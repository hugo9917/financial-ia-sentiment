{{
    config(
        materialized='table'
    )
}}

-- Backtest de una señal de sentimiento, por simbolo. Cierra el arco del
-- proyecto: pasa de "hay correlacion" a "que habria hecho una estrategia que
-- la use". La respuesta esperable es modesta -las correlaciones rezagadas son
-- debiles- y se reporta como tal, sin inflarla.
--
-- Señal (deliberadamente simple y honesta):
--   * si el sentimiento de la hora PREVIA > umbral positivo -> posicion larga
--   * si es < umbral negativo -> posicion corta
--   * si esta en el medio -> fuera del mercado (retorno 0)
-- El retorno de la estrategia en cada hora es signal · retorno_de_esta_hora.
-- Usar el sentimiento de la hora previa evita mirar el futuro: la decision se
-- toma con informacion disponible antes del movimiento.
--
-- Limitaciones que se asumen explicitamente (un backtest honesto las declara):
--   * sin costos de transaccion ni slippage
--   * horas sin dato de precio se saltan (no hay continuidad real de posicion)
--   * es una señal ingenua sobre pocos meses: ilustra el metodo, no una
--     estrategia desplegable

with signals as (

    select
        symbol,
        hour,
        hour_return_percent,
        lag(avg_sentiment_score) over (
            partition by symbol order by hour
        ) as prev_sentiment
    from {{ ref('fct_sentiment_price_hourly') }}

),

positioned as (

    select
        symbol,
        hour,
        hour_return_percent,
        prev_sentiment,

        case
            when prev_sentiment is null then 0
            when prev_sentiment > {{ var('sentiment_positive_threshold') }} then 1
            when prev_sentiment < {{ var('sentiment_negative_threshold') }} then -1
            else 0
        end as position,

        case
            when prev_sentiment is null
                 or hour_return_percent is null then 0
            when prev_sentiment > {{ var('sentiment_positive_threshold') }}
                then hour_return_percent
            when prev_sentiment < {{ var('sentiment_negative_threshold') }}
                then -hour_return_percent
            else 0
        end as strategy_return

    from signals

)

select
    symbol,

    count(*)                                            as total_hours,
    count(*) filter (where position != 0)               as hours_in_market,

    -- Retorno acumulado simple (suma de retornos horarios en %). Sumar en vez
    -- de componer mantiene la comparacion legible; ambas series usan el mismo
    -- criterio, asi que la comparacion es justa.
    round(sum(strategy_return)::numeric, 4)             as strategy_cum_return,
    round(sum(hour_return_percent)::numeric, 4)         as buy_hold_cum_return,
    round(
        (sum(strategy_return) - sum(hour_return_percent))::numeric, 4
    )                                                   as excess_return,

    -- Hit rate: de las horas con posicion, en cuantas acerto la direccion.
    round(
        100.0 * count(*) filter (where position != 0 and strategy_return > 0)
        / nullif(count(*) filter (where position != 0), 0),
        2
    )                                                   as hit_rate_percent,

    round(avg(strategy_return)::numeric, 6)             as avg_hourly_strategy_return,
    round(stddev_samp(strategy_return)::numeric, 6)     as strategy_return_stddev

from positioned
group by symbol
order by symbol
