from pathlib import Path

from poc.log import EventLog, stop_timings


def test_stop_timings(tmp_path: Path) -> None:
    log = EventLog(tmp_path / "session.jsonl")
    for event in ("stop_heard", "blocked", "acknowledged", "paused"):
        log.write(event)
    [row] = stop_timings(log.path)
    assert 0 <= row["blocked"] <= row["acknowledged"] <= row["paused"]
