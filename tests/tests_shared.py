"""Stand-ins the tests share."""
import json
import time
from pathlib import Path

from model_canvas import models, runner

ROOT = Path(__file__).parents[1]
GOOD = "<!doctype html><html><body><p data-testid=n>0</p><button data-testid=inc>+</button><script>let n=0;document.querySelector('button').onclick=()=>document.querySelector('p').textContent=++n</script></body></html>"
TESTS = [{"name": "adds", "steps": [["click", "inc"], ["is", "n", "1"]]}]


def fake_check(html, tests, stop=lambda: False):
    return runner.summary([{"name": t["name"], "ok": "BROKEN" not in html, "why": "" if "BROKEN" not in html else "broken"} for t in [{"name": "Loads"}] + tests])


class Fake:
    """A provider with prices, that records what it was sent."""
    demo = False
    cat = {r + "/m": {"id": r + "/m", "name": "M-" + r, "in": 2, "out": 10, "free": False, "open": False, "created": 1, "general": True} for r in ("anthropic", "openai", "google")}

    def __init__(self, **says):
        self.says, self.sent = says, []

    def catalog(self):
        return self.cat

    def need_key(self):
        if not self.says.get("credit", True):
            raise models.ModelError(models.NO_KEY)

    def ask(self, kind, model, prompt, most, stop=lambda: False):
        self.sent.append((kind, model, prompt, most))
        got = self.says.get(kind)
        got = got(prompt) if callable(got) else got
        if isinstance(got, Exception):
            raise got
        text = got or {"disagree": '[{"topic":"T","a":"A1","b":"B1","tradeoff":"x"}]', "plan": json.dumps({"requirements": ["Adds"], "tests": TESTS}),
                       "judge": '[{"n":1,"pass":true,"why":"ok"}]', "build": GOOD, "fix": GOOD}.get(kind, "an idea")
        return text, False, self.says.get("cost", .001)


def until(ok):
    for _ in range(600):
        if ok():
            return
        time.sleep(.02)
    raise AssertionError("it never happened")
