import asyncio

from poc.gate import Action, Answer, Gate
from poc.task import State, Task

SEND = Action("send_email", {"to": "alex@example.test"}, "Email to Alex. Should I send it?")


def run_with_reply(reply: str | None) -> tuple[Answer, Task, list[str]]:
    """Ask for approval, then answer with `reply` (or withdraw if None)."""
    spoken: list[str] = []
    gate, task = Gate(spoken.append), Task("reply to Alex")

    async def scenario() -> Answer:
        waiting = asyncio.create_task(gate.ask(task, SEND))
        await asyncio.sleep(0)
        assert task.state is State.AWAITING_APPROVAL
        if reply is None:
            task.move(State.PAUSING)
            gate.withdraw()
        else:
            assert gate.answer(reply)
        return (await waiting).answer

    return asyncio.run(scenario()), task, spoken


def test_reads_back_and_waits_for_yes() -> None:
    answer, task, spoken = run_with_reply("Yes, send it.")
    assert spoken == [SEND.readback]
    assert answer is Answer.YES
    assert task.state is State.EXECUTING


def test_no_goes_back_to_working() -> None:
    answer, task, _ = run_with_reply("No")
    assert answer is Answer.NO
    assert task.state is State.WORKING


def test_anything_else_is_a_change() -> None:
    answer, task, _ = run_with_reply("Change Friday to Monday")
    assert answer is Answer.CHANGE
    assert task.state is State.WORKING


def test_stop_withdraws_the_pending_action() -> None:
    answer, task, _ = run_with_reply(None)
    assert answer is Answer.WITHDRAWN
    assert task.state is State.PAUSING


def test_nothing_is_asked_while_paused() -> None:
    gate, task = Gate(lambda _: None), Task("reply to Alex")
    task.move(State.PAUSING)
    assert asyncio.run(gate.ask(task, SEND)).answer is Answer.WITHDRAWN


def test_answer_without_a_pending_action_is_ignored() -> None:
    assert not Gate(lambda _: None).answer("yes")
