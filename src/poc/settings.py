"""Settings: which keys and models to use, read from the environment.

Key values are never printed or logged.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Settings:
    model: str  # the AI model, through OpenRouter
    fallback_model: str  # used if the first model is unavailable
    speech_to_text: str  # LiveKit Inference model ids
    text_to_speech: str
    real_websites: bool  # False: every address shows the made-up conference page
    send_delay: float  # seconds a send takes, to rehearse a stop during a send
    read_delay: float  # seconds the made-up website takes, to rehearse a stop mid-read
    reasoning: str = "none"  # the model's hidden thinking: none, minimal, low, medium, high
    real_accounts: bool = False  # False: the made-up inbox and calendar in accounts.py
    composio_user_id: str = "natural-control-dev"  # who the Google account is connected under
    composio_api_key: str = field(default="", repr=False)  # never shown when printed


def load() -> Settings:
    env = os.environ
    return Settings(
        model=env.get("AGENT_MODEL", "moonshotai/kimi-k3.1-pro"),
        fallback_model=env.get("AGENT_FALLBACK_MODEL", "deepseek/deepseek-v4.1-flash"),
        speech_to_text=env.get("VOICE_STT", "deepgram/flux-general-en"),
        text_to_speech=env.get("VOICE_TTS", "cartesia/sonic-3"),
        real_websites=env.get("REAL_WEBSITES", "").lower() in ("1", "true", "yes"),
        send_delay=float(env.get("SEND_DELAY", "0")),
        read_delay=float(env.get("READ_DELAY", "0")),
        reasoning=env.get("AGENT_REASONING", "none"),
        real_accounts=env.get("REAL_ACCOUNTS", "").lower() in ("1", "true", "yes"),
        composio_user_id=env.get("COMPOSIO_USER_ID") or "natural-control-dev",
        composio_api_key=env.get("COMPOSIO_API_KEY", ""),
    )
