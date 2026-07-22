# Puerta Grande — Financial Sentiment Pipeline

Pipeline de datos que ingesta noticias financieras y precios de acciones, los
modela con dbt sobre PostgreSQL, y mide con rigor estadístico si el sentimiento
de las noticias tiene relación con el movimiento posterior de los precios.

Orquestado con Airflow, que ejecuta la ingesta y la transformación de forma
automática y programada — no es un conjunto de scripts que se corren a mano.

## La pregunta

¿El sentimiento de las noticias financieras anticipa el movimiento del precio,
o solo lo acompaña?

El proyecto reporta **dos coeficientes distintos** y la diferencia importa:

- **Contemporáneo** — sentimiento y retorno de la misma hora. Describe, no
  predice: la noticia y el movimiento pueden compartir una causa común.
- **Rezagado** — sentimiento de la hora *anterior* contra el retorno de esta
  hora. Es el único de los dos con contenido predictivo.

Y no se queda en el coeficiente: cada correlación va con su **intervalo de
confianza del 95%** (transformación de Fisher-z) y su **t-statistic**. La
significancia se decide por si el intervalo excluye el 0, no por un umbral
arbitrario de cantidad de datos.

> **El hallazgo, honesto:** con los datos actuales (~40 horas con noticias por
> símbolo), **ninguna correlación es estadísticamente significativa**. AAPL
> muestra el coeficiente rezagado más alto (r = 0.20), pero su IC es
> [-0.11, 0.48] — cruza el 0. El proyecto reporta que la señal no se distingue
> del ruido, en vez de vender un número como si fuera un hallazgo.

## Arquitectura

```
APIs externas          Airflow                dbt                   FastAPI
(Yahoo Finance,   →   ingesta (E/L)     →   transformación   →    API de
 NewsAPI)             cada 4 h, auto        + tests (T)           solo lectura
                          ↓                     ↓                      ↓
                    PostgreSQL            staging → marts          React
                    (tablas crudas)       (modelos dbt)           (dashboard)
```

La separación de responsabilidades es deliberada:

- **Airflow** orquesta y ejecuta la ingesta y dispara dbt. No transforma.
- **dbt** es dueño de toda la transformación y de las aserciones de calidad.
- **La API no calcula nada.** Es una capa fina de solo lectura sobre los marts.
  Si un modelo no está materializado, responde `503` con instrucciones — no
  rellena con valores plausibles.

## Modelos dbt

### Linaje

```
source: news_with_sentiment ─→ stg_news ──────┐
                                              ├─→ int_news_hourly ───┐
source: stock_prices ───────→ stg_stock_prices ┤                     ├─→ fct_sentiment_price_hourly
                                              └─→ int_stock_prices_hourly ┘         │
                                                                                     ├─→ agg_sentiment_correlation_by_symbol
                                                                                     ├─→ mart_rolling_correlation
                                                                                     └─→ mart_sentiment_strategy_backtest

sources (crudas) ────────────────────────────────────────────────→ mart_pipeline_health
```

| Modelo | Materialización | Grano | Qué responde |
|---|---|---|---|
| `stg_news` | view | un artículo | noticias limpias y tipadas |
| `stg_stock_prices` | view | una observación | precios limpios |
| `int_news_hourly` | ephemeral | una hora (mercado) | sentimiento agregado por hora |
| `int_stock_prices_hourly` | ephemeral | símbolo × hora | vela OHLCV por hora |
| `fct_sentiment_price_hourly` | **incremental** | símbolo × hora | hecho: precio × sentimiento |
| `agg_sentiment_correlation_by_symbol` | table | un símbolo | correlación + IC + significancia |
| `mart_rolling_correlation` | table | símbolo × hora | correlación en ventana móvil |
| `mart_sentiment_strategy_backtest` | table | un símbolo | backtest señal vs buy-and-hold |
| `mart_pipeline_health` | view | una fuente | frescura y volumen (observabilidad) |

**Materialización incremental** — `fct_sentiment_price_hourly` no se reconstruye
entero en cada corrida: procesa solo las últimas 48 horas (ventana de lookback
que captura datos que llegan tarde) y las upsertea (`delete+insert`). En cada
corrida toca ~100 filas en vez de miles.

**Decisión de modelado** — el sentimiento se agrega a nivel mercado, no por
símbolo. La columna `symbol` viene NULL en la mayoría de los artículos porque
las fuentes publican sobre todo noticias generales; agregar por símbolo
descartaría casi todo el volumen de noticias.

## Rigor analítico

Toda la estadística vive en dbt SQL (versionada, testeada, en el warehouse).

- **Significancia estadística** — cada correlación lleva su IC 95% (Fisher-z,
  calculado con `atanh`/`tanh` en SQL vía el macro `fisher_ci_bound`) y su
  t-statistic. `is_lagged_significant = true` solo si el IC excluye el 0.
- **Correlación rolling** — `mart_rolling_correlation` muestra cómo evoluciona
  la relación en el tiempo. Como `corr()` no es window function en PostgreSQL,
  la fórmula de Pearson se descompone en sumas de ventana.
- **Backtest** — `mart_sentiment_strategy_backtest` simula una señal naive
  (larga si el sentimiento previo supera un umbral, corta si es negativo) y la
  compara contra buy-and-hold. Con los datos actuales solo 2 de 7 símbolos le
  ganan a comprar y esperar: se reporta sin inflarlo, con sus limitaciones
  declaradas (sin costos de transacción, muestra corta).

## Orquestación (Airflow)

Dos DAGs, activos y programados:

- **`financial_data_pipeline`** (cada 4 h) —
  `[ingest_stocks, ingest_news] → dbt_build → dbt_source_freshness`. La ingesta
  reutiliza `ingestion/backfill.py` (yfinance para precios, sin límites de
  rate). Es **resiliente**: si una fuente externa se cae, esa tarea sale limpia
  con 0 filas sin tumbar el pipeline; el resto sigue.
- **`data_quality_checks`** (cada 2 h) — frescura de carga, integridad
  referencial sobre las tablas crudas, y `dbt test`. Lanza excepción (falla el
  DAG) cuando algo está mal, en vez de reportar salud falsa.

UI en http://localhost:8080 (usuario `admin` / `admin`).

## Observabilidad

- **`mart_pipeline_health`** — salud por fuente (volumen, última carga,
  antigüedad, semáforo ok/warn/error/empty), consultable en SQL.
- **`GET /api/pipeline/health`** — el estado global es el de la peor fuente.
- **`GET /metrics`** — formato Prometheus, con series de frescura por fuente
  (`puertagrande_source_load_age_hours{source,status}`) listas para alertas.

El semáforo mide frescura de **carga** (`created_at`), no de evento: distingue
"el pipeline se cayó" de "la fuente publica con atraso".

## Stack

PostgreSQL 15 · dbt 1.7 · Airflow 2.7 (Python 3.11) · FastAPI · React (Vite) ·
Docker Compose

## Puesta en marcha

Requisitos: Docker y Docker Compose.

```bash
# 1. Configurar el entorno
cp env.example .env
#    - completar las claves de API (NewsAPI, Alpha Vantage)
#    - generar las claves de Airflow y agregarlas al .env:
python -c "import base64,secrets; print('AIRFLOW_FERNET_KEY='+base64.urlsafe_b64encode(secrets.token_bytes(32)).decode())"
python -c "import secrets; print('AIRFLOW_SECRET_KEY='+secrets.token_hex(16))"

# 2. Levantar todo (db, backend, frontend, airflow)
docker compose up -d --build

# 3. Cargar datos reales (backfill inicial: 60 días de precios, 25 de noticias)
docker compose exec airflow-scheduler python /opt/airflow/ingestion/backfill.py stocks --days 60
docker compose exec airflow-scheduler python /opt/airflow/ingestion/backfill.py news --days 25

# 4. Construir los modelos (o esperar a que el DAG lo haga solo)
docker compose exec airflow-scheduler airflow dags trigger financial_data_pipeline
```

| Servicio | URL |
|---|---|
| Frontend | http://localhost:3000 |
| API (docs) | http://localhost:8000/docs |
| Airflow | http://localhost:8080 (admin/admin) |

Los DAGs arrancan activos: pasado el primer ciclo, el pipeline se refresca solo
cada 4 horas. Para desarrollo sin claves de API, `scripts/seed_dev_data.sql`
genera datos **sintéticos**:

```bash
docker compose exec db psql -U postgres -d financial_sentiment -f /scripts/seed_dev_data.sql
```

Sin modelos materializados la API responde `503`: es intencional. Los endpoints
dependen de dbt y prefieren decir que faltan antes que devolver datos vacíos que
parezcan reales.

## API

Solo lectura, sobre los marts de dbt.

| Endpoint | Devuelve |
|---|---|
| `GET /health` | estado del servicio (503 si la base no responde) |
| `GET /api/dashboard/stats` | métricas de cabecera |
| `GET /api/sentiment/summary` | distribución de sentimiento en una ventana |
| `GET /api/sentiment/timeline` | serie horaria de sentimiento y precio |
| `GET /api/correlation/analysis` | correlaciones + IC 95% + t-stat + significancia |
| `GET /api/correlation/backtest` | señal de sentimiento vs buy-and-hold |
| `GET /api/stocks/prices` | precios por símbolo |
| `GET /api/news/latest` | últimas noticias con sentimiento |
| `GET /api/pipeline/health` | salud del pipeline por fuente |
| `GET /metrics` | métricas Prometheus |

## Calidad de datos

Las validaciones están declaradas en los `schema.yml`, junto a los modelos:

- **Unicidad y grano** — claves primarias y combinaciones únicas por modelo.
- **Rangos** — el sentimiento vive en `[-1, 1]`; los precios de cierre son > 0;
  las correlaciones y sus IC en `[-1, 1]`.
- **Invariantes de negocio** — el máximo de una vela nunca es menor a su mínimo;
  el coeficiente siempre cae dentro de su propio intervalo de confianza.
- **Frescura** — `dbt source freshness` avisa a las 6 h y falla a las 24 h sin
  cargas nuevas.
- **Integridad de fuentes** — el DAG `data_quality_checks` valida las tablas
  crudas *antes* de que staging las filtre, y falla si algo está fuera de rango.

CI corre `dbt build` contra un PostgreSQL real en cada push: si una aserción
falla, los modelos aguas abajo no se construyen y el pipeline se corta. También
corre lint + tests del backend y el build del frontend.

## Desarrollo

```bash
# Tests del backend (35)
cd backend && pytest --cov=.

# Modelos y aserciones de dbt (71 tests)
cd dbt && dbt build

# Solo las aserciones
cd dbt && dbt test
```

## Estructura

```
├── backend/        # API FastAPI (solo lectura) + tests
├── dbt/            # El núcleo: modelos, tests y macros
│   ├── models/
│   │   ├── staging/        # limpieza
│   │   ├── intermediate/   # agregación horaria
│   │   └── marts/          # hechos, correlación, backtest, salud
│   └── macros/             # fisher_ci_bound, generate_schema_name
├── dags/           # Airflow: pipeline de datos y chequeos de calidad
├── ingestion/      # backfill.py y clientes de las APIs externas
├── frontend/       # Dashboard React
├── scripts/        # Utilidades y seed de desarrollo
├── init-db.sql     # Esquema (sin datos)
└── Dockerfile.airflow  # Imagen de Airflow con dbt + ingesta
```

## Licencia

MIT — ver [LICENSE](LICENSE).
