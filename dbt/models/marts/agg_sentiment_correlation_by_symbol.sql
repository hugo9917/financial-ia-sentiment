{{
    config(
        materialized='table'
    )
}}

-- Responde la pregunta que da nombre al proyecto: para cada simbolo, .que tan
-- fuerte es la relacion entre el sentimiento de las noticias y el movimiento
-- del precio, y es estadisticamente distinguible de ruido?
--
-- Se reportan dos coeficientes distintos y no es lo mismo cual se mire:
--   * contemporaneo: sentimiento y retorno de la MISMA hora. Describe, no
--     predice: la noticia y el movimiento pueden compartir una causa comun.
--   * rezagado (lagged): sentimiento de la hora ANTERIOR contra el retorno de
--     esta hora. Es el unico de los dos con contenido predictivo.
--
-- Cada coeficiente va con su intervalo de confianza del 95% (Fisher z) y su
-- t-statistic. La significancia se decide por si el IC excluye el 0, no por un
-- umbral arbitrario de cantidad de horas: r=0.2 con n=40 y r=0.2 con n=400 son
-- afirmaciones muy distintas, y solo el IC lo captura.

with hourly as (

    select * from {{ ref('fct_sentiment_price_hourly') }}

),

with_lag as (

    -- El lag se calcula aca, sobre el fact completo, no dentro del fact: el
    -- fact es incremental y una window function sobre su subconjunto daria
    -- valores erroneos en el borde. Este modelo es full-refresh y lee todas
    -- las filas, asi que la fila previa por simbolo siempre esta disponible.
    select
        *,
        lag(avg_sentiment_score) over (
            partition by symbol order by hour
        ) as prev_hour_avg_sentiment_score
    from hourly

),

by_symbol as (

    select
        symbol,

        count(*)                                        as total_hours,
        count(*) filter (where has_news_coverage)       as hours_with_news,
        min(hour)                                       as first_hour,
        max(hour)                                       as last_hour,

        sum(news_count)                                 as total_news_count,
        avg(avg_sentiment_score)::numeric(6, 4)         as mean_sentiment_score,
        avg(hour_return_percent)::numeric(10, 4)        as mean_hour_return_percent,
        stddev_samp(hour_return_percent)::numeric(10, 4) as volatility_hour_return_percent,

        -- corr() en PostgreSQL ignora las filas donde cualquiera de los dos
        -- argumentos es NULL. Se cuentan los pares validos de cada coeficiente
        -- por separado para poder anexar el IC correcto (usa n).
        corr(avg_sentiment_score, hour_return_percent)::numeric(6, 4)
            as corr_same_hour,
        count(*) filter (
            where avg_sentiment_score is not null
              and hour_return_percent is not null
        )                                               as n_same_hour,

        corr(prev_hour_avg_sentiment_score, hour_return_percent)::numeric(6, 4)
            as corr_lagged,
        count(*) filter (
            where prev_hour_avg_sentiment_score is not null
              and hour_return_percent is not null
        )                                               as n_lagged

    from with_lag

    group by symbol

),

with_stats as (

    select
        *,

        -- Intervalos de confianza del 95% (Fisher z). Ver macro fisher_ci_bound.
        ({{ fisher_ci_bound('corr_same_hour', 'n_same_hour', 'lower') }})::numeric(6, 4)
            as corr_same_hour_ci_low,
        ({{ fisher_ci_bound('corr_same_hour', 'n_same_hour', 'upper') }})::numeric(6, 4)
            as corr_same_hour_ci_high,
        ({{ fisher_ci_bound('corr_lagged', 'n_lagged', 'lower') }})::numeric(6, 4)
            as corr_lagged_ci_low,
        ({{ fisher_ci_bound('corr_lagged', 'n_lagged', 'upper') }})::numeric(6, 4)
            as corr_lagged_ci_high,

        -- t-statistic del coeficiente rezagado: t = r·√((n-2)/(1-r²)).
        -- Se reporta como referencia; la decision de significancia la toma el IC.
        case
            when n_lagged > 2 and corr_lagged is not null and abs(corr_lagged) < 1
            then (
                corr_lagged
                * sqrt((n_lagged - 2)::numeric / (1 - corr_lagged * corr_lagged))
            )::numeric(8, 4)
        end as t_statistic_lagged

    from by_symbol

)

select
    *,

    -- Significancia estadistica: el IC del coeficiente rezagado excluye el 0
    -- (equivalente a p < 0.05). Es la afirmacion honesta "hay relacion
    -- predictiva distinguible de ruido", no "junte suficientes horas".
    (
        corr_lagged_ci_low is not null
        and corr_lagged_ci_high is not null
        and sign(corr_lagged_ci_low) = sign(corr_lagged_ci_high)
    ) as is_lagged_significant,

    -- Se conserva el flag por tamaño de muestra como gate de suficiencia de
    -- datos: distinto de significancia, responde "hay datos como para siquiera
    -- mirar el coeficiente".
    (hours_with_news >= {{ var('min_hours_for_correlation') }})
        as has_sufficient_sample

from with_stats
