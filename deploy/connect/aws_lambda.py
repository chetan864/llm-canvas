"""AWS: hears when a tool is ready and saves it to S3. Use it behind a Lambda function URL or API Gateway.

Settings: CANVAS_URL, CANVAS_TOKEN, CANVAS_SECRET and BUCKET. The function's role needs s3:PutObject on that bucket."""
import base64
import os

import boto3
import canvas_client as canvas


def handler(event, context):
    head = {k.lower(): v for k, v in (event.get("headers") or {}).items()}
    body = (event.get("body") or "").encode()
    m = canvas.message(head.get("x-canvas-signature"), base64.b64decode(body) if event.get("isBase64Encoded") else body)
    if m is None:
        return {"statusCode": 401}
    if m["event"] in ("tool.ready", "tool.approved") and m["works"]:
        page = canvas.result(m["run"], m["version"])["html"]
        boto3.client("s3").put_object(Bucket=os.environ["BUCKET"], Key=canvas.file_name(m), Body=page.encode(), ContentType="text/html; charset=utf-8")
    return {"statusCode": 200}
