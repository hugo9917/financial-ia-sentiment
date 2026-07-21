# Puerta Grande — Financial Sentiment Pipeline

Pipeline de datos que ingesta noticias financieras y precios de acciones, los
modela con dbt sobre PostgreSQL, y mide si el sentimiento de las noticias tiene
relación con el movimiento posterior de los precios.

## La pregunta

¿El sentimiento de las noticias financieras anticipa el movimiento del precio,
o solo lo acompaña?

El proyecto reporta **dos coeficientes distintos** y la diferencia importa:

- **Contemporáneo** — sentimiento y retorno de la misma hora. Describe, no
  predice: la noticia y el movimiento pueden compartir una causa común.
- **Rezagado** — sentimiento de la hora *anterior* contra el retorno de esta
  hora. Es el único de los dos con contenido predictivo.

Además, cada símbolo lleva un flag `is_correlation_significant`. Un coeficiente
calculado sobre pocas horas no es interpretable, y el modelo lo dice en vez de
dejar que el consumidor lo lea como señal.

## Arquitectura

```
APIs externas          Airflow              dbt                  FastAPI
(Yahoo Finance,   →   ingesta (E/L)   →   transformación   →   API de
 Alpha Vantage,       cada 4 h            + tests (T)          solo lectura
 NewsAPI)                  ↓                   ↓                    ↓
                    PostgreSQL           staging/ marts/       React
                    (tablas crudas)      (modelos dbt)
```

La separación de responsabilidades es deliberada:

- **Airflow** orquesta y ejecuta la ingesta. No transforma.
- **dbt** es dueño de toda la transformación y de las aserciones de calidad.
- **La API no calcula nada.** Es una capa fina de solo lectura sobre los marts.
  Si un modelo no está materializado, responde `503` con instrucciones — no
  rellena con valores plausibles.

### Linaje de los modelos

```
source: news_with_sentiment ──→ stg_news ──────┐
                                               ├──→ int_news_hourly ────┐
source: stock_prices ───────→ stg_stock_prices ─┤                       ├──→ fct_sentiment_price_hourly
                                               └──→ int_stock_prices_hourly ┘            │
                                                                                          ↓
                                                              agg_sentiment_correlation_by_symbol
```

| Modelo | Materialización | Grano |
|---|---|---|
| `stg_news` | view | un artículo |
| `stg_stock_prices` | view | una observación de precio |
| `int_news_hourly` | ephemeral | una hora (mercado) |
| `int_stock_prices_hourly` | ephemeral | símbolo × hora |
| `fct_sentiment_price_hourly` | table | símbolo × hora |
| `agg_sentiment_correlation_by_symbol` | table | un símbolo |

**Decisión de modelado:** el sentimiento se agrega a nivel mercado, no por
símbolo. La columna `symbol` viene NULL en la mayoría de los artículos porque
las fuentes usadas publican sobre todo noticias generales; agregar por símbolo
descartaría casi todo el volumen de noticias.

## Stack

PostgreSQL · dbt 1.7 · Airflow 2.7 · FastAPI · React (Vite) · Docker Compose

## Puesta en marcha

Requisitos: Docker y Docker Compose.

```bash
# 1. Configurar el entorno
cp env.example .env        # completar con tus claves de API

# 2. Levantar los servicios
docker-compose up -d --build

# 3. Cargar datos de desarrollo (opcional, sintéticos)
docker-compose exec db psql -U postgres -f /scripts/seed_dev_data.sql

# 4. Construir los modelos
docker-compose exec airflow-scheduler bash -c "cd /opt/airflow/dbt && dbt deps && dbt build"
```

| Servicio | URL |
|---|---|
| Frontend | http://localhost:3000 |
| API (docs) | http://localhost:8000/docs |
| Airflow | http://localhost:8080 |

Sin el paso 4 la API responde `503`: es intencional. Los endpoints dependen de
los modelos de dbt y prefieren decir que faltan antes que devolver datos vacíos
que parezcan reales.

## Desarrollo

```bash
# Tests del backend
cd backend && pytest --cov=.

# Modelos y aserciones de dbt
cd dbt && dbt build

# Solo las aserciones
cd dbt && dbt test

# Frescura de las fuentes
cd dbt && dbt source freshness
```

### Datos de desarrollo

`scripts/seed_dev_data.sql` genera datos **sintéticos** para trabajar sin
depender de las APIs externas. Está separado de `init-db.sql` (que solo define
el esquema) a propósito: los datos de prueba no deberían poder colarse en un
entorno real sin que alguien lo decida explícitamente.

## Calidad de datos

Las validaciones están declaradas en los `schema.yml`, junto a los modelos:

- **Unicidad y grano** — claves primarias y combinaciones únicas por modelo.
- **Rangos** — el sentimiento vive en `[-1, 1]`; los precios de cierre son > 0.
- **Invariantes de negocio** — el máximo de una vela nunca es menor a su mínimo.
- **Frescura** — `dbt source freshness` avisa a las 6 h y falla a las 24 h sin
  datos nuevos.
- **Integridad de fuentes** — el DAG `data_quality_checks` valida las tablas
  crudas cada 2 horas, *antes* de que staging las filtre, y lanza excepción
  cuando algo falla.

CI corre `dbt build` contra un PostgreSQL real en cada push: si una aserción
falla, los modelos aguas abajo no se construyen y el pipeline se corta.

## Estructura

```
├── backend/        # API FastAPI (solo lectura) + tests
├── dbt/            # Modelos, tests y macros — el núcleo del proyecto
│   ├── models/
│   │   ├── staging/
│   │   ├── intermediate/
│   │   └── marts/
│   └── macros/
├── dags/           # Airflow: ingesta y chequeos de calidad
├── ingestion/      # Clientes de las APIs externas
├── frontend/       # Dashboard React
├── scripts/        # Utilidades y seed de desarrollo
└── init-db.sql     # Esquema (sin datos)
```

## Licencia

MIT — ver [LICENSE](LICENSE).
