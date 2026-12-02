"""The website reader: plain pages are downloaded and read as text; only a page that needs
JavaScript goes to the browser. No network: downloads and the browser are replaced."""

import asyncio

import pytest

from poc import web
from poc.settings import load
from poc.tools import Tools

EVENTS = """<html><head><title>Events</title><script>var x = "hidden";</script></head>
<body><nav><a href="/jobs">Jobs</a></nav>
<h1>Upcoming Events</h1>
<ul>
  <li><a href="/events/2248/">Python Camp Workshop</a> <time>10 Dec. 2026</time> Peshawar</li>
  <li><a href="https://pycon.tj/">PyCon Tajikistan 2026</a> <time>12 Dec. 2026</time></li>
</ul>
<p>{filler}</p>
<footer>Copyright</footer></body></html>"""


def events_page() -> str:
    return EVENTS.format(filler="More events are listed every week. " * 20)


def test_page_text_keeps_the_content_and_drops_scripts_and_navigation() -> None:
    text = web.page_text(events_page(), "https://www.python.org/events/")
    assert "Python Camp Workshop 10 Dec. 2026 Peshawar" in text
    assert "hidden" not in text and "Jobs" not in text and "Copyright" not in text


def test_page_text_lists_links_as_full_addresses() -> None:
    text = web.page_text(events_page(), "https://www.python.org/events/")
    assert "- Python Camp Workshop: https://www.python.org/events/2248/" in text
    assert "- PyCon Tajikistan 2026: https://pycon.tj/" in text


def test_a_page_with_almost_no_text_needs_the_browser() -> None:
    shell = '<html><body><div id="app"></div><script src="app.js"></script></body></html>'
    assert web.page_text(shell, "https://app.example/") == ""


def test_long_pages_are_cut_to_a_fixed_length() -> None:
    page = EVENTS.format(filler="word " * 10_000)
    assert len(web.page_text(page, "https://x.example/")) < web.MAX_TEXT + 5_000


def test_a_readable_page_never_opens_the_browser(monkeypatch: pytest.MonkeyPatch) -> None:
    async def download(url: str) -> str:
        return "Page text"

    async def browse(url: str, question: str, model: str) -> str:
        raise AssertionError("the browser should not be used")

    monkeypatch.setattr(web, "_download", download)
    monkeypatch.setattr(web, "_browse", browse)
    assert asyncio.run(web.read_website("https://x.example", "q", real=True)) == "Page text"


def test_a_javascript_page_falls_back_to_the_browser(monkeypatch: pytest.MonkeyPatch) -> None:
    async def download(url: str) -> str:
        return ""

    async def browse(url: str, question: str, model: str) -> str:
        return f"browser read {url}"

    monkeypatch.setattr(web, "_download", download)
    monkeypatch.setattr(web, "_browse", browse)
    result = asyncio.run(web.read_website("https://app.example", "q", real=True))
    assert result == "browser read https://app.example"


def test_the_model_thinks_only_if_asked(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("AGENT_REASONING", raising=False)
    assert load().reasoning == "none"
    monkeypatch.setenv("AGENT_REASONING", "low")
    assert load().reasoning == "low"


def test_the_readback_has_no_double_full_stop() -> None:
    spoken: list[str] = []

    class Gate:
        async def ask(self, task: object, action: object) -> object:
            spoken.append(action.readback)  # type: ignore[attr-defined]
            raise asyncio.CancelledError

    class Task:
        running = True

    tools = Tools(None, None, None, Gate(), lambda: Task(), spoken.append)  # type: ignore[arg-type]
    for body in ("The port works.", "Friday works for me. Best,"):
        with pytest.raises(asyncio.CancelledError):
            asyncio.run(tools.send_email("a@example.com", "Hi", body))
    assert spoken[0].endswith("Message: The port works. Should I send it?")
    assert spoken[1].endswith("Message: Friday works for me. Best. Should I send it?")
