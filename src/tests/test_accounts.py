import asyncio

from poc.accounts import demo_calendar, demo_inbox


def test_two_people_called_alex_chen_force_a_clarifying_question() -> None:
    """Task A turns on the agent having to ask which Alex Chen."""
    assert len(demo_inbox().search("alex chen")) == 2


def test_a_sent_email_is_found_in_sent() -> None:
    """Risk 2: the send is confirmed, not assumed."""
    inbox = demo_inbox()
    to, subject = "alex.chen@harbourdesign.example", "Re: design review"
    email_id = asyncio.run(inbox.send(to, subject, "Monday at 2 works."))
    assert inbox.in_sent(email_id, to, subject)


def test_an_added_event_is_found_on_the_calendar() -> None:
    """Risk 2: the calendar event is confirmed too."""
    calendar = demo_calendar()
    event_id = asyncio.run(
        calendar.add("Harbour Conference", "2026-11-21T09:00", "2026-11-21T17:00", "Harbour Hall")
    )
    assert calendar.find(event_id) is not None
