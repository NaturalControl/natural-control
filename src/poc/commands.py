"""Control words: stop, continue, end the session, yes and no.

Matched as plain text, with no AI involved, so a stop can't be slowed down or argued with
(FR3), and a yes is always an explicit answer (FR9). Anything else is OTHER: a request, an
answer or a correction, which goes to the agent.
"""

from __future__ import annotations

import re
from enum import Enum


class Command(Enum):
    STOP = "stop"
    CONTINUE = "continue"
    END = "end"  # end the session
    YES = "yes"
    NO = "no"
    OTHER = "other"


PHRASES = {
    Command.STOP: {"stop", "stop working", "stop the task", "pause", "wait", "hold on"},
    Command.CONTINUE: {"continue", "resume", "carry on", "keep going", "go on"},
    # The whole sentence must be one of these, so "say goodbye to Alex" is not an end.
    Command.END: {
        "end session",
        "end the session",
        "close the session",
        "stop the session",
        "end call",
        "end the call",
        "hang up",
        "goodbye",
        "good bye",
        "bye",
    },
    Command.NO: {"no", "nope", "no thanks", "don't", "do not", "don't send it", "not yet"},
}

# A yes is any short run of these words that starts with one of YES_STARTS:
# "yes", "yes send it", "okay go ahead". "Yes but change Friday" is not a yes.
YES_STARTS = {"yes", "yeah", "yep", "sure", "okay", "ok", "send", "add", "go", "do", "approve"}
YES_WORDS = YES_STARTS | {"it", "ahead", "please", "that"}

FILLERS = {"um", "uh", "so", "well", "just", "please", "now", "thanks"}


def normalize(text: str) -> list[str]:
    """Lower-case words with punctuation and leading or trailing filler words removed."""
    words = re.sub(r"[^a-z' ]+", " ", text.lower().replace("’", "'")).split()
    while words and words[0] in FILLERS:
        words.pop(0)
    while words and words[-1] in FILLERS:
        words.pop()
    return words


def classify(text: str) -> Command:
    """What a sentence asks the system to do."""
    words = normalize(text)
    sentence = " ".join(words)
    if "stop working" in sentence:  # pauses even inside a longer sentence
        return Command.STOP
    for command, phrases in PHRASES.items():
        if sentence in phrases:
            return command
    if words and words[0] in YES_STARTS and all(w in YES_WORDS for w in words):
        return Command.YES
    return Command.OTHER
