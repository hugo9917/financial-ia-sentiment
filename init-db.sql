-- Grant privileges to the postgres user
GRANT ALL PRIVILEGES ON DATABASE financial_sentiment TO postgres;

-- Crear base de datos para Airflow si no existe
SELECT 'CREATE DATABASE airflow' WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'airflow')\gexec

-- Conectar a la base de datos financial_sentiment
\c financial_sentiment;

-- Crear tabla para noticias con sentimiento
CREATE TABLE IF NOT EXISTS news_with_sentiment (
    id SERIAL PRIMARY KEY,
    title TEXT NOT NULL,
    description TEXT,
    url TEXT,
    published_at TIMESTAMP,
    source_name VARCHAR(255),
    sentiment_score DECIMAL(3,2),
    sentiment_subjectivity DECIMAL(3,2),
    symbol VARCHAR(10),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    -- Requerida por el ON CONFLICT (url) de la ingesta: la misma nota suele
    -- aparecer en varias corridas y la URL es su identificador natural.
    CONSTRAINT uq_news_url UNIQUE (url)
);

-- Crear tabla para precios de acciones
-- La constraint UNIQUE(symbol, timestamp) es requerida por el ON CONFLICT
-- de los scripts de ingesta (yahoo_finance_ingestion, alpha_vantage_ingestion).
CREATE TABLE IF NOT EXISTS stock_prices (
    id SERIAL PRIMARY KEY,
    symbol VARCHAR(10) NOT NULL,
    timestamp TIMESTAMP NOT NULL,
    open DECIMAL(12,4),
    high DECIMAL(12,4),
    low DECIMAL(12,4),
    close DECIMAL(12,4),
    volume BIGINT,
    change DECIMAL(12,4),
    change_percent DECIMAL(8,4),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_stock_prices_symbol_timestamp UNIQUE (symbol, timestamp)
);

-- Crear tabla para correlación de sentimiento financiero
CREATE TABLE IF NOT EXISTS financial_sentiment_correlation (
    id SERIAL PRIMARY KEY,
    hour TIMESTAMP,
    sentiment_category VARCHAR(50),
    avg_sentiment_score DECIMAL(3,2),
    avg_sentiment_subjectivity DECIMAL(3,2),
    avg_close_price DECIMAL(10,2),
    max_high_price DECIMAL(10,2),
    min_low_price DECIMAL(10,2),
    total_volume BIGINT,
    price_points INTEGER,
    price_change_percent DECIMAL(5,2),
    sentiment_change DECIMAL(3,2),
    news_count INTEGER,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Crear índices para mejorar el rendimiento
CREATE INDEX IF NOT EXISTS idx_news_published_at ON news_with_sentiment(published_at);
CREATE INDEX IF NOT EXISTS idx_news_sentiment_score ON news_with_sentiment(sentiment_score);
CREATE INDEX IF NOT EXISTS idx_stock_prices_timestamp ON stock_prices(timestamp);
CREATE INDEX IF NOT EXISTS idx_stock_prices_symbol_timestamp ON stock_prices(symbol, timestamp DESC);
CREATE INDEX IF NOT EXISTS idx_financial_hour ON financial_sentiment_correlation(hour);
CREATE INDEX IF NOT EXISTS idx_financial_sentiment_category ON financial_sentiment_correlation(sentiment_category);

-- Crear usuario para la aplicación (opcional)
-- CREATE USER app_user WITH PASSWORD 'app_password';
-- GRANT ALL PRIVILEGES ON DATABASE financial_sentiment TO app_user;
-- GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO app_user; 