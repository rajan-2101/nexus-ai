# nexus-ai

A serverless customer intelligence platform on AWS. It takes in customer messages from WhatsApp, Email, and Web — runs them through AI for sentiment analysis, intent classification, and urgency detection — then stores everything in a structured data lake and sends alerts when something needs immediate attention.

Built with AWS SAM. Runs entirely on managed services. No servers to maintain.

![Python](https://img.shields.io/badge/Python-3.13-blue)
![AWS SAM](https://img.shields.io/badge/AWS-SAM-orange)
![License](https://img.shields.io/badge/License-MIT-green)

---

## What it does

1. Customer sends a message (WhatsApp webhook, email via SES, or web widget POST)
2. API Gateway receives it, Lambda validates and normalizes the payload
3. Message goes into a Kinesis stream for real-time processing
4. Another Lambda picks it up and does two things:
   - Calls **Amazon Bedrock** (Nova Lite) to get sentiment score, intent category, urgency level, and a suggested reply
   - Calls **Amazon Comprehend** to detect the language
5. Raw message goes to S3 (Bronze layer), enriched version goes to S3 (Silver layer)
6. Conversation history gets saved to DynamoDB
7. If the message is highly negative or urgent, an SNS alert fires off an email

At night, Glue ETL jobs aggregate the Silver data into a Gold layer that Athena can query for dashboards.

## Architecture

```
                    ┌─────────────┐
                    │  WhatsApp   │
                    │  Email/SES  │──────┐
                    │  Web Widget │      │
                    └─────────────┘      ▼
                              ┌──────────────────┐
                              │   API Gateway     │
                              │   POST /ingest    │
                              └────────┬─────────┘
                                       ▼
                              ┌──────────────────┐
                              │  Lambda:          │
                              │  Ingestion        │
                              │  (validate,       │
                              │   normalize)      │
                              └────────┬─────────┘
                                       ▼
                              ┌──────────────────┐
                              │  Amazon Kinesis   │
                              │  (2 shards)       │
                              └────────┬─────────┘
                                       ▼
                              ┌──────────────────┐
                              │  Lambda:          │
                              │  Stream Processor │
                              └──┬──┬──┬──┬──┬───┘
                                 │  │  │  │  │
                    ┌────────────┘  │  │  │  └────────────┐
                    ▼               │  │  │               ▼
              ┌──────────┐         │  │  │         ┌──────────┐
              │ Bedrock  │         │  │  │         │Comprehend│
              │Nova Lite │         │  │  │         │(language)│
              │(AI)      │         │  │  │         └──────────┘
              └──────────┘         │  │  │
                    ┌──────────────┘  │  └──────────────┐
                    ▼                 ▼                  ▼
              ┌──────────┐    ┌──────────┐       ┌──────────┐
              │ S3 Data  │    │ DynamoDB │       │   SNS    │
              │  Lake    │    │(sessions)│       │ (alerts) │
              │Bronze/   │    └──────────┘       └──────────┘
              │Silver    │
              └────┬─────┘
                   │ (nightly)
                   ▼
              ┌──────────┐    ┌──────────┐
              │AWS Glue  │───>│ Athena   │
              │ETL Jobs  │    │(queries) │
              │Silver→   │    └──────────┘
              │Gold      │
              └──────────┘
```

## Project structure

```
nexus-ai/
├── lambdas/
│   ├── ingestion/              # receives and validates incoming messages
│   │   ├── handler.py
│   │   ├── requirements.txt
│   │   └── utils/validators.py
│   ├── stream_processor/       # AI analysis + storage + alerting
│   │   ├── handler.py
│   │   ├── bedrock_client.py
│   │   ├── comprehend_client.py
│   │   ├── dynamo_client.py
│   │   ├── sns_client.py
│   │   └── requirements.txt
│   └── response_sender/        # sends replies back via Twilio
│       ├── handler.py
│       └── requirements.txt
├── glue_jobs/
│   ├── bronze_to_silver.py     # cleans and enriches raw data
│   └── silver_to_gold.py       # aggregates for analytics
├── athena_queries/
│   ├── daily_sentiment_summary.sql
│   ├── top_intent_categories.sql
│   ├── high_urgency_messages.sql
│   └── channel_volume_trends.sql
├── infrastructure/
│   ├── template.yaml           # SAM/CloudFormation (everything)
│   ├── samconfig.toml
│   └── iam/
├── tests/
│   ├── test_ingestion.py
│   ├── test_stream_processor.py
│   └── sample_payloads/
├── scripts/
│   ├── bundle_project.py
│   ├── run_e2e_test.py
│   └── setup_local_env.sh
├── docs/
│   ├── architecture.md
│   ├── DEPLOYMENT_GUIDE.md
│   └── demo_video_script.md
├── .github/workflows/deploy.yml
├── .gitignore
├── .env.example
├── requirements-dev.txt
└── README.md
```

## Getting started

You need:
- AWS CLI v2 ([install](https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html))
- AWS SAM CLI ([install](https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/install-sam-cli.html))
- Python 3.13
- An AWS account with Bedrock access enabled for Amazon Nova Lite

```bash
# clone
git clone https://github.com/rajan-2101/nexus-ai.git
cd nexus-ai

# configure AWS (if not already done)
aws configure

# enable Amazon Nova Lite in Bedrock console
# https://us-east-1.console.aws.amazon.com/bedrock/home?region=us-east-1#/model-access

# build and deploy
cd infrastructure
sam build --template-file template.yaml
sam deploy --guided
```

After deploying, check your email and confirm the SNS subscription — otherwise you won't get alerts.

## API usage

Send a message through the web channel:

```bash
curl -X POST https://YOUR_ENDPOINT/dev/ingest \
  -H "Content-Type: application/json" \
  -d '{
    "customerId": "cust-001",
    "messageText": "I have been waiting 2 weeks for my refund. This is unacceptable.",
    "meta": {"name": "John"}
  }'
```

Response:
```json
{
  "message_id": "5df738f5-d153-4ac5-bfa6-15364f5c08f1",
  "status": "queued"
}
```

Behind the scenes, Bedrock analyzes it and produces something like:

```json
{
  "sentiment_score": -0.9,
  "sentiment_label": "negative",
  "intent_category": "billing",
  "urgency_level": "high",
  "suggested_reply": "I sincerely apologize for the delay with your refund. Let me escalate this to our billing team right away and ensure it is processed within 24 hours.",
  "summary": "Customer frustrated about a 2-week wait for refund processing"
}
```

Since the sentiment is very negative and urgency is high, an email alert gets sent automatically.

## Data lake

Messages flow through three layers:

- **Bronze** — raw messages exactly as received, partitioned by date
- **Silver** — enriched with AI analysis (sentiment, intent, urgency, language, suggested reply)
- **Gold** — nightly aggregations (daily sentiment averages, intent distributions, channel volumes)

All stored in S3 as JSON/Parquet. Glue crawlers catalog the schemas, and Athena queries the Gold layer directly.

## Monitoring

CloudWatch alarms are set up for:
- Lambda function errors (ingestion and stream processor)
- Kinesis iterator age (detects if processing falls behind)
- Glue job failures

All alarms notify via the same SNS topic, so you get emails for infrastructure issues too.

## Running tests

```bash
pip install -r requirements-dev.txt
pytest tests/ -v
```

## Cleanup

To tear everything down:

```bash
# empty the S3 bucket first
aws s3 rm s3://nexus-ai-data-lake-YOUR_ACCOUNT_ID-dev --recursive

# then delete the stack
cd infrastructure
sam delete --stack-name nexus-ai
```

## Tech stack

| Service | What it does |
|---------|-------------|
| API Gateway | REST endpoint for message ingestion |
| Lambda (Python 3.13) | Business logic — validation, AI analysis, storage |
| Kinesis Data Streams | Real-time message buffering |
| Amazon Bedrock (Nova Lite) | Sentiment, intent, urgency analysis + auto-reply |
| Amazon Comprehend | Language detection |
| S3 | Data lake storage (Bronze/Silver/Gold) |
| DynamoDB | Conversation session history |
| AWS Glue | ETL jobs + schema crawlers |
| Amazon Athena | SQL queries on Gold layer |
| SNS | Email alerts for urgent messages |
| CloudWatch | Logs, metrics, alarms |
| CloudFormation/SAM | Infrastructure as code |

## Cost

For a portfolio/demo project with low traffic, almost everything stays in the free tier. The only real cost is Kinesis (~$0.72/day for 2 shards). Bedrock charges per token but Nova Lite is cheap at $0.06 per million input tokens. Expect roughly $1-5/month for light usage.

## Author

**Rajan Verma**
B.Tech IT — KIET Group of Institutions, Ghaziabad
4x AWS Certified

- GitHub: [@rajan-2101](https://github.com/rajan-2101)
- Email: rajanverma192021@gmail.com

## License

MIT — see [LICENSE](LICENSE)
