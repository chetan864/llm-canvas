"""The Microsoft Agent Framework engine does everything the LangGraph one does: the same tests, and a few of its own."""
import json
import threading
import urllib.error
import urllib.request

import pytest

test_app = pytest.importorskip("test_app")
microsoft = pytest.importorskip("model_canvas.microsoft")
from model_canvas import app, graph                            # noqa: E402
from test_app import (SEAT, Ai, begin, msg, test_a_different_turn_replaces_what_came_after_it, test_a_finished_run_can_be_opened_and_the_free_version_keeps_the_latest,  # noqa: E402,F401
                      test_a_program_that_died_in_the_middle_of_a_call_can_go_on, test_an_error_goes_back_to_the_page_and_saves_nothing,
                      test_each_answer_is_saved_and_survives_a_new_program, test_it_waits_for_a_person_even_in_a_new_program, test_odd_messages_are_refused)


@pytest.fixture(autouse=True)
def engine(monkeypatch):
    monkeypatch.setattr(test_app, "graph", microsoft)


@pytest.fixture
def runs(tmp_path):
    return microsoft.Runs(tmp_path / "a" / "r.db", Ai())


def files(p):
    return [f for f in p.rglob("*") if f.is_file()]


def test_no_key_is_ever_saved_and_only_this_user_can_read(runs, tmp_path):
    r = begin(runs)
    runs.ask(msg(r, 0), "SECRET-KEY-123")
    runs.send.says = lambda by: (401, "", {"error": {"message": "bad key"}})
    runs.ask(msg(r, 1), "SECRET-KEY-456")
    assert files(tmp_path) and not any(b"SECRET-KEY" in f.read_bytes() for f in files(tmp_path))
    assert runs.path.stat().st_mode & 0o77 == 0 and runs.place.stat().st_mode & 0o77 == 0


def test_an_answer_that_was_saved_just_before_the_program_died_is_not_lost(runs, monkeypatch):
    r = begin(runs)
    runs.ask(msg(r, 0), "K")
    save, seen = microsoft.Box.save, []

    async def dies(self, c):
        i = await save(self, c)
        if len(c.state.get("steps", [])) == 2:                 # the second answer is in the file, and the power goes
            seen.append(i)
            raise KeyboardInterrupt
        return i
    monkeypatch.setattr(microsoft.Box, "save", dies)
    with pytest.raises(KeyboardInterrupt):
        runs.ask(msg(r, 1), "K")
    monkeypatch.setattr(microsoft.Box, "save", save)
    later = microsoft.Runs(runs.path, Ai())
    assert seen and len(later.open({"id": r["id"]})["answers"]) == 2
    assert later.ask(msg(r, 2), "K")["at"] == 3 and len(later.send.sent) == 1


def test_a_long_run_stays_small_and_a_deleted_one_leaves_nothing(runs, tmp_path):
    r = begin(runs)
    for i in range(120):
        assert runs.ask(msg(r, i), "K")["at"] == i + 1
    assert len(files(runs.place)) == 1 and len(runs.open({"id": r["id"]})["answers"]) == 120
    runs.delete({"id": r["id"]})
    assert files(runs.place) == [] and runs.points(r["id"]) == []


def test_the_two_engines_share_the_page_and_keep_their_runs_apart(runs, tmp_path):
    lg = graph.Runs(tmp_path / "b" / "r.db", Ai())
    srv, path = app.make({"ready": True, "microsoft": True, "engine": "microsoft", "seat": SEAT}, lg, 0, runs)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = "http://127.0.0.1:%d" % srv.server_port

    def call(p, body, origin=base, key=""):
        q = urllib.request.Request(base + path + p, json.dumps(body).encode(), {"Content-Type": "application/json", "Origin": origin, "X-Key": key})
        try:
            with urllib.request.urlopen(q) as r:
                return r.status, json.load(r)
        except urllib.error.HTTPError as e:
            return e.code, json.load(e)
    try:
        r = call("ms/start", {"task": "x", "seat": SEAT})[1]
        assert call("ms/ask", msg(r, 0), key="K")[1]["saved"] and runs.send.sent[0][2] == "K"
        assert len(call("ms/list", {})[1]) == 1 and call("lg/list", {})[1] == [] and call("lg/open", {"id": r["id"]})[0] == 400
        assert call("ms/start", {"task": "x", "seat": SEAT}, "https://evil.example")[0] == 403
    finally:
        srv.shutdown()
        srv.server_close()


def test_without_it_the_page_still_opens_and_says_what_to_install(capsys):
    assert app.run(type("A", (), {"engine": "microsoft"}), lambda: None, lambda: None) == 4
    assert "model-canvas[microsoft]" in capsys.readouterr().err
