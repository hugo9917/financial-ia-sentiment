{{
    config(
        materialized='view'
    )
}}

-- Salud del pipeline en una tabla queryable: una fila por fuente, con volumen,
-- ultima carga, antiguedad del dato mas reciente y un semaforo de frescura.
--
-- La frescura ya se chequea con `dbt source freshness`, pero eso es salida
-- efimera del CLI. Este modelo la deja persistida y consultable: la API la
-- expone en /api/pipeline/health y el DAG de calidad puede alertar sobre ella.
-- Es la respuesta a "como sabes que el pipeline esta sano?".
--
-- Los umbrales replican los de sources.yml (warn 6h / error 24h) para que el
-- semaforo de este modelo y la asercion de freshness cuenten la misma historia.

with sources as (

    select
        'news_with_sentiment' as source_name,
        count(*)              as row_count,
        max(created_at)       as last_loaded_at,
        max(published_at)     as last_event_at
    from {{ source('financial', 'news_with_sentiment') }}

    union all

    select
        'stock_prices'   as source_name,
        count(*)         as row_count,
        max(created_at)  as last_loaded_at,
        max("timestamp") as last_event_at
    from {{ source('financial', 'stock_prices') }}

),

scored as (

    select
        source_name,
        row_count,
        last_loaded_at,
        last_event_at,

        -- Dos señales distintas:
        --   * liveness del pipeline: hace cuanto que se cargo algo (created_at).
        --     Es lo que responde "sigue corriendo la ingesta?".
        --   * currency del dato: que tan viejo es el evento mas reciente
        --     (published_at / timestamp). Puede estar atrasado por la fuente
        --     (NewsAPI free demora articulos) aunque el pipeline este sano.
        round(
            extract(epoch from (now() - last_loaded_at)) / 3600.0, 2
        ) as hours_since_last_load,
        round(
            extract(epoch from (now() - last_event_at)) / 3600.0, 2
        ) as hours_since_last_event

    from sources

)

select
    *,
    -- El semaforo mide liveness (carga), consistente con el loaded_at_field de
    -- sources.yml: distingue "el pipeline se cayo" de "la fuente esta atrasada".
    case
        when row_count = 0 then 'empty'
        when hours_since_last_load > {{ var('freshness_error_hours', 24) }} then 'error'
        when hours_since_last_load > {{ var('freshness_warn_hours', 6) }} then 'warn'
        else 'ok'
    end as freshness_status
from scored
