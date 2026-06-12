# Deployment Guide

How to get nexus-ai running on your AWS account from scratch.

## What you need

- **AWS CLI v2** — `brew install awscli` on Mac
- **AWS SAM CLI** — `brew install aws-sam-cli`
- **Python 3.13** — `brew install python@3.13` (SAM needs the exact version matching the Lambda runtime)
- **An AWS account** with admin access
- **Git**

## 1. Set up AWS credentials

```bash
aws configure
```

Put in your access key, secret key, region (`us-east-1`), and output format (`json`).

Quick check that it works:
```bash
aws sts get-caller-identity
```

## 2. Turn on Bedrock model access

This is the step people forget. Go to the Bedrock console:

https://us-east-1.console.aws.amazon.com/bedrock/home?region=us-east-1#/model-access

Find **Amazon → Nova Lite**, check the box, save. It takes effect immediately since it's Amazon's own model — no marketplace agreements or waiting.

## 3. Clone and deploy

```bash
git clone https://github.com/rajan-2101/nexus-ai.git
cd nexus-ai
```

Update `infrastructure/samconfig.toml` with your email:
```toml
parameter_overrides = "Environment=\"dev\" AlertEmail=\"your-email@example.com\""
```

Then build and deploy:
```bash
cd infrastructure
sam build --template-file template.yaml
sam deploy --guided
```

The deploy takes about 3-5 minutes. It creates ~20 resources across API Gateway, Lambda, Kinesis, S3, DynamoDB, Glue, SNS, and CloudWatch.

## 4. After deployment

You'll see outputs like this:
```
IngestionEndpoint    https://xxxxxxxxxx.execute-api.us-east-1.amazonaws.com/dev/ingest
DataLakeBucket       nexus-ai-data-lake-XXXXXXXXXXXX-dev
```

Save the endpoint URL.

**Important:** Check your email for the SNS subscription confirmation. You need to click "Confirm subscription" or you won't get alert emails.

## 5. Test it

```bash
# happy customer
curl -X POST https://YOUR_ENDPOINT/dev/ingest \
  -H "Content-Type: application/json" \
  -d '{"customerId":"test-001","messageText":"Love the product!","meta":{"name":"Test"}}'

# angry customer (should trigger an email alert)
curl -X POST https://YOUR_ENDPOINT/dev/ingest \
  -H "Content-Type: application/json" \
  -d '{"customerId":"test-002","messageText":"Terrible service! 3 weeks waiting for refund!","meta":{"name":"Test"}}'
```

Check the stream processor logs to see the AI analysis:
```bash
aws logs tail /aws/lambda/nexus-ai-stream-processor-dev --follow
```

## 6. Tearing it down

```bash
# empty the S3 bucket first (required)
aws s3 rm s3://nexus-ai-data-lake-YOUR_ACCOUNT_ID-dev --recursive

cd infrastructure
sam delete --stack-name nexus-ai
```

---

## Things that might go wrong

These are real issues I ran into during development:

**"Binary validation failed for python"**
SAM needs the exact Python version matching the Lambda runtime. If you have Python 3.14 but the template says `python3.13`, it won't work. Install the right version with `brew install python@3.13`.

**"This Model is marked by provider as Legacy"**
Anthropic deprecated their older Claude models on Bedrock. If your account hasn't used them recently, they're blocked. The fix is to use Amazon Nova Lite instead — it's always available and doesn't need any marketplace agreement.

**"Retry your request with an inference profile"**
Newer third-party models on Bedrock can't be called directly by model ID anymore. You need to use an inference profile (like `us.anthropic.claude-3-5-haiku-...`). Again, Amazon's own models don't have this problem.

**"aws-marketplace:ViewSubscriptions" access denied**
Third-party models (Claude, Llama, Mistral) need you to accept a marketplace EULA in the Bedrock console before the Lambda role can invoke them. Add marketplace permissions to the IAM role, or just use Nova Lite.

**No alert email received**
Two possible reasons: either you didn't confirm the SNS subscription (check spam), or the Bedrock call failed so the pipeline never reached the alerting step. Check the stream processor Lambda logs.

## Cost estimate

For light usage (a few hundred messages per day):

| Service | Monthly cost |
|---------|-------------|
| Lambda | Free tier |
| API Gateway | Free tier |
| Kinesis (2 shards) | ~$22 |
| DynamoDB | Free tier |
| S3 | Free tier |
| Bedrock (Nova Lite) | <$1 |
| Comprehend | Free tier |
| Everything else | Free tier |
| **Total** | **~$23/month** |

You can bring this down to ~$1/month by using 1 shard or switching to Kinesis Data Streams on-demand mode.
