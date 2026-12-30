import threading
import time

import pytest
import models
from board import Board
from contracts import Task


def wait_for(board, task, state):
    for _ in range(300):
        if board.get(task)["status"] == state:
            return
        time.sleep(.01)
    pytest.fail(f"{task} did not reach {state}")


@pytest.mark.parametrize("success", [True, False])
def test_graph(tmp_path, monkeypatch, success):
    release = threading.Event()
    calls = []

    def work(prompt):
        goal = prompt.splitlines()[-1]
        calls.append(goal)
        if goal == "first":
            assert release.wait(4)
            return "ok" if success else ""
        return "ok"

    monkeypatch.setattr(models, "complete", work)
    path = tmp_path/"db"
    b = Board(path, 2, None)
    try:
        first = b.submit("first")
        child = b.submit_task(Task(goal="child", depends_on=[first]))
        last = b.submit_task(Task(goal="last", depends_on=[child]))
        other = b.submit("other")
        wait_for(b, other, "done")
        assert b.get(child)["status"] == "queued"
        assert b.get(last)["status"] == "queued"
        release.set()
        wait_for(b, last, "done" if success else "blocked")
        assert calls.count("first") == (1 if success else 2)
        assert calls.count("child") == int(success)
    finally:
        release.set()
        b.close()
    previous = calls.copy()
    Board(path, 2, None).close()
    assert calls == previous
