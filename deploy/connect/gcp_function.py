"""Google Cloud: hears when a tool is ready and saves it to Cloud Storage. Save as main.py in a Cloud Run function.

Settings: CANVAS_URL, CANVAS_TOKEN, CANVAS_SECRET and BUCKET. Needs functions-framework and google-cloud-storage.
The function's service account needs the role Storage Object User on that bucket."""
import os

import canvas_client as canvas
import functions_framework
from google.cloud import storage


@functions_framework.http
def canvas_ready(request):
    m = canvas.message(request.headers.get("X-Canvas-Signature"), request.get_data())
    if m is None:
        return "", 401
    if m["event"] in ("tool.ready", "tool.approved") and m["works"]:
        page = canvas.result(m["run"], m["version"])["html"]
        storage.Client().bucket(os.environ["BUCKET"]).blob(canvas.file_name(m)).upload_from_string(page, content_type="text/html; charset=utf-8")
    return "", 200
