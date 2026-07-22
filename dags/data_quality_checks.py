"""
Controles de calidad de datos sobre PostgreSQL.

Corre mas seguido que el pipeline principal para detectar degradacion entre
corridas: que la ingesta se haya cortado, o que entren filas que violan los
supuestos de los modelos.

Version anterior: validaba archivos JSON en /opt/airflow/data, un directorio
que no existe en esta arquitectura. Las tres tareas devolvian "directory does
not exist" y terminaban en verde, con lo cual el DAG reportaba salud sin
haber chequeado nada. Ahora los chequeos consultan la base y lanzan excepcion
cuando fallan, que es la unica forma de que Airflow los marque en rojo.
"""

import logging
import os
from datetime import datetime, timedelta

from airflow import DAG
from airflow.operators.bash import BashOperator
from airflow.operators.python import PythonOperator

logger = logging.getLogger(__name__)

DBT_PROJECT_DIR = os.getenv("DBT_PROJECT_DIR", "/opt/airflow/dbt")
DBT_PROFILES_DIR = os.getenv("DBT_PROFILES_DIR", "/opt/airflow/dbt")

# Umbrales de frescura de CARGA (created_at), no de evento (published_at).
# El pipeline corre cada 4h; si pasan mas de 6h sin cargar nada, algo se rompio.
# Se mide la carga y no el evento a proposito: NewsAPI free publica articulos
# con retraso, asi que medir published_at daria falsos positivos aunque la
# ingesta este corriendo bien. La currency del evento se reporta en
# mart_pipeline_health como señal informativa, no como gate duro. Consistente
# con el loaded_at_field de sources.yml y con dbt source freshness.
MAX_NEWS_AGE_HOURS = 6
MAX_PRICE_AGE_HOURS = 6

default_args = {
    "owner": "data-quality-team",
    # False a proposito: un chequeo de calidad fallido no debe bloquear los
    # chequeos de las horas siguientes. Con depends_on_past=True, una unica
    # falla dejaba el DAG trabado indefinidamente.
    "depends_on_past": False,
    "email_on_failure": False,
    "email_on_retry": False,
    "retries": 1,
    "retry_delay": timedelta(minutes=10),
}

dag = DAG(
    "data_quality_checks",
    default_args=default_args,
    description="Chequeos de frescura y calidad sobre los datos en PostgreSQL",
    start_date=datetime(2024, 1, 1),
    schedule="0 */2 * * *",  # Cada 2 horas
    catchup=False,
    tags=["data-quality", "dbt", "testing"],
)


def _db_config() -> dict:
    return {
        "host": os.getenv("DB_HOST", "db"),
        "database": os.getenv("DB_NAME", "financial_sentiment"),
        "user": os.getenv("DB_USER", "postgres"),
        "password": os.getenv("DB_PASSWORD", "password"),
        "port": int(os.getenv("DB_PORT", "5432")),
    }


def check_source_freshness(**context):
    """
    Verifica que las tablas crudas tengan datos recientes.

    Lanza AirflowException si algo esta fuera de umbral: devolver un string
    con el problema, como hacia la version anterior, deja la tarea en verde.
    """
    import psycopg2
    from airflow.exceptions import AirflowException

    problems = []

    with psycopg2.connect(**_db_config()) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT
                    COUNT(*),
                    EXTRACT(EPOCH FROM (NOW() - MAX(created_at))) / 3600
                FROM news_with_sentiment
                """
            )
            news_count, news_age_hours = cur.fetchone()

            if news_count == 0:
                problems.append("news_with_sentiment esta vacia")
            elif news_age_hours is not None and news_age_hours > MAX_NEWS_AGE_HOURS:
                problems.append(
                    f"ultima carga de noticias hace {news_age_hours:.1f}h "
                    f"(umbral {MAX_NEWS_AGE_HOURS}h)"
                )

            cur.execute(
                """
                SELECT
                    COUNT(*),
                    EXTRACT(EPOCH FROM (NOW() - MAX(created_at))) / 3600
                FROM stock_prices
                """
            )
            price_count, price_age_hours = cur.fetchone()

            if price_count == 0:
                problems.append("stock_prices esta vacia")
            elif price_age_hours is not None and price_age_hours > MAX_PRICE_AGE_HOURS:
                problems.append(
                    f"ultima carga de precios hace {price_age_hours:.1f}h "
                    f"(umbral {MAX_PRICE_AGE_HOURS}h)"
                )

    if problems:
        raise AirflowException("Frescura degradada: " + "; ".join(problems))

    logger.info(
        "Frescura OK: %s noticias, %s precios",
        news_count,
        price_count,
    )
    return f"news={news_count} prices={price_count}"


def check_referential_integrity(**context):
    """
    Chequeos que dbt no cubre porque involucran las tablas crudas antes de
    que staging las filtre: filas que la limpieza va a descartar en silencio.
    """
    import psycopg2
    from airflow.exceptions import AirflowException

    problems = []

    with psycopg2.connect(**_db_config()) as conn:
        with conn.cursor() as cur:
            # Scores fuera del rango que devuelve TextBlob: indicaria un bug
            # en la ingesta, no un dato legitimo.
            cur.execute(
                """
                SELECT COUNT(*) FROM news_with_sentiment
                WHERE sentiment_score IS NOT NULL
                  AND (sentiment_score < -1 OR sentiment_score > 1)
                """
            )
            out_of_range = cur.fetchone()[0]
            if out_of_range:
                problems.append(f"{out_of_range} scores fuera de [-1, 1]")

            # Precios no positivos: dato corrupto de la API.
            cur.execute("SELECT COUNT(*) FROM stock_prices WHERE close <= 0")
            bad_prices = cur.fetchone()[0]
            if bad_prices:
                problems.append(f"{bad_prices} cierres <= 0")

            # Velas imposibles.
            cur.execute("SELECT COUNT(*) FROM stock_prices WHERE high < low")
            bad_candles = cur.fetchone()[0]
            if bad_candles:
                problems.append(f"{bad_candles} filas con high < low")

    if problems:
        raise AirflowException("Integridad comprometida: " + "; ".join(problems))

    logger.info("Integridad OK")
    return "integrity ok"


freshness_check = PythonOperator(
    task_id="check_source_freshness",
    python_callable=check_source_freshness,
    dag=dag,
)

integrity_check = PythonOperator(
    task_id="check_referential_integrity",
    python_callable=check_referential_integrity,
    dag=dag,
)

# Las aserciones declaradas en los schema.yml de dbt. Corre despues de los
# chequeos sobre las tablas crudas: si la fuente ya esta rota, saber que los
# modelos derivados tambien lo estan no agrega informacion.
dbt_test = BashOperator(
    task_id="dbt_test",
    bash_command=(
        # log/target a /tmp: el usuario airflow no puede escribir en el
        # proyecto dbt montado desde el host.
        f"cd {DBT_PROJECT_DIR} && "
        f"DBT_LOG_PATH=/tmp/dbt/logs DBT_TARGET_PATH=/tmp/dbt/target "
        f"dbt test --profiles-dir {DBT_PROFILES_DIR} --target prod"
    ),
    dag=dag,
)

[freshness_check, integrity_check] >> dbt_test
