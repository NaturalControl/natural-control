"""The action gate: a send or create waits here until the user says yes (FR9, ADR 0001).

Reads never come through here; they just run. A write calls `ask()`, which reads the exact
details back and waits. The user's reply arrives through `answer()`. If the user stops,
`withdraw()` ends the wait and nothing is done.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum

from poc.commands import Command, classify
from poc.task import State, Task


@dataclass(frozen=True)
class Action:
    """One write, with the exact details the user approves."""

    kind: str  # "send_email" or "add_event"
    details: dict[str, str]
    readback: str  # what is read to the user, ending with the question


class Answer(Enum):
    YES = "yes"
    NO = "no"
    CHANGE = "change"  # the user asked for different details
    WITHDRAWN = "withdrawn"  # stopped before answering


@dataclass(frozen=True)
class Decision:
    answer: Answer
    note: str = ""  # the user's words, when they asked for a change


class Gate:
    def __init__(self, say: Callable[[str], None]) -> None:
        self._say = say
        self.pending: Action | None = None
        self._reply: asyncio.Future[Decision] | None = None

    async def ask(self, task: Task, action: Action) -> Decision:
        """Read the action back and wait for the user's decision."""
        if not task.running:
            return Decision(Answer.WITHDRAWN)  # nothing new happens while paused (FR8)
        task.move(State.AWAITING_APPROVAL)
        self.pending = action
        self._reply = asyncio.get_running_loop().create_future()
        self._say(action.readback)
        try:
            decision = await self._reply
        finally:
            self.pending, self._reply = None, None
        if decision.answer is Answer.YES:
            task.move(State.EXECUTING)
        elif decision.answer is not Answer.WITHDRAWN:
            task.move(State.WORKING)
        return decision

    def answer(self, text: str) -> bool:
        """Pass the user's reply to the waiting action. False if nothing is waiting."""
        if self._reply is None or self._reply.done():
            return False
        command = classify(text)
        if command is Command.YES:
            self._reply.set_result(Decision(Answer.YES))
        elif command is Command.NO:
            self._reply.set_result(Decision(Answer.NO))
        else:
            self._reply.set_result(Decision(Answer.CHANGE, note=text))
        return True

    def withdraw(self) -> None:
        """Drop the waiting action, if any. Called on stop."""
        if self._reply is not None and not self._reply.done():
            self._reply.set_result(Decision(Answer.WITHDRAWN))
