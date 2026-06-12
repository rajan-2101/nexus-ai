# Architecture

This doc explains how nexus-ai is put together and why I made certain choices.

## High-level flow

A message comes in through one of three channels (WhatsApp, email, or web). It hits API Gateway, which triggers the ingestion Lambda. That Lambda validates the payload, figures out which channel it came from, normalizes it into a common format, and pushes it into a Kinesis stream.

A second Lambda is attached to that Kinesis stream. Every time a batch of records lands, it:

1. Saves the raw message to S3 (Bronze layer)
2. Sends the message text to Amazon Bedrock (Nova Lite) for AI analysis — sentiment score, intent category, urgency level, and a suggested reply
3. Sends the text to Amazon Comprehend for language detection
4. Combines everything and saves the enriched record to S3 (Silver layer)
5. Stores the conversation in DynamoDB for session history
6. If the sentiment is very negative or the urgency is high, publishes an alert to SNS

At night, AWS Glue ETL jobs process the Silver layer into a Gold layer with aggregated metrics that Athena can query.

## Why these services

**Kinesis instead of SQS** — I needed real-time, ordered processing with the ability to replay events. SQS would work but doesn't give you ordering guarantees per partition key.

**Bedrock instead of calling an external API** — keeps everything within AWS. No API keys to manage, no external dependencies, and IAM handles auth. Nova Lite is cheap and fast enough for classification tasks.

**S3 data lake instead of just DynamoDB** — DynamoDB is great for session lookups but expensive for analytics queries. S3 with Glue/Athena gives you SQL analytics at a fraction of the cost.

**SAM instead of Terraform** — SAM is purpose-built for serverless on AWS. The template is simpler and the deploy workflow is more straightforward for a project that's 100% serverless.

## Data lake design

I'm using a medallion architecture:

**Bronze** (`s3://bucket/bronze/raw_messages/year=YYYY/month=MM/day=DD/`)
- Raw messages as-is from the ingestion Lambda
- Partitioned by date for efficient crawling
- 90-day lifecycle policy moves old data to Glacier

**Silver** (`s3://bucket/silver/enriched_messages/source=channel/year=YYYY/month=MM/day=DD/`)
- Messages enriched with Bedrock analysis and Comprehend language detection
- Partitioned by source channel and date
- This is what most queries should hit

**Gold** (`s3://bucket/gold/`)
- Nightly aggregations: daily sentiment averages, intent distributions, channel volumes
- Optimized for dashboard queries via Athena

## Lambda functions

### Ingestion (`lambdas/ingestion/`)
- 256 MB, 30s timeout
- Detects channel from headers/payload structure (Twilio signature → WhatsApp, SES metadata → email, `customerId` field → web)
- Validates required fields per channel
- Normalizes everything into a common schema before pushing to Kinesis
- Partition key is customer ID so messages from the same customer stay in order

### Stream Processor (`lambdas/stream_processor/`)
- 512 MB, 60s timeout (needs more memory/time for Bedrock calls)
- Processes Kinesis batches of up to 10 records
- Each record goes through: S3 Bronze save → Bedrock analysis → Comprehend language detection → S3 Silver save → DynamoDB save → SNS alert (if needed)
- Has retry logic with exponential backoff for Bedrock throttling
- Falls back to a neutral analysis if Bedrock fails completely (doesn't drop messages)

### Response Sender (`lambdas/response_sender/`)
- 256 MB, 30s timeout
- Sends replies back through Twilio (WhatsApp/SMS)
- Currently triggered manually; could be connected to an SQS queue for auto-replies

## IAM and security

Each Lambda has its own IAM role with only the permissions it needs:

- **Ingestion role**: CloudWatch Logs + Kinesis PutRecord
- **Stream Processor role**: CloudWatch Logs + Kinesis GetRecords + Bedrock Converse + Comprehend DetectLanguage + S3 Put/Get + DynamoDB Put/Get/Query + SNS Publish
- **Response Sender role**: CloudWatch Logs only

No wildcard `*` actions. Resources are scoped to the specific ARNs where possible.

## Monitoring

Four CloudWatch alarms:
1. **Ingestion Lambda errors** — fires if the ingestion function fails 5+ times in a minute
2. **Stream Processor errors** — fires if the processor fails 2+ times in a minute
3. **Kinesis iterator age** — fires if the consumer falls more than 10 minutes behind
4. **Glue job failures** — fires if any Glue job fails

All alarms route to the same SNS topic, so I get one email for any infrastructure issue.

Log groups retain data for 14 days. That's long enough for debugging without running up storage costs.

## What I'd add next

- **QuickSight dashboard** connected to Athena for real-time analytics
- **Step Functions** to orchestrate the response sender (auto-reply workflow)
- **API key auth** on the ingestion endpoint
- **Dead letter queue** on the Kinesis event source mapping for failed records
- **Multi-region** deployment for production workloads
