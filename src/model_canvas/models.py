"""Which models to use, what they cost, and the calls themselves. Each call goes straight to Anthropic, OpenAI or Google, with the owner's own keys."""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request

ROLES = ("builder", "reviewer", "architect")
NAMES = {"claude": "builder", "chatgpt": "reviewer", "gemini": "architect"}          # the same three slots as the website
ENV = {"anthropic": "ANTHROPIC_API_KEY", "openai": "OPENAI_API_KEY", "google": "GEMINI_API_KEY"}
CALLED = {"anthropic": "Claude", "openai": "ChatGPT", "google": "Gemini"}
NO_KEY = "set at least one key: ANTHROPIC_API_KEY for Claude, OPENAI_API_KEY for ChatGPT or GEMINI_API_KEY for Gemini, or start with --demo"
# Dollars per million tokens in and out: the list prices of December 2026, and for Gemini those from January 1, 2027. Change a version with MODEL_CANVAS_CLAUDE, _CHATGPT or _GEMINI.
PRICES = {"anthropic": ("claude-sonnet-5-6", "Claude Sonnet 5.6", 2, 10), "openai": ("gpt-6.1-sol", "GPT-6.1 Sol", 2, 10), "google": ("gemini-3.8-flash", "Gemini 3.8 Flash", 1.5, 7.5)}


class ModelError(Exception):
    pass


def company(model):
    return str(model or "").split("/")[0]


def catalog():
    out = {}
    for c, (model, name, inp, o) in PRICES.items():
        other = os.environ.get("MODEL_CANVAS_" + CALLED[c].upper(), "")
        i = c + "/" + (other or model)                         # for a version we don't know, a price on the safe side
        out[i] = {"id": i, "name": other or name, "in": 10 if other else inp, "out": 50 if other else o, "free": False, "open": False, "created": 0, "general": True}
    return out


def teams(cat):
    """Claude builds, ChatGPT reviews and Gemini designs."""
    of = {company(i): i for i in cat}
    return {"popular": dict(zip(ROLES, (of.get("anthropic"), of.get("openai"), of.get("google"))))}


class Direct:
    """Real calls. ask() returns (text, cut off?, cost in dollars)."""
    demo = False

    def __init__(self, keys=None):
        self.keys = {c: v for c, v in ((c, (keys or {}).get(c) or ("" if keys else os.environ.get(e, ""))) for c, e in ENV.items()) if v}
        self.cat = catalog()

    def catalog(self):
        return self.cat

    def teams(self):
        """The three, without those that have no key."""
        return {"popular": {r: m for r, m in teams(self.cat)["popular"].items() if company(m) in self.keys or not self.keys}}

    def need_key(self):
        if not self.keys:
            raise ModelError(NO_KEY)

    def _open(self, url, body, head):
        req = urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json", "User-Agent": "model-canvas", **head})
        try:
            with urllib.request.urlopen(req, timeout=600) as r:
                return r.status, json.load(r), r.headers
        except urllib.error.HTTPError as e:
            try:
                return e.code, json.load(e), e.headers
            except ValueError:
                return e.code, {}, e.headers
        except (OSError, ValueError) as e:
            raise ModelError("the model can't be reached (%s)" % type(e).__name__) from None

    def _send(self, c, name, prompt, most):
        key, talk = self.keys[c], [{"role": "user", "content": prompt}]
        if c == "anthropic":
            return self._open("https://api.anthropic.com/v1/messages", {"model": name, "max_tokens": most, "messages": talk}, {"x-api-key": key, "anthropic-version": "2023-06-01"})
        if c == "openai":
            return self._open("https://api.openai.com/v1/chat/completions", {"model": name, "max_completion_tokens": most, "messages": talk}, {"Authorization": "Bearer " + key})
        return self._open("https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent" % name,
                          {"contents": [{"role": "user", "parts": [{"text": prompt}]}], "generationConfig": {"maxOutputTokens": most}}, {"x-goog-api-key": key})

    @staticmethod
    def _read(c, j):
        """The text, whether it was cut off, and the tokens in and out."""
        if c == "anthropic":
            u = j.get("usage") or {}
            return "\n".join(p.get("text") or "" for p in j.get("content") or [] if p.get("type") == "text"), j.get("stop_reason") == "max_tokens", u.get("input_tokens"), u.get("output_tokens")
        if c == "openai":
            u, f = j.get("usage") or {}, (j.get("choices") or [{}])[0]
            return (f.get("message") or {}).get("content") or "", f.get("finish_reason") == "length", u.get("prompt_tokens"), u.get("completion_tokens")
        u, f = j.get("usageMetadata") or {}, (j.get("candidates") or [{}])[0]
        text = "".join(p.get("text") or "" for p in (f.get("content") or {}).get("parts") or [] if not p.get("thought"))
        return text, f.get("finishReason") == "MAX_TOKENS", u.get("promptTokenCount"), (u.get("candidatesTokenCount") or 0) + (u.get("thoughtsTokenCount") or 0)

    def ask(self, kind, model, prompt, most, stop=lambda: False):
        self.need_key()
        c = company(model)
        if c not in self.keys:
            raise ModelError("%s has no key. Set %s" % (CALLED.get(c, model), ENV.get(c, "its key")))
        for n in range(4):
            if stop():
                raise ModelError("stopped")
            code, j, head = self._send(c, model.split("/", 1)[1], prompt, most)
            if code == 200:
                text, cut, inp, out = self._read(c, j)
                m = self.cat.get(model) or {"in": 15, "out": 50}
                return text, cut, ((inp or len(prompt) / 4) * m["in"] + (out or len(text) / 3) * m["out"]) / 1e6
            said = json.dumps(j.get("error") or {}).lower()
            empty = any(w in said for w in ("credit balance", "insufficient_quota", "billing", "perday"))
            if (code == 429 or code >= 500) and not empty and n < 3:
                try:
                    wait = float(head.get("Retry-After") or 5 * (n + 1))
                except ValueError:
                    wait = 5
                for _ in range(int(min(wait, 60) * 4)):
                    if stop():
                        raise ModelError("stopped")
                    time.sleep(.25)
                continue
            if empty:
                raise ModelError("%s has no credit left, or its limit is used up. Add credit in your account there" % CALLED[c])
            if code == 401 or "api key not valid" in said:
                raise ModelError("%s doesn't accept its key. Check %s" % (CALLED[c], ENV[c]))
            err = j.get("error")
            raise ModelError(str((err.get("message") if isinstance(err, dict) else "") or "HTTP %s" % code)[:300])


class Demo:
    """Sample replies, so the whole flow can be tried with no key and no cost. The checks still really run."""
    demo = True
    cat = {"demo/" + r: {"id": "demo/" + r, "name": "Demo " + r, "in": 0, "out": 0, "free": True, "open": True, "created": 0, "general": True} for r in ROLES}

    def catalog(self):
        return self.cat

    def ask(self, kind, model, prompt, most, stop=lambda: False):
        def page(dec):
            return ("<!doctype html><html><body><p data-testid=count>0</p><button data-testid=dec>Less</button> <button data-testid=inc>More</button><script>"
                    "let n=0;const q=i=>document.querySelector('[data-testid='+i+']'),s=()=>q('count').textContent=n;q('inc').onclick=()=>{n++;s()};"
                    "q('dec').onclick=()=>{%s;s()}</script></body></html>" % dec)
        return {"idea": "[DEMO] One number, two buttons, stop at zero.", "critique": "[DEMO] The stop at zero is easy to forget.",
                "disagree": '[{"topic":"At zero","a":"Ignore the press","b":"Disable the button","tradeoff":"simpler vs clearer"}]',
                "plan": '{"requirements":["Counts up and down","Never goes below zero"],"tests":[{"name":"counts up","steps":[["click","inc"],["click","inc"],'
                        '["is","count","2"]]},{"name":"stops at zero","steps":[["click","dec"],["is","count","0"]]}]}',
                "build": page("n--"), "fix": page("n=Math.max(0,n-1)"),
                "compare": '{"winner":"tie","reason":"DEMO: both pages behave the same"}',
                "judge": '[{"n":1,"pass":true,"why":"DEMO: both buttons change the number"},{"n":2,"pass":true,"why":"DEMO: uses Math.max"}]'}[kind], False, 0.0
