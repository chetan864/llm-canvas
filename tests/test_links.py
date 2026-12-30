import http.server
import importlib
import json
import socket
import sys
import threading
import time
import types
from pathlib import Path

import pytest

from model_canvas import links as L, server
from model_canvas.engine import Runs
from model_canvas.models import Demo

ROOT = Path(__file__).parents[1]
SECRET = "s" * 30
RUN = types.SimpleNamespace(id="RUN1", state="waiting_for_decision", spent=.123, task="Secret merger tool <!channel>", error="", versions=[],
                            splits=[{"topic": "Pay [here](https://evil.test) @all", "a": "<https://evil.test|ok>", "b": "*b*", "tradeoff": ""}])


@pytest.fixture
def box():
    """A web server that keeps what it is sent, and answers with the codes in .codes, then 200."""
    got = types.SimpleNamespace(seen=[], codes=[])

    class H(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            got.seen.append((dict(self.headers), self.rfile.read(int(self.headers["Content-Length"]))))
            code = got.codes.pop(0) if got.codes else 200
            self.send_response(code)
            if code == 302:
                self.send_header("Location", "/other")
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, *a):
            pass
    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    got.url = "http://127.0.0.1:%d/hook" % s.server_port
    yield got
    s.shutdown()


def write(tmp_path, *links):
    p = tmp_path / "links.json"
    p.write_text(json.dumps({"links": list(links)}))
    return str(p)


def until(ok):
    for _ in range(500):
        if ok():
            return
        time.sleep(.02)
    raise AssertionError("timed out")


@pytest.fixture
def client(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "deploy/connect"))
    monkeypatch.setenv("CANVAS_SECRET", SECRET)
    monkeypatch.setenv("CANVAS_URL", "http://127.0.0.1:1")
    monkeypatch.setenv("CANVAS_TOKEN", "t")
    for m in ("canvas_client", "aws_lambda", "azure_function", "gcp_function"):
        sys.modules.pop(m, None)
    return importlib.import_module("canvas_client")


def test_a_webhook_is_signed_and_keeps_the_task_out(box, tmp_path, monkeypatch, client):
    monkeypatch.setenv("CANVAS_SECRET", SECRET)
    k = L.Links(L.read(write(tmp_path, {"name": "w", "type": "webhook", "url": box.url, "secret_env": "CANVAS_SECRET"})))
    k.tell("decision.needed", RUN)
    until(lambda: box.seen and k.last)
    head, body = box.seen[0]
    m = client.message(head["X-Canvas-Signature"], body)
    assert m["run"] == "RUN1" and m["event"] == head["X-Canvas-Event"] == "decision.needed" and m["spent_usd"] == .123
    assert b"merger" not in body and b"evil" not in body
    assert client.message(head["X-Canvas-Signature"], body + b" ") is None and client.message(None, body) is None and client.message("t=1,v1=0", body) is None
    assert client.message(head["X-Canvas-Signature"].replace("v1=", "v1=é"), body) is None
    assert client.message(head["X-Canvas-Signature"], body, max_age=-1) is None
    assert k.show()["links"][0]["last"]["ok"] and box.url not in json.dumps(k.show())


@pytest.mark.parametrize("codes,tries,ok", [([500, 503], 3, True), ([429], 2, True), ([404], 1, False), ([302], 1, False), ([500] * 5, 5, False)])
def test_retries_only_when_it_can_help(box, tmp_path, monkeypatch, codes, tries, ok):
    monkeypatch.setenv("S", SECRET)
    box.codes = list(codes)
    k = L.Links(L.read(write(tmp_path, {"name": "w", "type": "webhook", "url": box.url, "secret_env": "S"})), waits=(0,) * 5)
    k.tell("run.failed", RUN)
    until(lambda: k.last)
    assert len(box.seen) == tries and k.last["w"]["ok"] is ok


def test_a_models_words_cannot_make_links_or_mentions():
    m = {"event": "decision.needed", "run": "R", "spent_usd": 0, "task": RUN.task, "disagreements": RUN.splits, "version": 0, "works": False, "state": "x", "id": "1"}
    for kind in ("slack", "google-chat", "teams"):
        text = json.dumps(L.payload({"type": kind, "details": True}, m)["attachments"][0]["content"]["body"] if kind == "teams" else L.payload({"type": kind, "details": True}, m))
        assert "merger" in text and "written by AI" in text
        assert not any(x in text for x in ("<", "](", "://", "@all", "*b*", "|ok"))
        assert "merger" not in json.dumps(L.payload({"type": kind, "details": False}, m))
    card = L.payload({"type": "teams", "details": False}, m)
    assert card["type"] == "message" and card["attachments"][0]["contentType"] == "application/vnd.microsoft.card.adaptive"
    assert L.plain("a\u202eb\nc") == "a b c"


@pytest.mark.parametrize("link,why", [
    ({"type": "webhook", "url": "http://example.com", "secret_env": "S"}, "https"), ({"type": "webhook", "url": "https://x.test", "secret_env": "SHORT"}, "24"),
    ({"type": "webhook", "url": "https://x.test"}, "secret_env"), ({"type": "slack", "url": "https://hooks.slack.com/x"}, "password"), ({"type": "slack", "url_env": "BAD"}, "slack address"),
    ({"type": "slack", "url_env": "NOPE"}, "NOPE is empty"), ({"type": "fax"}, "type"), ({"type": "slack", "url_env": "SLACK", "events": ["x"]}, "events"),
    ({"type": "slack", "url_env": "SLACK", "detials": True}, "detials"), ({"type": "email", "to": "a@b.c\nBcc: x@y.z", "from": "a@b.c", "host": "h"}, "email"),
    ({"type": "slack", "url_env": "SLACK", "open_url": "javascript:x"}, "open_url")])
def test_a_wrong_setting_is_explained_and_shows_no_secret(tmp_path, monkeypatch, link, why):
    for k, v in {"S": SECRET, "SHORT": "abc", "BAD": "https://evil.test/hidden", "SLACK": "https://hooks.slack.com/services/hidden"}.items():
        monkeypatch.setenv(k, v)
    with pytest.raises(L.LinkError) as e:
        L.read(write(tmp_path, {"name": "n", **link}))
    assert why in str(e.value) and "hidden" not in str(e.value)


def test_the_example_file_is_valid(monkeypatch):
    for k, v in {"CANVAS_SECRET": SECRET, "SLACK_WEBHOOK_URL": "https://hooks.slack.com/x", "TEAMS_WEBHOOK_URL": "https://x.test", "GOOGLE_CHAT_WEBHOOK_URL": "https://chat.googleapis.com/x",
                 "SMTP_PASSWORD": "p"}.items():
        monkeypatch.setenv(k, v)
    assert [x["type"] for x in L.read(ROOT / "deploy/connect/links.json")] == list(L.TYPES)


def mail_server(replies=None):
    got, s = [], socket.create_server(("127.0.0.1", 0))

    def run():
        c, _ = s.accept()
        f = c.makefile("rwb")

        def say(x):
            f.write(x.encode() + b"\r\n")
            f.flush()
        say("220 hi")
        for line in f:
            got.append(line.decode().strip())
            cmd = line[:4].upper()
            if cmd == b"EHLO":
                say("250 test")
            elif cmd == b"RCPT" and replies:
                say(replies)
            elif cmd == b"DATA":
                say("354 go")
                while (x := f.readline().strip()) != b".":
                    got.append(x.decode())
                say("250 ok")
            elif cmd == b"QUIT":
                say("221 bye")
                break
            else:
                say("250 ok")
        c.close()
    threading.Thread(target=run, daemon=True).start()
    return s.getsockname()[1], got


def test_email(tmp_path):
    port, got = mail_server()
    link = L.read(write(tmp_path, {"name": "m", "type": "email", "to": "lead@example.com", "from": "c@example.com", "host": "127.0.0.1", "port": port, "open_url": "https://x.test/{run}"}))[0]
    m = {"event": "decision.needed", "id": "1", "run": "RUN1", "spent_usd": 0, "task": "Secret", "version": 0, "works": False}
    assert L.once(link, m)[:2] == (True, "sent")
    text = "\n".join(got)
    assert "Subject: A decision is waiting in Model canvas" in text and "https://x.test/RUN1" in text and "Secret" not in text
    port, _ = mail_server("550 no such person")
    link["port"] = port
    assert L.once(link, m)[0] is False and L.once(link, m)[2] is not None


def test_email_never_goes_unencrypted(monkeypatch, tmp_path):
    port, got = mail_server()
    link = L.read(write(tmp_path, {"name": "m", "type": "email", "to": "a@b.c", "from": "a@b.c", "host": "mail.test", "port": port}))[0]
    real = socket.create_connection
    monkeypatch.setattr(socket, "create_connection", lambda a, *x, **k: real(("127.0.0.1", a[1]), *x, **k))
    ok, _, _ = L.once(link, {"event": "decision.needed", "id": "1", "run": "R", "spent_usd": 0, "task": "x", "version": 0, "works": False})
    assert not ok and not any(x.startswith("DATA") or x.startswith("mail") for x in got)


def test_a_real_run_sends_both_messages(box, tmp_path, monkeypatch):
    monkeypatch.setenv("S", SECRET)
    k = L.Links(L.read(write(tmp_path, {"name": "w", "type": "webhook", "url": box.url, "secret_env": "S"})))
    from test_model_canvas import fake_check
    rs = Runs(Demo(), fake_check, k)
    run = rs.start("x")
    until(lambda: len(box.seen) == 1)
    rs.decide(run.id, [], "", "asha")
    until(lambda: len(box.seen) == 2)
    m = json.loads(box.seen[1][1])
    assert m["event"] == "tool.ready" and m["version"] == 1 and m["works"] and m["state"] == "done"
    rs.start("stop me")
    until(lambda: len(box.seen) == 3)


def test_the_command_line_test_and_the_api_refuse_a_bad_file(tmp_path, box, monkeypatch, capsys):
    from model_canvas.cli import main
    monkeypatch.setenv("S", SECRET)
    p = write(tmp_path, {"name": "w", "type": "webhook", "url": box.url, "secret_env": "S"})
    assert main(["test-links", p]) == 0 and "OK" in capsys.readouterr().out
    box.codes = [404]
    assert main(["test-links", p]) == 1
    assert main(["test-links", str(tmp_path / "none.json")]) == 4
    assert main(["api", "--demo", "--links", str(tmp_path / "none.json")]) == 4


# ---- the cloud examples, with stand-ins for each cloud's own library
def signed(m):
    body, t = json.dumps(m).encode(), str(int(time.time()))
    return body, {"X-Canvas-Signature": "t=%s,v1=%s" % (t, L.sign(SECRET, t, body))}


READY = {"event": "tool.ready", "run": "a/../b", "version": 2, "works": True}


def test_aws(client, monkeypatch):
    import base64
    saved = []
    monkeypatch.setitem(sys.modules, "boto3", types.SimpleNamespace(client=lambda n: types.SimpleNamespace(put_object=lambda **k: saved.append(k))))
    monkeypatch.setenv("BUCKET", "b")
    f = importlib.import_module("aws_lambda")
    monkeypatch.setattr(client, "result", lambda r, v: {"html": "<p>é</p>"})
    body, head = signed(READY)
    head = {k.lower(): v for k, v in head.items()}
    assert f.handler({"headers": head, "body": body.decode()}, None)["statusCode"] == 200
    assert f.handler({"headers": head, "body": base64.b64encode(body).decode(), "isBase64Encoded": True}, None)["statusCode"] == 200
    assert f.handler({"headers": {}, "body": body.decode()}, None)["statusCode"] == 401
    assert len(saved) == 2 and saved[0]["Key"] == "model-canvas/a%2F..%2Fb-v2.html" and saved[0]["Body"] == "<p>é</p>".encode()


def test_azure(client, monkeypatch):
    saved = []

    class App:
        def route(self, **k):
            return lambda f: f
    func = types.SimpleNamespace(FunctionApp=App, AuthLevel=types.SimpleNamespace(ANONYMOUS=0), HttpRequest=object, HttpResponse=lambda status_code: status_code)
    blob = types.SimpleNamespace(upload_blob=lambda data, **k: saved.append((data, k["overwrite"])))
    for name, mod in {"azure": types.ModuleType("azure"), "azure.functions": func, "azure.identity": types.SimpleNamespace(DefaultAzureCredential=object), "azure.storage": types.ModuleType("azure.storage"),
                      "azure.storage.blob": types.SimpleNamespace(ContentSettings=lambda **k: k, BlobServiceClient=lambda u, credential: types.SimpleNamespace(get_blob_client=lambda c, n: blob))}.items():
        monkeypatch.setitem(sys.modules, name, mod)
    sys.modules["azure"].functions = func
    monkeypatch.setenv("STORAGE_URL", "https://x")
    monkeypatch.setenv("CONTAINER", "c")
    f = importlib.import_module("azure_function")
    monkeypatch.setattr(client, "result", lambda r, v: {"html": "ok"})
    body, head = signed(READY)
    assert f.canvas_ready(types.SimpleNamespace(headers=head, get_body=lambda: body)) == 200 and saved == [(b"ok", True)]
    assert f.canvas_ready(types.SimpleNamespace(headers={}, get_body=lambda: body)) == 401


def test_google(client, monkeypatch):
    saved = []
    blob = types.SimpleNamespace(upload_from_string=lambda data, content_type: saved.append(data))
    cloud = types.ModuleType("google.cloud")
    cloud.storage = types.SimpleNamespace(Client=lambda: types.SimpleNamespace(bucket=lambda b: types.SimpleNamespace(blob=lambda n: blob)))
    monkeypatch.setitem(sys.modules, "google", types.ModuleType("google"))
    monkeypatch.setitem(sys.modules, "google.cloud", cloud)
    monkeypatch.setitem(sys.modules, "functions_framework", types.SimpleNamespace(http=lambda f: f))
    monkeypatch.setenv("BUCKET", "b")
    f = importlib.import_module("gcp_function")
    monkeypatch.setattr(client, "result", lambda r, v: {"html": "ok"})
    body, head = signed(READY)
    assert f.canvas_ready(types.SimpleNamespace(headers=head, get_data=lambda: body)) == ("", 200) and saved == ["ok"]
    failing, head2 = signed(dict(READY, works=False))
    f.canvas_ready(types.SimpleNamespace(headers=head2, get_data=lambda: failing))
    assert saved == ["ok"] and f.canvas_ready(types.SimpleNamespace(headers={}, get_data=lambda: body)) == ("", 401)


def test_the_links_call_is_in_the_api():
    assert any(r.path == "/v1/links" for r in server.routes(Runs(Demo())))
