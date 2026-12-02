"""Both demo tasks, driven step by step without the AI or LiveKit.

The test plays the AI's part by calling the tools directly, and the user's part by passing
sentences to the supervisor.
"""

import asyncio
from pathlib import Path
from typing import Any

from poc.accounts import demo_calendar, demo_inbox
from poc.log import EventLog, stop_timings
from poc.supervisor import Supervisor
from poc.task import State
from poc.tools import PAUSED, UNTRUSTED, Tools

ALEX = "alex.chen@harbourdesign.example"


class Handle:
    """Stands in for a LiveKit speech handle, so a test decides when speech finishes."""

    def __init__(self) -> None:
        self.interrupted = False
        self.callbacks: list[Any] = []

    def add_done_callback(self, callback: Any) -> None:
        self.callbacks.append(callback)

    def finish(self) -> None:
        for callback in self.callbacks:
            callback(self)


class Rig:
    def __init__(self, *, read_delay: float = 0, handles: bool = False):
        self.spoken: list[str] = []
        self.notes: list[str] = []
        self.handles: list[Handle] = []
        self.inbox = demo_inbox()

        def say(text: str, interruptible: bool = True) -> Handle | None:
            self.spoken.append(text)
            if handles:
                self.handles.append(Handle())
                return self.handles[-1]
            return None

        async def read_site(url: str, question: str) -> str:
            await asyncio.sleep(read_delay)
            return "Standard $180 with lunch. Student $60, no lunch."

        self.sup = Supervisor(say, lambda: None, self.notes.append)
        self.tools = Tools(
            self.inbox,
            demo_calendar(),
            read_site,
            self.sup.gate,
            lambda: self.sup.task,
            self.sup.say,
        )
        self.sup.tools = self.tools
        self.tools.carry_on = self.notes.append

    async def hear(self, text: str) -> bool:
        handled = await self.sup.on_sentence(text)
        await asyncio.sleep(0.01)
        return handled

    def state(self) -> State:
        assert self.sup.task is not None
        return self.sup.task.state


def test_task_a_clarify_correct_approve_send() -> None:
    async def scenario() -> None:
        r = Rig()
        assert not await r.hear("Reply to Alex Chen's invitation and say Friday at 2 works.")
        found = await r.tools.search_email("alex chen")
        assert found.startswith(UNTRUSTED) and found.count("Alex Chen") == 2

        first = asyncio.create_task(
            r.tools.send_email(ALEX, "Re: design review", "Friday at 2 works.")
        )
        await asyncio.sleep(0.01)
        assert r.state() is State.AWAITING_APPROVAL
        assert r.spoken[-1].endswith("Should I send it?") and "Friday" in r.spoken[-1]
        assert await r.hear("Change Friday to Monday.")
        assert "wants a change" in await first and r.inbox.sent == []

        second = asyncio.create_task(
            r.tools.send_email(ALEX, "Re: design review", "Monday at 2 works.")
        )
        await asyncio.sleep(0.01)
        assert await r.hear("Yes, send it.")
        assert (await second).startswith("DONE AND CONFIRMED.")
        assert [e.body for e in r.inbox.sent] == ["Monday at 2 works."]

        r.sup.on_idle()
        assert r.state() is State.DONE

    asyncio.run(scenario())


def test_task_b_stop_during_the_read_then_continue(tmp_path: Path) -> None:
    async def scenario() -> None:
        r = Rig(read_delay=0.2)
        r.sup._log = EventLog(tmp_path / "log.jsonl")
        await r.hear("Compare the ticket options on the conference site.")
        reading = asyncio.create_task(r.tools.read_website("https://example.test", "tickets"))
        await asyncio.sleep(0.05)

        await r.sup.stop("voice")
        assert r.state() is State.PAUSED
        assert "Pausing work." in r.spoken
        assert r.spoken[-1].startswith("Paused. Nothing has been sent or changed.")
        assert await r.tools.search_email("alex") == PAUSED  # nothing new while paused
        await reading

        assert await r.hear("continue")
        assert r.state() is State.WORKING
        assert "Nothing has been sent or changed." in r.notes[-1]

        [timing] = stop_timings(tmp_path / "log.jsonl")
        assert 0 <= timing["blocked"] <= timing["acknowledged"] <= timing["paused"]

    asyncio.run(scenario())


def test_stop_while_waiting_for_approval_withdraws_it() -> None:
    async def scenario() -> None:
        r = Rig()
        await r.hear("Reply to Alex.")
        sending = asyncio.create_task(r.tools.send_email(ALEX, "Re", "Friday works."))
        await asyncio.sleep(0.01)
        await r.sup.stop("key")
        assert await sending == PAUSED
        assert r.inbox.sent == []
        assert "Not done: send email." in r.spoken[-1]

        assert await r.hear("yes")  # an old yes after the pause approves nothing
        assert r.inbox.sent == []

    asyncio.run(scenario())


def test_spoken_yes_counts_only_after_the_read_back_finished() -> None:
    async def scenario() -> None:
        r = Rig(handles=True)
        await r.hear("Reply to Alex.")
        sending = asyncio.create_task(r.tools.send_email(ALEX, "Re", "Friday works."))
        await asyncio.sleep(0.01)

        assert await r.hear("okay")  # said over the read-back
        assert r.inbox.sent == [] and "Let me read it to the end first." in r.spoken

        r.handles[-1].finish()  # the repeated read-back played to the end
        await r.hear("yes")
        assert (await sending).startswith("DONE AND CONFIRMED.")

    asyncio.run(scenario())


def test_approve_key_works_while_the_read_back_plays() -> None:
    async def scenario() -> None:
        r = Rig(handles=True)
        await r.hear("Reply to Alex.")
        sending = asyncio.create_task(r.tools.send_email(ALEX, "Re", "Friday works."))
        await asyncio.sleep(0.01)
        await r.sup.on_key("approve")
        assert (await sending).startswith("DONE AND CONFIRMED.")

    asyncio.run(scenario())


def test_while_paused_other_requests_wait_for_continue_or_cancel() -> None:
    async def scenario() -> None:
        r = Rig()
        await r.hear("Reply to Alex.")
        await r.sup.stop("voice")
        assert await r.hear("What's on my calendar?")
        assert r.spoken[-1].startswith("The task is paused.")

    asyncio.run(scenario())


def test_event_times_are_read_back_as_spoken_words() -> None:
    from poc.tools import spoken_time

    assert spoken_time("2026-11-21T09:00") == "Saturday, November 21 at 9:00 AM"
    assert spoken_time("2026-11-21T17:00", date=False) == "5:00 PM"


def test_yes_and_no_are_answered_in_code_not_left_to_the_ai() -> None:
    """A spoken reply can interrupt the AI's turn, and LiveKit then drops the AI's answer, so
    the outcome of an approval is said by the system itself."""

    async def scenario() -> None:
        r = Rig()
        await r.hear("Reply to Alex.")
        declined = asyncio.create_task(r.tools.send_email(ALEX, "Re", "Friday works."))
        await asyncio.sleep(0.01)
        await r.hear("no")
        assert r.spoken[-1] == "Okay, I didn't send it."
        assert "said no" in await declined and r.inbox.sent == []

        approved = asyncio.create_task(r.tools.send_email(ALEX, "Re", "Friday works."))
        await asyncio.sleep(0.01)
        await r.hear("yes")
        await approved
        assert r.spoken[-1] == f"Email to {ALEX} sent."

    asyncio.run(scenario())


def test_yes_still_adds_and_confirms_when_livekit_cancels_the_waiting_tool() -> None:
    """What happened by voice: the user's "Add it." interrupted the AI's turn and LiveKit
    cancelled the tool that was waiting for the answer. The add must still finish and be
    confirmed out loud."""

    async def scenario() -> None:
        r = Rig()
        await r.hear("Add the workshop to my calendar.")
        adding = asyncio.create_task(
            r.tools.add_event("Python Camp Workshop", "2026-12-10T09:00", "2026-12-10T17:00", "")
        )
        await asyncio.sleep(0.01)
        await r.sup.on_sentence("Add it.")  # the answer arrives ...
        adding.cancel()  # ... and LiveKit cancels the interrupted turn's tool at once
        await asyncio.sleep(0.05)
        assert r.spoken[-1] == "Python Camp Workshop added to the calendar."
        r.sup.on_idle()
        assert r.state() is State.DONE

    asyncio.run(scenario())


def test_yes_still_counts_if_the_tool_was_cancelled_before_the_answer() -> None:
    """The other order: LiveKit cancels the tool as soon as the user starts speaking, and
    the words "yes" are recognised a moment later. The approval is still waiting for them."""

    async def scenario() -> None:
        r = Rig()
        await r.hear("Reply to Alex.")
        sending = asyncio.create_task(r.tools.send_email(ALEX, "Re", "Friday works."))
        await asyncio.sleep(0.01)
        sending.cancel()  # the user started speaking
        await asyncio.sleep(0.01)
        assert r.sup.gate.pending is not None  # still waiting for the answer
        await r.hear("yes")
        await asyncio.sleep(0.05)
        assert [e.body for e in r.inbox.sent] == ["Friday works."]
        assert r.spoken[-1] == f"Email to {ALEX} sent."

    asyncio.run(scenario())


def test_a_change_reaches_the_ai_even_if_its_turn_was_cancelled() -> None:
    async def scenario() -> None:
        r = Rig()
        await r.hear("Reply to Alex.")
        sending = asyncio.create_task(r.tools.send_email(ALEX, "Re", "Friday works."))
        await asyncio.sleep(0.01)
        sending.cancel()
        await r.hear("Change Friday to Monday.")
        await asyncio.sleep(0.01)
        assert r.inbox.sent == []
        assert "Change Friday to Monday." in r.notes[-1]  # passed to the AI to act on

    asyncio.run(scenario())


def test_continue_tells_the_ai_not_to_start_over() -> None:
    """After a stop mid-answer, continue must not redo the reading or repeat what was said."""

    async def scenario() -> None:
        r = Rig()
        await r.hear("List the next three events on python.org.")
        await r.sup.stop("voice")
        assert await r.hear("continue")
        note = r.notes[-1]
        assert "don't redo steps that finished" in note
        assert "without repeating it" in note
        assert "Nothing has been sent or changed." in note

    asyncio.run(scenario())


def test_ending_the_session_by_voice_drops_a_waiting_approval_and_closes() -> None:
    """ "End session" is handled in code: nothing waiting is sent, then the room is closed."""

    async def scenario() -> None:
        r = Rig()
        closed: list[str] = []

        async def end_session(goodbye: str) -> None:
            closed.append(goodbye)

        r.sup.end_session = end_session
        await r.hear("Reply to Alex.")
        sending = asyncio.create_task(r.tools.send_email(ALEX, "Re", "Friday works."))
        await asyncio.sleep(0.01)
        assert await r.hear("End session.")
        assert await sending == PAUSED
        assert await r.hear("yes")  # nothing is waiting any more
        assert r.inbox.sent == []
        assert closed == ["Ending the session. Goodbye."]

    asyncio.run(scenario())
