{{
    config(
        materialized='view'
    )
}}

-- Limpieza de la fuente de noticias: normaliza tipos, descarta filas sin las
-- claves minimas para analisis y deriva la categoria de sentimiento a partir
-- de los umbrales definidos en dbt_project.yml.

with source as (

    select * from {{ source('financial', 'news_with_sentiment') }}

),

cleaned as (

    select
        id                                          as news_id,
        nullif(btrim(title), '')                    as title,
        nullif(btrim(description), '')              as description,
        nullif(btrim(url), '')                      as url,
        nullif(btrim(source_name), '')              as source_name,
        upper(nullif(btrim(symbol), ''))            as symbol,
        published_at,
        date_trunc('hour', published_at)            as published_hour,
        sentiment_score::numeric(6, 4)              as sentiment_score,
        sentiment_subjectivity::numeric(6, 4)       as sentiment_subjectivity,
        created_at                                  as ingested_at

    from source

    -- Sin timestamp o sin score la fila no sirve para el analisis temporal
    -- de correlacion, que es el unico consumidor de este modelo.
    where published_at is not null
      and sentiment_score is not null

)

select
    *,
    case
        when sentiment_score >= {{ var('sentiment_positive_threshold') }} then 'positive'
        when sentiment_score <= {{ var('sentiment_negative_threshold') }} then 'negative'
        else 'neutral'
    end as sentiment_category

from cleaned
