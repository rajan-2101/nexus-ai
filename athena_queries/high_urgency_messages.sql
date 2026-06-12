-- athena_queries/high_urgency_messages.sql
-- Pulls customer messages in the last 24 hours that are flagged as high urgency
-- or have extremely negative sentiment, joining with customer metrics.

SELECT 
    m.message_id,
    m.customer_id,
    m.source,
    m.intent_category,
    m.urgency_level,
    m.sentiment_score,
    m.sentiment_label,
    m.content,
    m.suggested_reply,
    m.timestamp as message_time,
    c.total_messages as customer_total_history,
    c.avg_sentiment as customer_avg_sentiment_history
FROM 
    "nexus_ai_catalog_dev"."silver_enriched_messages" m
LEFT JOIN 
    "nexus_ai_catalog_dev"."gold_customer_metrics" c
    ON m.customer_id = c.customer_id
WHERE 
    m.urgency_level = 'high'
    OR m.sentiment_score <= -0.5
    AND CAST(m.processing_date AS DATE) >= CURRENT_DATE - INTERVAL '1' DAY
ORDER BY 
    m.sentiment_score ASC;
