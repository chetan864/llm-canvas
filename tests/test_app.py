"""`model-canvas app`: the website's own page on this computer, and the LangGraph engine under it."""
import json
import threading
import urllib.error
import urllib.request

import pytest

from model_canvas import app
from model_canvas.engine import RunError
from tests_shared import ROOT

graph = pytest.importorskip("model_canvas.graph")
SEAT = {"architect": "gemini", "builder": "claude", "tester": "chatgpt"}
REPLY = {"gemini": lambda t: {"candidates": [{"content": {"parts": [{"text": t}]}}], "usageMetadata": {}},
         "claude": lambda t: {"content": [{"type": "text", "text": t}], "usage": {"input_tokens": 1000, "output_tokens": 1000}},
         "chatgpt": lambda t: {"choices": [{"message": {"content": t}}], "usage": {"prompt_tokens": 1000, "completion_tokens": 1000}}}


class Ai:
    def __init__(self):
        self.sent, self.says = [], lambda by: (200, "", REPLY[by]("hello from " + by))

    def __call__(self, by, model, body, key):
        self.sent.append((by, model, key))
        return self.says(by)


@pytest.fixture
def runs(tmp_path):
    return graph.Runs(tmp_path / "a" / "r.db", Ai())


def msg(r, at, by="claude", kind="build"):
    return {"id": r["id"], "at": at, "by": by, "model": "m-1", "body": {"messages": ["hi"]}, "kind": kind, "job": "builder", "seat": SEAT}


def begin(runs, **more):
    return runs.start({"task": "a counter", "seat": SEAT, **more})


def test_each_answer_is_saved_and_survives_a_new_program(runs):
    r = begin(runs)
    a = runs.ask(msg(r, 0), "KEY-1")
    assert a["status"] == 200 and a["saved"] and a["at"] == 1 and runs.send.sent == [("claude", "m-1", "KEY-1")]
    runs.ask(msg(r, 1, "gemini", "review"), "KEY-2")
    later = graph.Runs(runs.path, Ai()).open({"id": r["id"]})
    assert [(x["by"], x["kind"], x["text"]) for x in later["answers"]] == [("claude", "build", "hello from claude"), ("gemini", "review", "hello from gemini")]
    assert later["steps"] == 2 and abs(later["usd"] - .012) < 1e-9 and later["answers"][0]["usd"] == later["usd"]


def test_an_error_goes_back_to_the_page_and_saves_nothing(runs):
    r = begin(runs)
    runs.send.says = lambda by: (429, "7", {"error": {"message": "slow down"}})
    a = runs.ask(msg(r, 0), "K")
    assert (a["status"], a["wait"], a["saved"]) == (429, "7", False)
    runs.send.says = lambda by: (200, "", REPLY[by](" "))
    assert runs.ask(msg(r, 0), "K")["saved"] is False
    runs.send.says = lambda by: (0, "", {})
    assert runs.ask(msg(r, 0), "K")["status"] == 0 and runs.open({"id": r["id"]})["answers"] == []


def test_a_program_that_died_in_the_middle_of_a_call_can_go_on(runs):
    r = begin(runs)
    runs.ask(msg(r, 0), "K")

    def dies(by):
        raise KeyboardInterrupt
    runs.send.says = dies
    with pytest.raises(KeyboardInterrupt):
        runs.ask(msg(r, 1), "K")
    later = graph.Runs(runs.path, Ai())
    assert len(later.open({"id": r["id"]})["answers"]) == 1
    assert later.ask(msg(r, 1), "K")["at"] == 2


def test_it_waits_for_a_person_even_in_a_new_program(runs):
    r = begin(runs, wait=True)
    runs.ask(msg(r, 0), "K")
    at = {"id": r["id"], "at": 1, "kind": "approve", "job": "architect", "seat": SEAT}
    runs.gate(at)
    assert runs.list()[0]["state"] == "waiting"
    runs.end({"id": r["id"], "state": "stopped"})
    later = graph.Runs(runs.path, Ai())
    assert later.list()[0]["state"] == "waiting"
    later.gate(at)
    assert later.answer({"id": r["id"], "text": "use rupees"})["at"] == 2
    assert later.open({"id": r["id"]})["answers"][1]["text"] == "use rupees"
    with pytest.raises(RunError):
        later.answer({"id": r["id"], "text": "again"})


def test_a_different_turn_replaces_what_came_after_it(runs):
    r = begin(runs)
    for i in range(3):
        runs.ask(msg(r, i), "K")
    assert runs.ask(msg(r, 1, "gemini"), "K")["at"] == 2
    assert [x["by"] for x in runs.open({"id": r["id"]})["answers"]] == ["claude", "gemini"]


def test_a_finished_run_can_be_opened_and_the_free_version_keeps_the_latest(runs):
    a = begin(runs)
    runs.ask(msg(a, 0), "K")
    runs.end({"id": a["id"], "state": "done"})
    assert runs.open({"id": a["id"]})["state"] == "done" and len(runs.open({"id": a["id"]})["answers"]) == 1
    b = begin(runs)
    assert [r["id"] for r in runs.list()] == [b["id"]]
    with pytest.raises(RunError):
        runs.open({"id": a["id"]})
    runs.delete({"id": b["id"]})
    assert runs.list() == []


def test_no_key_is_ever_saved(runs, tmp_path, monkeypatch):
    monkeypatch.setenv("LANGSMITH_TRACING", "true")
    r = begin(runs)
    runs.ask(msg(r, 0), "SECRET-KEY-123")
    for f in (tmp_path / "a").iterdir():
        assert b"SECRET-KEY" not in f.read_bytes()
    assert runs.path.stat().st_mode & 0o77 == 0


@pytest.mark.parametrize("bad", [{"by": "someone"}, {"model": "../x"}, {"body": "x"}, {"at": -1}, {"at": True}, {"seat": {}}, {"id": "nope"}])
def test_odd_messages_are_refused(runs, bad):
    with pytest.raises(RunError):
        runs.ask({**msg(begin(runs), 0), **bad}, "K")
    assert runs.send.sent == []


@pytest.fixture
def site(runs):
    srv, path = app.make({"ready": True, "engine": "langgraph", "seat": SEAT}, runs)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = "http://127.0.0.1:%d" % srv.server_port

    def call(p, body=None, **head):
        h = {"Content-Type": "application/json", "Origin": base, **{k.replace("_", "-"): v for k, v in head.items()}}
        try:
            with urllib.request.urlopen(urllib.request.Request(base + p, None if body is None else json.dumps(body).encode(), h)) as r:
                return r.status, r.read(), r.headers
        except urllib.error.HTTPError as e:
            return e.code, e.read(), e.headers
    yield path, call
    srv.shutdown()
    srv.server_close()


def test_the_page_is_the_website_with_the_add_on_after_it(site):
    path, call = site
    html, web = call(path)[1].decode(), (ROOT / "index.html").read_text(encoding="utf-8")
    i = html.index("<script>\n// The LangGraph add-on")
    assert html[:i].replace("connect-src 'self' https://", "connect-src https://") + html[html.index("</script>", i) + 9:] == web
    for f in ("runbook.html", "how-it-works.html", "api.html", "media/qr.svg", "examples/team.py"):
        assert call(path + f)[:2] == (200, (ROOT / f).read_bytes()), f
    code, part, head = call(path + "media/model-canvas-demo.mp4", Range="bytes=10-19")
    assert code == 206 and len(part) == 10 and head["Content-Range"].startswith("bytes 10-19/")


def test_the_package_has_the_same_pages_as_the_website():
    for f in app.SITE.rglob("*"):
        if f.is_file():
            assert f.read_bytes() == (ROOT / f.relative_to(app.SITE)).read_bytes(), "run pack_site: %s is old" % f.name


def test_other_websites_can_not_use_it(site, runs):
    path, call = site
    new = {"task": "x", "seat": SEAT}
    assert call("/")[0] == 404 and call("/wrong/")[0] == 404 and call(path + "../pyproject.toml")[0] == 404 and call(path, Host="evil.example")[0] == 404
    for head in ({"Origin": "https://evil.example"}, {"Origin": "null"}, {"Host": "evil.example"}):
        assert call(path + "lg/start", new, **head)[0] == 403
    assert call(path + "lg/start", new, Content_Type="text/plain")[0] == 400 and call(path + "lg/forget", {})[0] == 400
    assert runs.list() == []
    assert call(path + "lg/start", new)[0] == 200 and len(runs.list()) == 1


def test_without_langgraph_the_page_still_opens_and_says_what_to_install(capsys):
    from model_canvas import cli
    assert app.run(type("A", (), {"engine": "langgraph"}), lambda: None) == 4
    assert "pip install" in capsys.readouterr().err
    assert '"ready": false' in app.page({"ready": False}) and cli.main
