"""Call Model canvas, and check its messages, from any Python. Standard library only. Copy this file next to your function.

Set CANVAS_URL (the HTTPS address of your API), CANVAS_TOKEN (a key made for this app) and CANVAS_SECRET (the webhook secret).
Keep the last two in your cloud's secrets store."""
import hashlib
import hmac
import json
import os
import time
import urllib.parse
import urllib.request


def call(path, body=None):
    req = urllib.request.Request(os.environ["CANVAS_URL"].rstrip("/") + path, json.dumps(body).encode() if body is not None else None,
                                 {"Authorization": "Bearer " + os.environ["CANVAS_TOKEN"], "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def start(task, limit_usd=0.5, team="popular"):
    return call("/v1/runs", {"task": task, "limit_usd": limit_usd, "team": team})["run"]


def decide(run, choices=(), note="", decided_by=""):
    return call("/v1/decision", {"run": run, "choices": list(choices), "note": note, "decided_by": decided_by})


def result(run, version):
    return call("/v1/result?" + urllib.parse.urlencode({"run": run, "version": version}))


def message(header, body, max_age=300):
    """The message, or None if it isn't genuine or is more than five minutes old. body must be the exact bytes received."""
    parts = dict(p.partition("=")[::2] for p in (header or "").split(","))
    stamp = parts.get("t", "")
    if not (stamp.isascii() and stamp.isdigit()) or abs(time.time() - int(stamp)) > max_age:
        return None
    good = hmac.new(os.environ["CANVAS_SECRET"].encode(), (stamp + ".").encode() + body, hashlib.sha256).hexdigest()
    return json.loads(body) if hmac.compare_digest(good.encode(), parts.get("v1", "").encode()) else None


def file_name(m):
    """The same message always gives the same name, so a message that arrives twice does no harm."""
    return "model-canvas/%s-v%d.html" % (urllib.parse.quote(m["run"], safe=""), m["version"])
