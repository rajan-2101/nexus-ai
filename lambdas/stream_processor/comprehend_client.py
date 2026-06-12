# lambdas/stream_processor/comprehend_client.py
import logging
import boto3

logger = logging.getLogger()
logger.setLevel(logging.INFO)

class ComprehendClient:
    def __init__(self):
        # Default region configuration picked up from environment
        self.client = boto3.client('comprehend')

    def detect_language(self, text: str) -> tuple:
        """
        Detects the dominant language using AWS Comprehend.
        Returns:
            (language_code, confidence_score)
        Fallback:
            If text is empty or confidence is low (< 0.7), returns ("en", 1.0)
        """
        if not text or len(text.strip()) == 0:
            return "en", 1.0

        try:
            logger.info("Detecting language via Comprehend")
            response = self.client.detect_dominant_language(Text=text)
            languages = response.get('Languages', [])
            
            if languages:
                # Languages are sorted by score descending
                top_lang = languages[0]
                lang_code = top_lang.get('LanguageCode', 'en')
                score = top_lang.get('Score', 0.0)
                
                logger.info(f"Comprehend language prediction: {lang_code} with score {score}")
                
                if score >= 0.7:
                    return lang_code, score
                else:
                    logger.info(f"Low confidence ({score}) for language '{lang_code}'. Falling back to 'en'.")
                    return "en", score
                    
        except Exception as e:
            logger.error(f"Error calling AWS Comprehend: {str(e)}")
            
        # Standard fallback
        return "en", 1.0
