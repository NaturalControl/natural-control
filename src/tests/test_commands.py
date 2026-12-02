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


@pytest.mark.parametrize(
    "text", ["End session.", "end the session", "Goodbye.", "Bye!", "Hang up.", "Um, end session"]
)
def test_ending_the_session_is_a_control_word(text: str) -> None:
    assert classify(text) is Command.END


@pytest.mark.parametrize(
    "text", ["Say goodbye to Alex in the email.", "When does the session end?", "bye for now Alex"]
)
def test_a_sentence_that_only_mentions_ending_is_not_an_end(text: str) -> None:
    assert classify(text) is not Command.END
