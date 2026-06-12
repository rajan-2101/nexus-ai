# lambdas/ingestion/utils/validators.py
import re
import logging

logger = logging.getLogger()
logger.setLevel(logging.INFO)

# TODO: Implement actual crypto signature validation for Twilio in production.
# For now, we stub it and check if the header is present and format matches,
# as verifying signature requires twilio-python helper which is heavy for this lambda.
def validate_twilio_signature(signature_header: str, url: str, params: dict, auth_token: str) -> bool:
    """
    Validates Twilio webhook signatures.
    In a real app, you would use twilio.request_validator.RequestValidator.
    """
    if not signature_header:
        logger.warning("Twilio signature header missing!")
        return False
    
    # Just checking token length for a simple sanity check
    # Refactor this later with the official twilio SDK validator.
    if len(signature_header) < 10:
        logger.error("Invalid Twilio signature header format")
        return False
    
    return True

def validate_payload_schema(payload: dict, source: str) -> bool:
    """
    Verifies that all required fields for the specific source exist.
    """
    if source == "web":
        required = ["customerId", "messageText"]
        return all(field in payload for field in required)
        
    elif source == "email":
        required = ["sender", "bodyText"]
        return all(field in payload for field in required)
        
    elif source == "whatsapp":
        # Twilio WhatsApp webhook sends form-urlencoded data, which maps to:
        required = ["From", "Body"]
        return all(field in payload for field in required)
        
    return False

def sanitize_content(text: str) -> str:
    """
    Removes HTML tags, trims leading/trailing whitespace, and clips
    to a maximum of 2000 characters to prevent Bedrock context abuse.
    """
    if not text:
        return ""
        
    # Strip HTML tags
    clean_text = re.sub(r'<[^>]+>', '', text)
    
    # Trim whitespace and limit length
    clean_text = clean_text.strip()
    
    if len(clean_text) > 2000:
        logger.info("Message truncated: exceeded 2000 character limit.")
        clean_text = clean_text[:2000]
        
    return clean_text
