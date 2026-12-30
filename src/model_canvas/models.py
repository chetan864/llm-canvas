"""Which models to use, what they cost, and the calls themselves. Everything goes through OpenRouter with the owner's own key."""
from __future__ import annotations

import json
import os
import re
import threading
import time
import urllib.error
import urllib.request

API = "https://openrouter.ai/api/v1/"
ROLES = ("builder", "reviewer", "architect")
NAMES = {"claude": "builder", "chatgpt": "reviewer", "gemini": "architect"}          # the same three slots as the website
SKIP = re.compile(r"codex|cyber|image|audio|search|banana|preview|guard|safety|embed|toolcall|decider|omni|lfm|nano|ocr|vision|-vl|\dv\b|\dv-|math|translate"
                  r"|moderat|distill|deep-research|legal|pixtral|mythos|chat-latest|^openai.*-pro$")


class ModelError(Exception):
    pass


def company(model):
    return str(model or "").lstrip("~").split("/")[0].replace("meta-llama", "meta")


def catalog(listing):
    """OpenRouter's list, as {id: {...}} with prices per million tokens."""
    out = {}
    for m in listing:
        i = m.get("id")
        arch, price = m.get("architecture") or {}, m.get("pricing") or {}
        if not isinstance(i, str) or re.search(r"^~|^openrouter/|:(?!free$)", i) or (m.get("context_length") or 0) < 32000 \
                or (arch.get("output_modalities") or ["text"]) != ["text"]:
            continue
        free = i.endswith(":free")
        try:
            o, inp = float(price.get("completion") or 0) * 1e6, float(price.get("prompt") or 0) * 1e6
        except (TypeError, ValueError):
            continue
        if o <= 0 and not free:
            continue
        name = re.sub(r"\s*\(free\)", "", re.sub(r"^[^:]+:\s*", "", str(m.get("name") or i)), flags=re.I)
        out[i] = {"id": i, "name": name + (" (free)" if free else ""), "out": 0 if free else o, "in": 0 if free else inp or o / 3, "free": free,
                  "open": m.get("is_open_weight") is True, "created": m.get("created") or 0, "general": not SKIP.search(i)}
    return out


def teams(cat):
    """The three ready-made teams, chosen by the same rules as the website."""
    every = sorted(cat.values(), key=lambda m: -m["created"])

    def family(m):
        return re.sub(r"-$", "", re.sub(r"-+", "-", re.sub(r"[\d.]+", "", m["id"])))

    def of(c):
        seen, out = set(), []
        for m in every:
            if not m["free"] and m["general"] and company(m["id"]) == c and family(m) not in seen:
                seen.add(family(m))
                out.append(m)
        return out

    def mid(c, word=""):
        return next((m["id"] for m in of(c) if word in m["id"] and 5 <= m["out"] <= 20), None)

    def top(c):
        few = [m for m in of(c) if m["open"] and m["out"] <= 5][:6]
        return max(few, key=lambda m: m["out"])["id"] if few else None

    free, used = [m["id"] for m in every if m["free"] and m["general"]], []

    def take(*words):
        got = next((i for w in (*words, "") for i in free if re.search(w, i) and i not in used), None)
        used.append(got)
        return got

    return {"popular": dict(zip(ROLES, (mid("anthropic", "sonnet") or mid("anthropic"), mid("openai", "gpt"), mid("google", "gemini")))),
            "open": dict(zip(ROLES, (top("deepseek"), top("z-ai"), top("qwen")))),
            "free": dict(zip(ROLES, (take("glm", "intellect", "particle"), take("^openai", "nemotron.*ultra", "^nvidia"), take("^google.*31b", "^google", "flint"))))}


class OpenRouter:
    """Real calls. ask() returns (text, cut off?, cost in dollars)."""
    demo = False

    def __init__(self, key=None):
        self.key, self.cat, self.at, self.lock = key or os.environ.get("OPENROUTER_API_KEY", ""), {}, 0, threading.Lock()

    def _open(self, path, body=None, key=False):
        head = {"Content-Type": "application/json", "User-Agent": "model-canvas"}
        if body is not None or key:
            head["Authorization"] = "Bearer " + self.key
        req = urllib.request.Request(API + path, json.dumps(body).encode() if body is not None else None, head)
        try:
            with urllib.request.urlopen(req, timeout=300) as r:
                return r.status, json.load(r), r.headers
        except urllib.error.HTTPError as e:
            try:
                return e.code, json.load(e), e.headers
            except ValueError:
                return e.code, {}, e.headers
        except (OSError, ValueError) as e:
            raise ModelError("OpenRouter can't be reached (%s)" % type(e).__name__) from None

    def catalog(self):
        with self.lock:
            if not self.cat or time.time() - self.at > 3600:
                code, data, _ = self._open("models")
                if code != 200:
                    raise ModelError("OpenRouter's model list can't be read (HTTP %s)" % code)
                self.cat, self.at = catalog(data.get("data") or []), time.time()
            return self.cat

    def has_credit(self):
        """Whether this key can use paid models now. The same rule as the website."""
        if not self.key:
            raise ModelError("set OPENROUTER_API_KEY to your OpenRouter key, or start with --demo")
        code, j, _ = self._open("key", key=True)
        if code == 401:
            raise ModelError("OpenRouter doesn't accept this key")
        if code != 200:
            raise ModelError("your OpenRouter plan can't be checked (HTTP %s)" % code)
        k = j.get("data") or {}
        left = k.get("limit_remaining")
        return not k.get("is_free_tier") and not (isinstance(left, (int, float)) and left <= 0)

    def ask(self, kind, model, prompt, most, stop=lambda: False):
        if not self.key:
            raise ModelError("set OPENROUTER_API_KEY to your OpenRouter key, or start with --demo")
        for n in range(4):
            if stop():
                raise ModelError("stopped")
            code, j, head = self._open("chat/completions", {"model": model, "max_tokens": most, "messages": [{"role": "user", "content": prompt}]})
            err = j.get("error") or ((j.get("choices") or [{}])[0] or {}).get("error")
            if code == 200 and err:
                code = err.get("code") if isinstance(err.get("code"), int) else 500
            if code == 200:
                c, use, m = (j.get("choices") or [{}])[0], j.get("usage") or {}, self.cat.get(model) or {"in": 15, "out": 40}
                text = (c.get("message") or {}).get("content") or ""
                cost = use.get("cost")
                if not isinstance(cost, (int, float)):
                    cost = ((use.get("prompt_tokens") or len(prompt) / 4) * m["in"] + (use.get("completion_tokens") or len(text) / 3) * m["out"]) / 1e6
                cut = c.get("finish_reason") == "length"
                return text, cut, float(cost)
            busy = code == 429 or code >= 500 or ((err or {}).get("metadata") or {}).get("limit_source") == "openrouter_in_flight_budget"
            if busy and n < 3:
                try:
                    wait = float(head.get("Retry-After") or 5 * (n + 1))
                except ValueError:
                    wait = 5
                for _ in range(int(min(wait, 30) * 4)):
                    if stop():
                        raise ModelError("stopped")
                    time.sleep(.25)
                continue
            raise ModelError({401: "OpenRouter doesn't accept this key", 402: "your OpenRouter credit is used up. Add credit, or send \"plan\": \"free\""}.get(
                code, str((err or {}).get("message") or "HTTP %s" % code)[:300]))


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
