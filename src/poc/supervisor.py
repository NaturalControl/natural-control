"""Supervisor: decides what each sentence or key press does, and what is said back.

Every sentence comes here before the AI sees it. Control words (stop, continue, and yes or
no to a waiting action) are handled here, with no AI involved. Anything else starts a
task or corrects the current one, and goes on to the AI.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable
from typing import Any

from poc.commands import Command, classify
from poc.gate import Gate
from poc.log import EventLog
from poc.task import State, Task

SETTLE_SECONDS = 5.0  # longest a pause waits for a send already in progress
NEXT_STEP = "Say continue to carry on."


def resume_note(task: Task) -> str:
    """What the AI is told on continue. Saying only what was sent made it treat finished reads
    as not done and start over; in a replay of a stop mid-answer this wording went on from
    where the answer was cut off 10 times out of 10, against 8 for the old one."""
    return (
        "The user said continue. Pick the task up where it stopped, using what is already in "
        "the conversation: don't redo steps that finished, such as reading a page. If your last "
        "reply was cut off by the stop, the user heard only that part, so go on from where it "
        "stopped without repeating it. Sent or changed so far: " + Supervisor._work_report(task)
    )


class Supervisor:
    def __init__(
        self,
        say: Callable[..., Any],
        interrupt: Callable[[], None],
        carry_on: Callable[[str], None],
        log: EventLog | None = None,
    ) -> None:
        """`say(text, interruptible=True)` speaks and may return a speech handle.
        `interrupt()` stops speech and the AI's current turn. `carry_on(note)` asks the AI to
        continue the task, keeping the conversation."""
        self._say, self._interrupt, self._carry_on, self._log = say, interrupt, carry_on, log
        self.gate = Gate(self._say_readback)
        self.task: Task | None = None
        self.tools: Any = None  # agent.Tools, set once built; used to wait for a send
        # Set by the voice module: says the goodbye, then closes the room (and the mic).
        self.end_session: Callable[[str], Awaitable[None]] | None = None
        self._readback_heard = True
        self._fast_stop_at = float("-inf")

    # ---- what comes in --------------------------------------------------------------

    def on_partial(self, text: str) -> None:
        """Words heard so far. Only a stop is acted on this early (NFR3)."""
        if self.task is not None and self.task.running and classify(text) is Command.STOP:
            self._fast_stop_at = time.monotonic()
            asyncio.ensure_future(self.stop("voice"))

    async def on_sentence(self, text: str) -> bool:
        """A finished sentence. True if handled here; False to pass it on to the AI."""
        command = classify(text)
        if command is Command.END:
            await self.end()
            return True
        if command is Command.STOP:
            if time.monotonic() - self._fast_stop_at > 6:  # not the end of a stop already handled
                await self.stop("voice")
            return True
        if command is Command.CONTINUE and self._paused():
            await self.resume()
            return True
        if self.gate.pending is not None:
            if command is Command.YES and not self._readback_heard:
                self.say("Let me read it to the end first.")
                self._say_readback(self.gate.pending.readback)
            else:
                self._answer(text)
            return True
        if self._paused():
            self.say("The task is paused. " + NEXT_STEP)
            return True
        if self.task is None or not self.task.running:
            self.task = Task(text)  # a new request; otherwise a correction to the current one
            self._write("task_started")
        return False

    async def on_key(self, key: str) -> None:
        """A key or button in the web client."""
        if key == "stop":
            await self.stop("key")
        elif key == "resume":
            await self.resume()
        elif key in ("approve", "decline"):
            self._answer("yes" if key == "approve" else "no")

    def on_idle(self) -> None:
        """The AI has finished its turn. A task with nothing pending is done."""
        if self.task is not None and self.task.state is State.WORKING and not self._busy():
            self.task.move(State.DONE)
            self._write("task_done")

    async def end(self) -> None:
        """End the session by voice, with no AI involved. Nothing new starts, a waiting
        approval is dropped, and a send already going through is allowed to finish."""
        task = self.task
        settled = True
        if task is not None and task.running:
            task.move(State.PAUSING)
            self._interrupt()
            self.gate.withdraw()
            settled = await self._settle()
            task.move(State.PAUSED)
        self._write("session_ended")
        goodbye = "Ending the session."
        if not settled:
            goodbye += " A send was still going through."
        goodbye += " Goodbye."
        if self.end_session is not None:
            await self.end_session(goodbye)
        else:
            self.say(goodbye)

    def _answer(self, text: str) -> None:
        """Pass a reply to the waiting action. A no is acknowledged here, in code: a spoken
        reply can interrupt the AI's turn, and LiveKit then drops the AI's own answer."""
        action = self.gate.pending
        if self.gate.answer(text) and action is not None and classify(text) is Command.NO:
            self.say(
                "Okay, I didn't send it."
                if action.kind == "send_email"
                else "Okay, I didn't add it."
            )

    # ---- stop and continue ---------------------------------------------------------

    async def stop(self, source: str) -> None:
        """Block new actions, say so at once, then confirm the pause and what finished (FR8)."""
        task = self.task
        if task is None or not task.running:
            if self._paused():
                self.say("Already paused. " + NEXT_STEP)
            elif time.monotonic() - self._fast_stop_at > 6:
                self.say("Nothing is running right now.")
            return
        self._write("stop_heard", source=source)
        withdrawn = self.gate.pending
        task.move(State.PAUSING)  # from here no tool will start anything new
        self._write("blocked")
        self._interrupt()
        self.gate.withdraw()
        self.say("Pausing work.", interruptible=False)
        self._write("acknowledged")
        settled = await self._settle()
        task.move(State.PAUSED)
        self._write("paused")
        report = ["Paused.", self._work_report(task)]
        if withdrawn is not None:
            report.append(f"Not done: {withdrawn.kind.replace('_', ' ')}.")
        if not settled:
            report.append("A send is still going through; I'll tell you how it ends.")
        self.say(" ".join([*report, NEXT_STEP]))

    async def resume(self) -> None:
        if not self._paused():
            self.say("There's nothing paused to continue.")
            return
        assert self.task is not None
        self.task.move(State.WORKING)
        self._write("resumed")
        self.say("Continuing.")
        self._carry_on(resume_note(self.task))

    # ---- speech ---------------------------------------------------------------------

    def say(self, text: str, interruptible: bool = True) -> None:
        self._say(text, interruptible)

    def _say_readback(self, text: str) -> None:
        """Read an action back. A spoken yes counts only once this has played to the end."""
        handle = self._say(text, True)
        self._readback_heard = handle is None  # no handle: typed or tests, shown at once
        if handle is not None:
            handle.add_done_callback(self._readback_done)

    def _readback_done(self, handle: Any) -> None:
        if not handle.interrupted:
            self._readback_heard = True

    # ---- helpers --------------------------------------------------------------------

    def _paused(self) -> bool:
        return self.task is not None and self.task.state in (State.PAUSING, State.PAUSED)

    def _writing(self) -> bool:
        return self.tools is not None and self.tools.writing is not None

    def _busy(self) -> bool:
        return self._writing() or (self.tools is not None and self.tools.calls > 0)

    async def _settle(self) -> bool:
        """Wait for a send already in progress. True if nothing is left in progress."""
        if not self._writing():
            return True
        try:
            await asyncio.wait_for(asyncio.shield(self.tools.writing), SETTLE_SECONDS)
        except TimeoutError:
            return False
        self.tools.writing = None
        return True

    @staticmethod
    def _work_report(task: Task) -> str:
        if not task.done_work:
            return "Nothing has been sent or changed."
        return "Done so far: " + "; ".join(task.done_work) + "."

    def _write(self, event: str, **fields: Any) -> None:
        if self._log is not None:
            self._log.write(event, **fields)
