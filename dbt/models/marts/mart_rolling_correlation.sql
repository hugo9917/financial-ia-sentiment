{{
    config(
        materialized='table',
        indexes=[
            {'columns': ['symbol', 'hour']}
        ]
    )
}}

-- Correlacion rezagada (sentimiento de la hora previa vs. retorno) calculada
-- sobre una ventana movil por simbolo. El agregado agg_..._by_symbol da un
-- unico numero por toda la historia; esto muestra como la relacion cambia en
-- el tiempo: puede ser fuerte en un periodo y desaparecer en otro.
--
-- Tecnica: PostgreSQL no permite corr() como window function, solo como
-- agregado. Pero la formula de Pearson se descompone en sumas
--     r = (n·Σxy - Σx·Σy) / √[(n·Σx² - (Σx)²)·(n·Σy² - (Σy)²)]
-- y cada suma SI es una window function. Se calculan sobre un frame movil de
-- las ultimas N filas y se arma r a mano. Solo cuentan las horas con ambos
-- valores presentes (se filtran los pares incompletos antes de la ventana).

{% set window_size = var('rolling_correlation_window', 72) %}

with base as (

    select
        symbol,
        hour,
        prev_sentiment,
        hour_return_percent
    from (
        select
            symbol,
            hour,
            hour_return_percent,
            lag(avg_sentiment_score) over (
                partition by symbol order by hour
            ) as prev_sentiment
        from {{ ref('fct_sentiment_price_hourly') }}
    ) lagged
    -- corr() ignora NULLs; para replicar eso en la ventana, se excluyen los
    -- pares incompletos antes de armar el frame movil.
    where prev_sentiment is not null
      and hour_return_percent is not null

),

windowed as (

    select
        symbol,
        hour,
        prev_sentiment,
        hour_return_percent,

        count(*) over w                                     as n,
        sum(prev_sentiment) over w                          as sum_x,
        sum(hour_return_percent) over w                     as sum_y,
        sum(prev_sentiment * hour_return_percent) over w    as sum_xy,
        sum(prev_sentiment * prev_sentiment) over w         as sum_xx,
        sum(hour_return_percent * hour_return_percent) over w as sum_yy

    from base

    window w as (
        partition by symbol
        order by hour
        rows between {{ window_size - 1 }} preceding and current row
    )

)

select
    symbol,
    hour,
    n                                       as window_pairs,

    -- Denominador de Pearson. Se calcula aparte para no dividir por cero ni
    -- sacar raiz de un negativo por error de redondeo (greatest(...,0)).
    case
        when n >= {{ var('rolling_correlation_min_pairs', 10) }}
        then round(
            (n * sum_xy - sum_x * sum_y) / nullif(
                sqrt(
                    greatest(n * sum_xx - sum_x * sum_x, 0)
                    * greatest(n * sum_yy - sum_y * sum_y, 0)
                ),
                0
            ),
            4
        )
    end as rolling_corr_lagged

from windowed
order by symbol, hour
