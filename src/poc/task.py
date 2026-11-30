"""The task and its state (SRS S.9, simplified for the POC).

A task can only move between states along the arrows in ALLOWED. Anything else is a bug,
so it raises an error instead of being ignored. Cancellation is not part of the POC
(Development Plan, "Not addressed by the POC"), so there is no Cancelled state.
"""

from __future__ import annotations

from enum import Enum


class State(Enum):
    WORKING = "Working"
    AWAITING_APPROVAL = "AwaitingApproval"
    EXECUTING = "Executing"
    PAUSING = "Pausing"
    PAUSED = "Paused"
    DONE = "Done"


RUNNING = {State.WORKING, State.AWAITING_APPROVAL, State.EXECUTING}

ALLOWED: dict[State, set[State]] = {
    State.WORKING: {State.AWAITING_APPROVAL, State.PAUSING, State.DONE},
    State.AWAITING_APPROVAL: {State.EXECUTING, State.WORKING, State.PAUSING},
    State.EXECUTING: {State.WORKING, State.PAUSING},
    State.PAUSING: {State.PAUSED},
    State.PAUSED: {State.WORKING},
    State.DONE: set(),
}


class Task:
    def __init__(self, request: str) -> None:
        self.request = request
        self.state = State.WORKING
        # track what's finished, so a "continue" doesn't repeat it (Risk 3)
        self.done_work: list[str] = []  

    @property
    def running(self) -> bool:
        """True while the task may take new actions. False once stopped or finished."""
        return self.state in RUNNING

    def move(self, new: State) -> None:
        """Change state, or raise ValueError if that move isn't allowed."""
        if new not in ALLOWED[self.state]:
            raise ValueError(f"a task can't go from {self.state.value} to {new.value}")
        self.state = new
