"""The tools must be readable by LiveKit. Skipped when the voice extra isn't installed (CI)."""

import pytest

from poc.accounts import demo_calendar, demo_inbox
from poc.ai import make_assistant
from poc.gate import Gate
from poc.tools import Tools


async def no_answer(text: str) -> bool:
    return False


def test_livekit_can_describe_every_tool_to_the_model() -> None:
    llm = pytest.importorskip("livekit.agents.llm")
    tools = Tools(demo_inbox(), demo_calendar(), None, Gate(print), lambda: None, print)  # type: ignore[arg-type]
    agent = make_assistant(tools, no_answer)
    names = set()
    for tool in agent.tools:  # type: ignore[attr-defined]
        llm.utils.build_strict_openai_schema(tool)  # raises if a parameter type can't be read
        names.add(tool.info.name)
    assert names == {"search_email", "read_website", "send_email", "add_event"}
