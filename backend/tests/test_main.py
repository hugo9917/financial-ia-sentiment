"""
Tests de la API.

El foco esta en el contrato que la refactorizacion introdujo: la API no
inventa datos. Cuando no hay datos, o los modelos de dbt no existen, tiene que
decirlo, no rellenar con valores plausibles.
"""

import db
import main
import pytest

# =============================================================================
# VALIDACION DE IDENTIFICADORES
# =============================================================================


@pytest.mark.parametrize("name", ["marts", "staging", "public", "_private", "s1"])
def test_safe_identifier_accepts_valid_names(name):
    assert main._safe_identifier(name) == name


@pytest.mark.parametrize(
    "name",
    [
        "marts; DROP TABLE users",
        "public-schema",
        "1schema",
        "MAYUSCULAS",
        "",
        "esquema con espacios",
    ],
)
def test_safe_identifier_rejects_injection_and_invalid_names(name):
    with pytest.raises(ValueError):
        main._safe_identifier(name)


# =============================================================================
# HEALTH
# =============================================================================


def test_health_ok_when_database_reachable(client, monkeypatch):
    monkeypatch.setattr(db, "check_connection", lambda: True)

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "healthy"
    assert response.json()["checks"]["database"] == "ok"


def test_health_returns_503_when_database_unreachable(client, monkeypatch):
    """El health check tiene que reflejar el estado real, no responder 200 fijo."""
    monkeypatch.setattr(db, "check_connection", lambda: False)

    response = client.get("/health")

    assert response.status_code == 503
    assert response.json()["status"] == "unhealthy"


# =============================================================================
# MODELOS DE DBT AUSENTES
# =============================================================================


@pytest.mark.parametrize(
    "endpoint",
    [
        "/api/sentiment/summary",
        "/api/sentiment/timeline",
        "/api/correlation/analysis",
        "/api/stocks/prices",
        "/api/news/latest",
        "/api/dashboard/stats",
    ],
)
def test_endpoints_return_503_when_dbt_models_missing(client, monkeypatch, endpoint):
    """
    Sin modelos materializados la API responde 503 con una instruccion
    accionable. Antes cada uno de estos endpoints devolvia 200 con datos
    generados con random.
    """
    monkeypatch.setattr(db, "table_exists", lambda table, schema: False)

    response = client.get(endpoint)

    assert response.status_code == 503
    assert "dbt build" in response.json()["detail"]


# =============================================================================
# SENTIMENT SUMMARY
# =============================================================================


def test_sentiment_summary_computes_percentages(client, monkeypatch):
    monkeypatch.setattr(db, "table_exists", lambda table, schema: True)
    monkeypatch.setattr(
        db,
        "fetch_one",
        lambda query, params=None: {
            "total_news": 200,
            "average_sentiment_score": 0.1234,
            "average_subjectivity": 0.5,
            "positive_count": 100,
            "neutral_count": 60,
            "negative_count": 40,
            "last_published_at": "2026-07-21T10:00:00Z",
        },
    )

    body = client.get("/api/sentiment/summary").json()

    assert body["total_news"] == 200
    assert body["positive_sentiment"] == 50.0
    assert body["neutral_sentiment"] == 30.0
    assert body["negative_sentiment"] == 20.0
    assert body["average_sentiment_score"] == 0.1234


def test_sentiment_summary_reports_emptiness_without_dividing_by_zero(
    client, monkeypatch
):
    """Cero noticias es un resultado valido y debe informarse como tal."""
    monkeypatch.setattr(db, "table_exists", lambda table, schema: True)
    monkeypatch.setattr(
        db,
        "fetch_one",
        lambda query, params=None: {
            "total_news": 0,
            "average_sentiment_score": None,
            "average_subjectivity": None,
            "positive_count": 0,
            "neutral_count": 0,
            "negative_count": 0,
            "last_published_at": None,
        },
    )

    response = client.get("/api/sentiment/summary")
    body = response.json()

    assert response.status_code == 200
    assert body["total_news"] == 0
    assert "message" in body


# =============================================================================
# TIMELINE
# =============================================================================


def test_timeline_preserves_null_sentiment_for_hours_without_news(client, monkeypatch):
    """
    Una hora sin noticias tiene sentimiento desconocido, no cero. Convertirlo
    a 0.0 lo haria indistinguible de sentimiento genuinamente neutro.
    """
    monkeypatch.setattr(db, "table_exists", lambda table, schema: True)
    monkeypatch.setattr(
        db,
        "fetch_all",
        lambda query, params=None: [
            {
                "time_period": "2026-07-21T10:00:00Z",
                "sentiment_score": None,
                "avg_price": 150.5,
                "news_volume": 0,
                "trade_volume": 1000,
            }
        ],
    )

    point = client.get("/api/sentiment/timeline").json()["timeline"][0]

    assert point["sentiment_score"] is None
    assert point["avg_price"] == 150.5


# =============================================================================
# CORRELACION
# =============================================================================


def test_correlation_exposes_confidence_interval_and_significance(client, monkeypatch):
    """
    El contrato incluye el IC y la significancia estadistica, no solo el
    coeficiente: un r sin su intervalo no es interpretable.
    """
    monkeypatch.setattr(db, "table_exists", lambda table, schema: True)
    monkeypatch.setattr(
        db,
        "fetch_all",
        lambda query, params=None: [
            {
                "symbol": "AAPL",
                "total_hours": 41,
                "hours_with_news": 41,
                "total_news_count": 52,
                "mean_sentiment_score": 0.08,
                "mean_hour_return_percent": 0.03,
                "volatility_hour_return_percent": 0.59,
                "corr_same_hour": 0.11,
                "corr_lagged": 0.20,
                "corr_lagged_ci_low": -0.11,
                "corr_lagged_ci_high": 0.48,
                "t_statistic_lagged": 1.29,
                "n_lagged": 41,
                "is_lagged_significant": False,
                "has_sufficient_sample": True,
                "first_hour": "2026-04-24T13:00:00",
                "last_hour": "2026-07-21T19:00:00",
            }
        ],
    )

    item = client.get("/api/correlation/analysis").json()["correlation_analysis"][0]

    assert item["symbol"] == "AAPL"
    # El IC cruza el cero -> no significativo, aunque r=0.20 parezca "alto".
    assert item["correlation_lagged_ci"] == [-0.11, 0.48]
    assert item["is_significant"] is False
    assert item["n_observations"] == 41


def test_backtest_reports_symbols_beating_buy_hold(client, monkeypatch):
    monkeypatch.setattr(db, "table_exists", lambda table, schema: True)
    monkeypatch.setattr(
        db,
        "fetch_all",
        lambda query, params=None: [
            {
                "symbol": "NVDA",
                "total_hours": 420,
                "hours_in_market": 20,
                "strategy_cum_return": 4.0,
                "buy_hold_cum_return": 2.19,
                "excess_return": 1.81,
                "hit_rate_percent": 60.0,
                "avg_hourly_strategy_return": 0.01,
                "strategy_return_stddev": 0.5,
            },
            {
                "symbol": "AAPL",
                "total_hours": 420,
                "hours_in_market": 20,
                "strategy_cum_return": 2.74,
                "buy_hold_cum_return": 13.02,
                "excess_return": -10.28,
                "hit_rate_percent": 60.0,
                "avg_hourly_strategy_return": 0.005,
                "strategy_return_stddev": 0.4,
            },
        ],
    )

    body = client.get("/api/correlation/backtest").json()

    assert body["symbols"] == 2
    assert body["symbols_beating_buy_hold"] == 1


# =============================================================================
# VALIDACION DE PARAMETROS
# =============================================================================


@pytest.mark.parametrize(
    "url",
    [
        "/api/news/latest?sentiment=bullish",  # fuera del enum permitido
        "/api/news/latest?limit=0",
        "/api/news/latest?limit=500",
        "/api/sentiment/summary?hours=0",
        "/api/stocks/prices?hours=99999",
    ],
)
def test_invalid_query_parameters_are_rejected(client, url):
    assert client.get(url).status_code == 422


def test_news_filter_by_sentiment_is_passed_through(client, monkeypatch):
    monkeypatch.setattr(db, "table_exists", lambda table, schema: True)
    captured = {}

    def fake_fetch_all(query, params=None):
        captured["query"] = query
        captured["params"] = params
        return []

    monkeypatch.setattr(db, "fetch_all", fake_fetch_all)

    client.get("/api/news/latest?sentiment=positive&limit=10")

    assert "sentiment_category = %s" in captured["query"]
    assert captured["params"] == ("positive", 10)


# =============================================================================
# OBSERVABILIDAD
# =============================================================================


def test_pipeline_health_returns_503_when_model_missing(client, monkeypatch):
    monkeypatch.setattr(db, "table_exists", lambda table, schema: False)

    response = client.get("/api/pipeline/health")

    assert response.status_code == 503
    assert "dbt build" in response.json()["detail"]


def test_pipeline_health_overall_is_worst_source(client, monkeypatch):
    """El estado global es el peor: una fuente en error hunde el conjunto."""
    monkeypatch.setattr(db, "table_exists", lambda table, schema: True)
    monkeypatch.setattr(
        db,
        "fetch_all",
        lambda query, params=None: [
            {
                "source_name": "stock_prices",
                "row_count": 2940,
                "last_loaded_at": "2026-07-21T22:00:00",
                "last_event_at": "2026-07-21T19:30:00",
                "hours_since_last_load": 1.5,
                "hours_since_last_event": 4.5,
                "freshness_status": "ok",
            },
            {
                "source_name": "news_with_sentiment",
                "row_count": 176,
                "last_loaded_at": "2026-07-20T10:00:00",
                "last_event_at": "2026-07-20T09:00:00",
                "hours_since_last_load": 30.0,
                "hours_since_last_event": 31.0,
                "freshness_status": "error",
            },
        ],
    )

    body = client.get("/api/pipeline/health").json()

    assert body["overall_status"] == "error"
    assert len(body["sources"]) == 2


# =============================================================================
# METRICAS
# =============================================================================


def test_metrics_reports_database_down(client, monkeypatch):
    monkeypatch.setattr(db, "check_connection", lambda: False)

    body = client.get("/metrics").text

    assert "puertagrande_database_up 0" in body


# =============================================================================
# WEBSOCKET
# =============================================================================


def test_websocket_module_cannot_generate_prices():
    """
    El broadcast periodico tiene que reflejar la base, no generar precios.

    Antes emitia random.uniform(100, 500) cada 30 segundos: el dashboard se
    veia vivo aun con la ingesta caida, que en un panel financiero es el peor
    modo de falla posible. Se comprueba que el modulo ya no tenga acceso al
    generador de aleatorios, no que el texto no aparezca: un chequeo sobre el
    codigo fuente lo rompe cualquier comentario que mencione random.
    """
    import websocket_manager

    assert not hasattr(websocket_manager, "random")


def test_latest_prices_query_uses_distinct_on(monkeypatch):
    """Un precio por simbolo: el mas reciente."""
    import db
    import websocket_manager

    captured = {}

    def fake_fetch_all(query, params=None):
        captured["query"] = query
        return []

    monkeypatch.setattr(db, "fetch_all", fake_fetch_all)
    websocket_manager._latest_prices_by_symbol()

    assert "DISTINCT ON (symbol)" in captured["query"]
    assert "ORDER BY symbol, price_at DESC" in captured["query"]
