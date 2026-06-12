# lambdas/ingestion/handler.py
import os
import json
import uuid
import logging
from datetime import datetime
import urllib.parse
import boto3

from utils.validators import validate_twilio_signature, validate_payload_schema, sanitize_content

# Setup logging
logger = logging.getLogger()
logger.setLevel(logging.INFO)

# Clients
kinesis_client = boto3.client('kinesis')
KINESIS_STREAM_NAME = os.environ.get('KINESIS_STREAM_NAME', 'nexus-ai-kinesis-stream-dev')

def get_source_type(headers: dict, body: str, parsed_body: dict) -> str:
    """
    Detect the channel source from payload structure or headers.
    """
    # 1. Twilio Whatsapp Webhook
    if 'x-twilio-signature' in headers or 'X-Twilio-Signature' in headers:
        return 'whatsapp'
    if parsed_body and 'From' in parsed_body and parsed_body['From'].startswith('whatsapp:'):
        return 'whatsapp'
        
    # 2. AWS SES Email Inbound (usually passed via SNS or directly)
    # Checks for SES specific metadata
    if parsed_body and ('notificationType' in parsed_body or 'mail' in parsed_body):
        return 'email'
        
    # 3. Fallback Web widget
    if parsed_body and 'customerId' in parsed_body:
        return 'web'
        
    return 'unknown'

def lambda_handler(event, context):
    logger.info(f"Received raw event: {json.dumps(event)}")
    
    headers = event.get('headers', {}) or {}
    body_str = event.get('body', '') or ''
    is_base64_encoded = event.get('isBase64Encoded', False)
    
    # API Gateway might pass None headers, so safeguard
    headers = {k.lower(): v for k, v in headers.items()}
    
    # Parse Body
    parsed_body = {}
    if body_str:
        try:
            # Handle url-encoded bodies (Twilio webhook sends application/x-www-form-urlencoded)
            content_type = headers.get('content-type', '')
            if 'application/x-www-form-urlencoded' in content_type:
                # urlencoded parsing
                parsed_body = dict(urllib.parse.parse_qsl(body_str))
            else:
                parsed_body = json.loads(body_str)
        except Exception as e:
            logger.error(f"Error parsing body: {str(e)}")
            return {
                "statusCode": 400,
                "headers": {"Content-Type": "application/json"},
                "body": json.dumps({"error": "Malformed request body."})
            }
            
    # Detect Source
    source = get_source_type(headers, body_str, parsed_body)
    logger.info(f"Detected message source: {source}")
    
    if source == 'unknown':
        return {
            "statusCode": 400,
            "headers": {"Content-Type": "application/json"},
            "body": json.dumps({"error": "Unable to determine message source."})
        }
        
    # Validation
    if not validate_payload_schema(parsed_body, source):
        logger.warning(f"Payload validation failed for source: {source}")
        return {
            "statusCode": 400,
            "headers": {"Content-Type": "application/json"},
            "body": json.dumps({"error": "Required fields are missing for the source."})
        }
        
    # Signature Check (Twilio)
    if source == 'whatsapp':
        sig = headers.get('x-twilio-signature', '')
        # Simple verification helper
        # We can construct the webhook URL from API Gateway context if needed
        domain = event.get('requestContext', {}).get('domainName', '')
        path = event.get('requestContext', {}).get('path', '')
        url = f"https://{domain}{path}"
        
        # Verify twilio signature
        if not validate_twilio_signature(sig, url, parsed_body, "auth_token_secret"):
            logger.warning("Twilio signature validation failed.")
            # We fail silently or return 401. Let's return 401 for safety.
            return {
                "statusCode": 401,
                "headers": {"Content-Type": "application/json"},
                "body": json.dumps({"error": "Invalid signature check."})
            }
            
    # Normalization Step
    message_id = str(uuid.uuid4())
    customer_id = ""
    content = ""
    metadata = {}
    
    # Extract based on source
    if source == 'whatsapp':
        customer_id = parsed_body.get('From', '').replace('whatsapp:', '')
        content = parsed_body.get('Body', '')
        metadata = {
            "smsMessageSid": parsed_body.get('SmsMessageSid'),
            "numMedia": parsed_body.get('NumMedia', '0'),
            "profileName": parsed_body.get('ProfileName', '')
        }
    elif source == 'email':
        mail_info = parsed_body.get('mail', {})
        customer_id = parsed_body.get('sender') or mail_info.get('source') or "unknown_email"
        content = parsed_body.get('bodyText') or parsed_body.get('content', '')
        metadata = {
            "subject": mail_info.get('commonHeaders', {}).get('subject', 'No Subject'),
            "messageId": mail_info.get('messageId')
        }
    elif source == 'web':
        customer_id = parsed_body.get('customerId')
        content = parsed_body.get('messageText')
        metadata = parsed_body.get('meta', {})
        
    # Sanitize content text
    sanitized_content = sanitize_content(content)
    
    normalized_record = {
        "message_id": message_id,
        "source": source,
        "customer_id": customer_id,
        "content": sanitized_content,
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "metadata": metadata
    }
    
    logger.info(f"Normalized message: {json.dumps(normalized_record)}")
    
    # Put to Kinesis Stream
    try:
        response = kinesis_client.put_record(
            StreamName=KINESIS_STREAM_NAME,
            Data=json.dumps(normalized_record),
            PartitionKey=customer_id # ensures sequential processing per customer
        )
        logger.info(f"Pushed to Kinesis successfully: {response.get('SequenceNumber')}")
    except Exception as e:
        logger.error(f"Error publishing to Kinesis: {str(e)}")
        return {
            "statusCode": 500,
            "headers": {"Content-Type": "application/json"},
            "body": json.dumps({"error": "Failed to stream message to internal buffers."})
        }
        
    return {
        "statusCode": 200,
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": "*"
        },
        "body": json.dumps({
            "message_id": message_id,
            "status": "queued"
        })
    }
