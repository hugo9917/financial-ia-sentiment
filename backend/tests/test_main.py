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


def test_correlation_exposes_significance_flag(client, monkeypatch):
    """
    Un coeficiente calculado sobre muestra chica no debe presentarse igual que
    uno solido: is_significant es parte del contrato.
    """
    monkeypatch.setattr(db, "table_exists", lambda table, schema: True)
    monkeypatch.setattr(
        db,
        "fetch_all",
        lambda query, params=None: [
            {
                "symbol": "AAPL",
                "total_hours": 5,
                "hours_with_news": 3,
                "total_news_count": 7,
                "mean_sentiment_score": 0.2,
                "mean_hour_return_percent": 0.5,
                "volatility_hour_return_percent": 1.1,
                "corr_sentiment_return_same_hour": 0.9,
                "corr_sentiment_return_lagged": None,
                "is_correlation_significant": False,
                "first_hour": "2026-07-21T06:00:00Z",
                "last_hour": "2026-07-21T10:00:00Z",
            }
        ],
    )

    item = client.get("/api/correlation/analysis").json()["correlation_analysis"][0]

    assert item["symbol"] == "AAPL"
    assert item["is_significant"] is False
    assert item["correlation_lagged"] is None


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
