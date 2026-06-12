# lambdas/stream_processor/dynamo_client.py
import os
import time
import logging
import boto3
from boto3.dynamodb.conditions import Key

logger = logging.getLogger()
logger.setLevel(logging.INFO)

class DynamoClient:
    def __init__(self, table_name=None):
        self.db = boto3.resource('dynamodb')
        self.table_name = table_name or os.environ.get('DYNAMO_TABLE_NAME', 'nexus-ai-conversations-dev')
        self.table = self.db.Table(self.table_name)

    def save_message(self, message: dict) -> None:
        """
        Saves a fully enriched message record into DynamoDB.
        Keys:
          - PK: customer_id (S)
          - SK: timestamp_message_id (S) [Value: timestamp#message_id]
        """
        timestamp = message.get("timestamp")
        message_id = message.get("message_id")
        
        # Sort Key composition
        sk_value = f"{timestamp}#{message_id}"
        
        item = {
            "customer_id": message.get("customer_id"),
            "timestamp_message_id": sk_value,
            "messageId": message_id,
            "source": message.get("source"),
            "content": message.get("content"),
            "timestamp": timestamp,
            "sentimentScore": str(message.get("sentiment_score", 0.0)),
            "sentimentLabel": message.get("sentiment_label", "neutral"),
            "intentCategory": message.get("intent_category", "general"),
            "urgencyLevel": message.get("urgency_level", "medium"),
            "suggestedReply": message.get("suggested_reply", ""),
            "summary": message.get("summary", ""),
            "language": message.get("language", "en"),
            "languageConfidence": str(message.get("language_confidence", 1.0)),
            "metadata": message.get("metadata", {}),
            # Set a 90-day TTL for individual messages to control storage costs
            "ttl": int(time.time()) + (90 * 24 * 60 * 60)
        }

        logger.info(f"Saving message item to DynamoDB: {item['customer_id']} | {item['timestamp_message_id']}")
        self.table.put_item(Item=item)
        
        # Now update the rolling latest session history (last 5 messages)
        self._update_latest_session(message.get("customer_id"), item)

    def _update_latest_session(self, customer_id: str, new_item: dict) -> None:
        """
        Maintains a single record for 'session#latest' per customer containing the 5 most recent messages.
        This allows fast lookup of the current conversation history without scanning multiple rows.
        """
        try:
            logger.info(f"Updating rolling session history for customer: {customer_id}")
            
            # Fetch latest 10 messages from DB to be safe, then sort and keep top 5
            # We query the customer's items where SK starts with '20' (representing ISO timestamps)
            # This filters out the 'session#latest' record itself from the query
            response = self.table.query(
                KeyConditionExpression=Key('customer_id').eq(customer_id) & Key('timestamp_message_id').begins_with('20'),
                ScanIndexForward=False, # Descending order (latest first)
                Limit=10
            )
            
            recent_items = response.get('Items', [])
            
            # Extract basic info from the top 5 items
            recent_list = []
            for item in recent_items[:5]:
                recent_list.append({
                    "messageId": item.get("messageId"),
                    "source": item.get("source"),
                    "content": item.get("content"),
                    "timestamp": item.get("timestamp"),
                    "sentimentLabel": item.get("sentimentLabel"),
                    "intentCategory": item.get("intentCategory"),
                    "urgencyLevel": item.get("urgencyLevel")
                })
                
            # Write/Overwrite the session status record
            session_item = {
                "customer_id": customer_id,
                "timestamp_message_id": "session#latest",
                "lastUpdated": new_item.get("timestamp"),
                "totalMessagesCount": len(recent_items),
                "messages": recent_list
            }
            
            self.table.put_item(Item=session_item)
            logger.info("Session history updated successfully.")
            
        except Exception as e:
            logger.error(f"Failed to update latest session record: {str(e)}")
            # We don't crash the lambda for this secondary feature, just log it.
            # TODO: add retry logic here once we test in prod
            pass
            
    def get_latest_session(self, customer_id: str) -> dict:
        """
        Retrieves the latest session item containing the last 5 messages.
        """
        try:
            response = self.table.get_item(
                Key={
                    "customer_id": customer_id,
                    "timestamp_message_id": "session#latest"
                }
            )
            return response.get('Item', {})
        except Exception as e:
            logger.error(f"Error fetching latest session: {str(e)}")
            return {}
