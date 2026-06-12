# scripts/run_e2e_test.py
import os
import sys
import json
import time
import requests
import boto3
from datetime import datetime

# Load environment if dotenv is installed, or try reading standard env
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

# Retrieve env configurations
AWS_REGION = os.environ.get("AWS_REGION", "us-east-1")
S3_BUCKET_NAME = os.environ.get("S3_BUCKET_NAME")
DYNAMO_TABLE_NAME = os.environ.get("DYNAMO_TABLE_NAME")
API_ENDPOINT = os.environ.get("API_ENDPOINT") # API Gateway endpoint output URL

if not API_ENDPOINT:
    print("Error: API_ENDPOINT environment variable must be set to run integration tests.")
    print("Example: export API_ENDPOINT='https://{api-id}.execute-api.us-east-1.amazonaws.com/dev/ingest'")
    sys.exit(1)

# Initialize AWS clients
s3 = boto3.client('s3', region_name=AWS_REGION)
dynamodb = boto3.resource('dynamodb', region_name=AWS_REGION)

def send_test_message(source: str, payload: dict) -> str:
    """
    POSTs a message to the API Gateway ingestion endpoint.
    Returns the message_id if successful.
    """
    print(f"\n[E2E] Sending test message for channel: {source}...")
    headers = {"Content-Type": "application/json"}
    
    if source == "whatsapp":
        # In real life, Twilio sends application/x-www-form-urlencoded
        # Let's adjust header and format accordingly
        headers = {"Content-Type": "application/x-www-form-urlencoded", "X-Twilio-Signature": "local-sandbox-signature-test"}
        import urllib.parse
        body = urllib.parse.urlencode(payload)
    else:
        body = json.dumps(payload)
        
    try:
        response = requests.post(API_ENDPOINT, data=body, headers=headers, timeout=15)
        if response.status_code == 200:
            res_json = response.json()
            msg_id = res_json.get("message_id")
            print(f"[E2E] Success! Ingested message_id: {msg_id}")
            return msg_id
        else:
            print(f"[E2E] Failed! HTTP {response.status_code}: {response.text}")
            return None
    except Exception as e:
        print(f"[E2E] Connection error: {str(e)}")
        return None

def verify_dynamodb_record(message_id: str, customer_id: str) -> bool:
    """
    Checks if a message was successfully processed and written to DynamoDB.
    """
    if not DYNAMO_TABLE_NAME:
        print("[E2E] DynamoDB Table name environment variable missing. Skipping database check.")
        return True
        
    table = dynamodb.Table(DYNAMO_TABLE_NAME)
    print(f"[E2E] Querying DynamoDB for message_id {message_id}...")
    
    try:
        # Search by partition key (customer_id)
        # Scan or query items starting with the customer_id
        response = table.query(
            KeyConditionExpression=boto3.dynamodb.conditions.Key('customer_id').eq(customer_id)
        )
        items = response.get('Items', [])
        
        for item in items:
            if item.get('messageId') == message_id:
                print(f"[E2E] DynamoDB record found!")
                print(f"      Sentiment: {item.get('sentimentLabel')} | Urgency: {item.get('urgencyLevel')}")
                return True
                
        print(f"[E2E] Record NOT found in DynamoDB for message_id: {message_id}")
        return False
    except Exception as e:
        print(f"[E2E] DynamoDB check error: {str(e)}")
        return False

def verify_s3_bronze_record(message_id: str) -> bool:
    """
    Checks if raw record is stored in S3 Bronze layer.
    """
    if not S3_BUCKET_NAME:
        print("[E2E] S3 Bucket name missing. Skipping storage check.")
        return True
        
    print(f"[E2E] Searching S3 Bronze archive for message_id {message_id}...")
    
    # Hive partition folders: bronze/raw_messages/year=YYYY/month=MM/day=DD/msg_id.json
    now = datetime.utcnow()
    year = now.strftime('%Y')
    month = now.strftime('%m')
    day = now.strftime('%d')
    
    s3_key = f"bronze/raw_messages/year={year}/month={month}/day={day}/{message_id}.json"
    
    try:
        s3.head_object(Bucket=S3_BUCKET_NAME, Key=s3_key)
        print(f"[E2E] Bronze JSON found in S3 at key: {s3_key}")
        return True
    except Exception as e:
        # Check if it's 404 or access denied
        print(f"[E2E] S3 Bronze check failed for key {s3_key}: {str(e)}")
        return False

def run_e2e_pipeline():
    print("=== STARTING END-TO-END INTEGRATION TEST ===")
    
    # Load test inputs
    test_whatsapp = {
        "SmsMessageSid": "SMtest12345",
        "From": "whatsapp:+919999999999",
        "To": "whatsapp:+14155238886",
        "Body": "I have an emergency! My billing card was charged twice and I cannot pay my rent. Resolve this immediately!",
        "ProfileName": "Rajan Verma"
    }
    
    test_web = {
        "customerId": "cust_web_782",
        "messageText": "Hello, I just wanted to leave some feedback. Your portal UI is very intuitive and beautiful! Keep it up.",
        "meta": {"browser": "Firefox"}
    }
    
    # 1. Send Messages
    whatsapp_id = send_test_message("whatsapp", test_whatsapp)
    web_id = send_test_message("web", test_web)
    
    if not whatsapp_id and not web_id:
        print("\n[E2E] Critical: No messages were ingested. Exiting.")
        sys.exit(1)
        
    # 2. Wait for stream processing (Bedrock + Comprehend + Dynamo + S3)
    wait_seconds = 20
    print(f"\n[E2E] Waiting {wait_seconds} seconds for stream processing to catch up...")
    time.sleep(wait_seconds)
    
    # 3. Verifications
    passed = True
    
    # Verify WhatsApp Ingestion (Urgent)
    if whatsapp_id:
        print("\n--- Verifying WhatsApp (Urgent message) flow ---")
        db_ok = verify_dynamodb_record(whatsapp_id, "+919999999999")
        s3_ok = verify_s3_bronze_record(whatsapp_id)
        if not (db_ok and s3_ok):
            passed = False
            
    # Verify Web Ingestion (Feedback)
    if web_id:
        print("\n--- Verifying Web widget (Feedback message) flow ---")
        db_ok = verify_dynamodb_record(web_id, "cust_web_782")
        s3_ok = verify_s3_bronze_record(web_id)
        if not (db_ok and s3_ok):
            passed = False
            
    print("\n=========================================")
    if passed:
        print("🎉 E2E TEST STATUS: PASSED")
        sys.exit(0)
    else:
        print("❌ E2E TEST STATUS: FAILED")
        sys.exit(1)

if __name__ == "__main__":
    run_e2e_pipeline()
