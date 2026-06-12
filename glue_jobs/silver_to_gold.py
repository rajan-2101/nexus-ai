# glue_jobs/silver_to_gold.py
import sys
from awsglue.transforms import *
from awsglue.utils import getResolvedOptions
from pyspark.context import SparkContext
from awsglue.context import GlueContext
from awsglue.job import Job
from pyspark.sql.functions import col, avg, count, sum, max, when, first, row_number
from pyspark.sql.window import Window

# Get parameters
args = getResolvedOptions(sys.argv, ['JOB_NAME', 's3_bucket'])

sc = SparkContext()
glueContext = GlueContext(sc)
spark = glueContext.spark_session
job = Job(glueContext)
job.init(args['JOB_NAME'], args)

s3_bucket = args['s3_bucket']
silver_path = f"s3://{s3_bucket}/silver/enriched_messages/"
gold_path = f"s3://{s3_bucket}/gold/"

print(f"Reading enriched Parquet data from {silver_path}...")
df_silver = spark.read.parquet(silver_path)

if df_silver.rdd.isEmpty():
    print("Silver data layer is empty. Exiting job.")
    job.commit()
    sys.exit(0)

# Cast sentiment_score to float just in case
df_silver = df_silver.withColumn("sentiment_score", col("sentiment_score").cast("double"))

# Map urgency level to numeric values for scoring
df_silver = df_silver.withColumn(
    "urgency_score",
    when(col("urgency_level") == "high", 3.0)
    .when(col("urgency_level") == "medium", 2.0)
    .otherwise(1.0)
)

# =========================================================================
# GOLD TABLE 1: Daily Sentiment Summary
# =========================================================================
# Partitioned by processing_date
print("Aggregating Daily Sentiment table...")
daily_sentiment = df_silver.groupBy("processing_date", "source").agg(
    avg("sentiment_score").alias("avg_sentiment"),
    count("message_id").alias("total_messages"),
    sum(when(col("sentiment_label") == "negative", 1).otherwise(0)).alias("negative_count"),
    sum(when(col("sentiment_label") == "positive", 1).otherwise(0)).alias("positive_count")
)

daily_sentiment.write \
    .mode("overwrite") \
    .partitionBy("processing_date") \
    .parquet(f"{gold_path}daily_sentiment/")

# =========================================================================
# GOLD TABLE 2: Intent Summary
# =========================================================================
# Unpartitioned or partitioned by intent_category
print("Aggregating Intent Summary table...")
# Finding the top source for each intent category
source_window = Window.partitionBy("intent_category").orderBy(col("source_count").desc())
intent_source_counts = df_silver.groupBy("intent_category", "source").count().alias("source_count")

top_source_df = intent_source_counts.withColumn("rn", row_number().over(source_window)) \
    .filter(col("rn") == 1) \
    .select("intent_category", col("source").alias("top_source"))

intent_metrics = df_silver.groupBy("intent_category").agg(
    count("message_id").alias("total_messages"),
    avg("urgency_score").alias("avg_urgency_score")
)

intent_summary = intent_metrics.join(top_source_df, on="intent_category", how="left")

intent_summary.write \
    .mode("overwrite") \
    .parquet(f"{gold_path}intent_summary/")

# =========================================================================
# GOLD TABLE 3: Customer Metrics
# =========================================================================
# Aggregate CRM customer behaviors
print("Aggregating Customer Metrics table...")
# Window to find the dominant intent per customer
intent_window = Window.partitionBy("customer_id").orderBy(col("intent_count").desc())
customer_intent_counts = df_silver.groupBy("customer_id", "intent_category").count().alias("intent_count")

dominant_intent_df = customer_intent_counts.withColumn("rn", row_number().over(intent_window)) \
    .filter(col("rn") == 1) \
    .select("customer_id", col("intent_category").alias("dominant_intent"))

customer_aggregates = df_silver.groupBy("customer_id").agg(
    count("message_id").alias("total_messages"),
    avg("sentiment_score").alias("avg_sentiment"),
    max("timestamp").alias("last_contact")
)

customer_metrics = customer_aggregates.join(dominant_intent_df, on="customer_id", how="left")

# Write output partitioned by dominant_intent
customer_metrics.write \
    .mode("overwrite") \
    .partitionBy("dominant_intent") \
    .parquet(f"{gold_path}customer_metrics/")

job.commit()
print("Silver to Gold ETL finished successfully.")
