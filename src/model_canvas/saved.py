"""What the LangGraph and the Microsoft engine of `model-canvas app` share: the call to an AI company, the list of runs, and what the page may ask for.

An engine adds four things: begin a run, give its saved steps, erase it, and go: take one message, work, and rest until the next one."""
from __future__ import annotations

import json
import os
import re
import secrets
import sqlite3
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

from .engine import RunError
from .models import Direct

JOBS = ("architect", "builder", "tester")
AIS = {"gemini": "google", "claude": "anthropic", "chatgpt": "openai"}
USD = {"claude": (2, 10), "chatgpt": (2, 10)}                  # per million tokens in and out, the same as on the page
STATES = ("open", "waiting", "stopped", "failed", "done")


def send(by, model, body, key):
    """One call to one company: (status, seconds to wait, reply)."""
    url, head = {
        "gemini": ("https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent" % model, {"x-goog-api-key": key}),
        "claude": ("https://api.anthropic.com/v1/messages", {"x-api-key": key, "anthropic-version": "2023-06-01"}),
        "chatgpt": ("https://api.openai.com/v1/chat/completions", {"Authorization": "Bearer " + key})}[by]
    req = urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json", "User-Agent": "model-canvas", **head})
    try:
        with urllib.request.urlopen(req, timeout=900) as r:
            return r.status, "", json.load(r)
    except urllib.error.HTTPError as e:
        try:
            return e.code, e.headers.get("Retry-After") or "", json.load(e)
        except ValueError:
            return e.code, e.headers.get("Retry-After") or "", {}
    except (OSError, ValueError):
        return 0, "", {}                                       # no connection. The page tries again


def answered(send, m, key):
    """Asks one AI. Gives (what goes back to the page, the step to save), and no step when there is no answer."""
    status, wait, j = send(m["by"], m["model"], m["body"], key)
    out = {"status": status, "wait": wait, "body": j, "saved": False, "at": m["at"]}
    if status != 200:
        return out, None
    text, cut, inp, made = Direct._read(AIS[m["by"]], j)
    if not text.strip():
        return out, None
    a, b = USD.get(m["by"], (0, 0))
    return out, {"by": m["by"], "text": text, "cut": cut, "usd": ((inp or m["size"] / 3) * a + (made or 0) * b) / 1e6}


def added(steps, out, m, step):
    """The steps with one more. A different turn replaces what came after it."""
    done = steps[:m["at"]] + [dict(step, kind=m["kind"], job=m["job"], seat=m["seat"])]
    return done, dict(out or {}, saved=True, at=len(done))


class Saved:
    """Every run of one engine on this computer. This version keeps the latest one."""

    FILE, PLACE = None, ""                                     # the engine's own file, and the setting that can move it

    def __init__(self, path=None, send=send):
        self.path, self.send = Path(path or os.environ.get(self.PLACE) or self.FILE), send
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            os.close(os.open(self.path, os.O_CREAT | os.O_RDWR, 0o600))                          # only this user can read it
        self.db = sqlite3.connect(self.path, check_same_thread=False, timeout=30)
        self.db.execute("create table if not exists runs(id text primary key, task text, seat text, wait int, sample int, state text, steps int, usd real, made real)")
        self.db.commit()
        self.lock, self.locks = threading.RLock(), {}

    def alone(self, i):
        """One message at a time for each run."""
        with self.lock:
            return self.locks.setdefault(i, threading.Lock())

    # ---- the list
    def mark(self, i, **new):
        with self.lock, self.db:
            self.db.execute("update runs set %s where id=?" % ", ".join(k + "=?" for k in new), (*new.values(), i))

    def list(self):
        with self.lock:
            rows = self.db.execute("select id, task, seat, wait, sample, state, steps, usd, made from runs order by made desc, rowid desc limit 50").fetchall()
        return [dict(zip(("id", "task", "seat", "wait", "sample", "state", "steps", "usd", "made"), (r[0], r[1], json.loads(r[2]), bool(r[3]), bool(r[4]), *r[5:]))) for r in rows]

    def row(self, i):
        r = next((r for r in self.list() if r["id"] == i), None)
        if not r:
            raise RunError("that run isn't saved on this computer")
        return r

    def forget(self, i):
        self.erase(i)
        with self.lock, self.db:
            self.db.execute("delete from runs where id=?", (i,))

    def tidy(self, keep):
        for r in self.list():
            if r["id"] != keep:
                self.forget(r["id"])

    # ---- what the page asks for
    def start(self, b):
        i, seat = secrets.token_urlsafe(12), self.seat(b)
        with self.lock, self.db:
            self.db.execute("insert into runs values(?,?,?,?,?,?,?,?,?)", (i, self.text(b, "task", 8000), json.dumps(seat), b.get("wait") is True, b.get("sample") is True, "open", 0, 0, time.time()))
        self.begin(i)
        self.tidy(i)
        return dict(self.row(i), answers=[])

    def open(self, b):
        """A saved run with all its answers. The page goes through them again without asking any AI, and carries on where they end."""
        r = self.row(self.text(b, "id", 40))
        return dict(r, answers=self.steps(r["id"]))

    def ask(self, b, key=""):
        by = b.get("by")
        if by not in AIS or not re.fullmatch(r"[\w.-]{1,80}", str(b.get("model") or "")) or not isinstance(b.get("body"), dict):
            raise RunError("that message can't be read")
        i = self.text(b, "id", 40)
        self.mark(i, state="open")
        return self.go(i, {**self.step(b), "do": "ask", "by": by, "model": b["model"], "body": b["body"], "size": len(json.dumps(b["body"]))}, key=key)["out"]

    def keep(self, b):
        i = self.text(b, "id", 40)
        self.mark(i, state="open")
        return self.go(i, {**self.step(b), "do": "keep", "by": str(b.get("by"))[:20], "text": self.text(b, "text", 200000)})["out"]

    def gate(self, b):
        i = self.text(b, "id", 40)
        self.go(i, {**self.step(b), "do": "approve"})
        self.mark(i, state="waiting")
        return {}

    def answer(self, b):
        i = self.text(b, "id", 40)
        out = self.go(i, self.text(b, "text", 4000), at="approve")["out"]
        self.mark(i, state="open")
        return out

    def end(self, b):
        i, state = self.text(b, "id", 40), b.get("state")
        if state not in STATES:
            raise RunError("that state isn't known")
        if state == "done":
            self.go(i, {"do": "end"})
        elif self.row(i)["state"] == "waiting" and state == "stopped":
            state = "waiting"                                  # stopped while it waited for a person: it still waits
        self.mark(i, state=state)
        return {}

    def delete(self, b):
        self.forget(self.row(self.text(b, "id", 40))["id"])
        return {}

    # ---- reading what came in
    @staticmethod
    def text(b, name, most):
        v = b.get(name)
        if not isinstance(v, str) or len(v) > most:
            raise RunError("'%s' can't be read" % name)
        return v

    @staticmethod
    def seat(b):
        s = b.get("seat")
        if not isinstance(s, dict) or any(s.get(j) not in AIS for j in JOBS):
            raise RunError("each job needs one of: " + ", ".join(AIS))
        return {j: s[j] for j in JOBS}

    def step(self, b):
        at = b.get("at")
        if not isinstance(at, int) or isinstance(at, bool) or not 0 <= at <= 500:
            raise RunError("that message can't be read")
        return {"at": at, "kind": str(b.get("kind"))[:20], "job": str(b.get("job"))[:20], "seat": self.seat(b)}
