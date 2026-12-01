import pytest

from poc.settings import load

NAMES = [
    "AGENT_MODEL",
    "AGENT_FALLBACK_MODEL",
    "VOICE_STT",
    "VOICE_TTS",
    "REAL_WEBSITES",
    "SEND_DELAY",
    "READ_DELAY",
]


def test_defaults_need_no_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """With nothing set, the demo runs offline with no rehearsal delays."""
    for name in NAMES:
        monkeypatch.delenv(name, raising=False)
    s = load()
    assert s.model and s.fallback_model and s.speech_to_text and s.text_to_speech
    assert not s.real_websites
    assert s.send_delay == 0 and s.read_delay == 0


def test_environment_overrides_the_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AGENT_MODEL", "some/model")
    monkeypatch.setenv("REAL_WEBSITES", "true")
    monkeypatch.setenv("SEND_DELAY", "0.5")
    monkeypatch.setenv("READ_DELAY", "12")
    s = load()
    assert s.model == "some/model"
    assert s.real_websites
    assert s.send_delay == 0.5 and s.read_delay == 12


@pytest.mark.parametrize("value", ["", "0", "false", "no"])
def test_real_websites_stays_off_unless_turned_on(
    monkeypatch: pytest.MonkeyPatch, value: str
) -> None:
    monkeypatch.setenv("REAL_WEBSITES", value)
    assert not load().real_websites
