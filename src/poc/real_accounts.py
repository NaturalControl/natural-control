"""Real mail and calendar: Gmail and Google Calendar through Composio.

Same functions as the made-up `Inbox` and `Calendar` in `accounts.py`, so the tools and the
gate don't change. Turned on with REAL_ACCOUNTS=1; needs the `accounts` extra and a Google
test account connected once:

    uv run --extra accounts --env-file .env.local python -m poc.real_accounts

Second check behind the gate: a send or create is refused unless an approved write is in
progress (`allow_write`), so a code path that skipped the gate still can't send anything.
"""

from __future__ import annotations

import asyncio
import subprocess
import sys
import time
from collections.abc import Callable, Mapping
from datetime import datetime
from typing import Any

from poc.accounts import Email, Event

TIMEZONE = "America/Toronto"
TOOLKIT_VERSIONS = {"gmail": "20261105_00", "googlecalendar": "20261103_00"}
WRITE_TOOLS = frozenset({"GMAIL_SEND_EMAIL", "GOOGLECALENDAR_CREATE_EVENT"})
MAX_EMAILS = 5
MAX_BODY = 2000  # characters of each email given to the AI

Execute = Callable[[str, dict[str, Any]], Mapping[str, Any]]


class AccountError(Exception):
    """Composio refused or failed. The message never includes email content."""


class Apps:
    """Runs Composio tools for one connected Google account."""

    def __init__(self, execute: Execute) -> None:
        self._execute = execute
        self.allow_write: Callable[[], bool] = lambda: False  # set by voice.py

    def run(self, tool: str, args: dict[str, Any]) -> Mapping[str, Any]:
        if tool in WRITE_TOOLS and not self.allow_write():
            raise AccountError(f"{tool} refused: no approved send or add is in progress")
        result = dict(self._execute(tool, args))
        if not result.get("successful", False):
            raise AccountError(f"{tool} failed")
        data = result.get("data") or {}
        return data if isinstance(data, Mapping) else {}


def _email(message: Mapping[str, Any]) -> Email:
    return Email(
        str(message.get("messageId") or message.get("id") or ""),
        str(message.get("sender") or ""),
        str(message.get("subject") or ""),
        str(message.get("messageText") or "")[:MAX_BODY],
    )


class RealInbox:
    def __init__(self, apps: Apps) -> None:
        self._apps = apps

    def address(self) -> str:
        """The connected Gmail address, so the assistant can say which account it uses."""
        return str(self._apps.run("GMAIL_GET_PROFILE", {}).get("emailAddress") or "")

    def search(self, query: str) -> list[Email]:
        """Gmail search, newest first. An empty query lists the inbox."""
        data = self._apps.run(
            "GMAIL_FETCH_EMAILS",
            {
                "query": query or "in:inbox",
                "max_results": MAX_EMAILS,
                "include_payload": True,
                "verbose": True,
            },
        )
        return [_email(m) for m in data.get("messages") or []]

    async def send(self, to: str, subject: str, body: str) -> str:
        """Send exactly the approved email (no signature added). Returns its id."""
        args = {"recipient_email": to, "subject": subject, "body": body}
        data = await asyncio.to_thread(
            self._apps.run, "GMAIL_SEND_EMAIL", {**args, "include_signature": False}
        )
        found = data.get("response_data") or data
        return str(found.get("id") or found.get("messageId") or "")

    def in_sent(self, email_id: str, to: str, subject: str) -> bool:
        """Look the email up again: it must be in Sent, to that address, with that subject."""
        if not email_id:
            return False
        try:
            data = self._apps.run(
                "GMAIL_FETCH_MESSAGE_BY_MESSAGE_ID", {"message_id": email_id, "format": "full"}
            )
        except AccountError:
            return False
        return (
            "SENT" in (data.get("labelIds") or [])
            and to.lower() in str(data.get("to") or "").lower()
            and str(data.get("subject") or "").strip().lower() == subject.strip().lower()
        )


class RealCalendar:
    def __init__(self, apps: Apps) -> None:
        self._apps = apps

    async def add(self, title: str, start: str, end: str, place: str) -> str:
        """Add exactly the approved event, with no invitations or Meet link. Returns its id."""
        length = datetime.fromisoformat(end) - datetime.fromisoformat(start)
        minutes = max(int(length.total_seconds() // 60), 0)
        args: dict[str, Any] = {
            "summary": title,
            "start_datetime": start,
            "event_duration_hour": minutes // 60,
            "event_duration_minutes": minutes % 60,
            "timezone": TIMEZONE,
            "create_meeting_room": False,
            "send_updates": "none",
            "exclude_organizer": True,
        }
        if place:
            args["location"] = place
        data = await asyncio.to_thread(self._apps.run, "GOOGLECALENDAR_CREATE_EVENT", args)
        created = data.get("response_data") or data
        return str(created.get("id") or "")

    def find(self, event_id: str) -> Event | None:
        """Look the event up again, to check it was really added."""
        if not event_id:
            return None
        try:
            data = self._apps.run(
                "GOOGLECALENDAR_EVENTS_GET", {"event_id": event_id, "time_zone": TIMEZONE}
            )
        except AccountError:
            return None
        found = data.get("response_data") or data
        if not found.get("id"):
            return None
        start, end = found.get("start") or {}, found.get("end") or {}
        return Event(
            str(found["id"]),
            str(found.get("summary") or ""),
            str(start.get("dateTime") or start.get("date") or ""),
            str(end.get("dateTime") or end.get("date") or ""),
            str(found.get("location") or ""),
        )


def connect(api_key: str, user_id: str) -> tuple[Apps, RealInbox, RealCalendar]:
    """The real inbox and calendar for the Google account connected under `user_id`."""
    if not api_key:
        raise AccountError("REAL_ACCOUNTS is on but COMPOSIO_API_KEY is empty")
    from composio import Composio  # imported here: optional extra

    composio: Any = Composio(api_key=api_key, toolkit_versions=TOOLKIT_VERSIONS)

    def execute(tool: str, args: dict[str, Any]) -> Mapping[str, Any]:
        try:
            return dict(composio.tools.execute(tool, args, user_id=user_id))
        except Exception as error:  # network or Composio failure: one error type for the tools
            raise AccountError(f"{tool} failed") from error

    apps = Apps(execute)
    return apps, RealInbox(apps), RealCalendar(apps)


def _connections(composio: Any, user_id: str) -> dict[str, str]:
    found: dict[str, str] = {}
    for account in composio.connected_accounts.list(user_ids=[user_id]).items:
        if found.get(account.toolkit.slug) != "ACTIVE":
            found[account.toolkit.slug] = account.status
    return found


def main() -> None:
    """Connect Gmail and Google Calendar once (opens a Google sign-in), then check a read."""
    from composio import Composio

    from poc import settings

    s = settings.load()
    if not s.composio_api_key:
        sys.exit("COMPOSIO_API_KEY is empty. Put a project key (starts with ak_) in .env.local.")
    composio: Any = Composio(api_key=s.composio_api_key)
    configs = {c.toolkit.slug: c.id for c in composio.auth_configs.list().items}
    status = _connections(composio, s.composio_user_id)
    for toolkit in ("gmail", "googlecalendar"):
        if status.get(toolkit) == "ACTIVE":
            print(f"{toolkit}: already connected")
            continue
        if toolkit not in configs:
            created = composio.auth_configs.create(toolkit, {"type": "use_composio_managed_auth"})
            configs[toolkit] = created.id
        request = composio.connected_accounts.link(s.composio_user_id, configs[toolkit])
        print(f"{toolkit}: sign in at {request.redirect_url}")
        subprocess.run(["open", request.redirect_url], check=False)
        deadline = time.monotonic() + 600
        while _connections(composio, s.composio_user_id).get(toolkit) != "ACTIVE":
            if time.monotonic() > deadline:
                sys.exit(f"{toolkit}: not connected in time. Run this again for a new link.")
            time.sleep(3)
        print(f"{toolkit}: connected")
    _, inbox, _ = connect(s.composio_api_key, s.composio_user_id)
    print(f"Read check: {len(inbox.search(''))} recent inbox emails found")


if __name__ == "__main__":
    main()
