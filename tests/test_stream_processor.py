# tests/test_stream_processor.py
import sys
import os
import json
import base64
import unittest
from unittest.mock import MagicMock, patch
import importlib

# Set environment variables BEFORE importing the handler
os.environ["S3_BUCKET_NAME"] = "test-bucket"
os.environ["DYNAMO_TABLE_NAME"] = "test-conversations-table"
os.environ["SNS_TOPIC_ARN"] = "arn:aws:sns:us-east-1:123456789012:nexus-ai-alerts-dev"
os.environ["BEDROCK_MODEL_ID"] = "anthropic.claude-haiku-20240307-v1:0"

class TestStreamProcessor(unittest.TestCase):
    def setUp(self):
        # Prevent cache conflicts across test files named 'handler.py'
        if 'handler' in sys.modules:
            del sys.modules['handler']
            
        # Add lambda directory to the front of sys path
        processor_path = os.path.abspath(os.path.join(os.path.dirname(__file__), '../lambdas/stream_processor'))
        if processor_path not in sys.path:
            sys.path.insert(0, processor_path)
            
        # Dynamically import the handler
        self.handler = importlib.import_module('handler')
        
        # Sample normalized message (like what Kinesis would receive)
        self.message = {
            "message_id": "test-uuid-1234",
            "source": "web",
            "customer_id": "cust_123",
            "content": "This product is absolutely terrible. It broke on the first day!",
            "timestamp": "2026-06-12T10:30:00Z",
            "metadata": {}
        }
        
    def tearDown(self):
        # Clean up path and module cache
        if 'handler' in sys.modules:
            del sys.modules['handler']

    def _create_kinesis_event(self, record_data: dict) -> dict:
        serialized = json.dumps(record_data)
        encoded = base64.b64encode(serialized.encode('utf-8')).decode('utf-8')
        
        return {
            "Records": [
                {
                    "kinesis": {
                        "data": encoded,
                        "sequenceNumber": "495451152"
                    },
                    "eventSource": "aws:kinesis"
                }
            ]
        }

    @patch('handler.s3_client')
    @patch('handler.bedrock')
    @patch('handler.comprehend')
    @patch('handler.dynamo')
    @patch('handler.sns')
    def test_processor_success_without_alert(self, mock_sns, mock_dynamo, mock_comprehend, mock_bedrock, mock_s3):
        # Setup mock returns
        mock_bedrock.analyze_message.return_value = {
            "sentiment_score": 0.4,
            "sentiment_label": "positive",
            "intent_category": "feedback",
            "urgency_level": "low",
            "suggested_reply": "Thanks for the feedback!",
            "summary": "Customer likes the product"
        }
        mock_comprehend.detect_language.return_value = ("en", 0.99)
        
        event = self._create_kinesis_event(self.message)
        
        resp = self.handler.lambda_handler(event, None)
        
        self.assertEqual(resp["statusCode"], 200)
        self.assertEqual(json.loads(resp["body"])["processed"], 1)
        self.assertEqual(json.loads(resp["body"])["failed"], 0)
        
        mock_bedrock.analyze_message.assert_called_once_with(self.message["content"])
        mock_comprehend.detect_language.assert_called_once_with(self.message["content"])
        
        mock_dynamo.save_message.assert_called_once()
        saved_record = mock_dynamo.save_message.call_args[0][0]
        self.assertEqual(saved_record["sentiment_label"], "positive")
        self.assertEqual(saved_record["language"], "en")
        
        # Verify S3 PUT was called twice with S3 bucket configured
        self.assertEqual(mock_s3.put_object.call_count, 2)
        
        mock_sns.send_alert.assert_not_called()

    @patch('handler.s3_client')
    @patch('handler.bedrock')
    @patch('handler.comprehend')
    @patch('handler.dynamo')
    @patch('handler.sns')
    def test_processor_triggers_sns_alert_on_negative_sentiment(self, mock_sns, mock_dynamo, mock_comprehend, mock_bedrock, mock_s3):
        mock_bedrock.analyze_message.return_value = {
            "sentiment_score": -0.8,
            "sentiment_label": "negative",
            "intent_category": "technical_support",
            "urgency_level": "medium",
            "suggested_reply": "We apologize, let us check your account.",
            "summary": "Unhappy customer with failing login"
        }
        mock_comprehend.detect_language.return_value = ("en", 0.99)
        
        event = self._create_kinesis_event(self.message)
        
        self.handler.lambda_handler(event, None)
        
        mock_sns.send_alert.assert_called_once()
        alerted_record = mock_sns.send_alert.call_args[0][0]
        self.assertEqual(alerted_record["sentiment_score"], -0.8)

    @patch('handler.s3_client')
    @patch('handler.bedrock')
    @patch('handler.comprehend')
    @patch('handler.dynamo')
    @patch('handler.sns')
    def test_processor_triggers_sns_alert_on_high_urgency(self, mock_sns, mock_dynamo, mock_comprehend, mock_bedrock, mock_s3):
        mock_bedrock.analyze_message.return_value = {
            "sentiment_score": -0.2,
            "sentiment_label": "negative",
            "intent_category": "billing",
            "urgency_level": "high",
            "suggested_reply": "We'll call you right now.",
            "summary": "Urgent billing question"
        }
        mock_comprehend.detect_language.return_value = ("en", 0.95)
        
        event = self._create_kinesis_event(self.message)
        
        self.handler.lambda_handler(event, None)
        
        mock_sns.send_alert.assert_called_once()
        alerted_record = mock_sns.send_alert.call_args[0][0]
        self.assertEqual(alerted_record["urgency_level"], "high")

if __name__ == '__main__':
    unittest.main()
