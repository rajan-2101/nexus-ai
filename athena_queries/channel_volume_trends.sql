-- athena_queries/channel_volume_trends.sql
-- Displays the hourly count of messages per communication channel
-- over the last 7 days to analyze peak traffic hours.

SELECT 
    source,
    DATE_TRUNC('hour', from_iso8601_timestamp(timestamp)) AS message_hour,
    count(message_id) AS message_volume
FROM 
    "nexus_ai_catalog_dev"."silver_enriched_messages"
WHERE 
    CAST(processing_date AS DATE) >= CURRENT_DATE - INTERVAL '7' DAY
GROUP BY 
    source,
    DATE_TRUNC('hour', from_iso8601_timestamp(timestamp))
ORDER BY 
    message_hour DESC,
    source;
