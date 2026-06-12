# lambdas/response_sender/handler.py
import os
import json
import logging
import urllib.request
import urllib.parse

logger = logging.getLogger()
logger.setLevel(logging.INFO)

# In a real setup, we would read the Twilio credentials from AWS Secrets Manager
TWILIO_AUTH_TOKEN = os.environ.get('TWILIO_AUTH_TOKEN', 'fake_token')
TWILIO_ACCOUNT_SID = os.environ.get('TWILIO_ACCOUNT_SID', 'ACxxxxxxxxx')

def send_whatsapp_message(to_number: str, body: str) -> bool:
    """
    Dispatches a WhatsApp message via Twilio API.
    """
    logger.info(f"Sending WhatsApp message to {to_number}...")
    
    # Twilio API Endpoint for Messages
    url = f"https://api.twilio.com/2010-04-01/Accounts/{TWILIO_ACCOUNT_SID}/Messages.json"
    
    # WhatsApp requires 'whatsapp:' prefix
    data = {
        "From": "whatsapp:+14155238886", # Standard Twilio sandbox number
        "To": f"whatsapp:{to_number}",
        "Body": body
    }
    
    # Form encode data
    encoded_data = urllib.parse.urlencode(data).encode('utf-8')
    
    # Prepare request with basic auth
    req = urllib.request.Request(url, data=encoded_data, method='POST')
    
    # Simple Basic Auth string construction
    import base64
    auth_str = f"{TWILIO_ACCOUNT_SID}:{TWILIO_AUTH_TOKEN}"
    b64_auth = base64.b64encode(auth_str.encode('utf-8')).decode('utf-8')
    req.add_header("Authorization", f"Basic {b64_auth}")
    req.add_header("Content-Type", "application/x-www-form-urlencoded")
    
    try:
        # Avoid making real network requests during unit tests or mock runs
        if TWILIO_AUTH_TOKEN == 'fake_token' or 'sandbox' in TWILIO_AUTH_TOKEN:
            logger.info("[MOCK] Bypassing real Twilio request. Payload:")
            logger.info(f"[MOCK] To: {data['To']} | Body: {data['Body']}")
            return True
            
        with urllib.request.urlopen(req, timeout=10) as response:
            res_body = response.read().decode('utf-8')
            logger.info(f"Twilio response: {res_body}")
            return True
    except Exception as e:
        logger.error(f"Error calling Twilio API: {str(e)}")
        # We don't crash, we just return False
        return False

def lambda_handler(event, context):
    """
    Triggered by SNS alerts or a message queue to dispatch automated replies.
    """
    logger.info(f"Response sender received event: {json.dumps(event)}")
    
    # Process records if triggered by SNS
    if 'Records' in event:
        for record in event['Records']:
            sns_msg = record.get('Sns', {}).get('Message', '')
            if not sns_msg:
                continue
                
            try:
                # Expecting JSON string from our Stream Processor
                msg_data = json.loads(sns_msg)
                source = msg_data.get('source')
                customer_id = msg_data.get('customer_id')
                suggested_reply = msg_data.get('suggested_reply')
                
                if not suggested_reply:
                    logger.info("No suggested reply found in event, skipping.")
                    continue
                    
                if source == 'whatsapp':
                    success = send_whatsapp_message(customer_id, suggested_reply)
                    logger.info(f"WhatsApp dispatch status: {success}")
                elif source == 'email':
                    # TODO: Integrate SES send_email here once sandbox limits are resolved
                    logger.info(f"[SES MOCK] Sending email to {customer_id}: {suggested_reply}")
                else:
                    logger.info(f"Auto-reply not supported for source: {source}")
                    
            except json.JSONDecodeError:
                logger.error(f"Failed to parse SNS message as JSON: {sns_msg}")
            except Exception as e:
                logger.error(f"Failed to send reply: {str(e)}")
                
    return {
        "statusCode": 200,
        "body": json.dumps({"status": "dispatched"})
    }
