# glue_jobs/bronze_to_silver.py
import sys
from awsglue.transforms import *
from awsglue.utils import getResolvedOptions
from pyspark.context import SparkContext
from awsglue.context import GlueContext
from awsglue.job import Job
from pyspark.sql.functions import col, length, split, when, to_date

# Resolve parameters
args = getResolvedOptions(sys.argv, ['JOB_NAME', 's3_bucket'])

sc = SparkContext()
glueContext = GlueContext(sc)
spark = glueContext.spark_session
job = Job(glueContext)
job.init(args['JOB_NAME'], args)

s3_bucket = args['s3_bucket']
bronze_path = f"s3://{s3_bucket}/bronze/raw_messages/"
silver_path = f"s3://{s3_bucket}/silver/enriched_messages/"

# 1. Read Raw JSON from Bronze S3 using Glue Catalog or direct read
print(f"Reading raw bronze logs from {bronze_path}...")
datasource = glueContext.create_dynamic_frame.from_options(
    connection_type="s3",
    connection_options={"paths": [bronze_path], "recurse": True},
    format="json"
)

# Convert to DataFrame for transformations
df = datasource.toDF()

# --- DEBUGGING SCRIPT LEFT IN BY ACCIDENT ---
# print("--- SAMPLE SCHEMA ---")
# df.printSchema()
# print(f"Count of records to transform: {df.count()}")
# df.show(5)
# ---------------------------------------------

if df.rdd.isEmpty():
    print("Bronze bucket is empty. Exiting job early.")
    job.commit()
    sys.exit(0)

# 2. Schema Cleaning
# Required fields: message_id, customer_id, content
df_cleaned = df.dropna(subset=["message_id", "customer_id", "content"])

# Cast types & Parse timestamps
df_cleaned = df_cleaned.withColumn("timestamp", col("timestamp").cast("string"))

# Deduplicate on message_id (keep latest)
df_dedup = df_cleaned.dropDuplicates(["message_id"])

# Word Count calculation
df_enriched = df_dedup.withColumn("word_count", when(col("content") == "", 0).otherwise(split(col("content"), " ").size()))

# Multilingual flag (if language is not English, set true)
df_enriched = df_enriched.withColumn(
    "is_multilingual",
    when(col("language").isNotNull() & (col("language") != "en"), True).otherwise(False)
)

# Add Processing date partition column
# Glue jobs typically partition by date columns parsed from timestamp
df_enriched = df_enriched.withColumn("processing_date", to_date(col("timestamp")))

# 4. Write back to S3 Silver partitioned by source and date
# Convert back to DynamicFrame
from awsglue.dynamicframe import DynamicFrame
dyf_write = DynamicFrame.fromDF(df_enriched, glueContext, "dyf_write")

print(f"Writing enriched silver Parquet data to {silver_path}...")
# Partition keys: source, year, month, day. Since the S3 prefix path will append these folders.
# Pyspark DataFrame write is often simpler for partitioning
df_enriched.write \
    .mode("overwrite") \
    .partitionBy("source", "processing_date") \
    .parquet(silver_path)

job.commit()
print("Bronze to Silver ETL completed successfully.")
