{{
    config(
        materialized='view'
    )
}}

-- Limpieza de la serie OHLCV. `timestamp` y `close` son palabras reservadas o
-- ambiguas segun el motor, asi que se renombran a nombres explicitos aca para
-- que los modelos aguas abajo no tengan que citarlas.

with source as (

    select * from {{ source('financial', 'stock_prices') }}

),

cleaned as (

    select
        id                                  as stock_price_id,
        upper(btrim(symbol))                as symbol,
        "timestamp"                         as price_at,
        date_trunc('hour', "timestamp")     as price_hour,
        open                                as open_price,
        high                                as high_price,
        low                                 as low_price,
        close                               as close_price,
        volume,
        change                              as price_change,
        change_percent                      as price_change_percent,
        created_at                          as ingested_at

    from source

    -- Un cierre nulo o <= 0 es dato corrupto de la API, no una observacion
    -- valida: dejarlo pasar rompe los calculos de retorno aguas abajo.
    where "timestamp" is not null
      and close is not null
      and close > 0

)

select * from cleaned
