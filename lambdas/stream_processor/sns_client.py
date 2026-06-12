# lambdas/stream_processor/sns_client.py
import os
import logging
import boto3

logger = logging.getLogger()
logger.setLevel(logging.INFO)

class SNSClient:
    def __init__(self, topic_arn=None):
        self.client = boto3.client('sns')
        self.topic_arn = topic_arn or os.environ.get('SNS_TOPIC_ARN')

    def send_alert(self, message_record: dict) -> dict:
        """
        Publishes a message alert to the SNS alerts topic.
        """
        if not self.topic_arn:
            logger.warning("SNS_TOPIC_ARN is not configured, skipping alert.")
            return {}
            
        customer_id = message_record.get("customer_id", "Unknown")
        urgency = message_record.get("urgency_level", "medium").upper()
        sentiment_label = message_record.get("sentiment_label", "neutral").upper()
        sentiment_score = message_record.get("sentiment_score", 0.0)
        content = message_record.get("content", "")
        timestamp = message_record.get("timestamp", "")
        
        # Snip content for readability in SMS/Emails
        content_snippet = content[:150] + "..." if len(content) > 150 else content
        
        # Format Alert message
        email_body = (
            f"🚨 NEXUS-AI ALERT: Urgent Customer Action Required\n"
            f"==================================================\n"
            f"Customer ID: {customer_id}\n"
            f"Channel:     {message_record.get('source', 'unknown')}\n"
            f"Timestamp:   {timestamp}\n"
            f"Urgency:     {urgency}\n"
            f"Sentiment:   {sentiment_label} (Score: {sentiment_score})\n"
            f"Intent:      {message_record.get('intent_category', 'general')}\n"
            f"--------------------------------------------------\n"
            f"Message Snippet:\n"
            f"\"{content_snippet}\"\n"
            f"--------------------------------------------------\n"
            f"Suggested Reply:\n"
            f"\"{message_record.get('suggested_reply', '')}\"\n"
            f"==================================================\n"
            f"This alert was generated automatically by the nexus-ai streaming pipeline."
        )
        
        # Vary subject by urgency and sentiment
        if urgency == "HIGH" and sentiment_label == "NEGATIVE":
            subject = f"🔴 CRITICAL Alert: Highly Frustrated Customer ({customer_id})"
        elif urgency == "HIGH":
            subject = f"🟡 High Urgency Alert: Customer Action Required ({customer_id})"
        else:
            subject = f"🔵 Negative Sentiment Alert: Customer ({customer_id})"
            
        try:
            logger.info(f"Publishing SNS alert to {self.topic_arn} with subject: {subject}")
            response = self.client.publish(
                TopicArn=self.topic_arn,
                Message=email_body,
                Subject=subject
            )
            logger.info(f"SNS notification sent. Message ID: {response.get('MessageId')}")
            return response
        except Exception as e:
            logger.error(f"Failed to publish to SNS: {str(e)}")
            # We don't crash the pipeline for alert delivery failure
            return {}
            
# simple client debugging test case
# if __name__ == '__main__':
#     client = SNSClient("arn:aws:sns:us-east-1:123456789012:nexus-ai-alerts-dev")
#     client.send_alert({"customer_id": "test_cust", "content": "I hate this", "urgency_level": "high", "sentiment_label": "negative"})
