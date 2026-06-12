# lambdas/stream_processor/bedrock_client.py
import os
import json
import time
import re
import logging
import boto3
from botocore.exceptions import ClientError

logger = logging.getLogger()
logger.setLevel(logging.INFO)

class BedrockClient:
    def __init__(self, model_id="amazon.nova-lite-v1:0"):
        self.client = boto3.client('bedrock-runtime')
        self.model_id = os.environ.get('BEDROCK_MODEL_ID', model_id)

    def analyze_message(self, message_text: str) -> dict:
        """
        Calls Bedrock (Amazon Nova Lite) to perform classification and reply generation.
        Uses the Converse API for broad model compatibility.
        Includes retry logic with exponential backoff.
        """
        system_prompt = (
            "You are an AI customer intelligence agent. You must analyze the customer message and return "
            "a valid JSON object with the following fields and types:\n"
            "- sentiment_score: float between -1.0 (very negative) and 1.0 (very positive)\n"
            "- sentiment_label: string, must be one of ['positive', 'neutral', 'negative']\n"
            "- intent_category: string, must be one of ['billing', 'technical_support', 'feedback', 'sales', 'general']\n"
            "- urgency_level: string, must be one of ['low', 'medium', 'high']\n"
            "- suggested_reply: string, a polite, helpful, and concise response to the customer\n"
            "- summary: string, a single sentence summarizing the customer's request\n\n"
            "CRITICAL: Your response must contain ONLY the raw JSON object. Do not include markdown code blocks, "
            "backticks, explanation text, or formatting. Just raw valid JSON."
        )

        user_content = f"Customer message: \"{message_text}\""

        max_retries = 3
        backoff = 2

        for attempt in range(max_retries):
            try:
                logger.info(f"Invoking Bedrock, attempt {attempt + 1}")
                response = self.client.converse(
                    modelId=self.model_id,
                    system=[{"text": system_prompt}],
                    messages=[
                        {
                            "role": "user",
                            "content": [{"text": user_content}]
                        }
                    ],
                    inferenceConfig={
                        "maxTokens": 1000,
                        "temperature": 0.0
                    }
                )

                raw_text = response['output']['message']['content'][0]['text'].strip()

                # Clean up any potential markdown fences
                if raw_text.startswith("```"):
                    raw_text = re.sub(r"^```(?:json)?\n", "", raw_text)
                    raw_text = re.sub(r"\n```$", "", raw_text)
                    raw_text = raw_text.strip()

                parsed_json = json.loads(raw_text)
                return parsed_json

            except ClientError as e:
                error_code = e.response.get('Error', {}).get('Code')
                if error_code in ['ThrottlingException', 'ModelStreamErrorException'] and attempt < max_retries - 1:
                    sleep_time = backoff ** attempt
                    logger.warning(f"Bedrock throttled: {str(e)}. Sleeping for {sleep_time}s...")
                    time.sleep(sleep_time)
                else:
                    logger.error(f"AWS Bedrock client error: {str(e)}")
                    raise e
            except json.JSONDecodeError as e:
                logger.warning(f"Failed to parse Bedrock response as JSON: {raw_text}. Error: {str(e)}")
                if attempt < max_retries - 1:
                    time.sleep(1)
                else:
                    return self._get_fallback_analysis(message_text, f"JSON parse error: {str(e)}")
            except Exception as e:
                logger.error(f"Unexpected error calling Bedrock: {str(e)}")
                if attempt == max_retries - 1:
                    return self._get_fallback_analysis(message_text, str(e))
                time.sleep(1)

        return self._get_fallback_analysis(message_text, "Max retries exceeded")

    def _get_fallback_analysis(self, text: str, reason: str) -> dict:
        """
        Returns a structured dictionary when Bedrock fails to return a result.
        """
        logger.warning(f"Using Bedrock fallback analysis. Reason: {reason}")
        return {
            "sentiment_score": 0.0,
            "sentiment_label": "neutral",
            "intent_category": "general",
            "urgency_level": "medium",
            "suggested_reply": "Thank you for reaching out. We have received your message and our support team will get back to you shortly.",
            "summary": text[:60] + "..." if len(text) > 60 else text
        }
