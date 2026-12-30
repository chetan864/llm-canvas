"""Tells other systems when a person is needed or a tool is ready: signed webhooks, Slack, Microsoft Teams, Google Chat and email.

The owner lists the places in one file. Nothing in a request, and nothing a model writes, can add or change an address.
A message holds the run's id, state and cost. The task and the models' words are left out unless that link says "details": true."""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
import smtplib
import ssl
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from email.message import EmailMessage

EVENTS = {"decision.needed": "A decision is waiting", "tool.ready": "A tool is ready", "run.failed": "A run failed", "tool.approved": "A tool was approved for use"}
WAITS = (0, 5, 30, 120, 600)
HOSTS = {"slack": ("hooks.slack.com", "hooks.slack-gov.com"), "google-chat": ("chat.googleapis.com",)}
TYPES = ("webhook", "slack", "teams", "google-chat", "email")
LOCAL = ("localhost", "127.0.0.1", "::1")
KEYS = {"name", "type", "events", "details", "open_url", "url", "url_env", "secret_env", "to", "from", "host", "port", "user", "password_env"}


class LinkError(ValueError):
    pass


def sign(secret, stamp, body):
    return hmac.new(secret.encode(), ("%s." % stamp).encode() + body, hashlib.sha256).hexdigest()


def _env(link, key, what):
    name = link.get(key)
    value = os.environ.get(name, "") if isinstance(name, str) else ""
    if not value:
        raise LinkError("%s: put %s in an environment variable, and its name in \"%s\"%s" % (link["name"], what, key, " (%s is empty)" % name if name else ""))
    return value


def read(path):
    """The links in a file, checked. Secrets come from environment variables, so the file itself holds none."""
    try:
        with open(path, encoding="utf-8-sig") as f:
            data = json.load(f)
    except OSError as e:
        raise LinkError("can't read %s (%s)" % (path, e.strerror)) from None
    except ValueError:
        raise LinkError("%s isn't valid JSON" % path) from None
    items, names = data.get("links") if isinstance(data, dict) else None, set()
    if not isinstance(items, list) or not items:
        raise LinkError('%s must look like {"links": [...]}' % path)
    out = []
    for raw in items:
        if not isinstance(raw, dict) or not isinstance(raw.get("name"), str) or not re.fullmatch(r"[\w -]{1,40}", raw["name"], re.A) or raw["name"] in names:
            raise LinkError("every link needs its own short name, made of letters, digits, spaces and hyphens")
        names.add(raw["name"])
        link, n = dict(raw), raw["name"]
        extra = set(link) - KEYS
        if extra:
            raise LinkError("%s: unknown setting %s" % (n, ", ".join(sorted(extra))))
        if link.get("type") not in TYPES:
            raise LinkError("%s: type must be one of %s" % (n, ", ".join(TYPES)))
        events = link.setdefault("events", list(EVENTS))
        if not isinstance(events, list) or not events or any(e not in EVENTS for e in events):
            raise LinkError("%s: events may be %s" % (n, ", ".join(EVENTS)))
        if not isinstance(link.setdefault("details", False), bool):
            raise LinkError("%s: details must be true or false" % n)
        if "open_url" in link and not re.fullmatch(r"https://[^\s<>|\"]+", str(link["open_url"])):
            raise LinkError("%s: open_url must start with https://" % n)
        if link["type"] == "email":
            to = link.get("to")
            to = [to] if isinstance(to, str) else to
            ok = isinstance(to, list) and to and all(isinstance(a, str) and re.fullmatch(r"[^\s@,<>]+@[^\s@,<>]+", a) for a in to)
            if not ok or not isinstance(link.get("host"), str) or not re.fullmatch(r"[^\s@,<>]+@[^\s@,<>]+", str(link.get("from"))):
                raise LinkError('%s: email needs "to", "from" and "host", your mail server' % n)
            link["to"], link["port"] = to, link.get("port", 587)
            if type(link["port"]) is not int or not 0 < link["port"] < 65536:
                raise LinkError("%s: port must be a number, usually 587 or 465" % n)
            if link.get("user"):
                link["_password"] = _env(link, "password_env", "the mail password")
        else:
            if link["type"] != "webhook" and "url" in link:
                raise LinkError("%s: a %s address works like a password. Put it in an environment variable and use \"url_env\"" % (n, link["type"]))
            url = link.get("url") or _env(link, "url_env", "the address")
            u = urllib.parse.urlparse(str(url))
            if u.scheme != "https" and not (link["type"] == "webhook" and u.scheme == "http" and u.hostname in LOCAL):
                raise LinkError("%s: the address must start with https://" % n)
            if link["type"] in HOSTS and u.hostname not in HOSTS[link["type"]]:
                raise LinkError("%s: that isn't a %s address. It should start with https://%s/" % (n, link["type"], HOSTS[link["type"]][0]))
            link["_url"] = str(url)
            if link["type"] == "webhook":
                link["_secret"] = _env(link, "secret_env", "a secret of 24 or more characters")
                if len(link["_secret"]) < 24:
                    raise LinkError("%s: the secret must have 24 or more characters" % n)
        out.append(link)
    return out


def plain(text, most=300):
    """A model's words, made safe to show in chat: no links, no mentions, no formatting, one line."""
    text = re.sub(r"[\x00-\x1f\x7f-\x9f\u200b-\u200f\u202a-\u202e\u2066-\u2069]+", " ", str(text))
    return re.sub(r"\s+", " ", re.sub(r"[<>\[\]()`*_~|@#]", " ", re.sub(r"://|www\.", " ", text, flags=re.I))).strip()[:most]


def words(link, m):
    """The message a person reads, as (title, lines)."""
    lines = ["Run %s, $%.2f spent." % (m["run"], m["spent_usd"])]
    if m["event"] == "tool.ready":
        lines.append("Version %d passed its checks. Have a person try it before use." % m["version"] if m["works"] else "Version %d needs a look: open the result to see why." % m["version"])
    if link["details"]:
        lines.append("Task: " + plain(m["task"]))
        for d in m.get("disagreements", []):
            lines.append("%s? a: %s / b: %s" % (plain(d["topic"], 100), plain(d["a"], 160), plain(d["b"], 160)))
        if m.get("disagreements"):
            lines.append("The options were written by AI models.")
        if m.get("error"):
            lines.append("Why: " + plain(m["error"]))
    if link.get("open_url"):
        lines.append(link["open_url"].replace("{run}", m["run"]))
    return EVENTS.get(m["event"], "Test message") + " in Model canvas", lines


def payload(link, m):
    if link["type"] == "webhook":
        keep = {k: v for k, v in m.items() if link["details"] or k not in ("task", "disagreements", "error")}
        return keep
    title, lines = words(link, m)
    if link["type"] == "teams":
        body = [{"type": "TextBlock", "text": title, "weight": "Bolder", "size": "Medium", "wrap": True}] + [{"type": "TextBlock", "text": x, "wrap": True} for x in lines]
        card = {"$schema": "http://adaptivecards.io/schemas/adaptive-card.json", "type": "AdaptiveCard", "version": "1.4", "body": body}
        return {"type": "message", "attachments": [{"contentType": "application/vnd.microsoft.card.adaptive", "contentUrl": None, "content": card}]}
    return {"text": "\n".join([title] + lines)}


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def once(link, m):
    """One try: (worked, what happened, is it worth trying again)."""
    if link["type"] == "email":
        title, lines = words(link, m)
        mail = EmailMessage()
        mail["Subject"], mail["From"], mail["To"] = title, link["from"], ", ".join(link["to"])
        mail["Message-ID"], mail["Auto-Submitted"] = "<%s@model-canvas>" % m["id"], "auto-generated"
        mail.set_content("\n\n".join(lines))
        try:
            ctx = ssl.create_default_context()
            if link["port"] == 465:
                s = smtplib.SMTP_SSL(link["host"], 465, timeout=20, context=ctx)
            else:
                s = smtplib.SMTP(link["host"], link["port"], timeout=20)
            with s:
                if link["port"] != 465 and link["host"] not in LOCAL:
                    s.starttls(context=ctx)                 # refuses to go on unencrypted
                if link.get("user"):
                    s.login(link["user"], link["_password"])
                s.send_message(mail)
            return True, "sent", False
        except smtplib.SMTPAuthenticationError:
            return False, "the mail server refused the user name or password", False
        except smtplib.SMTPResponseException as e:
            return False, "the mail server answered %s" % e.smtp_code, e.smtp_code < 500
        except smtplib.SMTPRecipientsRefused:
            return False, "the mail server refused the address", False
        except (OSError, smtplib.SMTPException) as e:
            return False, type(e).__name__, True
    data, head = json.dumps(payload(link, m)).encode(), {"Content-Type": "application/json", "User-Agent": "model-canvas"}
    if link["type"] == "webhook":
        stamp = str(int(time.time()))
        head.update({"X-Canvas-Event": m["event"], "X-Canvas-Signature": "t=%s,v1=%s" % (stamp, sign(link["_secret"], stamp, data))})
    try:
        with urllib.request.build_opener(_NoRedirect).open(urllib.request.Request(link["_url"], data, head, method="POST"), timeout=15) as r:
            return True, "sent (%d)" % r.status, False
    except urllib.error.HTTPError as e:
        return False, "the address answered %d" % e.code, e.code >= 500 or e.code in (408, 425, 429)
    except Exception as e:  # noqa: BLE001
        return False, type(e).__name__, True


class Links:
    """Sends in the background, so a slow chat server never holds up a run. Messages waiting to be retried are lost if the API stops."""

    def __init__(self, links=(), waits=WAITS):
        self.links, self.waits, self.last, self.lock = list(links), waits, {}, threading.Lock()
        self.pool = ThreadPoolExecutor(8) if self.links else None

    def tell(self, event, run):
        v = run.versions[-1] if run.versions else None
        m = {"event": event, "id": secrets.token_hex(12), "run": run.id, "state": run.state, "version": v["version"] if v else 0, "works": bool(v and v["works"]),
             "spent_usd": round(run.spent, 4), "task": run.task}
        if event == "decision.needed":
            m["disagreements"] = [dict(d) for d in run.splits]
        if event == "run.failed":
            m["error"] = run.error
        for link in self.links:
            if event in link["events"]:
                self.pool.submit(self.deliver, link, m)

    def deliver(self, link, m):
        for wait in self.waits:
            time.sleep(wait)
            ok, what, again = once(link, m)
            if ok or not again:
                break
        with self.lock:
            self.last[link["name"]] = {"event": m["event"], "run": m["run"], "result": what, "ok": ok, "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        if not ok:
            print("model-canvas api: the message to %s was not delivered: %s" % (link["name"], what), file=sys.stderr, flush=True)
        return ok, what

    def show(self):
        """Names, never addresses."""
        with self.lock:
            return {"links": [{"name": x["name"], "type": x["type"], "events": x["events"], "details": x["details"], "last": self.last.get(x["name"])} for x in self.links]}


def test(path):
    """Sends one test message to every link in the file."""
    m = {"event": "test", "id": secrets.token_hex(12), "run": "TEST", "state": "test", "version": 0, "works": False, "spent_usd": 0.0, "task": "This is a test"}
    bad = 0
    for link in read(path):
        ok, what, _ = once(link, m)
        print("%-4s %s (%s): %s" % ("OK" if ok else "FAIL", link["name"], link["type"], what))
        bad += not ok
    return 1 if bad else 0
