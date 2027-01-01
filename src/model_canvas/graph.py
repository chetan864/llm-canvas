"""The LangGraph engine of `model-canvas app`. Needs:  pip install "model-canvas[langgraph]"

The page is the same as the website and decides what the team does next. Here, a LangGraph graph carries each message:

    next ──> ask      sends one message to an AI and keeps the answer
     ^  ──> keep      keeps a sample answer (no AI is asked)
     │  ──> approve   stops until a person has read the design
     └──────┘  ──> END

LangGraph writes the run to a file on this computer after every step. So a run that stopped can carry on from the last answer, even after the app or the
computer was closed, and no answer is paid for twice. A key is passed along only for the call it belongs to. It is never part of what is saved."""
from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import TypedDict

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from langsmith import tracing_context

from .engine import RunError
from .saved import Saved, added, answered, send


class State(TypedDict, total=False):
    steps: list          # [{kind, job, by, seat, text, cut, usd}]: every answer so far, in order
    msg: dict            # what the page asked for last
    out: dict            # what goes back to the page


class Runs(Saved):
    """Every LangGraph run on this computer."""

    FILE, PLACE = Path.home() / ".model-canvas" / "langgraph-runs.db", "MODEL_CANVAS_LANGGRAPH_FILE"

    def __init__(self, path=None, send=send):
        super().__init__(path, send)
        self.saver = SqliteSaver(sqlite3.connect(self.path, check_same_thread=False, timeout=30))
        self.saver.setup()

    # ---- the graph
    def graph(self, key=""):
        def add(s, step, out=None):
            steps, out = added(s["steps"], s.get("out") if out is None else out, s["msg"], step)
            return {"steps": steps, "out": out}

        def following(s):
            return {"msg": interrupt("waiting for the next message"), "out": {}}

        def ask(s):
            out, step = answered(self.send, s["msg"], key)
            return add(s, step, out) if step else {"out": out}

        def keep(s):
            return add(s, {"by": s["msg"]["by"], "text": s["msg"]["text"], "cut": False, "usd": 0})

        def approve(s):
            return add(s, {"by": "you", "text": interrupt("waiting for a person to read the design"), "cut": False, "usd": 0})

        g = StateGraph(State)
        g.add_node("next", following)
        g.add_edge(START, "next")
        g.add_conditional_edges("next", lambda s: s["msg"]["do"], {"ask": "ask", "keep": "keep", "approve": "approve", "end": END})
        for name, node in (("ask", ask), ("keep", keep), ("approve", approve)):
            g.add_node(name, node)
            g.add_edge(name, "next")
        return g.compile(checkpointer=self.saver)

    @staticmethod
    def where(i):
        return {"configurable": {"thread_id": i}}

    def go(self, i, resume, at="next", key=""):
        """Gives the graph what it is waiting for, and lets it work until it waits again."""
        with self.alone(i), tracing_context(enabled=False):             # nothing goes to LangSmith, whatever this computer is set to
            self.row(i)
            g, w = self.graph(key), self.where(i)
            now = g.get_state(w)
            if now.next != (at,):                              # cut off in the middle of a step, or already finished: go back to waiting
                if at != "next":
                    raise RunError("this run isn't waiting for that")
                g.update_state(w, {"out": {}}, as_node="keep")
                g.invoke(None, w, durability="sync")
            g.invoke(Command(resume=resume), w, durability="sync")
            s = g.get_state(w).values
        self.mark(i, steps=len(s["steps"]), usd=sum(x["usd"] for x in s["steps"]))
        return s

    def begin(self, i):
        with tracing_context(enabled=False):
            self.graph().invoke({"steps": [], "out": {}}, self.where(i), durability="sync")

    def steps(self, i):
        return self.graph().get_state(self.where(i)).values.get("steps", [])

    def erase(self, i):
        self.saver.delete_thread(i)
