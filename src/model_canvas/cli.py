"""The model-canvas command."""
from __future__ import annotations

import argparse
import sys
import time

from . import __version__, links, server
from .engine import RunError, Runs
from .models import Demo, ModelError, OpenRouter


def build(a):
    """Discuss, ask the person at the keyboard, build, and save the page."""
    runs, last = Runs(Demo() if a.demo else OpenRouter()), ""
    try:
        run = runs.start(a.task, a.plan, None, a.limit, a.skip_decision)
        while True:
            if run.step != last:
                last = run.step
                print("... " + last, file=sys.stderr, flush=True)
            if run.state == "waiting_for_decision":
                picks = []
                for d in run.splits:
                    print("\n%s (%s)\n  a: %s\n  b: %s" % (d["topic"], d["tradeoff"], d["a"], d["b"]))
                    c = input("a, b, or Enter to skip: ").strip().lower()
                    if c in ("a", "b"):
                        picks.append({"topic": d["topic"], "choice": c})
                runs.decide(run.id, picks, input("Anything to add? "), "the person at the keyboard")
            elif run.state != "working":
                break
            time.sleep(.2)
    except (RunError, ModelError) as e:
        print("model-canvas: %s" % e, file=sys.stderr)
        return 4
    except (KeyboardInterrupt, EOFError):
        print("model-canvas: stopped. To run without a person, add --skip-decision", file=sys.stderr)
        return 4
    if not run.versions:
        print("model-canvas: %s" % run.error, file=sys.stderr)
        return 4
    v = run.versions[-1]
    with open(a.out, "w", encoding="utf-8") as f:
        f.write(v["html"])
    print("%s\nSaved to %s. Spent $%.4f. Read the code before you open it." % (v["answer"], a.out, run.spent))
    return 0 if v["works"] else 1


def test_links(a):
    try:
        return links.test(a.file)
    except links.LinkError as e:
        print("model-canvas: %s" % e, file=sys.stderr)
        return 4


def main(argv=None):
    p = argparse.ArgumentParser(prog="model-canvas", description="AI models argue, you decide, and the build is tested.")
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="cmd", required=True)
    server.setup(sub)
    b = sub.add_parser("build", help="build one small tool from the command line")
    b.add_argument("task")
    b.add_argument("--plan", default="auto", choices=["auto", "free"], help="auto uses your credit, then free models (default)")
    b.add_argument("--limit", type=float, default=.5, metavar="USD", help="stop before spending more than this (default 0.50)")
    b.add_argument("--out", default="tool.html", metavar="FILE")
    b.add_argument("--skip-decision", action="store_true", help="for scripts: let the builder settle the disagreements")
    b.add_argument("--demo", action="store_true", help="sample replies: no key, no cost")
    b.set_defaults(fn=build)
    t = sub.add_parser("test-links", help="send a test message to every place in a links file")
    t.add_argument("file")
    t.set_defaults(fn=test_links)
    a = p.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
