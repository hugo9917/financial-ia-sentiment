{{
    config(
        materialized='ephemeral'
    )
}}

-- Consolida las observaciones intra-hora en una vela OHLCV por simbolo y hora.
--
-- El open y el close de la hora no son min/max: son la primera y la ultima
-- observacion por tiempo. `array_agg(... order by ...)` es la forma directa de
-- obtener un first/last value dentro de un GROUP BY en PostgreSQL.

with prices as (

    select * from {{ ref('stg_stock_prices') }}

),

hourly as (

    select
        symbol,
        price_hour                                          as hour,

        count(*)                                            as price_points,
        (array_agg(open_price  order by price_at asc))[1]   as hour_open_price,
        (array_agg(close_price order by price_at desc))[1]  as hour_close_price,
        max(high_price)                                     as max_high_price,
        min(low_price)                                      as min_low_price,
        avg(close_price)::numeric(12, 4)                    as avg_close_price,
        sum(volume)                                         as total_volume

    from prices

    group by symbol, price_hour

)

select
    *,
    -- Retorno intra-hora. hour_open_price puede ser NULL si la fuente no
    -- reporto apertura; nullif protege ademas de una division por cero.
    round(
        ((hour_close_price - hour_open_price) / nullif(hour_open_price, 0)) * 100,
        4
    ) as hour_return_percent

from hourly
