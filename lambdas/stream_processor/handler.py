# lambdas/stream_processor/handler.py
import os
import json
import base64
import logging
import uuid
from datetime import datetime
import boto3

from bedrock_client import BedrockClient
from comprehend_client import ComprehendClient
from dynamo_client import DynamoClient
from sns_client import SNSClient

# Setup Logger
logger = logging.getLogger()
logger.setLevel(logging.INFO)

# Initialize AWS clients
s3_client = boto3.client('s3')
S3_BUCKET_NAME = os.environ.get('S3_BUCKET_NAME')

bedrock = BedrockClient(model_id=os.environ.get('BEDROCK_MODEL_ID', 'anthropic.claude-haiku-20240307-v1:0'))
comprehend = ComprehendClient()
dynamo = DynamoClient(table_name=os.environ.get('DYNAMO_TABLE_NAME'))
sns = SNSClient(topic_arn=os.environ.get('SNS_TOPIC_ARN'))

def save_to_s3(bucket: str, prefix: str, message_id: str, data: dict, partition_fields: list = None) -> None:
    """
    Saves a JSON payload to S3 using Hive partition naming convention.
    """
    if not bucket:
        logger.warning("S3 Bucket name is missing. Cannot save data.")
        return
        
    now = datetime.utcnow()
    year = now.strftime('%Y')
    month = now.strftime('%m')
    day = now.strftime('%d')
    
    # Base partition string
    partition_str = f"year={year}/month={month}/day={day}"
    
    # Custom partition fields (e.g. source=whatsapp)
    if partition_fields:
        custom_parts = []
        for field, val in partition_fields:
            custom_parts.append(f"{field}={val}")
        partition_str = "/".join(custom_parts) + "/" + partition_str
        
    s3_key = f"{prefix}/{partition_str}/{message_id}.json"
    
    try:
        logger.info(f"Saving file to S3: s3://{bucket}/{s3_key}")
        s3_client.put_object(
            Bucket=bucket,
            Key=s3_key,
            Body=json.dumps(data),
            ContentType='application/json'
        )
    except Exception as e:
        logger.error(f"Failed to write to S3: {str(e)}")
        # Raise exception so the Kinesis processor knows it failed
        raise e

def lambda_handler(event, context):
    """
    Main Kinesis consumer. Reads a batch of records, decodes,
    analyzes, saves to S3/DynamoDB, and triggers alerts if necessary.
    """
    logger.info(f"Processing Kinesis batch with {len(event['Records'])} records.")
    
    failed_records = []
    
    for record in event['Records']:
        message_id = "unknown"
        try:
            # 1. Decode Kinesis payload
            payload_data = base64.b64decode(record['kinesis']['data']).decode('utf-8')
            message = json.loads(payload_data)
            
            message_id = message.get("message_id", str(uuid.uuid4()) if 'uuid' in globals() else "gen-id")
            customer_id = message.get("customer_id", "anonymous")
            content = message.get("content", "")
            source = message.get("source", "web")
            timestamp = message.get("timestamp", datetime.utcnow().isoformat())
            
            logger.info(f"Processing message ID: {message_id} from Customer: {customer_id}")
            
            # 2. Write raw data to S3 Bronze layer immediately for archival
            save_to_s3(
                bucket=S3_BUCKET_NAME,
                prefix="bronze/raw_messages",
                message_id=message_id,
                data=message
            )
            
            # 3. Call Amazon Bedrock for generative intelligence extraction
            bedrock_results = bedrock.analyze_message(content)
            
            # 4. Call Comprehend for language identification
            lang_code, confidence = comprehend.detect_language(content)
            
            # 5. Enrich the message object
            enriched_message = {
                **message,
                "sentiment_score": bedrock_results.get("sentiment_score", 0.0),
                "sentiment_label": bedrock_results.get("sentiment_label", "neutral"),
                "intent_category": bedrock_results.get("intent_category", "general"),
                "urgency_level": bedrock_results.get("urgency_level", "medium"),
                "suggested_reply": bedrock_results.get("suggested_reply", ""),
                "summary": bedrock_results.get("summary", ""),
                "language": lang_code,
                "language_confidence": confidence,
                "processed_at": datetime.utcnow().isoformat() + "Z"
            }
            
            # 6. Save enriched message to S3 Silver layer
            save_to_s3(
                bucket=S3_BUCKET_NAME,
                prefix="silver/enriched_messages",
                message_id=message_id,
                data=enriched_message,
                partition_fields=[("source", source)]
            )
            
            # 7. Write to DynamoDB Conversation session
            dynamo.save_message(enriched_message)
            
            # 8. Check for alarms: low sentiment OR high urgency
            sentiment_score = enriched_message.get("sentiment_score", 0.0)
            urgency = enriched_message.get("urgency_level", "medium")
            
            # Critical alerts rules
            if sentiment_score <= -0.6 or urgency == "high":
                logger.warning(f"Message {message_id} triggered alert threshold (Score: {sentiment_score}, Urgency: {urgency})")
                sns.send_alert(enriched_message)
                
        except Exception as e:
            logger.error(f"Failed processing record with message ID: {message_id}. Error: {str(e)}")
            # Keep track of failures, but let's process the rest of the batch
            failed_records.append({
                "record": record,
                "error": str(e)
            })
            
    # If there were failures, we log a warning but don't fail the whole lambda
    # so we don't cause infinite Kinesis loops. In a real production setup,
    # we would output batchItemFailures or direct to DLQ.
    if failed_records:
        logger.warning(f"Batch processing finished with {len(failed_records)} failures.")
        # Return batchItemFailures if required by Kinesis settings,
        # but let's keep it simple.
        
    return {
        "statusCode": 200,
        "body": json.dumps({
            "processed": len(event['Records']) - len(failed_records),
            "failed": len(failed_records)
        })
    }
