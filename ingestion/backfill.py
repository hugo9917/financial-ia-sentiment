#!/usr/bin/env python3
"""
Backfill de datos historicos reales.

Carga series densas, no una foto puntual. Los scripts previos de ingesta
descargaban 30 dias de historia y guardaban unicamente la ultima fila
(`hist.iloc[-1]`), lo que dejaba un punto por simbolo: insuficiente para
calcular correlaciones, que es el objetivo del proyecto.

Uso:
    python -m ingestion.backfill stocks --days 60
    python -m ingestion.backfill news --days 25
    python -m ingestion.backfill stocks --dry-run    # sin escribir en la base

Es idempotente: reejecutarlo actualiza las filas existentes en vez de
duplicarlas, apoyandose en las constraints unicas del esquema.
"""

# La imagen de Airflow 2.7 corre Python 3.8, que evalua las anotaciones de
# funcion en tiempo de definicion y no soporta `list[tuple]` ni `dict | None`.
# Este import las vuelve perezosas (strings), asi el mismo archivo corre igual
# en 3.8 (Airflow) y en 3.11+ (backend / local).
from __future__ import annotations

import argparse
import logging
import os
import sys
from datetime import datetime, timedelta, timezone

import psycopg2
from psycopg2.extras import execute_values

# Tamaño de lote para las escrituras por batch.
PAGE_SIZE = 500


def _insert_in_batches(cur, statement: str, rows: list[tuple]) -> int:
    """
    Ejecuta execute_values por lotes y suma las filas afectadas.

    execute_values con page_size hace varios round-trips internamente, pero
    cur.rowcount queda con el conteo del ULTIMO lote solamente. Sumar lote a
    lote es lo unico que da un total real: si no, el script reporta menos
    filas de las que escribio.
    """
    affected = 0
    for start in range(0, len(rows), PAGE_SIZE):
        batch = rows[start : start + PAGE_SIZE]
        execute_values(cur, statement, batch, page_size=PAGE_SIZE)
        affected += cur.rowcount
    return affected

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s"
)
logger = logging.getLogger("backfill")

DB_CONFIG = {
    "host": os.getenv("DB_HOST", os.getenv("PG_HOST", "localhost")),
    "dbname": os.getenv("DB_NAME", os.getenv("PG_DB", "financial_sentiment")),
    "user": os.getenv("DB_USER", os.getenv("PG_USER", "postgres")),
    "password": os.getenv("DB_PASSWORD", os.getenv("PG_PASSWORD", "password")),
    "port": int(os.getenv("DB_PORT", os.getenv("PG_PORT", "5432"))),
}

SYMBOLS = ["AAPL", "GOOGL", "MSFT", "TSLA", "META", "NVDA", "AMZN"]

# Consultas de mercado general. El modelo de sentimiento agrega a nivel
# mercado (ver dbt/models/intermediate/int_news_hourly.sql), asi que interesa
# cobertura amplia y no noticias atribuidas a un unico ticker.
#
# Los terminos van entre comillas y se buscan solo en el titulo: con busqueda
# de texto completo y terminos sueltos, NewsAPI devolvia notas del Mundial y
# de brotes alimentarios porque mencionaban "market" o "stock" al pasar. Ese
# ruido entra directo al score de sentimiento y contamina la correlacion.
NEWS_QUERIES = [
    '"stock market" OR "stocks"',
    '"federal reserve" OR "interest rates"',
    '"earnings" OR "wall street"',
    '"nasdaq" OR "s&p 500" OR "dow jones"',
    '"inflation" OR "recession"',
]

# Restringir a prensa financiera es la segunda linea de defensa: aunque un
# titular coincida por casualidad, la fuente acota el dominio.
NEWS_DOMAINS = ",".join(
    [
        "reuters.com",
        "bloomberg.com",
        "cnbc.com",
        "marketwatch.com",
        "ft.com",
        "wsj.com",
        "finance.yahoo.com",
        "fortune.com",
        "barrons.com",
        "investing.com",
    ]
)


# =============================================================================
# PRECIOS
# =============================================================================


def fetch_stock_history(days: int) -> list[tuple]:
    """
    Descarga velas horarias reales de Yahoo Finance.

    Intervalo de 60m: Yahoo solo sirve intradiario hasta 730 dias atras, y la
    granularidad horaria es la que necesita fct_sentiment_price_hourly. Con
    velas diarias todas las filas caerian en la misma hora y la correlacion
    horaria perderia sentido.
    """
    import yfinance as yf

    rows: list[tuple] = []

    for symbol in SYMBOLS:
        try:
            history = yf.Ticker(symbol).history(
                period=f"{days}d", interval="60m", auto_adjust=False
            )
        except Exception as exc:  # noqa: BLE001
            logger.error("Fallo la descarga de %s: %s", symbol, exc)
            continue

        if history.empty:
            logger.warning("Sin datos para %s", symbol)
            continue

        # El cierre previo permite calcular la variacion de cada vela. shift(1)
        # deja NaN en la primera fila, que se omite mas abajo.
        previous_close = history["Close"].shift(1)

        for ts, row in history.iterrows():
            close = float(row["Close"])
            prev = previous_close.loc[ts]

            if prev is None or prev != prev or prev <= 0:  # NaN o invalido
                change = None
                change_percent = None
            else:
                change = round(close - float(prev), 4)
                change_percent = round((change / float(prev)) * 100, 4)

            # La columna es TIMESTAMP sin zona: se normaliza a UTC y se quita
            # el tzinfo para que no dependa de la zona del proceso.
            timestamp = ts.tz_convert("UTC").tz_localize(None) if ts.tzinfo else ts

            rows.append(
                (
                    symbol,
                    timestamp.to_pydatetime(),
                    float(row["Open"]),
                    float(row["High"]),
                    float(row["Low"]),
                    close,
                    int(row["Volume"]),
                    change,
                    change_percent,
                )
            )

        logger.info("%s: %s velas horarias", symbol, len(history))

    return rows


def store_stock_rows(rows: list[tuple]) -> int:
    """Inserta las velas, actualizando las que ya existan."""
    if not rows:
        return 0

    with psycopg2.connect(**DB_CONFIG) as conn:
        with conn.cursor() as cur:
            return _insert_in_batches(
                cur,
                """
                INSERT INTO stock_prices
                    (symbol, timestamp, open, high, low, close, volume,
                     change, change_percent)
                VALUES %s
                ON CONFLICT (symbol, timestamp) DO UPDATE SET
                    open = EXCLUDED.open,
                    high = EXCLUDED.high,
                    low = EXCLUDED.low,
                    close = EXCLUDED.close,
                    volume = EXCLUDED.volume,
                    change = EXCLUDED.change,
                    change_percent = EXCLUDED.change_percent
                """,
                rows,
            )


# =============================================================================
# NOTICIAS
# =============================================================================


def fetch_news(days: int) -> list[tuple]:
    """
    Descarga noticias reales de NewsAPI y les calcula sentimiento.

    El plan gratuito de NewsAPI solo cubre ~30 dias hacia atras y limita el
    volumen por request, por eso se consultan varios terminos amplios en vez
    de uno solo.
    """
    import requests
    from textblob import TextBlob

    api_key = os.getenv("NEWS_API_KEY")
    if not api_key:
        logger.error("Falta NEWS_API_KEY en el entorno")
        return []

    since = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%d")
    seen_urls: set[str] = set()
    rows: list[tuple] = []

    for query in NEWS_QUERIES:
        try:
            response = requests.get(
                "https://newsapi.org/v2/everything",
                params={
                    "q": query,
                    "searchIn": "title",
                    "domains": NEWS_DOMAINS,
                    "language": "en",
                    "sortBy": "publishedAt",
                    "pageSize": 100,
                    "from": since,
                    "apiKey": api_key,
                },
                timeout=30,
            )
            response.raise_for_status()
        except requests.RequestException as exc:
            logger.error("Fallo la consulta %r: %s", query, exc)
            continue

        payload = response.json()
        if payload.get("status") != "ok":
            logger.error("NewsAPI rechazo %r: %s", query, payload.get("message"))
            continue

        articles = payload.get("articles", [])
        logger.info("%r: %s articulos", query, len(articles))

        for article in articles:
            url = article.get("url")
            title = article.get("title")

            # La URL es la clave natural de deduplicacion; el mismo articulo
            # aparece en varias consultas.
            if not url or not title or url in seen_urls:
                continue
            seen_urls.add(url)

            description = article.get("description") or ""
            blob = TextBlob(f"{title}. {description}")

            published_raw = article.get("publishedAt")
            try:
                published_at = datetime.fromisoformat(
                    published_raw.replace("Z", "+00:00")
                ).replace(tzinfo=None)
            except (AttributeError, ValueError):
                continue

            rows.append(
                (
                    title,
                    description or None,
                    url,
                    published_at,
                    (article.get("source") or {}).get("name"),
                    round(blob.sentiment.polarity, 4),
                    round(blob.sentiment.subjectivity, 4),
                    None,  # symbol: son noticias de mercado, sin ticker asignado
                )
            )

    return rows


def store_news_rows(rows: list[tuple]) -> int:
    """Inserta las noticias, ignorando las ya conocidas por URL."""
    if not rows:
        return 0

    with psycopg2.connect(**DB_CONFIG) as conn:
        with conn.cursor() as cur:
            return _insert_in_batches(
                cur,
                """
                INSERT INTO news_with_sentiment
                    (title, description, url, published_at, source_name,
                     sentiment_score, sentiment_subjectivity, symbol)
                VALUES %s
                ON CONFLICT (url) DO NOTHING
                """,
                rows,
            )


# =============================================================================
# CLI
# =============================================================================


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", choices=["stocks", "news", "all"])
    parser.add_argument(
        "--days",
        type=int,
        default=60,
        help="Dias hacia atras (precios: hasta 730; noticias: ~30 en plan free)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Descarga y reporta sin escribir en la base",
    )
    args = parser.parse_args()

    total = 0

    if args.source in ("stocks", "all"):
        rows = fetch_stock_history(args.days)
        logger.info("Precios descargados: %s filas", len(rows))
        if args.dry_run:
            for row in rows[:3]:
                logger.info("  muestra: %s", row)
        else:
            stored = store_stock_rows(rows)
            logger.info("Precios escritos: %s", stored)
            total += stored

    if args.source in ("news", "all"):
        rows = fetch_news(min(args.days, 30))
        logger.info("Noticias descargadas: %s articulos unicos", len(rows))
        if args.dry_run:
            for row in rows[:3]:
                logger.info("  muestra: %s | score=%s", row[0][:60], row[5])
        else:
            stored = store_news_rows(rows)
            logger.info("Noticias escritas: %s", stored)
            total += stored

    if not args.dry_run:
        logger.info("Total de filas escritas: %s", total)
        logger.info("Siguiente paso: cd dbt && dbt build")

    return 0


if __name__ == "__main__":
    sys.exit(main())
