"""The Microsoft Agent Framework engine of `model-canvas app`. Needs Python 3.11 and:  pip install "model-canvas[microsoft]"

The page is the same as the website and decides what the team does next. Here, a Microsoft workflow carries each message:

    next ──> ask      sends one message to an AI and keeps the answer
     ^  ──> keep      keeps a sample answer (no AI is asked)
     │  ──> approve   stops until a person has read the design
     └──────┘

The framework writes a checkpoint to this computer after every step. So a run that stopped can carry on from the last answer, even after the app or the
computer was closed, and no answer is paid for twice. A key is passed along only for the call it belongs to. It is never part of what is saved.
Only the framework's core is used: no Azure, no Microsoft account, and nothing is sent to Microsoft."""
from __future__ import annotations

import asyncio
import os
import shutil
from pathlib import Path

from agent_framework import Executor, FileCheckpointStorage, WorkflowBuilder, WorkflowCheckpointException, WorkflowContext, handler, response_handler

from .engine import RunError
from .saved import Saved, added, answered, send

NAME = "model-canvas"


class Next(Executor):
    """Waits for the page, and hands its message to the right place."""

    @handler
    async def wait(self, word: str, ctx: WorkflowContext[dict]) -> None:
        await ctx.request_info("the next message", dict)

    @response_handler
    async def got(self, asked: str, msg: dict, ctx: WorkflowContext[dict]) -> None:
        if msg["do"] != "end":
            await ctx.send_message(msg, target_id=msg["do"])


class Place(Executor):
    def add(self, ctx, m, step, out=None):
        steps, out = added(ctx.get_state("steps", []), out, m, step)
        ctx.set_state("steps", steps)
        ctx.set_state("out", out)


class Ask(Place):
    def __init__(self, send, key):
        super().__init__(id="ask")
        self.send, self.key = send, key                        # held here for this one call, and not in the workflow's state

    @handler
    async def ask(self, m: dict, ctx: WorkflowContext[str]) -> None:
        out, step = answered(self.send, m, self.key)
        if step:
            self.add(ctx, m, step, out)
        else:
            ctx.set_state("out", out)
        await ctx.send_message("done")


class Keep(Place):
    @handler
    async def keep(self, m: dict, ctx: WorkflowContext[str]) -> None:
        self.add(ctx, m, {"by": m["by"], "text": m["text"], "cut": False, "usd": 0})
        await ctx.send_message("done")


class Approve(Place):
    @handler
    async def stop(self, m: dict, ctx: WorkflowContext[str]) -> None:
        await ctx.request_info(m, str)

    @response_handler
    async def read(self, m: dict, wish: str, ctx: WorkflowContext[str]) -> None:
        self.add(ctx, m, {"by": "you", "text": wish, "cut": False, "usd": 0})
        await ctx.send_message("done")


class Box(FileCheckpointStorage):
    """The framework's own checkpoint files, for one run. The list of runs also notes their order, and where the run rests."""

    def __init__(self, runs, i):
        super().__init__(runs.folder(i))
        self.runs, self.i = runs, i

    async def save(self, checkpoint):
        c = await super().save(checkpoint)
        rest = [e.source_executor_id for e in checkpoint.pending_request_info_events.values()]
        busy = any(checkpoint.messages.values())
        with self.runs.lock, self.runs.db:
            self.runs.db.execute("insert into points(run, point, rest) values(?,?,?)", (self.i, c, rest[0] if rest and not busy else ""))
        return c


class Runs(Saved):
    """Every Microsoft Agent Framework run on this computer."""

    FILE, PLACE = Path.home() / ".model-canvas" / "microsoft-runs.db", "MODEL_CANVAS_MICROSOFT_FILE"

    def __init__(self, path=None, send=send):
        super().__init__(path, send)
        self.place = self.path.with_name(self.path.stem + "-steps")
        with self.lock, self.db:
            self.db.execute("create table if not exists points(n integer primary key autoincrement, run text, point text, rest text)")

    # ---- the workflow
    def workflow(self, box, key=""):
        first, places = Next(id="next"), (Ask(self.send, key), Keep(id="keep"), Approve(id="approve"))
        w = WorkflowBuilder(name=NAME, start_executor=first, checkpoint_storage=box, max_iterations=1_000_000)
        for p in places:
            w = w.add_edge(first, p).add_edge(p, first)
        return w.build()

    def folder(self, i):
        f = self.place / i
        f.mkdir(parents=True, exist_ok=True, mode=0o700)
        if os.name != "nt":
            f.parent.chmod(0o700)                              # only this user can read it
        return f

    def points(self, i):
        """[(number, checkpoint, where it rests)], the newest first."""
        with self.lock:
            return self.db.execute("select n, point, rest from points where run=? order by n desc", (i,)).fetchall()

    def go(self, i, resume, at="next", key=""):
        """Gives the workflow what it is waiting for, and lets it work until it waits again."""
        with self.alone(i):
            self.row(i)
            try:
                s = asyncio.run(self.going(i, resume, at, key))
            except WorkflowCheckpointException:
                raise RunError("this run was saved by another version, and can't be read. Start a new one") from None
        self.mark(i, steps=len(s["steps"]), usd=sum(x["usd"] for x in s["steps"]))
        return s

    async def going(self, i, resume, at, key):
        box = Box(self, i)
        await self.finish(i, box)
        rests = [p for p in self.points(i) if p[2]]
        if at != "next" and (not rests or rests[0][2] != at):
            raise RunError("this run isn't waiting for that")
        point = next((p[1] for p in rests if p[2] == at), None)                                  # cut off in the middle of a step, or already finished: back to where it waited
        if not point:
            raise RunError("this run can't carry on. Start a new one")
        asked = next(iter((await box.load(point)).pending_request_info_events))
        w = self.workflow(box, key)
        await w.run(checkpoint_id=point, responses={asked: resume})
        s = await self.state(i, box)
        await self.clear(i, box)
        return s

    async def finish(self, i, box):
        """The program died after an answer was saved and before the run rested again: let it rest, and the answer stays."""
        p = self.points(i)
        rest = next((x for x in p if x[2]), None)
        if p and not p[0][2] and rest:
            last = await box.load(p[0][1])
            if any(last.messages.values()) and last.state.get("steps") != (await box.load(rest[1])).state.get("steps"):
                await self.workflow(box).run(checkpoint_id=p[0][1])

    async def state(self, i, box):
        p = self.points(i)
        s = (await box.load(p[0][1])).state if p else {}
        return {"steps": s.get("steps", []), "out": s.get("out", {})}

    async def clear(self, i, box):
        """Only the newest place to start from is needed, and what came after it."""
        p = self.points(i)
        n = next((x[0] for x in p if x[2] == "next"), 0)
        for old in [x for x in p if x[0] < n]:
            await box.delete(old[1])
            with self.lock, self.db:
                self.db.execute("delete from points where n=?", (old[0],))

    def begin(self, i):
        asyncio.run(self.workflow(Box(self, i)).run("start"))

    def steps(self, i):
        async def read():
            box = Box(self, i)
            await self.finish(i, box)
            return (await self.state(i, box))["steps"]
        with self.alone(i):
            return asyncio.run(read())

    def erase(self, i):
        with self.lock, self.db:
            self.db.execute("delete from points where run=?", (i,))
        shutil.rmtree(self.place / i, ignore_errors=True)
