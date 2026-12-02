"""Voice: connects LiveKit to the supervisor.

LiveKit carries the audio, turns speech into text and text into speech, and runs the AI
model with our tools. Talking over the system stops its speech (FR2); that is LiveKit's own
behaviour. Run it from `src/` with
`uv run --extra voice --env-file .env.local python -m poc.voice dev`.
"""

from __future__ import annotations

import asyncio
import contextlib
import functools
from datetime import datetime
from pathlib import Path
from typing import Any

from livekit import rtc
from livekit.agents import AgentServer, AgentSession, JobContext, cli
from livekit.agents.voice import room_io

from poc import settings
from poc.accounts import Calendar, Inbox, demo_calendar, demo_inbox
from poc.ai import make_assistant, model
from poc.log import EventLog
from poc.real_accounts import AccountError, RealCalendar, RealInbox, connect
from poc.supervisor import Supervisor
from poc.tools import Tools
from poc.web import read_website

STILL_WORKING_AFTER = 15.0  # seconds a tool runs before the user hears it's still going
STILL_WORKING_EVERY = 20.0


def preload(proc: Any) -> None:
    """Import the heavy libraries when the worker starts, not during a session: imported
    late, they froze the voice loop for 8 s on connecting and 14 s on the first website."""
    from livekit.plugins import openai  # noqa: F401

    with contextlib.suppress(ImportError):  # only with the browser extra
        import browser_use  # noqa: F401


# One process kept loaded and waiting, so a session doesn't wait for startup (9 s in dev).
server = AgentServer(setup_fnc=preload, num_idle_processes=1)


@server.rtc_session()
async def entrypoint(ctx: JobContext) -> None:
    s = settings.load()
    session: AgentSession[None] = AgentSession(
        stt=s.speech_to_text,
        tts=s.text_to_speech,
        llm=model(s.model, s.fallback_model, s.reasoning),
        # Don't start the AI's reply before the sentence is finished: the supervisor must see
        # every sentence first (a "yes" must reach the gate, not the AI).
        turn_handling={"preemptive_generation": {"enabled": False}},
    )
    log = EventLog(Path("logs") / f"session-{datetime.now():%Y%m%d-%H%M%S}.jsonl")

    def say(text: str, interruptible: bool = True) -> Any:
        return session.say(text, allow_interruptions=interruptible, add_to_chat_ctx=False)

    def carry_on(note: str) -> None:
        session.generate_reply(instructions=note)

    sup = Supervisor(say, lambda: session.interrupt(), carry_on, log)
    inbox: Inbox | RealInbox = demo_inbox()
    calendar: Calendar | RealCalendar = demo_calendar()
    account = ""  # the connected Gmail address, told to the AI
    if s.real_accounts:
        apps, inbox, calendar = connect(s.composio_api_key, s.composio_user_id)
        with contextlib.suppress(AccountError):
            account = await asyncio.to_thread(inbox.address)
        # Second check behind the gate: Composio only sends or creates while an approved
        # write is in progress.
        apps.allow_write = lambda: tools.writing is not None and not tools.writing.done()
    tools = Tools(
        inbox,
        calendar,
        functools.partial(read_website, real=s.real_websites, model=s.model, delay=s.read_delay),
        sup.gate,
        lambda: sup.task,
        sup.say,
    )
    sup.tools = tools

    async def end_session(goodbye: str) -> None:
        """Say goodbye, then close the room: the web client disconnects and its mic stops."""
        handle = session.say(goodbye, allow_interruptions=False, add_to_chat_ctx=False)
        await handle.wait_for_playout()
        await ctx.delete_room()

    sup.end_session = end_session
    tools.carry_on = carry_on

    @session.on("metrics_collected")
    def timing(event: Any) -> None:
        """How long the AI and the voice took, for finding what is slow. No content."""
        m = event.metrics
        fields = {
            k: round(v, 2)
            for k in ("ttft", "duration", "ttfb")
            if isinstance(v := getattr(m, k, None), float)
        }
        if fields:
            log.write("timing", kind=type(m).__name__, **fields)

    @session.on("user_input_transcribed")
    def heard(event: Any) -> None:
        if not event.is_final:
            sup.on_partial(event.transcript)

    @ctx.room.on("data_received")
    def key(packet: rtc.DataPacket) -> None:
        if packet.topic == "control":
            asyncio.ensure_future(sup.on_key(packet.data.decode(errors="ignore").strip()))

    async def typed(text: str) -> None:
        if not await sup.on_sentence(text):
            session.generate_reply(user_input=text)

    def on_text(_session: AgentSession[None], event: room_io.TextInputEvent) -> None:
        asyncio.ensure_future(typed(event.text))

    await session.start(
        agent=make_assistant(tools, sup.on_sentence, account),
        room=ctx.room,
        room_options=room_io.RoomOptions(
            text_input=room_io.TextInputOptions(text_input_cb=on_text)
        ),
    )
    await ctx.connect()
    asyncio.ensure_future(watch(ctx.room, session, sup, tools))
    sup.say("Natural Control is ready. What would you like to do?")


async def watch(room: rtc.Room, session: AgentSession[None], sup: Supervisor, tools: Tools) -> None:
    """Every 0.1 s: show the task state and any action waiting for approval in the web client
    (the `task_state` and `approval` attributes), mark the task finished once the AI, the
    tools and the speech have been quiet for 2 s, and say "Still working on it." during a
    long tool call."""
    shown: tuple[str, str] = ("", "")
    quiet_since, working_since, told_at = 0.0, 0.0, 0.0
    while True:
        busy = (
            tools.calls > 0
            or tools.thinking > 0
            or tools.writing is not None
            or session.current_speech is not None
            or sup.gate.pending is not None
        )
        now = asyncio.get_running_loop().time()
        if busy:
            quiet_since = 0.0
        elif not quiet_since:
            quiet_since = now
        if quiet_since and now - quiet_since > 2:
            sup.on_idle()
        # A long tool call with nothing said: tell the user it's still going.
        if tools.calls > 0 and sup.gate.pending is None:
            working_since = working_since or now
            if (
                now - working_since > STILL_WORKING_AFTER
                and now - told_at > STILL_WORKING_EVERY
                and session.current_speech is None
            ):
                sup.say("Still working on it.")
                told_at = now
        else:
            working_since = told_at = 0.0
        state = sup.task.state.value if sup.task is not None else ""
        # The exact details waiting for a yes, so the page can show them beside the buttons.
        approval = sup.gate.pending.readback if sup.gate.pending is not None else ""
        if (state, approval) != shown:
            shown = (state, approval)
            await room.local_participant.set_attributes({"task_state": state, "approval": approval})
        await asyncio.sleep(0.1)


if __name__ == "__main__":
    cli.run_app(server)
