-- athena_queries/top_intent_categories.sql
-- Ranks intent categories based on volume, average urgency score,
-- and identifies the primary channel/source for each category.

SELECT 
    intent_category,
    total_messages,
    avg_urgency_score,
    top_source,
    -- Rank intents based on volume
    RANK() OVER (ORDER BY total_messages DESC) as volume_rank
FROM 
    "nexus_ai_catalog_dev"."gold_intent_summary"
ORDER BY 
    total_messages DESC;
