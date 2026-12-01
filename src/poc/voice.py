"""Voice: connects LiveKit to the supervisor.

LiveKit carries the audio, turns speech into text and text into speech, and runs the AI
model with our tools. Talking over the system stops its speech (FR2); that is LiveKit's own
behaviour. Run it from `src/` with
`uv run --extra voice --env-file .env.local python -m poc.voice dev`.
"""

from __future__ import annotations

import asyncio
import functools
from datetime import datetime
from pathlib import Path
from typing import Any

from livekit import rtc
from livekit.agents import AgentServer, AgentSession, JobContext, cli
from livekit.agents.voice import room_io

from poc import settings
from poc.accounts import demo_calendar, demo_inbox
from poc.ai import make_assistant, model
from poc.log import EventLog
from poc.supervisor import Supervisor
from poc.tools import Tools
from poc.web import read_website

server = AgentServer()


@server.rtc_session()
async def entrypoint(ctx: JobContext) -> None:
    s = settings.load()
    session: AgentSession[None] = AgentSession(
        stt=s.speech_to_text,
        tts=s.text_to_speech,
        llm=model(s.model, s.fallback_model),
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
    tools = Tools(
        demo_inbox(),
        demo_calendar(),
        functools.partial(read_website, real=s.real_websites, model=s.model, delay=s.read_delay),
        sup.gate,
        lambda: sup.task,
        sup.say,
    )
    sup.tools = tools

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
        agent=make_assistant(tools, sup.on_sentence),
        room=ctx.room,
        room_options=room_io.RoomOptions(
            text_input=room_io.TextInputOptions(text_input_cb=on_text)
        ),
    )
    await ctx.connect()
    asyncio.ensure_future(watch(ctx.room, session, sup, tools))
    sup.say("Natural Control is ready. What would you like to do?")


async def watch(room: rtc.Room, session: AgentSession[None], sup: Supervisor, tools: Tools) -> None:
    """Every 0.1 s: show the task state in the web client (the `task_state` attribute), and
    mark the task finished once the AI, the tools and the speech have been quiet for 2 s."""
    shown, quiet_since = "", 0.0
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
        state = sup.task.state.value if sup.task is not None else ""
        if state != shown:
            shown = state
            await room.local_participant.set_attributes({"task_state": state})
        await asyncio.sleep(0.1)


if __name__ == "__main__":
    cli.run_app(server)
