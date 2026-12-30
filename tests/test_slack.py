import json
import time
from pathlib import Path

import pytest

from model_canvas import slack_app as S
from model_canvas.engine import RunError, Runs
from tests_shared import Fake, fake_check, until

ROOT = Path(__file__).parents[1]
CH, ANN, BOB, EVE = "C0123ABCD", "U0000ANN1", "U0000BOB1", "U0000EVE1"


class Web:
    """Stands in for Slack, and records every call."""

    def __init__(self):
        self.calls, self.broken = [], ()

    def __getattr__(self, name):
        def call(**k):
            self.calls.append((name, k))
            if name in self.broken:
                raise OSError("not_in_channel")
            return {"ts": "1.%d" % len(self.calls)}
        return call

    def of(self, name):
        return [k for n, k in self.calls if n == name]


@pytest.fixture
def slack(monkeypatch, tmp_path):
    monkeypatch.setattr("model_canvas.engine.teams", lambda cat: {"popular": {"builder": "anthropic/m", "reviewer": "openai/m", "architect": "google/m"}})

    def make(fake=None, **settings):
        f = tmp_path / "slack.json"
        f.write_text(json.dumps({"channels": [CH], **settings}))
        a = S.App(Runs(fake or Fake(), fake_check), Web(), S.read(f), "T1", lambda url, words: a.told.append(words))
        a.told = []
        return a
    return make


def ask(a, text="a bill splitter", user=ANN, team="T1", channel=CH, command="/canvas"):
    return a.handle("slash_commands", {"command": command, "text": text, "user_id": user, "user_name": "ann", "team_id": team, "channel_id": channel, "response_url": "u"})


def press(a, action, run, user=BOB, team="T1", channel=CH, pick="b"):
    return a.handle("interactive", {"type": "block_actions", "user": {"id": user, "username": "bob", "team_id": team}, "channel": {"id": channel}, "trigger_id": "t", "message": {"ts": "9"},
                                    "actions": [{"action_id": action, "value": run}], "state": {"values": {"side0": {"pick": {"selected_option": {"value": pick}}}}}})


def test_ask_decide_build_and_change_in_one_thread(slack):
    a = slack()
    assert "On it" in ask(a)["text"]
    until(lambda: any("Decision" in str(k) or "disagree" in str(k) for k in a.web.of("chat_postMessage")))
    run = next(iter(a.runs.runs.values()))
    msg = a.web.of("chat_postMessage")[1]
    assert msg["thread_ts"] == "1.1" and [b["type"] for b in msg["blocks"]] == ["section", "section", "actions", "actions", "context"]
    press(a, "pick", run.id)                                   # only picking a side starts nothing
    assert run.state == "waiting_for_decision"
    press(a, "canvas_build", run.id)
    until(lambda: a.web.of("files_upload_v2"))
    assert run.decision == {"choices": [{"topic": "T", "choice": "b", "option": "B1"}], "note": "", "decided_by": "bob (Slack U0000BOB1)"}
    assert run.started_by == "ann (Slack U0000ANN1)" and a.web.of("files_upload_v2")[0]["thread_ts"] == "1.1"
    assert "Decided by bob" in str(a.web.of("chat_update")[0])
    press(a, "canvas_build", run.id)
    until(lambda: a.web.of("chat_postEphemeral"))
    assert "already" in a.web.of("chat_postEphemeral")[0]["text"]
    press(a, "canvas_change", run.id)
    view = a.web.of("views_open")[0]["view"]
    sent = {"type": "view_submission", "user": {"id": BOB, "username": "bob", "team_id": "T1"},
            "view": {"callback_id": "canvas_change", "private_metadata": view["private_metadata"], "state": {"values": {"change": {"text": {"value": "bigger"}}}}}}
    assert a.handle("interactive", sent) is None
    until(lambda: len(a.web.of("files_upload_v2")) == 2)
    assert run.versions[1]["change"] == "bigger"


@pytest.mark.parametrize("who,want", [({"team": "T2"}, "workspace"), ({"channel": "C0999ZZZZ"}, "channel"), ({"user": EVE}, "list")])
def test_only_listed_people_and_places(slack, who, want):
    a = slack(people=[ANN])
    assert want in ask(a, **who)["text"] and not a.web.calls and not a.runs.runs


def test_a_decision_needs_a_decider_in_the_same_channel(slack):
    a = slack(deciders=[BOB], channels=[CH, "C0999ZZZZ"])
    ask(a)
    until(lambda: a.runs.runs and next(iter(a.runs.runs.values())).state == "waiting_for_decision")
    run = next(iter(a.runs.runs.values()))
    press(a, "canvas_build", run.id, user=EVE)
    press(a, "canvas_build", run.id, team="T2")
    press(a, "canvas_build", run.id, channel="C0999ZZZZ")
    press(a, "canvas_build", "made-up")
    until(lambda: len(a.web.of("chat_postEphemeral")) == 4)
    assert run.state == "waiting_for_decision"


def test_the_day_has_a_limit_even_when_many_ask_at_once(slack):
    a = slack(limit_usd=1, daily_limit_usd=2)
    for _ in range(6):
        ask(a)
    until(lambda: sum("used up" in str(k) for k in a.web.of("chat_postMessage")) + len(a.told) >= 0 and len(a.runs.runs) == 2)
    time.sleep(.3)
    assert len(a.runs.runs) == 2 and "used up" in ask(a)["text"]


def test_words_cannot_make_links_or_mentions_and_all_text_is_plain(slack):
    bad = "<!channel> *x* https://evil.test @here"
    a = slack(Fake(disagree=json.dumps([{"topic": bad * 9, "a": bad * 9, "b": bad * 9}] * 4)))
    ask(a, bad)
    until(lambda: len(a.web.of("chat_postMessage")) == 2)
    text = json.dumps(a.web.of("chat_postMessage"))
    assert not any(x in text for x in ("<!", "://", "@here", "mrkdwn"))
    for b in a.web.of("chat_postMessage")[1]["blocks"]:
        for e in b.get("elements", []):
            assert all(0 < len(o["text"]["text"]) <= 75 for o in e.get("options", []))


def test_a_channel_without_the_app_costs_nothing(slack):
    a = slack()
    a.web.broken = ("chat_postMessage",)
    ask(a)
    until(lambda: a.told)
    assert "invite" in a.told[0] and not a.runs.runs


def test_a_held_page_is_not_uploaded(slack):
    a = slack()

    def hold(run, v):
        raise RunError("nobody has approved it yet")
    a.runs.gate = hold
    ask(a)
    until(lambda: a.runs.runs and next(iter(a.runs.runs.values())).state == "waiting_for_decision")
    press(a, "canvas_build", next(iter(a.runs.runs)))
    until(lambda: "held back" in str(a.web.of("chat_postMessage")))
    assert not a.web.of("files_upload_v2")


@pytest.mark.parametrize("c", [{}, {"channels": ["general"]}, {"channels": [CH], "x": 1}, {"channels": [CH], "limit_usd": True}, {"channels": [CH], "people": "U1"}])
def test_a_wrong_file_is_explained(tmp_path, c):
    (tmp_path / "s.json").write_text(json.dumps(c))
    with pytest.raises(S.SlackError):
        S.read(tmp_path / "s.json")


def test_example_files_and_missing_tokens(monkeypatch):
    c = S.read(ROOT / "deploy/connect/slack.json")
    m = json.loads((ROOT / "deploy/connect/slack-manifest.json").read_text())
    assert m["features"]["slash_commands"][0]["command"] == c["command"] and m["settings"]["socket_mode_enabled"]
    monkeypatch.delenv("SLACK_BOT_TOKEN", raising=False)
    with pytest.raises(S.SlackError, match="SLACK_BOT_TOKEN"):
        S.connect(None, c)


def test_a_run_can_be_saved_and_carried_on(monkeypatch):
    from model_canvas.engine import Run
    monkeypatch.setattr("model_canvas.engine.teams", lambda cat: {"popular": {"builder": "anthropic/m"}})
    r = Runs(Fake(), fake_check)
    run = r.start("x", by="ann")
    until(lambda: run.state == "waiting_for_decision")
    kept = json.loads(json.dumps(run.dump()))
    again = Runs(Fake(), fake_check)
    again.lookup = lambda i: Run.load(kept, again.llm, fake_check, again.happened) if i == kept["id"] else None
    again.decide(run.id, [], "", "bob")
    until(lambda: again.get(run.id).state == "done")
    assert again.get(run.id).spent > run.spent and again.get(run.id).started_by == "ann"
    assert Run.load(dict(kept, state="working"), r.llm).state == "failed"
