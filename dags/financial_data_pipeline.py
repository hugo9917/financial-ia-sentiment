"""
Pipeline de datos financieros y analisis de sentimiento.

Division de responsabilidades:
  * Airflow orquesta y ejecuta la ingesta (E y L: traer de las APIs a Postgres).
  * dbt hace toda la transformacion (T) y valida con sus propios tests.

La logica de correlacion vivia antes como SQL embebido en este archivo; ahora
es dbt/models/marts/fct_sentiment_price_hourly.sql, versionado y testeado.
"""

import os
from datetime import datetime, timedelta

from airflow import DAG
from airflow.operators.bash import BashOperator
from airflow.operators.python import PythonOperator

# Directorio del proyecto dbt dentro del contenedor de Airflow.
DBT_PROJECT_DIR = os.getenv("DBT_PROJECT_DIR", "/opt/airflow/dbt")
DBT_PROFILES_DIR = os.getenv("DBT_PROFILES_DIR", "/opt/airflow/dbt")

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
    description="Ingesta de datos financieros y transformacion con dbt",
    start_date=datetime(2024, 1, 1),
    schedule="0 */4 * * *",  # Cada 4 horas
    catchup=False,
    tags=["financial", "sentiment", "data-pipeline"],
)


def ingest_financial_data(**context):
    """
    Función para ingesta de datos financieros desde APIs
    """
    import requests
    import pandas as pd
    import psycopg2
    from datetime import datetime, timedelta
    import os
    import logging

    # Configurar logging
    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger(__name__)

    # Configuración de la base de datos
    DB_CONFIG = {
        "host": os.getenv("DB_HOST", "postgres"),
        "database": os.getenv("DB_NAME", "financial_sentiment"),
        "user": os.getenv("DB_USER", "postgres"),
        "password": os.getenv("DB_PASSWORD", "password"),
        "port": int(os.getenv("DB_PORT", "5432")),
    }

    # Configuración de APIs
    ALPHA_VANTAGE_KEY = os.getenv("ALPHA_VANTAGE_KEY", "demo_key")
    NEWS_API_KEY = os.getenv("NEWS_API_KEY", "demo_key")

    try:
        # Conectar a la base de datos
        conn = psycopg2.connect(**DB_CONFIG)
        cursor = conn.cursor()

        # Obtener noticias financieras
        logger.info("Obteniendo noticias financieras...")

        if NEWS_API_KEY != "demo_key":
            # Usar API real
            symbols = ["AAPL", "MSFT", "GOOGL", "TSLA", "AMZN"]
            all_news = []

            for symbol in symbols:
                news_url = f"https://newsapi.org/v2/everything?q={symbol}&apiKey={NEWS_API_KEY}&pageSize=10&sortBy=publishedAt"
                response = requests.get(news_url, timeout=30)

                if response.status_code == 200:
                    news_data = response.json()
                    if news_data.get("articles"):
                        for article in news_data["articles"]:
                            article["symbol"] = symbol
                            all_news.append(article)
                else:
                    logger.warning(
                        f"Error obteniendo noticias para {symbol}: {response.status_code}"
                    )
        else:
            # Datos de ejemplo para desarrollo
            all_news = [
                {
                    "title": f'Sample Financial News for AAPL {datetime.now().strftime("%H:%M")}',
                    "description": "This is a sample financial news article for testing purposes.",
                    "publishedAt": datetime.now().isoformat(),
                    "url": "https://example.com",
                    "source": {"name": "Sample News"},
                    "symbol": "AAPL",
                },
                {
                    "title": f'Sample Financial News for MSFT {datetime.now().strftime("%H:%M")}',
                    "description": "Another sample financial news article for testing.",
                    "publishedAt": datetime.now().isoformat(),
                    "url": "https://example.com",
                    "source": {"name": "Sample News"},
                    "symbol": "MSFT",
                },
            ]

        # Obtener precios de acciones
        logger.info("Obteniendo precios de acciones...")

        if ALPHA_VANTAGE_KEY != "demo_key":
            # Usar API real
            symbols = ["AAPL", "MSFT", "GOOGL", "TSLA", "AMZN"]
            all_stocks = []

            for symbol in symbols:
                stock_url = f"https://www.alphavantage.co/query?function=TIME_SERIES_INTRADAY&symbol={symbol}&interval=1min&apikey={ALPHA_VANTAGE_KEY}"
                response = requests.get(stock_url, timeout=30)

                if response.status_code == 200:
                    stock_data = response.json()
                    if "Time Series (1min)" in stock_data:
                        for timestamp, values in stock_data[
                            "Time Series (1min)"
                        ].items():
                            values["symbol"] = symbol
                            values["timestamp"] = timestamp
                            all_stocks.append(values)
                else:
                    logger.warning(
                        f"Error obteniendo precios para {symbol}: {response.status_code}"
                    )
        else:
            # Datos de ejemplo para desarrollo
            current_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            all_stocks = [
                {
                    "1. open": "150.00",
                    "2. high": "151.00",
                    "3. low": "149.00",
                    "4. close": "150.50",
                    "5. volume": "1000000",
                    "symbol": "AAPL",
                    "timestamp": current_time,
                },
                {
                    "1. open": "340.00",
                    "2. high": "342.00",
                    "3. low": "339.00",
                    "4. close": "341.50",
                    "5. volume": "800000",
                    "symbol": "MSFT",
                    "timestamp": current_time,
                },
            ]

        # Guardar noticias en la base de datos
        logger.info("Guardando noticias en la base de datos...")
        for news in all_news:
            cursor.execute(
                """
                INSERT INTO news_with_sentiment (title, description, url, published_at, source_name, symbol)
                VALUES (%s, %s, %s, %s, %s, %s)
                ON CONFLICT (url) DO NOTHING
            """,
                (
                    news.get("title", ""),
                    news.get("description", ""),
                    news.get("url", ""),
                    datetime.fromisoformat(news["publishedAt"].replace("Z", "+00:00")),
                    news.get("source", {}).get("name", "Unknown"),
                    news.get("symbol", "UNKNOWN"),
                ),
            )

        # Guardar precios en la base de datos
        logger.info("Guardando precios en la base de datos...")
        for stock in all_stocks:
            cursor.execute(
                """
                INSERT INTO stock_prices (symbol, timestamp, open, high, low, close, volume)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (symbol, timestamp) DO NOTHING
            """,
                (
                    stock["symbol"],
                    datetime.strptime(stock["timestamp"], "%Y-%m-%d %H:%M:%S"),
                    float(stock["1. open"]),
                    float(stock["2. high"]),
                    float(stock["3. low"]),
                    float(stock["4. close"]),
                    int(stock["5. volume"]),
                ),
            )

        conn.commit()
        cursor.close()
        conn.close()

        logger.info(
            f"Pipeline completado: {len(all_news)} noticias, {len(all_stocks)} precios"
        )
        return f"Data ingested successfully: {len(all_news)} news, {len(all_stocks)} stock prices"

    except Exception as e:
        logger.error(f"Error in data ingestion: {str(e)}")
        raise


def process_sentiment(**context):
    """
    Función para procesar análisis de sentimiento usando TextBlob
    """
    import psycopg2
    import pandas as pd
    from textblob import TextBlob
    from datetime import datetime
    import os
    import logging

    # Configurar logging
    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger(__name__)

    # Configuración de la base de datos
    DB_CONFIG = {
        "host": os.getenv("DB_HOST", "postgres"),
        "database": os.getenv("DB_NAME", "financial_sentiment"),
        "user": os.getenv("DB_USER", "postgres"),
        "password": os.getenv("DB_PASSWORD", "password"),
        "port": int(os.getenv("DB_PORT", "5432")),
    }

    try:
        # Conectar a la base de datos
        conn = psycopg2.connect(**DB_CONFIG)
        cursor = conn.cursor()

        # Obtener noticias sin análisis de sentimiento
        cursor.execute(
            """
            SELECT id, title, description 
            FROM news_with_sentiment 
            WHERE sentiment_score IS NULL
            ORDER BY published_at DESC
            LIMIT 100
        """
        )

        news_to_process = cursor.fetchall()
        logger.info(f"Procesando sentimiento para {len(news_to_process)} noticias")

        for news_id, title, description in news_to_process:
            # Combinar título y descripción para análisis
            text = f"{title} {description}"

            # Análisis de sentimiento con TextBlob
            blob = TextBlob(text)
            sentiment_score = blob.sentiment.polarity
            sentiment_subjectivity = blob.sentiment.subjectivity

            # Actualizar la base de datos
            cursor.execute(
                """
                UPDATE news_with_sentiment 
                SET sentiment_score = %s, sentiment_subjectivity = %s
                WHERE id = %s
            """,
                (sentiment_score, sentiment_subjectivity, news_id),
            )

        conn.commit()
        cursor.close()
        conn.close()

        logger.info(
            f"Análisis de sentimiento completado para {len(news_to_process)} noticias"
        )
        return f"Sentiment analysis completed for {len(news_to_process)} articles"

    except Exception as e:
        logger.error(f"Error in sentiment processing: {str(e)}")
        raise



# =============================================================================
# TRANSFORMACION Y CALIDAD: delegadas a dbt
# =============================================================================
#
# `update_correlation_table` y `validate_data_quality` fueron eliminadas.
#
# La primera ejecutaba un INSERT ... SELECT contra columnas que no existen
# (s.close_price cuando la columna real es close) y un ON CONFLICT sobre una
# constraint inexistente: nunca pudo haber corrido con exito. Su reemplazo es
# el modelo dbt fct_sentiment_price_hourly.
#
# La segunda contaba filas y, ante un problema, solo escribia un warning y
# devolvia un string: la tarea terminaba en verde con datos malos. `dbt test`
# corta el pipeline de verdad cuando una asercion falla.

# Definir tareas
ingest_task = PythonOperator(
    task_id="ingest_financial_data",
    python_callable=ingest_financial_data,
    dag=dag,
)

sentiment_task = PythonOperator(
    task_id="process_sentiment",
    python_callable=process_sentiment,
    dag=dag,
)

# `dbt build` corre modelos y tests intercalados en orden de dependencias: si
# un test falla, los modelos aguas abajo no se construyen y no se propagan
# datos malos a los marts que consume la API.
dbt_build_task = BashOperator(
    task_id="dbt_build",
    bash_command=(
        f"cd {DBT_PROJECT_DIR} && "
        f"dbt build --profiles-dir {DBT_PROFILES_DIR} --target prod"
    ),
    dag=dag,
)

# La frescura se chequea despues del build para no bloquearlo: que la fuente
# este atrasada es una alerta operativa, no un motivo para no transformar lo
# que ya se tiene.
dbt_freshness_task = BashOperator(
    task_id="dbt_source_freshness",
    bash_command=(
        f"cd {DBT_PROJECT_DIR} && "
        f"dbt source freshness --profiles-dir {DBT_PROFILES_DIR} --target prod"
    ),
    dag=dag,
)

# Definir dependencias
ingest_task >> sentiment_task >> dbt_build_task >> dbt_freshness_task
