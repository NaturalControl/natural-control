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
    "REAL_ACCOUNTS",
    "COMPOSIO_API_KEY",
    "COMPOSIO_USER_ID",
]


def test_defaults_need_no_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """With nothing set, the demo runs offline with no rehearsal delays."""
    for name in NAMES:
        monkeypatch.delenv(name, raising=False)
    s = load()
    assert s.model and s.fallback_model and s.speech_to_text and s.text_to_speech
    assert not s.real_websites and not s.real_accounts
    assert s.send_delay == 0 and s.read_delay == 0
    assert s.composio_user_id == "natural-control-dev"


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


def test_real_accounts_turn_on_and_the_key_is_never_printed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("REAL_ACCOUNTS", "1")
    monkeypatch.setenv("COMPOSIO_API_KEY", "ak_secret_value")
    s = load()
    assert s.real_accounts and s.composio_api_key == "ak_secret_value"
    assert "ak_secret_value" not in repr(s)
