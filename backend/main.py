"""
Backend del proyecto Puerta Grande.

La API es una capa fina de solo-lectura sobre los modelos que materializa dbt.
No genera datos ni calcula agregaciones: si un endpoint no tiene datos que
servir, lo dice explicitamente en vez de devolver valores inventados.
"""

import logging
import re
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone

import db
import uvicorn
from config import settings
from fastapi import FastAPI, HTTPException, Query, WebSocket, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse

logging.basicConfig(
    level=getattr(logging, settings.LOG_LEVEL.upper()),
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


# =============================================================================
# NOMBRES DE SCHEMA
# =============================================================================

_IDENTIFIER_RE = re.compile(r"^[a-z_][a-z0-9_]*$")


def _safe_identifier(name: str) -> str:
    """
    Los nombres de schema vienen de configuracion, no de input del usuario,
    pero igual se validan: interpolar un identificador sin verificar es la
    puerta de entrada mas comun a inyeccion SQL cuando la config es editable.
    """
    if not _IDENTIFIER_RE.match(name):
        raise ValueError(f"Nombre de schema invalido: {name!r}")
    return name


MARTS = _safe_identifier(settings.DBT_MARTS_SCHEMA)
STAGING = _safe_identifier(settings.DBT_STAGING_SCHEMA)


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _require_model(table: str, schema: str) -> None:
    """
    Falla con un mensaje accionable si el modelo de dbt todavia no existe.
    'Todavia no corrio dbt' y 'no hay datos' son problemas distintos y el
    consumidor de la API necesita poder distinguirlos.
    """
    if not db.table_exists(table, schema):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                f"El modelo {schema}.{table} no existe. "
                f"Ejecutar `dbt build` para materializar los modelos."
            ),
        )


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Iniciando aplicacion Puerta Grande")
    logger.info("Entorno: %s | Debug: %s", settings.ENVIRONMENT, settings.DEBUG)
    db.init_pool()
    yield
    db.close_pool()
    logger.info("Aplicacion detenida")


app = FastAPI(
    title="Puerta Grande - Financial Sentiment Analysis",
    description=(
        "API de solo-lectura sobre los marts de dbt: correlacion entre el "
        "sentimiento de noticias financieras y el movimiento de precios."
    ),
    version="2.0.0",
    docs_url="/docs" if settings.DEBUG else None,
    redoc_url="/redoc" if settings.DEBUG else None,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.CORS_ORIGINS.split(",") if o.strip()],
    allow_credentials=True,
    allow_methods=["GET"],
    allow_headers=["*"],
)

if settings.ENVIRONMENT == "production":
    app.add_middleware(
        TrustedHostMiddleware,
        allowed_hosts=["localhost", "127.0.0.1", "*.puertagrande.com"],
    )


# =============================================================================
# ENDPOINTS BASICOS
# =============================================================================


@app.get("/")
def root():
    """Informacion de la API."""
    return {
        "message": "Puerta Grande - Financial Sentiment Analysis API",
        "version": "2.0.0",
        "environment": settings.ENVIRONMENT,
        "docs": "/docs" if settings.DEBUG else "deshabilitado en produccion",
    }


@app.get("/health")
def health_check():
    """
    Health check real: verifica la conexion a la base. Devuelve 503 si la base
    no responde, para que orquestadores y load balancers puedan actuar.
    """
    database_ok = db.check_connection()

    payload = {
        "status": "healthy" if database_ok else "unhealthy",
        "environment": settings.ENVIRONMENT,
        "checks": {"database": "ok" if database_ok else "unreachable"},
        "timestamp": _utc_now_iso(),
    }

    if not database_ok:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, content=payload
        )
    return payload


@app.get("/api/info")
def api_info():
    """Endpoints disponibles y su modelo de dbt de respaldo."""
    return {
        "name": "Puerta Grande API",
        "version": "2.0.0",
        "data_source": "modelos dbt materializados en PostgreSQL",
        "endpoints": {
            "/api/dashboard/stats": f"{MARTS}.fct_sentiment_price_hourly",
            "/api/sentiment/summary": f"{STAGING}.stg_news",
            "/api/sentiment/timeline": f"{MARTS}.fct_sentiment_price_hourly",
            "/api/correlation/analysis": f"{MARTS}.agg_sentiment_correlation_by_symbol",
            "/api/stocks/prices": f"{STAGING}.stg_stock_prices",
            "/api/news/latest": f"{STAGING}.stg_news",
        },
    }


# =============================================================================
# SENTIMENT
# =============================================================================


@app.get("/api/sentiment/summary")
def get_sentiment_summary(hours: int = Query(720, ge=1, le=8760)):
    """Resumen agregado del sentimiento en la ventana pedida."""
    _require_model("stg_news", STAGING)
    since = datetime.now(timezone.utc) - timedelta(hours=hours)

    summary = db.fetch_one(
        f"""
        SELECT
            COUNT(*) AS total_news,
            AVG(sentiment_score) AS average_sentiment_score,
            AVG(sentiment_subjectivity) AS average_subjectivity,
            COUNT(*) FILTER (WHERE sentiment_category = 'positive')
                AS positive_count,
            COUNT(*) FILTER (WHERE sentiment_category = 'neutral')
                AS neutral_count,
            COUNT(*) FILTER (WHERE sentiment_category = 'negative')
                AS negative_count,
            MAX(published_at) AS last_published_at
        FROM {STAGING}.stg_news
        WHERE published_at >= %s
        """,
        (since,),
    )

    total = summary["total_news"] or 0
    if total == 0:
        return {
            "total_news": 0,
            "message": "Sin noticias en la ventana solicitada",
            "window_hours": hours,
        }

    def pct(count: int) -> float:
        return round((count / total) * 100, 2)

    return {
        "total_news": total,
        "positive_sentiment": pct(summary["positive_count"]),
        "neutral_sentiment": pct(summary["neutral_count"]),
        "negative_sentiment": pct(summary["negative_count"]),
        "average_sentiment_score": round(float(summary["average_sentiment_score"]), 4),
        "average_subjectivity": round(float(summary["average_subjectivity"]), 4),
        "window_hours": hours,
        "last_published_at": summary["last_published_at"],
    }


@app.get("/api/sentiment/timeline")
def get_sentiment_timeline(hours: int = Query(720, ge=1, le=8760)):
    """
    Serie horaria de sentimiento y precio promedio, tomada directamente del
    mart. Las horas sin noticias aparecen con sentimiento NULL, no con cero.
    """
    _require_model("fct_sentiment_price_hourly", MARTS)
    since = datetime.now(timezone.utc) - timedelta(hours=hours)

    rows = db.fetch_all(
        f"""
        SELECT
            hour                        AS time_period,
            AVG(avg_sentiment_score)    AS sentiment_score,
            AVG(avg_close_price)        AS avg_price,
            SUM(news_count)             AS news_volume,
            SUM(total_volume)           AS trade_volume
        FROM {MARTS}.fct_sentiment_price_hourly
        WHERE hour >= %s
        GROUP BY hour
        ORDER BY hour DESC
        """,
        (since,),
    )

    return {
        "timeline": [
            {
                "time_period": r["time_period"],
                "sentiment_score": (
                    round(float(r["sentiment_score"]), 4)
                    if r["sentiment_score"] is not None
                    else None
                ),
                "avg_price": (
                    round(float(r["avg_price"]), 2)
                    if r["avg_price"] is not None
                    else None
                ),
                "news_volume": int(r["news_volume"] or 0),
                "trade_volume": int(r["trade_volume"] or 0),
            }
            for r in rows
        ],
        "period_hours": hours,
        "granularity": "hourly",
        "points": len(rows),
    }


# =============================================================================
# CORRELACION
# =============================================================================


@app.get("/api/correlation/analysis")
def get_correlation_analysis():
    """
    Coeficientes de correlacion por simbolo, calculados por dbt.

    Se exponen el contemporaneo y el rezagado por separado: solo el segundo
    tiene lectura predictiva, y `is_significant` indica si la muestra alcanza
    para interpretarlo.
    """
    _require_model("agg_sentiment_correlation_by_symbol", MARTS)

    rows = db.fetch_all(f"""
        SELECT
            symbol,
            total_hours,
            hours_with_news,
            total_news_count,
            mean_sentiment_score,
            mean_hour_return_percent,
            volatility_hour_return_percent,
            corr_same_hour,
            corr_lagged,
            corr_lagged_ci_low,
            corr_lagged_ci_high,
            t_statistic_lagged,
            n_lagged,
            is_lagged_significant,
            has_sufficient_sample,
            first_hour,
            last_hour
        FROM {MARTS}.agg_sentiment_correlation_by_symbol
        ORDER BY symbol
        """)

    def as_float(value):
        return float(value) if value is not None else None

    return {
        "correlation_analysis": [
            {
                "symbol": r["symbol"],
                "total_hours": r["total_hours"],
                "hours_with_news": r["hours_with_news"],
                "total_news_count": r["total_news_count"],
                "mean_sentiment_score": as_float(r["mean_sentiment_score"]),
                "mean_hour_return_percent": as_float(r["mean_hour_return_percent"]),
                "volatility_percent": as_float(r["volatility_hour_return_percent"]),
                "correlation_same_hour": as_float(r["corr_same_hour"]),
                "correlation_lagged": as_float(r["corr_lagged"]),
                # Intervalo de confianza 95% (Fisher z) del coeficiente rezagado.
                "correlation_lagged_ci": [
                    as_float(r["corr_lagged_ci_low"]),
                    as_float(r["corr_lagged_ci_high"]),
                ],
                "t_statistic": as_float(r["t_statistic_lagged"]),
                "n_observations": r["n_lagged"],
                # Significancia real: el IC excluye el 0 (p < 0.05).
                "is_significant": r["is_lagged_significant"],
                "has_sufficient_sample": r["has_sufficient_sample"],
                "first_hour": r["first_hour"],
                "last_hour": r["last_hour"],
            }
            for r in rows
        ],
        "symbols": len(rows),
        "notes": (
            "correlation_lagged usa el sentimiento de la hora previa (unico con "
            "lectura predictiva). is_significant=true solo si su intervalo de "
            "confianza del 95% excluye el 0."
        ),
    }


@app.get("/api/correlation/backtest")
def get_correlation_backtest():
    """
    Resultado del backtest de la señal de sentimiento vs buy-and-hold, por
    símbolo, desde mart_sentiment_strategy_backtest.

    La señal es deliberadamente naive; el endpoint reporta el resultado sin
    inflarlo (typicamente la estrategia no le gana a comprar y esperar).
    """
    _require_model("mart_sentiment_strategy_backtest", MARTS)

    rows = db.fetch_all(f"""
        SELECT
            symbol, total_hours, hours_in_market,
            strategy_cum_return, buy_hold_cum_return, excess_return,
            hit_rate_percent, avg_hourly_strategy_return, strategy_return_stddev
        FROM {MARTS}.mart_sentiment_strategy_backtest
        ORDER BY excess_return DESC
        """)

    def as_float(v):
        return float(v) if v is not None else None

    results = [
        {
            "symbol": r["symbol"],
            "hours_in_market": r["hours_in_market"],
            "strategy_return_percent": as_float(r["strategy_cum_return"]),
            "buy_hold_return_percent": as_float(r["buy_hold_cum_return"]),
            "excess_return_percent": as_float(r["excess_return"]),
            "hit_rate_percent": as_float(r["hit_rate_percent"]),
        }
        for r in rows
    ]

    beat = sum(1 for r in results if (r["excess_return_percent"] or 0) > 0)

    return {
        "backtest": results,
        "symbols": len(results),
        "symbols_beating_buy_hold": beat,
        "notes": (
            "Señal naive, sin costos de transacción, sobre pocos meses. Ilustra "
            "el método; no es una estrategia desplegable."
        ),
    }


# =============================================================================
# STOCKS
# =============================================================================


@app.get("/api/stocks/prices")
def get_stock_prices(
    symbol: str | None = Query(None, max_length=10),
    hours: int = Query(168, ge=1, le=8760),
):
    """Observaciones de precio en la ventana pedida, opcionalmente por simbolo."""
    _require_model("stg_stock_prices", STAGING)
    since = datetime.now(timezone.utc) - timedelta(hours=hours)

    query = f"""
        SELECT
            symbol, price_at, open_price, high_price, low_price,
            close_price, volume, price_change, price_change_percent
        FROM {STAGING}.stg_stock_prices
        WHERE price_at >= %s
    """
    params: tuple = (since,)

    if symbol:
        query += " AND symbol = %s"
        params += (symbol.upper(),)

    query += " ORDER BY symbol, price_at DESC"

    rows = db.fetch_all(query, params)

    return {
        "stocks": [
            {
                "symbol": r["symbol"],
                "timestamp": r["price_at"],
                "open": float(r["open_price"]) if r["open_price"] is not None else None,
                "high": float(r["high_price"]) if r["high_price"] is not None else None,
                "low": float(r["low_price"]) if r["low_price"] is not None else None,
                "close": float(r["close_price"]),
                "price": float(r["close_price"]),
                "volume": int(r["volume"] or 0),
                "change": (
                    float(r["price_change"]) if r["price_change"] is not None else None
                ),
                "change_percent": (
                    float(r["price_change_percent"])
                    if r["price_change_percent"] is not None
                    else None
                ),
            }
            for r in rows
        ],
        "count": len(rows),
        "window_hours": hours,
    }


@app.get("/api/stocks/symbols")
def get_tracked_symbols():
    """Simbolos con datos disponibles y su ultima observacion."""
    _require_model("stg_stock_prices", STAGING)

    rows = db.fetch_all(f"""
        SELECT
            symbol,
            COUNT(*)        AS observations,
            MIN(price_at)   AS first_seen,
            MAX(price_at)   AS last_seen
        FROM {STAGING}.stg_stock_prices
        GROUP BY symbol
        ORDER BY symbol
        """)
    return {"symbols": rows, "count": len(rows)}


# =============================================================================
# NOTICIAS
# =============================================================================


@app.get("/api/news/latest")
def get_latest_news(
    limit: int = Query(50, ge=1, le=200),
    sentiment: str | None = Query(None, pattern="^(positive|neutral|negative)$"),
):
    """Ultimas noticias con su sentimiento, desde el modelo de staging."""
    _require_model("stg_news", STAGING)

    query = f"""
        SELECT
            news_id, title, description, url, source_name, symbol,
            published_at, sentiment_score, sentiment_subjectivity,
            sentiment_category
        FROM {STAGING}.stg_news
    """
    params: tuple = ()

    if sentiment:
        query += " WHERE sentiment_category = %s"
        params += (sentiment,)

    query += " ORDER BY published_at DESC LIMIT %s"
    params += (limit,)

    rows = db.fetch_all(query, params)

    return {
        "news": [
            {
                "id": r["news_id"],
                "title": r["title"],
                "description": r["description"],
                "url": r["url"],
                "source_name": r["source_name"],
                "symbol": r["symbol"],
                "published_at": r["published_at"],
                "sentiment_score": float(r["sentiment_score"]),
                "sentiment_subjectivity": (
                    float(r["sentiment_subjectivity"])
                    if r["sentiment_subjectivity"] is not None
                    else None
                ),
                "sentiment_label": r["sentiment_category"],
            }
            for r in rows
        ],
        "count": len(rows),
    }


# =============================================================================
# OBSERVABILIDAD
# =============================================================================


@app.get("/api/pipeline/health")
def get_pipeline_health():
    """
    Salud del pipeline por fuente, desde el modelo dbt mart_pipeline_health.

    Responde "¿cómo sé que el pipeline está sano?": volumen, antigüedad de la
    última carga (liveness) y del último evento (currency), y un semáforo.
    """
    _require_model("mart_pipeline_health", MARTS)

    rows = db.fetch_all(f"""
        SELECT
            source_name, row_count, last_loaded_at, last_event_at,
            hours_since_last_load, hours_since_last_event, freshness_status
        FROM {MARTS}.mart_pipeline_health
        ORDER BY source_name
        """)

    def as_float(v):
        return float(v) if v is not None else None

    sources = [
        {
            "source": r["source_name"],
            "row_count": r["row_count"],
            "last_loaded_at": r["last_loaded_at"],
            "last_event_at": r["last_event_at"],
            "hours_since_last_load": as_float(r["hours_since_last_load"]),
            "hours_since_last_event": as_float(r["hours_since_last_event"]),
            "status": r["freshness_status"],
        }
        for r in rows
    ]

    # El estado global es el peor de las fuentes: si algo está en error, el
    # pipeline no está sano aunque el resto esté bien.
    severity = {"ok": 0, "warn": 1, "error": 2, "empty": 3}
    overall = "ok"
    for s in sources:
        if severity.get(s["status"], 0) > severity.get(overall, 0):
            overall = s["status"]

    return {
        "overall_status": overall if sources else "unknown",
        "sources": sources,
        "generated_at": _utc_now_iso(),
    }


# =============================================================================
# DASHBOARD
# =============================================================================


@app.get("/api/dashboard/stats")
def get_dashboard_stats():
    """Metricas de cabecera, todas derivadas de los modelos de dbt."""
    _require_model("fct_sentiment_price_hourly", MARTS)
    _require_model("stg_news", STAGING)

    news = db.fetch_one(f"""
        SELECT
            COUNT(*)             AS total_news_analyzed,
            AVG(sentiment_score) AS average_sentiment,
            MAX(published_at)    AS last_news_at
        FROM {STAGING}.stg_news
        """)

    coverage = db.fetch_one(f"""
        SELECT
            COUNT(DISTINCT symbol) AS total_stocks_tracked,
            MAX(hour)              AS last_hour_modeled
        FROM {MARTS}.fct_sentiment_price_hourly
        """)

    correlation = None
    if db.table_exists("agg_sentiment_correlation_by_symbol", MARTS):
        # Solo promedia coeficientes estadisticamente significativos (IC excluye
        # el 0). Si ninguno lo es, devuelve NULL: no hay señal que reportar.
        correlation = db.fetch_one(f"""
            SELECT AVG(corr_lagged) AS avg_lagged_correlation
            FROM {MARTS}.agg_sentiment_correlation_by_symbol
            WHERE is_lagged_significant
            """)

    avg_corr = (correlation or {}).get("avg_lagged_correlation")

    return {
        "total_news_analyzed": news["total_news_analyzed"] or 0,
        "total_stocks_tracked": coverage["total_stocks_tracked"] or 0,
        "average_sentiment": (
            round(float(news["average_sentiment"]), 4)
            if news["average_sentiment"] is not None
            else None
        ),
        # None significa que ningun simbolo alcanza la muestra minima todavia,
        # no que la correlacion sea cero.
        "average_lagged_correlation": (
            round(float(avg_corr), 4) if avg_corr is not None else None
        ),
        "last_news_at": news["last_news_at"],
        "last_hour_modeled": coverage["last_hour_modeled"],
        "generated_at": _utc_now_iso(),
    }


# =============================================================================
# WEBSOCKET
# =============================================================================

from websocket_manager import manager, websocket_endpoint  # noqa: E402


@app.websocket("/ws")
async def websocket_handler(websocket: WebSocket):
    """Canal de actualizaciones en tiempo real."""
    await websocket_endpoint(websocket)


@app.get("/ws/stats")
def get_websocket_stats():
    """Estadisticas de conexiones WebSocket activas."""
    return {
        "websocket_stats": manager.get_connection_stats(),
        "timestamp": _utc_now_iso(),
    }


# =============================================================================
# METRICAS
# =============================================================================


@app.get("/metrics", response_class=PlainTextResponse)
def get_metrics():
    """
    Metricas en formato Prometheus, derivadas del estado real del pipeline.
    Sirven para alertar sobre frescura: si last_news_age_seconds crece sin
    parar, la ingesta se corto.
    """
    database_ok = db.check_connection()
    lines = [
        "# HELP puertagrande_database_up Conexion a PostgreSQL disponible",
        "# TYPE puertagrande_database_up gauge",
        f"puertagrande_database_up {1 if database_ok else 0}",
    ]

    if database_ok and db.table_exists("stg_news", STAGING):
        row = db.fetch_one(f"""
            SELECT
                COUNT(*) AS news_total,
                EXTRACT(EPOCH FROM (NOW() - MAX(published_at))) AS last_news_age_seconds
            FROM {STAGING}.stg_news
            """)
        lines += [
            "",
            "# HELP puertagrande_news_total Noticias modeladas",
            "# TYPE puertagrande_news_total counter",
            f"puertagrande_news_total {row['news_total'] or 0}",
        ]
        age_seconds = row["last_news_age_seconds"]
        if age_seconds is not None:
            lines += [
                "",
                "# HELP puertagrande_last_news_age_seconds "
                "Antiguedad de la noticia mas reciente",
                "# TYPE puertagrande_last_news_age_seconds gauge",
                f"puertagrande_last_news_age_seconds {int(age_seconds)}",
            ]

    # Frescura por fuente desde el modelo de salud: una serie por tabla, con
    # label source y status. Deja armar alertas de Prometheus del tipo
    # "avisar si alguna fuente pasa a status=error".
    if database_ok and db.table_exists("mart_pipeline_health", MARTS):
        health = db.fetch_all(f"""
            SELECT source_name, row_count, hours_since_last_load, freshness_status
            FROM {MARTS}.mart_pipeline_health
            """)
        if health:
            lines += [
                "",
                "# HELP puertagrande_source_load_age_hours "
                "Horas desde la ultima carga por fuente",
                "# TYPE puertagrande_source_load_age_hours gauge",
            ]
            for h in health:
                age = h["hours_since_last_load"]
                if age is not None:
                    lines.append(
                        f"puertagrande_source_load_age_hours"
                        f'{{source="{h["source_name"]}",'
                        f'status="{h["freshness_status"]}"}} {float(age)}'
                    )

    return "\n".join(lines) + "\n"


# =============================================================================
# MANEJO DE ERRORES
# =============================================================================


@app.exception_handler(db.DatabaseUnavailable)
async def database_unavailable_handler(request, exc):
    logger.error("Base de datos no disponible: %s", exc)
    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        content={
            "error": "Base de datos no disponible",
            "status_code": 503,
            "timestamp": _utc_now_iso(),
        },
    )


@app.exception_handler(Exception)
async def general_exception_handler(request, exc):
    logger.exception("Excepcion no manejada: %s", exc)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={
            "error": "Error interno del servidor",
            "status_code": 500,
            "timestamp": _utc_now_iso(),
        },
    )


if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host=settings.API_HOST,
        port=settings.API_PORT,
        reload=settings.DEBUG,
        log_level=settings.LOG_LEVEL.lower(),
    )
