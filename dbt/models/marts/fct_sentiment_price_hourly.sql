{{
    config(
        materialized='incremental',
        unique_key='sentiment_price_hourly_id',
        incremental_strategy='delete+insert',
        on_schema_change='sync_all_columns',
        indexes=[
            {'columns': ['symbol', 'hour'], 'unique': True},
            {'columns': ['hour']}
        ]
    )
}}

-- Tabla de hechos: una fila por simbolo y hora, cruzando la vela de precio
-- contra la senal de sentimiento de mercado de esa misma hora.
--
-- Incremental: en cada corrida solo se reprocesan las ultimas
-- `incremental_lookback_hours` horas y se upsertean (delete+insert por la
-- surrogate key). La ventana de lookback, en vez de "solo lo nuevo", cubre
-- los datos que llegan tarde: una noticia o un precio de hace unas horas que
-- recien aparece en la fuente actualiza la fila correspondiente.
--
-- Nota de diseno: el calculo de lag (sentimiento de la hora previa) NO vive
-- aca. Una window function sobre un subconjunto incremental daria valores
-- equivocados en el borde inferior de la ventana, porque le faltaria la fila
-- anterior. El lag se calcula en agg_sentiment_correlation_by_symbol, que lee
-- el fact completo y por lo tanto siempre tiene el contexto correcto.
--
-- Grano: (symbol, hour). El lado izquierdo es precios: sin observacion de
-- precio no hay fila, aunque haya noticias en esa hora.

with prices as (

    select * from {{ ref('int_stock_prices_hourly') }}

),

news as (

    select * from {{ ref('int_news_hourly') }}

),

joined as (

    select
        {{ dbt_utils.generate_surrogate_key(['prices.symbol', 'prices.hour']) }}
                                                as sentiment_price_hourly_id,

        prices.symbol,
        prices.hour,

        -- Metricas de precio
        prices.price_points,
        prices.hour_open_price,
        prices.hour_close_price,
        prices.max_high_price,
        prices.min_low_price,
        prices.avg_close_price,
        prices.total_volume,
        prices.hour_return_percent,

        -- Metricas de sentimiento (NULL cuando no hubo noticias en la hora)
        news.news_count,
        news.distinct_source_count,
        news.avg_sentiment_score,
        news.avg_sentiment_subjectivity,
        news.stddev_sentiment_score,
        news.positive_news_count,
        news.neutral_news_count,
        news.negative_news_count,

        -- Flag explicito para que el consumidor distinga "no hubo noticias"
        -- de "hubo noticias con sentimiento cero".
        (news.hour is not null)                 as has_news_coverage

    from prices
    left join news
        on prices.hour = news.hour

)

select * from joined

{% if is_incremental() %}

-- Solo las ultimas N horas: el delete+insert las reemplaza, capturando datos
-- que llegaron tarde sin reconstruir toda la historia.
where hour >= (
    select coalesce(max(hour), '1900-01-01'::timestamp) from {{ this }}
) - (interval '1 hour' * {{ var('incremental_lookback_hours', 48) }})

{% endif %}
