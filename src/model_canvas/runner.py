"""Runs a page an AI wrote, inside a locked box, and checks it. No AI model is called here.

The page runs in a sandboxed frame inside a browser that has no route to any network. harness.js is the same code the website uses."""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

OPS = ("click", "type", "press", "see", "is", "gone")
HARNESS = Path(__file__).with_name("harness.js").read_text(encoding="utf-8")
HOST = ("<!doctype html><meta charset=utf-8><meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; script-src 'unsafe-inline'; "
        "style-src 'unsafe-inline'; img-src data: blob:; font-src data:; media-src data: blob:; frame-src 'none'; form-action 'none'\">"
        "<body><script>const hex=()=>[...crypto.getRandomValues(new Uint8Array(8))].map(b=>b.toString(16).padStart(2,'0')).join(''),"
        "el=(t,p={})=>Object.assign(document.createElement(t),p);\n" + HARNESS + "</script>")
MISSING = ("no browser to test the build in. Run:  python -m playwright install chromium   "
           "(on Linux, add --with-deps). Or set MODEL_CANVAS_BROWSER to the path of Chrome")


class RunnerError(Exception):
    pass


def clean_tests(tests):
    """Keeps only tests made of the six known steps, so a test can never carry code."""
    out = []
    for t in tests if isinstance(tests, list) else []:
        steps = t.get("steps") if isinstance(t, dict) else None
        steps = [[str(x) for x in (s if isinstance(s, list) else [s])] for s in steps] if isinstance(steps, list) else []
        if 0 < len(steps) <= 15 and all(s and s[0] in OPS and len(s) > 1 and re.fullmatch(r"[\w-]{1,40}", s[1], re.A) for s in steps):
            out.append({"name": str(t.get("name") or "test")[:90], "steps": steps})
    return out[:6]


def _launch(p):
    try:
        return p.chromium.launch(executable_path=os.environ.get("MODEL_CANVAS_BROWSER") or None,
                                 chromium_sandbox=os.environ.get("MODEL_CANVAS_NO_BROWSER_SANDBOX") != "1",
                                 proxy={"server": "http://127.0.0.1:9", "bypass": "<-loopback>"})      # nothing listens there: no network at all
    except Exception as e:  # noqa: BLE001
        text = str(e)
        if "Executable doesn't exist" in text or "executable" in text.lower() and "exist" in text.lower():
            raise RunnerError(MISSING) from None
        if "sandbox" in text.lower():
            raise RunnerError("the browser can't lock itself down as this user. Run as a normal user, not root. Inside a container that holds "
                              "nothing else, you can set MODEL_CANVAS_NO_BROWSER_SANDBOX=1") from None
        raise RunnerError("the test browser didn't start: " + text.splitlines()[0][:200]) from None


def run_tests(html, tests, stop=lambda: False):
    """{'all', 'passed', 'total', 'results': [{'name', 'ok', 'why'}]}. Every test gets a fresh copy of the page."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        raise RunnerError("the playwright package is missing. Run:  pip install playwright") from None
    results = []
    with sync_playwright() as p:
        browser = _launch(p)
        try:
            for t in [{"name": "Loads without errors", "steps": []}] + tests:
                if stop():
                    raise RunnerError("stopped")
                ctx = browser.new_context(service_workers="block", accept_downloads=False)
                ctx.route("**/*", lambda r: r.fulfill(content_type="text/html", body=HOST) if r.request.url == "http://canvas.invalid/"
                          and r.request.is_navigation_request() and r.request.frame.parent_frame is None else r.abort())
                page = ctx.new_page()
                page.goto("http://canvas.invalid/")
                got = page.evaluate("([h,s])=>Promise.race([runOne(h,s),new Promise(r=>setTimeout(()=>r(null),27000))])", [html, t["steps"]])
                got = got or {"errs": [], "fail": "did not finish"}
                why = "; ".join(x for x in [got["fail"], *got["errs"]] if x)[:900]
                results.append({"name": t["name"], "ok": not why, "why": why})
                ctx.close()
        finally:
            browser.close()
    return summary(results)


def summary(results):
    good = sum(r["ok"] for r in results)
    return {"all": good == len(results), "passed": good, "total": len(results), "results": results}


def report(run):
    return "\n".join("%s %s%s" % ("PASS" if r["ok"] else "FAIL", r["name"], ": " + r["why"] if r["why"] else "") for r in run["results"])


def contract(tests):
    if not tests:
        return ""
    return ('The page must pass these tests. Put data-testid="<id>" on the matching elements.\nEach step is [action, data-testid, value]. click, type '
            "(sets the value), press (a key), see (text contains), is (text equals exactly), gone (hidden, missing or no longer contains).\n%s\n" % json.dumps(tests))
