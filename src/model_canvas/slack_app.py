"""Start a run, pick a side and ask for changes without leaving Slack.

It uses Slack's Socket Mode: this program calls out to Slack, so it needs no public address and opens no door into your network.
Only the channels and people in the owner's file can use it, and people from other companies are refused."""
from __future__ import annotations

import json
import os
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from .engine import RunError
from .links import plain
from .models import ModelError

KEYS = {"channels", "people", "deciders", "team", "limit_usd", "daily_limit_usd", "command"}


class SlackError(ValueError):
    pass


def read(path):
    try:
        with open(path, encoding="utf-8-sig") as f:
            c = json.load(f)
    except OSError as e:
        raise SlackError("can't read %s (%s)" % (path, e.strerror)) from None
    except ValueError:
        raise SlackError("%s isn't valid JSON" % path) from None
    if not isinstance(c, dict) or set(c) - KEYS:
        raise SlackError("%s: settings may be %s" % (path, ", ".join(sorted(KEYS))))
    for k, letters in (("channels", "CG"), ("people", "UW"), ("deciders", "UW")):
        ids = c.get(k, [])
        if not isinstance(ids, list) or not all(isinstance(i, str) and re.fullmatch("[%s][A-Z0-9]{6,20}" % letters, i) for i in ids):
            raise SlackError('%s: "%s" must be a list of Slack ids, such as "%s0123ABCD"' % (path, k, letters[0]))
    if not c.get("channels"):
        raise SlackError('%s: list at least one channel id in "channels"' % path)
    c.setdefault("team", "popular")
    c.setdefault("command", "/canvas")
    for k, usual in (("limit_usd", .25), ("daily_limit_usd", 5)):
        v = c.setdefault(k, usual)
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not .05 <= v <= 10000:
            raise SlackError("%s: %s must be a number, 0.05 or more" % (path, k))
    return c


def text(t):
    return {"type": "section", "text": {"type": "plain_text", "text": t[:2900], "emoji": False}}


def button(label, action, value, main=False):
    b = {"type": "button", "text": {"type": "plain_text", "text": label}, "action_id": action, "value": value}
    return dict(b, style="primary") if main else b


class App:
    def __init__(self, runs, web, config, home=None, answer=lambda url, words: None):
        """web: a slack_sdk WebClient. home: the workspace's own id, so guests from other companies can be told apart."""
        self.runs, self.web, self.c, self.home = runs, web, config, home
        self.answer, self.starting = answer, threading.Lock()
        self.lock, self.day, self.today, self.pool = threading.Lock(), "", [], ThreadPoolExecutor(4)
        runs.watchers.append(self.watch)

    # ---- who may do what
    def allowed(self, user, team, channel=None, decide=False):
        if self.home and team != self.home:
            return "Only people from this workspace can use this."
        if channel is not None and channel not in self.c["channels"]:
            return "This isn't switched on in this channel."
        if self.c.get("people") and user not in self.c["people"] and user not in self.c.get("deciders", []):
            return "You're not on the list of people who can use this. Ask the person who set it up."
        if decide and self.c.get("deciders") and user not in self.c["deciders"]:
            return "Someone on the deciders list needs to do this."
        return ""

    def money(self, run=None):
        """Adds a run to today's list if the day's limit allows it. An open run counts as its full limit."""
        with self.lock:
            day = time.strftime("%Y-%m-%d", time.gmtime())
            if day != self.day:
                self.day, self.today = day, []
            used = sum(r.limit if r.state in ("working", "waiting_for_decision") else r.spent for r in self.today)
            if run is None:
                return used + self.c["limit_usd"] <= self.c["daily_limit_usd"]
            if run not in self.today:
                self.today.append(run)

    # ---- from Slack. Each returns what to send back at once
    def command(self, p):
        user, channel = p.get("user_id", ""), p.get("channel_id", "")
        no = self.allowed(user, p.get("team_id"), channel)
        task = (p.get("text") or "").strip()
        if no:
            return {"response_type": "ephemeral", "text": no}
        if not task or task.lower() == "help":
            return {"response_type": "ephemeral", "text": "Say what you need, such as:  %s a bill splitter that rounds fairly\nLeave out private or company data." % self.c["command"]}
        if len(task) > 3000:
            return {"response_type": "ephemeral", "text": "That's too long. Use at most 3,000 characters."}
        if not self.money():
            return {"response_type": "ephemeral", "text": "Today's spending limit for Slack is used up. It starts again at midnight UTC."}
        self.pool.submit(self.safely, self.begin, user, p.get("user_name", ""), channel, task, p.get("response_url", ""))
        return {"response_type": "ephemeral", "text": "On it. Watch the channel."}

    def begin(self, user, name, channel, task, back=""):
        try:
            top = self.web.chat_postMessage(channel=channel, text="A new tool was asked for", blocks=[text("%s asked for: %s\nThe models are discussing it. This takes a few minutes." % (plain(name, 80), plain(task, 1500)))])
        except Exception:
            self.answer(back, "I can't post in this channel. Invite the app with /invite, then try again.")
            raise
        at = {"channel": channel, "ts": top["ts"]}
        try:
            with self.starting:
                if not self.money():
                    return self.reply(at, "It couldn't start: today's spending limit for Slack is used up.")
                self.money(self.runs.start(task, self.c["team"], None, self.c["limit_usd"], by=self.person(user, name), where={"slack": at}))
        except (RunError, ModelError) as e:
            self.reply(at, "It couldn't start: %s." % e)

    def action(self, p):
        """A button in a message."""
        a, user = (p.get("actions") or [{}])[0], p.get("user") or {}
        channel, i = (p.get("channel") or {}).get("id", ""), a.get("value", "")
        if a.get("action_id") not in ("canvas_build", "canvas_change"):
            return None                                        # a radio button being picked needs no answer
        no = self.allowed(user.get("id"), user.get("team_id"), channel, a["action_id"] == "canvas_build") or self.not_here(i, channel)
        if no:
            self.pool.submit(self.safely, self.say, channel, user.get("id"), no)
        elif a["action_id"] == "canvas_build":
            self.pool.submit(self.safely, self.decide, i, p, user, channel)
        else:                                                  # Slack closes the window for opening a form after 3 seconds
            self.safely(self.web.views_open, trigger_id=p.get("trigger_id"), view={
                "type": "modal", "callback_id": "canvas_change", "private_metadata": json.dumps({"run": i, "channel": channel}), "title": {"type": "plain_text", "text": "Ask for a change"},
                "submit": {"type": "plain_text", "text": "Make it"}, "blocks": [{"type": "input", "block_id": "change", "label": {"type": "plain_text", "text": "What should change?"},
                                                                              "element": {"type": "plain_text_input", "action_id": "text", "multiline": True, "max_length": 2000}}]})
        return None

    def not_here(self, i, channel):
        try:
            here = self.runs.get(i).where.get("slack", {}).get("channel") == channel
        except RunError:
            here = False
        return "" if here else "That run is no longer available."

    def decide(self, i, p, user, channel):
        run = self.runs.get(i)
        picked = ((p.get("state") or {}).get("values") or {})
        choices = []
        for n, d in enumerate(run.splits):
            got = (((picked.get("side%d" % n) or {}).get("pick") or {}).get("selected_option") or {}).get("value")
            if got in ("a", "b"):
                choices.append({"topic": d["topic"], "choice": got})
        who = self.person(user["id"], user.get("username") or user.get("name", ""))
        try:
            self.runs.decide(i, choices, "", who)
        except RunError:
            return self.say(channel, user["id"], "Someone has already decided this one.")
        said = "\n".join("%s: %s" % (plain(c["topic"], 100), plain(c["option"], 200)) for c in run.decision["choices"]) or "The builder will settle the disagreements."
        self.web.chat_update(channel=channel, ts=(p.get("message") or {}).get("ts"), text="Decided", blocks=[text("Decided by %s\n%s\nBuilding and testing it now." % (plain(user.get("username") or user.get("name", ""), 80), said))])

    def form(self, p):
        """The change form being sent."""
        view, user = p.get("view") or {}, p.get("user") or {}
        if view.get("callback_id") != "canvas_change":
            return None
        try:
            meta = json.loads(view.get("private_metadata") or "{}")
            want = view["state"]["values"]["change"]["text"]["value"].strip()
        except (ValueError, KeyError, AttributeError, TypeError):
            return None
        no = self.allowed(user.get("id"), user.get("team_id"), meta.get("channel", "")) or self.not_here(meta.get("run"), meta.get("channel")) or ("" if want else "Say what should change.")
        if not no:
            try:
                self.runs.change(meta["run"], want, self.person(user["id"], user.get("username") or user.get("name", "")))
            except (RunError, ModelError) as e:
                no = str(e)
        if no:
            return {"response_action": "errors", "errors": {"change": no[:140]}}
        self.pool.submit(self.safely, self.reply, self.runs.get(meta["run"]).where["slack"], "%s asked for a change: %s" % (plain(user.get("username") or user.get("name", ""), 80), plain(want, 600)))
        return None

    # ---- to Slack
    def watch(self, event, run, by):
        if "slack" in run.where and event in ("decision.needed", "tool.ready", "run.failed"):
            self.pool.submit(self.safely, getattr(self, {"decision.needed": "needed", "tool.ready": "ready", "run.failed": "failed"}[event]), run)

    def needed(self, run):
        blocks = [text("The models disagree. Pick a side, then build." if run.splits else "The models agree on how to build it.")]
        for n, d in enumerate(run.splits):
            blocks.append(text("%s\na: %s\nb: %s" % (plain(d["topic"], 200), plain(d["a"], 300), plain(d["b"], 300))))
            blocks.append({"type": "actions", "block_id": "side%d" % n, "elements": [{"type": "radio_buttons", "action_id": "pick", "options": [
                {"text": {"type": "plain_text", "text": k + ": " + (plain(d[k], 68) or "this side")}, "value": k} for k in ("a", "b")]}]})
        blocks.append({"type": "actions", "block_id": "go", "elements": [button("Build with these choices" if run.splits else "Build it", "canvas_build", run.id, True)]})
        blocks.append({"type": "context", "elements": [{"type": "plain_text", "text": "The options were written by AI models. $%.2f spent of $%.2f." % (run.spent, run.limit)}]})
        self.reply(run.where["slack"], "A decision is needed", blocks)

    def ready(self, run):
        v, at = run.versions[-1], run.where["slack"]
        try:
            self.runs.gate(run, v)
            held = ""
        except RunError as e:
            held = str(e)
        self.reply(at, v["answer"], [text("Version %d. %s\n%s\n$%.2f spent." % (v["version"], plain(v["answer"], 400), "It is held back: %s." % held if held else "Read the code before you open it. AI wrote it.", run.spent)),
                                     {"type": "actions", "elements": [button("Ask for a change", "canvas_change", run.id)]}])
        if not held:
            self.web.files_upload_v2(channel=at["channel"], thread_ts=at["ts"], content=v["html"], filename="tool-v%d.html" % v["version"], title="Tool, version %d" % v["version"])

    def failed(self, run):
        self.reply(run.where["slack"], "This one stopped: %s. $%.2f spent." % (plain(run.error, 300), run.spent))

    def reply(self, at, words, blocks=None):
        self.web.chat_postMessage(channel=at["channel"], thread_ts=at["ts"], text=plain(words, 300), blocks=blocks or [text(words)])

    def say(self, channel, user, words):
        self.web.chat_postEphemeral(channel=channel, user=user, text=words)

    def person(self, user, name):
        return "%s (Slack %s)" % (plain(name, 80) or "someone", user)

    def safely(self, f, *a, **k):
        try:
            return f(*a, **k)
        except Exception as e:  # noqa: BLE001
            why = getattr(e, "response", None)
            print("model-canvas slack: %s failed (%s)" % (getattr(f, "__name__", "call"), (why.get("error") if hasattr(why, "get") else None) or type(e).__name__), file=sys.stderr, flush=True)

    def handle(self, kind, payload):
        """What to answer to one message from Slack."""
        if kind == "slash_commands" and payload.get("command") == self.c["command"]:
            return self.command(payload)
        if kind == "interactive":
            return {"block_actions": self.action, "view_submission": self.form}.get(payload.get("type"), lambda p: None)(payload)
        return None


def connect(runs, config):
    bot, app = os.environ.get("SLACK_BOT_TOKEN", ""), os.environ.get("SLACK_APP_TOKEN", "")
    if not bot.startswith("xoxb-") or not app.startswith("xapp-"):
        raise SlackError("set SLACK_BOT_TOKEN (starts with xoxb-) and SLACK_APP_TOKEN (starts with xapp-)")
    try:
        from slack_sdk import WebClient
        from slack_sdk.errors import SlackApiError
        from slack_sdk.http_retry.builtin_handlers import RateLimitErrorRetryHandler
        from slack_sdk.socket_mode import SocketModeClient
        from slack_sdk.socket_mode.response import SocketModeResponse
        from slack_sdk.webhook import WebhookClient
    except ImportError:
        raise SlackError("Slack needs one more package. Run:  pip install slack_sdk") from None
    web = WebClient(token=bot, retry_handlers=[RateLimitErrorRetryHandler(max_retry_count=2)])
    try:
        home = web.auth_test()["team_id"]
        client = SocketModeClient(app_token=app, web_client=web)

        def answer(url, words):
            if url.startswith("https://hooks.slack.com/"):
                WebhookClient(url).send(text=words, response_type="ephemeral")
        a = App(runs, web, config, home, answer)

        def hear(c, req):
            answer = a.safely(a.handle, req.type, req.payload)
            c.send_socket_mode_response(SocketModeResponse(envelope_id=req.envelope_id, payload=answer))
        client.socket_mode_request_listeners.append(hear)
        client.connect()
    except SlackApiError as e:
        raise SlackError("Slack refused: %s" % e.response.get("error")) from None
    except OSError as e:
        raise SlackError("Slack can't be reached (%s)" % type(e).__name__) from None
    print("Slack is connected. Try:  %s a bill splitter" % config["command"], flush=True)
    return a
