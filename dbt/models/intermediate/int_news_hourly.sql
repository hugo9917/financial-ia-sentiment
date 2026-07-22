{{
    config(
        materialized='ephemeral'
    )
}}

-- Sentimiento agregado por hora, a nivel mercado (no por simbolo).
--
-- Decision de modelado: `news_with_sentiment.symbol` viene NULL en la mayoria
-- de los articulos, porque las fuentes usadas publican mayormente noticias de
-- mercado general sin atribucion a un ticker. Agregar por simbolo descartaria
-- casi todo el volumen de noticias, asi que este modelo trata el sentimiento
-- como una senal de mercado que luego se cruza contra cada simbolo.

select
    published_hour                                                  as hour,

    count(*)                                                        as news_count,
    count(distinct source_name)                                     as distinct_source_count,

    avg(sentiment_score)::numeric(6, 4)                             as avg_sentiment_score,
    avg(sentiment_subjectivity)::numeric(6, 4)                      as avg_sentiment_subjectivity,
    min(sentiment_score)::numeric(6, 4)                             as min_sentiment_score,
    max(sentiment_score)::numeric(6, 4)                             as max_sentiment_score,
    stddev_samp(sentiment_score)::numeric(6, 4)                     as stddev_sentiment_score,

    count(*) filter (where sentiment_category = 'positive')         as positive_news_count,
    count(*) filter (where sentiment_category = 'neutral')          as neutral_news_count,
    count(*) filter (where sentiment_category = 'negative')         as negative_news_count

from {{ ref('stg_news') }}

group by published_hour
