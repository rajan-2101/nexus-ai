# Demo Video Script - nexus-ai

This document contains the complete production script, pre-recording checklist, caption overlays, and LinkedIn caption for the **nexus-ai** technical demo video.

---

## 1. Pre-Recording Checklist

Before you press record, ensure your desktop environment is clean and all systems are configured as follows:

- [ ] **System Resolution**: Set screen resolution to exactly **1920x1080**.
- [ ] **Browser Tabs**: Open a single window in Google Chrome with the following tabs pre-loaded in order:
  1. GitHub repository: `https://github.com/rajanvermaa/nexus-ai`
  2. CloudWatch Logs (Group: `/aws/lambda/nexus-ai-stream-processor-dev`): Open the log stream view.
  3. DynamoDB Console: Open the `nexus-ai-conversations-dev` table details.
  4. S3 Bucket Console: Navigate to `nexus-ai-data-lake-<account-id>-dev/bronze/raw_messages/year=2026/month=06/day=12/`
  5. QuickSight Dashboard: Pre-load the populated analytics view.
- [ ] **Postman App**: Open Postman, create a new request tab, and pre-populate:
  - **Method**: `POST`
  - **URL**: Your API Gateway Endpoint (e.g., `https://{api-id}.execute-api.us-east-1.amazonaws.com/dev/ingest`)
  - **Body (JSON)**:
    ```json
    {
      "customerId": "+919876543210",
      "messageText": "I was charged twice this month and no one is responding to my emails. This is completely unacceptable.",
      "meta": {
        "browser": "Chrome",
        "os": "macOS"
      }
    }
    ```
- [ ] **Pre-Populate Data**: Trigger the API endpoint once using Postman *prior to recording* so that the logs, DynamoDB records, S3 bucket structure, and QuickSight aggregates already have entries prepared.
- [ ] **Mouse pointer**: Turn on a cursor highlight or ensure the pointer is easily visible.
- [ ] **Clean desktop**: Hide system trays, notifications, and bookmarks.

---

## 2. Screen Recording Script (Second-by-Second)

**Total Target Duration**: 75–80 seconds (Max 90 seconds)  
**Style**: Deliberate mouse movements, steady transitions, no vocal narration.

---

### [0:00 - 0:10] GitHub Repository & README
* **SCREEN**: GitHub repository homepage at `github.com/rajanvermaa/nexus-ai`.
* **ACTION**: Scroll slowly down from the repository title badges. Move past the "Why I Built This" section, pausing for 3 seconds on the ASCII System Architecture diagram. Continue scrolling past the directory layout, then stop.
* **NARRATION**: None.
* **FOCUS**: The system architecture diagram detailing the Kinesis streaming and Bedrock Claude Haiku flows.

### [0:10 - 0:25] Ingestion API Call (Postman)
* **SCREEN**: Postman application displaying the POST request configuration.
* **ACTION**: Hover the cursor over the API Gateway endpoint URL. Slowly move the mouse to select the raw JSON message body. Hover over the **Send** button and click once. Wait 1 second for the request to complete, then hover over the return payload displaying `statusCode: 200` with the generated `message_id`.
* **NARRATION**: None.
* **FOCUS**: The `"message_id"` returned in the JSON payload response.

### [0:25 - 0:40] Streaming & Process Logs (AWS CloudWatch)
* **SCREEN**: AWS Console displaying CloudWatch Log Stream details.
* **ACTION**: Switch to the CloudWatch browser tab. Refresh the log stream page once. Scroll down slowly. Move the cursor over key logger tags:
  - Highlight line containing `"Processing message ID: ..."`
  - Highlight line containing `"Invoking Bedrock, attempt 1"`
  - Highlight line containing `"Saving message item to DynamoDB..."`
  - Highlight line containing `"Message triggered alert threshold"`
  Pause for 3 seconds on the alert threshold log.
* **NARRATION**: None.
* **FOCUS**: The log entries confirming Bedrock invocation and alert criteria checking.

### [0:40 - 0:55] Conversation Session Storage (AWS DynamoDB)
* **SCREEN**: AWS Console displaying DynamoDB items for table `nexus-ai-conversations-dev`.
* **ACTION**: Switch to the DynamoDB browser tab. Click the **Explore table items** button. Scroll to find the record with partition key `customer_id` `+919876543210`. Click to expand the item. Slowly hover the mouse pointer over the enriched attributes:
  - `sentimentLabel: negative`
  - `sentimentScore: -0.87`
  - `urgencyLevel: high`
  - `intentCategory: billing`
  - `suggestedReply`: [Slowly scroll across the generated text block]
  Hold cursor steady on these properties for 3 seconds.
* **NARRATION**: None.
* **FOCUS**: The Bedrock-enriched sentiment scores and the auto-reply text block.

### [0:55 - 0:70] S3 Data Lake Bronze Layer
* **SCREEN**: AWS Console displaying S3 bucket prefix contents.
* **ACTION**: Switch to the S3 browser tab. Hover the mouse over the filepath prefix path: `bronze/raw_messages/year=2026/month=06/day=12/`. Hover over the JSON file containing the corresponding `message_id` filename. Click the file checkbox, then click **Open** at the top right. A new tab opens showing the raw JSON payload. Highlight the raw message text inside the JSON payload.
* **NARRATION**: None.
* **FOCUS**: The structured JSON file stored in S3.

### [0:70 - 0:85] QuickSight Business Analytics
* **SCREEN**: Amazon QuickSight Dashboard showing live customer intelligence metrics.
* **ACTION**: Switch to the QuickSight tab. Pan the cursor slowly across the active visualization charts:
  - Hover over the **Daily Sentiment Trend** line chart.
  - Hover over the **Intent Category Breakdown** vertical bar chart showing "billing" as the leading intent.
  - Hover over the **Channel Volume Distribution** pie chart showing volume shares from web, whatsapp, and email.
  Let the cursor rest in the center of the dashboard as the recording fades out.
* **NARRATION**: None.
* **FOCUS**: The overall data lake analytics dashboard.

---

## 3. Caption Overlay Suggestions

Add these short, text callouts in your editor (e.g., bottom-center or left-aligned) to guide the viewer:

1. **[0:01]** "Serverless Architecture Overview"
2. **[0:12]** "Live REST API Call"
3. **[0:27]** "Kinesis Stream Processed"
4. **[0:34]** "Bedrock Claude Analysis"
5. **[0:43]** "DynamoDB Session Updated"
6. **[0:58]** "S3 Data Lake Archive"
7. **[0:72]** "QuickSight Analytics Dashboard"

---

## 4. LinkedIn Post Caption

Copy and paste this caption when sharing your video on LinkedIn:

```text
I just built and deployed a serverless customer intelligence platform on AWS. 

It normalizes customer messages from WhatsApp, SES, and Web chats in real-time, enriches them using Amazon Bedrock (Claude 3 Haiku) and Comprehend, and pushes raw/cleaned logs into S3. From there, AWS Glue handles daily aggregations so we can query metrics with Athena and visualize trends in QuickSight. 

AWS Certifications are great for theory, but building end-to-end architectures is where it actually clicks. 

Demo video below.
```
