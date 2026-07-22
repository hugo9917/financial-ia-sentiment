"""
Pipeline de datos financieros y análisis de sentimiento.

División de responsabilidades:
  * Airflow orquesta y ejecuta (E y L: traer de las APIs a Postgres).
  * dbt hace toda la transformación (T) y valida con sus propios tests.

Flujo:
    ingest_stocks ─┐
                   ├─► dbt_build ─► dbt_source_freshness
    ingest_news  ──┘

La ingesta reutiliza ingestion/backfill.py, el mismo código probado que se
usa para la carga inicial. Con una ventana corta (--days 2) e idempotencia
(ON CONFLICT), cada corrida refresca lo reciente sin duplicar. La versión
anterior de este DAG tenía ~200 líneas de ingesta inline contra Alpha Vantage
(25 requests/día en el plan free); backfill.py usa yfinance, sin límites.

El sentimiento se calcula dentro de backfill.py al momento de insertar las
noticias, así que no hay una tarea de sentimiento separada.
"""

import os
from datetime import datetime, timedelta

from airflow import DAG
from airflow.operators.bash import BashOperator

DBT_PROJECT_DIR = os.getenv("DBT_PROJECT_DIR", "/opt/airflow/dbt")
DBT_PROFILES_DIR = os.getenv("DBT_PROFILES_DIR", "/opt/airflow/dbt")
INGESTION_DIR = os.getenv("INGESTION_DIR", "/opt/airflow/ingestion")

# dbt escribe logs y artefactos compilados dentro del proyecto por defecto,
# pero el proyecto se monta como volumen del host y el usuario airflow
# (uid 50000) no puede escribir ahí. Se redirigen a /tmp vía env vars
# (inequívocas, a diferencia de la posición de --log-path en el CLI) para no
# chocar con permisos ni ensuciar el working tree del host con target/ y logs/.
DBT_ENV = "DBT_LOG_PATH=/tmp/dbt/logs DBT_TARGET_PATH=/tmp/dbt/target"
DBT_FLAGS = f"--profiles-dir {DBT_PROFILES_DIR} --target prod"

# Ventana de refresco en cada corrida. Corta a propósito: el objetivo es
# mantener lo reciente al día, no re-descargar meses cada 4 horas.
INGEST_WINDOW_DAYS = 2

default_args = {
    "owner": "financial-sentiment-team",
    "depends_on_past": False,
    "email_on_failure": True,
    "email_on_retry": False,
    "retries": 2,
    "retry_delay": timedelta(minutes=5),
}

dag = DAG(
    "financial_data_pipeline",
    default_args=default_args,
    description="Ingesta de datos financieros y transformación con dbt",
    start_date=datetime(2024, 1, 1),
    schedule="0 */4 * * *",  # Cada 4 horas
    catchup=False,
    tags=["financial", "sentiment", "data-pipeline"],
)

# Precios: yfinance vía backfill.py. Sin límites de rate.
ingest_stocks = BashOperator(
    task_id="ingest_stocks",
    bash_command=(
        f"python {INGESTION_DIR}/backfill.py stocks --days {INGEST_WINDOW_DAYS}"
    ),
    dag=dag,
)

# Noticias: NewsAPI vía backfill.py, con sentimiento calculado al insertar.
ingest_news = BashOperator(
    task_id="ingest_news",
    bash_command=(
        f"python {INGESTION_DIR}/backfill.py news --days {INGEST_WINDOW_DAYS}"
    ),
    dag=dag,
)

# `dbt build` corre modelos y tests intercalados en orden de dependencias: si
# un test falla, los modelos aguas abajo no se construyen y no se propagan
# datos malos a los marts que consume la API.
dbt_build = BashOperator(
    task_id="dbt_build",
    bash_command=f"cd {DBT_PROJECT_DIR} && {DBT_ENV} dbt build {DBT_FLAGS}",
    dag=dag,
)

# La frescura se chequea después del build para no bloquearlo: que la fuente
# esté atrasada es una alerta operativa, no un motivo para no transformar lo
# que ya se tiene.
dbt_freshness = BashOperator(
    task_id="dbt_source_freshness",
    bash_command=(
        f"cd {DBT_PROJECT_DIR} && {DBT_ENV} dbt source freshness {DBT_FLAGS}"
    ),
    dag=dag,
)

[ingest_stocks, ingest_news] >> dbt_build >> dbt_freshness
