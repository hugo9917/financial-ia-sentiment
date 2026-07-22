-- =============================================================================
-- DATOS DE DESARROLLO
-- =============================================================================
--
-- Datos SINTETICOS para desarrollo local y CI. No representan mercados reales
-- y no deben cargarse en un entorno productivo.
--
-- Existen para que `dbt build` tenga filas sobre las que construir y testear
-- sin depender de las APIs externas (que requieren claves y tienen limites de
-- rate). Estan aca, en un archivo opt-in, y no en init-db.sql, justamente para
-- que nadie termine sirviendo estos numeros creyendo que son reales:
--
--     psql -f scripts/seed_dev_data.sql
--
-- Cubren varias horas y simbolos a proposito: con una sola hora, corr() no
-- tiene pares suficientes y los marts de correlacion quedan todos en NULL.

\c financial_sentiment;

-- -----------------------------------------------------------------------------
-- Noticias: 12 horas, sentimiento variado
-- -----------------------------------------------------------------------------
INSERT INTO news_with_sentiment
    (title, description, url, published_at, source_name, sentiment_score,
     sentiment_subjectivity, symbol)
SELECT
    'Dev headline ' || i,
    'Synthetic article generated for local development.',
    'https://example.invalid/dev-news/' || i,
    NOW() - (i || ' hours')::interval,
    (ARRAY['Reuters', 'Bloomberg', 'CNBC', 'MarketWatch'])[1 + (i % 4)],
    -- Onda suave en [-0.6, 0.6] para que haya senal y no solo ruido.
    ROUND((0.6 * SIN(i::numeric / 2))::numeric, 2),
    ROUND((0.3 + 0.4 * ABS(COS(i::numeric / 3)))::numeric, 2),
    NULL
FROM generate_series(1, 12) AS i
ON CONFLICT (url) DO NOTHING;

-- -----------------------------------------------------------------------------
-- Precios: mismas 12 horas, 3 simbolos
-- -----------------------------------------------------------------------------
INSERT INTO stock_prices
    (symbol, timestamp, open, high, low, close, volume, change, change_percent)
SELECT
    s.symbol,
    NOW() - (i || ' hours')::interval,
    s.base_price + (i % 3),
    s.base_price + (i % 3) + 1.5,
    s.base_price + (i % 3) - 1.5,
    s.base_price + (i % 3) + ROUND((0.8 * SIN(i::numeric / 2))::numeric, 2),
    1000000 + (i * 5000),
    ROUND((0.8 * SIN(i::numeric / 2))::numeric, 2),
    ROUND((0.8 * SIN(i::numeric / 2) / s.base_price * 100)::numeric, 2)
FROM generate_series(1, 12) AS i
CROSS JOIN (VALUES
    ('AAPL', 185.50),
    ('GOOGL', 142.80),
    ('MSFT', 378.20)
) AS s(symbol, base_price)
ON CONFLICT (symbol, timestamp) DO NOTHING;
