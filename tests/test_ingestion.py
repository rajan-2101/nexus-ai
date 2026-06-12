# tests/test_ingestion.py
import sys
import os
import json
import unittest
from unittest.mock import MagicMock, patch
import importlib

# Set environment variables BEFORE importing the handler
os.environ["KINESIS_STREAM_NAME"] = "nexus-ai-kinesis-stream-dev"

class TestIngestionHandler(unittest.TestCase):
    def setUp(self):
        # Prevent cache conflicts across test files named 'handler.py'
        if 'handler' in sys.modules:
            del sys.modules['handler']
            
        # Add lambda directory to the front of sys path
        ingestion_path = os.path.abspath(os.path.join(os.path.dirname(__file__), '../lambdas/ingestion'))
        if ingestion_path not in sys.path:
            sys.path.insert(0, ingestion_path)
            
        # Dynamically import the handler
        self.handler = importlib.import_module('handler')
        
        # Load sample payloads
        payloads_dir = os.path.join(os.path.dirname(__file__), 'sample_payloads')
        
        with open(os.path.join(payloads_dir, 'whatsapp_payload.json')) as f:
            self.whatsapp_data = json.load(f)
            
        with open(os.path.join(payloads_dir, 'email_payload.json')) as f:
            self.email_data = json.load(f)
            
        with open(os.path.join(payloads_dir, 'web_payload.json')) as f:
            self.web_data = json.load(f)

    def tearDown(self):
        # Clean up path and module cache
        if 'handler' in sys.modules:
            del sys.modules['handler']

    @patch('handler.kinesis_client')
    def test_web_widget_ingestion_success(self, mock_kinesis):
        mock_kinesis.put_record.return_value = {"SequenceNumber": "1234567890"}
        
        event = {
            "headers": {"Content-Type": "application/json"},
            "body": json.dumps(self.web_data),
            "isBase64Encoded": False
        }
        
        resp = self.handler.lambda_handler(event, None)
        
        self.assertEqual(resp["statusCode"], 200)
        body = json.loads(resp["body"])
        self.assertEqual(body["status"], "queued")
        self.assertTrue("message_id" in body)
        
        mock_kinesis.put_record.assert_called_once()
        call_args = mock_kinesis.put_record.call_args[1]
        data = json.loads(call_args["Data"])
        
        self.assertEqual(data["source"], "web")
        self.assertEqual(data["customer_id"], "cust_web_12984")
        self.assertEqual(data["content"], self.web_data["messageText"])

    @patch('handler.kinesis_client')
    def test_whatsapp_twilio_ingestion_success(self, mock_kinesis):
        mock_kinesis.put_record.return_value = {"SequenceNumber": "9999999"}
        
        import urllib.parse
        encoded_body = urllib.parse.urlencode(self.whatsapp_data)
        
        event = {
            "headers": {
                "Content-Type": "application/x-www-form-urlencoded",
                "X-Twilio-Signature": "mocked_sig_passed"
            },
            "body": encoded_body,
            "isBase64Encoded": False
        }
        
        with patch('handler.validate_twilio_signature', return_value=True):
            resp = self.handler.lambda_handler(event, None)
            
        self.assertEqual(resp["statusCode"], 200)
        body = json.loads(resp["body"])
        self.assertTrue("message_id" in body)
        
        call_args = mock_kinesis.put_record.call_args[1]
        data = json.loads(call_args["Data"])
        self.assertEqual(data["source"], "whatsapp")
        self.assertEqual(data["customer_id"], "+919876543210")
        self.assertEqual(data["content"], self.whatsapp_data["Body"])

    @patch('handler.kinesis_client')
    def test_email_ses_ingestion_success(self, mock_kinesis):
        mock_kinesis.put_record.return_value = {"SequenceNumber": "88888"}
        
        event = {
            "headers": {"Content-Type": "application/json"},
            "body": json.dumps(self.email_data),
            "isBase64Encoded": False
        }
        
        resp = self.handler.lambda_handler(event, None)
        self.assertEqual(resp["statusCode"], 200)
        
        call_args = mock_kinesis.put_record.call_args[1]
        data = json.loads(call_args["Data"])
        self.assertEqual(data["source"], "email")
        self.assertEqual(data["customer_id"], "customer@example.com")
        self.assertTrue("access denied" in data["content"])

    @patch('handler.kinesis_client')
    def test_invalid_web_payload_returns_400(self, mock_kinesis):
        bad_data = {"messageText": "Hello"}
        event = {
            "headers": {"Content-Type": "application/json"},
            "body": json.dumps(bad_data),
            "isBase64Encoded": False
        }
        
        resp = self.handler.lambda_handler(event, None)
        self.assertEqual(resp["statusCode"], 400)
        body = json.loads(resp["body"])
        self.assertTrue("error" in body)
        mock_kinesis.put_record.assert_not_called()

if __name__ == '__main__':
    unittest.main()
