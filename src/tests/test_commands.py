import pytest

from poc.commands import Command, classify


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Stop working.", Command.STOP),
        ("Okay, stop working now, I need to check something", Command.STOP),
        ("Pause", Command.STOP),
        ("Continue", Command.CONTINUE),
        ("Yes", Command.YES),
        ("Yes, send it.", Command.YES),
        ("Okay go ahead", Command.YES),
        ("No", Command.NO),
        ("Don't send it", Command.NO),
        ("Yes but change Friday to Monday", Command.OTHER),
        ("Change Friday to Monday", Command.OTHER),
        ("Reply to Alex Chen", Command.OTHER),
        ("", Command.OTHER),
    ],
)
def test_classify(text: str, expected: Command) -> None:
    assert classify(text) is expected
