"""Event log: one JSON line per event, and stop timings from it (NFR3).

Events record what happened, never what was said or written (no email text, no speech).
Each line has a monotonic time in seconds, so a clock change can't distort a measurement.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any


class EventLog:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path

    def write(self, event: str, **fields: Any) -> None:
        line = {"event": event, "t": round(time.monotonic(), 4), **fields}
        with self.path.open("a", encoding="utf-8") as file:
            file.write(json.dumps(line) + "\n")


def stop_timings(path: Path) -> list[dict[str, float]]:
    """For each stop: milliseconds until new actions were blocked, the acknowledgment
    started, and the pause was confirmed. NFR3 asks for these separately."""
    events = [json.loads(line) for line in path.read_text().splitlines() if line]
    rows = []
    for i, event in enumerate(events):
        if event["event"] != "stop_heard":
            continue
        later = events[i + 1 :]
        row = {"blocked": -1.0, "acknowledged": -1.0, "paused": -1.0}
        for name in row:
            match = next((e for e in later if e["event"] == name), None)
            if match is not None:
                row[name] = round((match["t"] - event["t"]) * 1000, 1)
        rows.append(row)
    return rows
