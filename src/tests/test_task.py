import pytest

from poc.task import State, Task


def test_new_task_is_working_and_running() -> None:
    task = Task("reply to Alex")
    assert task.state is State.WORKING
    assert task.running


def test_a_send_is_only_reachable_through_approval() -> None:
    """Risk 2: nothing executes without passing through approval."""
    task = Task("reply to Alex")
    with pytest.raises(ValueError):
        task.move(State.EXECUTING)
    task.move(State.AWAITING_APPROVAL)
    task.move(State.EXECUTING)


def test_stop_blocks_new_actions_then_continue_resumes() -> None:
    """Risk 3: after a stop nothing new happens until continue."""
    task = Task("compare the tickets")
    task.move(State.PAUSING)
    assert not task.running
    task.move(State.PAUSED)
    assert not task.running
    task.move(State.WORKING)
    assert task.running


def test_finished_tasks_cannot_move() -> None:
    task = Task("reply to Alex")
    task.move(State.DONE)
    assert not task.running
    with pytest.raises(ValueError):
        task.move(State.WORKING)
