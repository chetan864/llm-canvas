"""Azure: hears when a tool is ready and saves it to Blob Storage. Save as function_app.py in a Python function app.

Settings: CANVAS_URL, CANVAS_TOKEN, CANVAS_SECRET, STORAGE_URL (https://NAME.blob.core.windows.net) and CONTAINER.
Needs azure-functions, azure-identity and azure-storage-blob. The app's identity needs the role Storage Blob Data Contributor."""
import os

import azure.functions as func
import canvas_client as canvas
from azure.identity import DefaultAzureCredential
from azure.storage.blob import BlobServiceClient, ContentSettings

app = func.FunctionApp()


@app.route(route="canvas", methods=["POST"], auth_level=func.AuthLevel.ANONYMOUS)      # the signature is the check
def canvas_ready(req: func.HttpRequest) -> func.HttpResponse:
    m = canvas.message(req.headers.get("X-Canvas-Signature"), req.get_body())
    if m is None:
        return func.HttpResponse(status_code=401)
    if m["event"] in ("tool.ready", "tool.approved") and m["works"]:
        page = canvas.result(m["run"], m["version"])["html"]
        store = BlobServiceClient(os.environ["STORAGE_URL"], credential=DefaultAzureCredential())
        store.get_blob_client(os.environ["CONTAINER"], canvas.file_name(m)).upload_blob(page.encode(), overwrite=True, content_settings=ContentSettings(content_type="text/html; charset=utf-8"))
    return func.HttpResponse(status_code=200)
