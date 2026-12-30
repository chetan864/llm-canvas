"""`model-canvas api`: the whole flow as an HTTP API you run yourself."""
from __future__ import annotations

import os
import sys
import threading

from . import __version__, runner
from .apihost import TOKEN_ENV, ApiError, Route, add_arguments, need, serve
from .engine import RunError, Runs
from .links import LinkError, Links, read
from .models import NAMES, Demo, ModelError, OpenRouter, teams

PORT = 8709                                                 # only the usual one. Change it with --port or CANVAS_PORT


def routes(runs, caller=lambda: ""):
    """caller: the name of the key that is calling, when the host can tell. It is recorded beside any name the caller sends."""
    browsers = threading.BoundedSemaphore(2)

    def text(body, name, most, needed=False):
        v = need(body, name, str, "some text") if needed else body.get(name, "")
        if not isinstance(v, str) or len(v) > most:
            raise ApiError(400, "'%s' must be text of at most %d characters" % (name, most))
        return v.strip()

    def named(name):
        key = caller()
        return "%s, sent by %s (name not checked)" % (name or "unnamed", key) if key else name

    def start(body, q):
        limit, models = body.get("limit_usd", .5), body.get("models")
        if isinstance(limit, bool) or not isinstance(limit, (int, float)) or not .05 <= limit <= 50:
            raise ApiError(400, "'limit_usd' must be a number from 0.05 to 50")
        if models is not None and not isinstance(models, (dict, list)):
            raise ApiError(400, "'models' must be a list of names: claude, chatgpt, gemini")
        plan = str(body.get("plan", body.get("team", "auto")))
        if not text(body, "task", 4000, True):
            raise ApiError(400, "'task' is needed: what to build")
        return runs.start(text(body, "task", 4000, True), plan, models, limit, body.get("skip_decision") is True, by=named(text(body, "started_by", 200))).view()

    def decide(body, q):
        choices = body.get("choices", [])
        if not isinstance(choices, list) or not all(isinstance(c, dict) for c in choices):
            raise ApiError(400, "'choices' must be a list")
        return runs.decide(need(body, "run", str, "the run's id"), choices, text(body, "note", 4000), named(text(body, "decided_by", 200))).view()

    def result(body, q):
        run = runs.get(q.get("run"))
        n = q.get("version", str(len(run.versions)))
        v = next((v for v in run.versions if str(v["version"]) == n), None)
        if v is None:
            raise ApiError(404, "that version isn't there yet. The run's state is %s" % run.state)
        runs.gate(run, v)
        return dict(v, run=run.id, decision=run.decision, spent_usd=round(run.spent, 4))

    def check(body, q):
        html = need(body, "html", str, "a complete HTML page")
        tests = runner.clean_tests(body.get("tests"))
        if len(html) > 500000:
            raise ApiError(413, "'html' may be at most 500,000 characters")
        if len(tests) != len(body.get("tests") or []):
            raise ApiError(400, "up to 6 tests, each with up to 15 steps like [\"click\", \"a-data-testid\"]. Actions: " + ", ".join(runner.OPS))
        if not browsers.acquire(timeout=60):
            raise ApiError(503, "busy, try again in a moment")
        try:
            return runs.check(html, tests)
        finally:
            browsers.release()

    def show_teams(body, q):
        cat = runs.llm.catalog()
        ready = {"demo": {m.split("/")[1]: m for m in cat}} if runs.llm.demo else runs.llm.teams() if hasattr(runs.llm, "teams") else {"paid" if k == "popular" else k: v for k, v in teams(cat).items() if k != "open"}
        return {"plans": ready, "names": NAMES, "models": sorted(({"id": m["id"], "name": m["name"], "usd_per_million_output_tokens": m["out"]} for m in cat.values()), key=lambda m: m["id"])}

    return [
        Route("POST", "/v1/runs", "Start a run. The models discuss, then wait for a person", start, {"task": "A counter that never goes below zero", "models": ["claude", "chatgpt", "gemini"], "plan": "auto", "limit_usd": 0.5}),
        Route("GET", "/v1/run", "How a run is doing: ideas, disagreements, cost and versions", lambda b, q: runs.get(q.get("run")).view(), query={"run": "the run's id"}),
        Route("POST", "/v1/decision", "A person settles the disagreements, and the build starts", decide,
              {"run": "RUN-ID", "choices": [{"topic": "At zero", "choice": "a"}], "note": "Make the number large", "decided_by": "asha@example.com"}),
        Route("GET", "/v1/result", "One finished version: the page, its checks and the second opinion", result, query={"run": "the run's id", "version": "a number (default: the latest)"}),
        Route("POST", "/v1/changes", "Ask for a change. It becomes the next tested version", lambda b, q: runs.change(need(b, "run", str, "the run's id"), text(b, "request", 4000, True), named(text(b, "asked_by", 200))).view(),
              {"run": "RUN-ID", "request": "Make the buttons bigger"}),
        Route("POST", "/v1/compare", "Was the team worth it? One model builds the same thing alone", lambda b, q: runs.compare(need(b, "run", str, "the run's id"), named(text(b, "asked_by", 200))).view(),
              {"run": "RUN-ID"}),
        Route("POST", "/v1/stop", "Stop a run", lambda b, q: runs.stop(need(b, "run", str, "the run's id")).view(), {"run": "RUN-ID"}),
        Route("POST", "/v1/check", "Test a page you already have. Calls no AI model", check,
              {"html": "<p data-testid=hi>Hello</p>", "tests": [{"name": "says hello", "steps": [["see", "hi", "Hello"]]}]}),
        Route("GET", "/v1/links", "Where messages go, and whether the last one arrived", lambda b, q: runs.links.show()),
        Route("GET", "/v1/models", "Which model fills each slot today, paid and free", show_teams),
    ]


def setup(sub):
    p = sub.add_parser("api", help="run an HTTP API on this computer, so your own systems can use Model canvas")
    port = os.environ.get("CANVAS_PORT", "")
    add_arguments(p, int(port) if port.isascii() and port.isdigit() else PORT)
    p.add_argument("--demo", action="store_true", help="sample replies: no key, no cost. The checks still really run")
    p.add_argument("--links", metavar="FILE", help="where to send messages: webhooks, Slack, Teams, Google Chat and email")
    p.add_argument("--slack", metavar="FILE", help="start runs and decide from Slack. Needs: pip install slack_sdk")
    p.set_defaults(fn=start_api)


def start_api(a):
    try:
        links = Links(read(a.links) if a.links else ())
    except LinkError as e:
        print("model-canvas: %s" % e, file=sys.stderr)
        return 4
    runs = Runs(Demo() if a.demo else OpenRouter(), links=links)
    if getattr(a, "join", None):
        a.join(runs)
    if a.slack:
        from . import slack_app
        try:
            slack_app.connect(runs, slack_app.read(a.slack))
        except slack_app.SlackError as e:
            print("model-canvas: %s" % e, file=sys.stderr)
            return 4
    if not a.keys and os.environ.get("CANVAS_TOKEN"):
        os.environ.setdefault(TOKEN_ENV, os.environ["CANVAS_TOKEN"])
    if not (a.new_key or a.remove_key):
        print("In the window or app that calls it, set CANVAS_URL to the address below and CANVAS_TOKEN to its token.")
    return serve("model-canvas", __version__, routes(runs), a, (RunError, ModelError, runner.RunnerError))
