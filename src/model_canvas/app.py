"""`model-canvas app`: the website, on this computer, with a choice of engine.

The page is the website's own page. With the Built-in engine it works exactly as it does online. With LangGraph or Microsoft
Agent Framework, addon.js sends each message through graph.py or microsoft.py.
Only this computer can reach it, and its address holds a secret that changes every time."""
from __future__ import annotations

import json
import mimetypes
import secrets
import sys
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .engine import RunError

SITE = Path(__file__).with_name("site")
ADDON = Path(__file__).with_name("addon.js")
USUAL = {"architect": "gemini", "builder": "claude", "tester": "chatgpt"}
CALLS = ("start", "open", "ask", "keep", "gate", "answer", "end", "list", "delete")
NEED = 'LangGraph is not installed. Run:  pip install -U "model-canvas[langgraph]"'
NEED_MS = 'Microsoft Agent Framework is not installed. It needs Python 3.11 or newer. Run:  pip install -U "model-canvas[microsoft]"'


def page(here):
    """The website's page. Only two things are added: it may talk to this app, and the add-on comes after its own script."""
    html, old = (SITE / "index.html").read_text(encoding="utf-8"), "connect-src https://"
    if html.count(old) != 1 or html.count("</body>") < 1:
        raise RunError("the page in this package is not complete. Install it again")
    addon = ADDON.read_text(encoding="utf-8").replace("__HERE__", json.dumps(here).replace("<", "\\u003c"))
    i = html.rindex("</body>")
    return html[:i].replace(old, "connect-src 'self' https://") + "<script>\n" + addon + "</script>" + html[i:]


def make(here, runs=None, port=0, ms=None):
    """The server, and the path that only this computer's user is told. runs: the LangGraph runs. ms: the Microsoft ones."""
    secret = "/" + secrets.token_urlsafe(24)
    files = {"/" + f.relative_to(SITE).as_posix(): f for f in SITE.rglob("*") if f.is_file() and f.name != "index.html"}

    class Handler(BaseHTTPRequestHandler):
        server_version, sys_version, protocol_version = "model-canvas", "", "HTTP/1.1"

        def log_message(self, *a):
            pass

        def send(self, code, kind, data, **more):
            self.send_response(code)
            for k, v in {"Content-Type": kind, "Content-Length": str(len(data)), "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer",
                         "X-Frame-Options": "DENY", "Cross-Origin-Resource-Policy": "same-origin", **more}.items():
                self.send_header(k, v)
            self.end_headers()
            try:
                self.wfile.write(data)
            except OSError:
                pass                                           # the page was closed meanwhile. The step is saved anyway

        def json(self, code, d):
            self.close_connection = self.close_connection or code >= 400
            self.send(code, "application/json", json.dumps(d).encode("utf-8", "replace"))

        def ours(self):
            """Another website can point its own name at this computer, so the name has to be right too."""
            return self.headers.get("Host") in ("127.0.0.1:%d" % self.server.server_port, "localhost:%d" % self.server.server_port)

        def inside(self):
            p = self.path.split("?")[0]
            return p[len(secret):] if secrets.compare_digest(p[:len(secret) + 1].encode(), (secret + "/").encode()) else None

        def do_GET(self):
            p = self.inside()
            if not self.ours() or p is None:
                return self.json(404, {"error": "not found"})
            if p in ("/", "/index.html"):
                return self.send(200, "text/html; charset=utf-8", page(here).encode())
            f = files.get(p)
            if not f:
                return self.json(404, {"error": "not found"})
            data, kind, span = f.read_bytes(), mimetypes.guess_type(f.name)[0] or "text/plain", self.headers.get("Range", "")
            kind = {".js": "text/javascript", ".vtt": "text/vtt", ".svg": "image/svg+xml", ".html": "text/html"}.get(f.suffix, kind)
            a, _, b = span[6:].partition("-")
            if span.startswith("bytes=") and a.isdigit() and int(a) < len(data) and (not b or b.isdigit()):          # a film is fetched in parts
                a, z = int(a), min(int(b) if b else len(data) - 1, len(data) - 1)
                return self.send(206, kind, data[a:z + 1], **{"Content-Range": "bytes %d-%d/%d" % (a, z, len(data)), "Accept-Ranges": "bytes"})
            return self.send(200, kind + ("; charset=utf-8" if kind.startswith("text/") else ""), data, **{"Accept-Ranges": "bytes"})

        def do_POST(self):
            p, size = self.inside(), self.headers.get("Content-Length", "")
            if not self.ours() or p is None or self.headers.get("Origin") != "http://" + self.headers.get("Host", ""):
                return self.json(403, {"error": "not allowed"})
            what = p[4:] if p.startswith(("/lg/", "/ms/")) else ""
            mine, need = (ms, NEED_MS) if p.startswith("/ms/") else (runs, NEED)
            if what not in CALLS or not size.isdigit() or int(size) > 4_000_000 or self.headers.get("Content-Type") != "application/json":
                return self.json(400, {"error": "that can't be read"})
            try:
                body = json.loads(self.rfile.read(int(size)))
                if mine is None:
                    raise RunError(need)
                if what == "list":
                    return self.json(200, mine.list())
                if not isinstance(body, dict):
                    raise ValueError
                return self.json(200, mine.ask(body, self.headers.get("X-Key", "")) if what == "ask" else getattr(mine, what)(body))
            except RunError as e:
                return self.json(400, {"error": str(e)})
            except ValueError:
                return self.json(400, {"error": "that can't be read"})

    srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    srv.daemon_threads = True
    return srv, secret + "/"


def langgraph(**more):
    """The saved runs, or None when LangGraph isn't installed."""
    try:
        from .graph import Runs
    except ImportError:
        return None
    return Runs(**more)


def microsoft(**more):
    """The saved runs, or None when Microsoft Agent Framework isn't installed."""
    try:
        from .microsoft import Runs
    except ImportError:
        return None
    return Runs(**more)


def setup(sub):
    p = sub.add_parser("app", help="open the website on this computer, with a choice of engine: built-in, LangGraph or Microsoft Agent Framework")
    p.add_argument("--engine", choices=("builtin", "langgraph", "microsoft"), default="builtin", help="what carries the messages (default: builtin)")
    for j, who in USUAL.items():
        p.add_argument("--" + j, choices=("gemini", "claude", "chatgpt"), default=who, help="default: " + who)
    p.add_argument("--port", type=int, default=0, help="default: any free one")
    p.add_argument("--no-open", action="store_true", help="only print the address")
    p.set_defaults(fn=run)
    return p


def run(a, runs=langgraph, ms=microsoft):
    try:
        runs, ms = runs(), ms()
        if a.engine == "langgraph" and runs is None:
            raise RunError(NEED)
        if a.engine == "microsoft" and ms is None:
            raise RunError(NEED_MS)
        srv, path = make({"ready": runs is not None, "microsoft": ms is not None, "engine": a.engine, "seat": {j: getattr(a, j) for j in USUAL}}, runs, a.port, ms)
    except (RunError, OSError) as e:
        print("model-canvas: %s" % e, file=sys.stderr)
        return 4
    url = "http://127.0.0.1:%d%s" % (srv.server_port, path)
    print("Model canvas is open at\n  %s\nOnly this computer can reach it. Keep this window open, and press Ctrl+C to close the app." % url, flush=True)
    if not a.no_open:
        webbrowser.open(url)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
    return 0
