"""Real Gmail and Calendar (Composio), with Composio replaced by a fake: no keys needed.

The key property (Risk 2): nothing reaches Gmail or the calendar without the user's yes,
even though the real accounts can really send.
"""

import asyncio
from typing import Any

import pytest

from poc.real_accounts import AccountError, Apps, RealCalendar, RealInbox
from poc.supervisor import Supervisor
from poc.task import State
from poc.tools import PAUSED, UNTRUSTED, Tools

LUCAS = "lucas@example.com"


class FakeComposio:
    """Answers the Composio tools the adapter uses, and records every call."""

    def __init__(self, fail: str = "") -> None:
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self.fail = fail

    def tools(self) -> list[str]:
        return [tool for tool, _ in self.calls]

    def execute(self, tool: str, args: dict[str, Any]) -> dict[str, Any]:
        self.calls.append((tool, args))
        if tool == self.fail:
            raise AccountError(f"{tool} failed")
        if tool == "GMAIL_FETCH_EMAILS":
            message = {
                "messageId": "m1",
                "sender": "Lucas DeBoer <lucas@example.com>",
                "subject": "Demo tomorrow",
                "messageText": "Can you confirm you're presenting? " + "x" * 5000,
            }
            return {"successful": True, "data": {"messages": [message]}}
        if tool == "GMAIL_SEND_EMAIL":
            return {"successful": True, "data": {"id": "sent-1"}}
        if tool == "GMAIL_FETCH_MESSAGE_BY_MESSAGE_ID":
            sent = next(a for t, a in self.calls if t == "GMAIL_SEND_EMAIL")
            data = {"labelIds": ["SENT"], "to": sent["recipient_email"], "subject": sent["subject"]}
            return {"successful": True, "data": data}
        if tool == "GOOGLECALENDAR_CREATE_EVENT":
            return {"successful": True, "data": {"response_data": {"id": "ev-1"}}}
        if tool == "GOOGLECALENDAR_EVENTS_GET":
            event = {
                "id": args["event_id"],
                "summary": "PyCon",
                "start": {"dateTime": "2027-05-14T09:00:00-04:00"},
                "end": {"dateTime": "2027-05-14T17:00:00-04:00"},
            }
            return {"successful": True, "data": event}
        return {"successful": False, "data": {}}


class Rig:
    """The real-account classes wired to the gate exactly as voice.py wires them."""

    def __init__(self, fail: str = "") -> None:
        self.google = FakeComposio(fail)
        self.apps = Apps(self.google.execute)
        self.spoken: list[str] = []

        def say(text: str, interruptible: bool = True) -> None:
            self.spoken.append(text)

        async def read_site(url: str, question: str) -> str:
            return ""

        self.sup = Supervisor(say, lambda: None, lambda note: None)
        self.tools = Tools(
            RealInbox(self.apps),
            RealCalendar(self.apps),
            read_site,
            self.sup.gate,
            lambda: self.sup.task,
            self.sup.say,
        )
        self.sup.tools = self.tools
        self.apps.allow_write = lambda: (
            self.tools.writing is not None and not self.tools.writing.done()
        )

    async def hear(self, text: str) -> bool:
        handled = await self.sup.on_sentence(text)
        await asyncio.sleep(0.01)
        return handled


def test_search_gives_the_ai_sender_subject_and_a_trimmed_body() -> None:
    async def scenario() -> None:
        r = Rig()
        await r.hear("Check my inbox for emails from Lucas.")
        found = await r.tools.search_email("from:lucas")
        assert found.startswith(UNTRUSTED)
        assert "Lucas DeBoer" in found and "Demo tomorrow" in found
        assert len(found) < 2500  # the long body is cut down
        assert r.google.calls[0] == (
            "GMAIL_FETCH_EMAILS",
            {"query": "from:lucas", "max_results": 5, "include_payload": True, "verbose": True},
        )

    asyncio.run(scenario())


def test_an_empty_search_lists_the_inbox() -> None:
    google = FakeComposio()
    inbox = RealInbox(Apps(google.execute))
    inbox.search("")
    assert google.calls[0][1]["query"] == "in:inbox"


def test_a_send_outside_the_gate_is_refused_before_reaching_gmail() -> None:
    """The second check: code that skips the gate still can't send."""
    google = FakeComposio()
    inbox = RealInbox(Apps(google.execute))
    with pytest.raises(AccountError, match="refused"):
        asyncio.run(inbox.send(LUCAS, "Hi", "Not approved."))
    calendar = RealCalendar(Apps(google.execute))
    with pytest.raises(AccountError, match="refused"):
        asyncio.run(calendar.add("X", "2027-01-01T09:00", "2027-01-01T10:00", ""))
    assert google.calls == []


def test_no_sends_nothing_and_yes_sends_exactly_the_approved_email() -> None:
    async def scenario() -> None:
        r = Rig()
        await r.hear("Reply to Lucas and say I'm presenting.")

        declined = asyncio.create_task(r.tools.send_email(LUCAS, "Re: Demo", "I'm presenting."))
        await asyncio.sleep(0.01)
        assert r.sup.task is not None and r.sup.task.state is State.AWAITING_APPROVAL
        assert await r.hear("no")
        assert "said no" in await declined
        assert "GMAIL_SEND_EMAIL" not in r.google.tools()

        approved = asyncio.create_task(r.tools.send_email(LUCAS, "Re: Demo", "I'm presenting."))
        await asyncio.sleep(0.01)
        assert await r.hear("yes")
        assert (await approved).startswith("DONE AND CONFIRMED.")
        sends = [a for t, a in r.google.calls if t == "GMAIL_SEND_EMAIL"]
        assert sends == [
            {
                "recipient_email": LUCAS,
                "subject": "Re: Demo",
                "body": "I'm presenting.",
                "include_signature": False,
            }
        ]
        assert r.google.tools()[-1] == "GMAIL_FETCH_MESSAGE_BY_MESSAGE_ID"  # checked in Sent
        assert r.tools.writing is None  # writes are locked again afterwards

    asyncio.run(scenario())


def test_stop_while_waiting_for_approval_sends_nothing() -> None:
    async def scenario() -> None:
        r = Rig()
        await r.hear("Reply to Lucas.")
        sending = asyncio.create_task(r.tools.send_email(LUCAS, "Re", "Sure."))
        await asyncio.sleep(0.01)
        await r.sup.stop("voice")
        assert await sending == PAUSED
        assert await r.hear("yes")  # a yes after the pause approves nothing
        assert "GMAIL_SEND_EMAIL" not in r.google.tools()

    asyncio.run(scenario())


def test_yes_adds_the_event_with_no_invitations_and_checks_it() -> None:
    async def scenario() -> None:
        r = Rig()
        await r.hear("Add PyCon to my calendar.")
        adding = asyncio.create_task(
            r.tools.add_event("PyCon", "2027-05-14T09:00", "2027-05-14T17:00", "Long Beach")
        )
        await asyncio.sleep(0.01)
        assert "GOOGLECALENDAR_CREATE_EVENT" not in r.google.tools()
        assert await r.hear("yes")
        assert (await adding).startswith("DONE AND CONFIRMED.")
        [create] = [a for t, a in r.google.calls if t == "GOOGLECALENDAR_CREATE_EVENT"]
        assert create["summary"] == "PyCon" and create["start_datetime"] == "2027-05-14T09:00"
        assert (create["event_duration_hour"], create["event_duration_minutes"]) == (8, 0)
        assert create["location"] == "Long Beach"
        assert create["send_updates"] == "none" and create["create_meeting_room"] is False

    asyncio.run(scenario())


def test_a_failed_send_is_reported_as_unknown_not_retried() -> None:
    async def scenario() -> None:
        r = Rig(fail="GMAIL_SEND_EMAIL")
        await r.hear("Reply to Lucas.")
        sending = asyncio.create_task(r.tools.send_email(LUCAS, "Re", "Sure."))
        await asyncio.sleep(0.01)
        assert await r.hear("yes")
        assert (await sending).startswith("OUTCOME UNKNOWN")
        assert r.sup.task is not None and r.sup.task.state is State.WORKING
        assert r.sup.task.done_work[-1].endswith("but I couldn't confirm it")

    asyncio.run(scenario())


def test_an_email_is_only_confirmed_if_gmail_has_it_in_sent() -> None:
    def inbox_answering(data: dict[str, Any]) -> RealInbox:
        return RealInbox(Apps(lambda tool, args: {"successful": True, "data": data}))

    good = {"labelIds": ["SENT"], "to": LUCAS, "subject": "Re: Demo"}
    assert inbox_answering(good).in_sent("id", LUCAS, "Re: Demo")
    assert not inbox_answering({**good, "labelIds": ["DRAFT"]}).in_sent("id", LUCAS, "Re: Demo")
    assert not inbox_answering(good).in_sent("id", "curtis@example.com", "Re: Demo")
    assert not inbox_answering(good).in_sent("", LUCAS, "Re: Demo")


def test_the_assistant_is_told_which_account_it_uses() -> None:
    """Asked "which email is this?", the AI must know, not guess."""
    from poc.ai import account_note

    google = FakeComposio()
    google.execute = lambda tool, args: {  # type: ignore[method-assign]
        "successful": True,
        "data": {"emailAddress": "test.account@gmail.com"},
    }
    inbox = RealInbox(Apps(google.execute))
    assert inbox.address() == "test.account@gmail.com"
    assert "test.account@gmail.com" in account_note(inbox.address())
    assert "made-up" in account_note("")
