-- athena_queries/daily_sentiment_summary.sql
-- Computes the daily average sentiment score across channels and includes
-- a 7-day moving rolling average of the sentiment.

SELECT 
    processing_date,
    source,
    avg_sentiment,
    total_messages,
    negative_count,
    positive_count,
    -- Calculate 7-day rolling average sentiment score
    AVG(avg_sentiment) OVER(
        PARTITION BY source 
        ORDER BY CAST(processing_date AS DATE) 
        ROWS BETWEEN 6 PRECEDING AND CURRENT ROW
    ) AS rolling_avg_sentiment_7d
FROM 
    "nexus_ai_catalog_dev"."gold_daily_sentiment"
WHERE 
    CAST(processing_date AS DATE) >= CURRENT_DATE - INTERVAL '30' DAY
ORDER BY 
    processing_date DESC, 
    source;
