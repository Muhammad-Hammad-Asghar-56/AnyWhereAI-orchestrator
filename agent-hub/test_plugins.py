import shutil
import time
from unittest.mock import Mock

import pytest
import models
from board import Board
from contracts import Task, Criterion
from registry import Registry


@pytest.fixture
def plugins(tmp_path):
    for name in ("agents","skills"):
        shutil.copytree(models.ROOT / name, tmp_path / name)
    return Registry(tmp_path)


@pytest.fixture
def board(tmp_path,plugins):
    b = Board(tmp_path/"board.db", 2, None, plugins)
    yield b
    b.close()


def finished(b,t):
    for _ in range(400):
        r = b.get(t)
        if r["status"] in ("done","blocked","failed","cancelled"):
            return r
        time.sleep(.01)
    pytest.fail("Worker did not finish")


def test_new_agent(board, tmp_path, monkeypatch):
    folder = tmp_path/"agents"/"research"
    folder.mkdir()
    (folder/"agent.yaml").write_text("name: research\nrole: Compare\nprompt: prompt.md\npermissions: {}")
    (folder/"prompt.md").write_text("Check supplied sources.")
    assert "research" in board.command("reload agents")
    call = Mock(return_value="answer")
    monkeypatch.setattr(models,"complete",call)
    assert finished(board,board.submit("research: compare"))["status"] == "done"
    assert call.call_args.args[0].startswith("Check supplied sources.")
    with pytest.raises(PermissionError):
        board.registry.skill("research","word-count")


@pytest.mark.parametrize("file,value",[
    ("tests/cases.json","[]"),("tests/cases.json",'[{"input":{"text":"x"},"output":{}}]'),
    ("upstream.yaml","executor: hub.words\nversion: latest"),("schema.json","{}")])
def test_disabled(plugins,tmp_path,file,value):
    (tmp_path/"skills"/"word-count"/file).write_text(value)
    plugins.reload()
    assert "manager" in plugins.disabled and "manager" not in plugins.agents
    assert "development" in plugins.agents


@pytest.mark.parametrize("grant",["commands: [whoami]", "paths: [../]", "secrets: [HUB_TOKEN]", "network: all"])
def test_capabilities(plugins,tmp_path,grant):
    file = tmp_path/"agents"/"automation"/"agent.yaml"
    file.write_text(file.read_text().split("permissions:")[0]+"permissions: {"+grant+"}")
    plugins.reload()
    assert "automation" in plugins.disabled


def test_script_and_graph(board,monkeypatch):
    call = Mock(return_value="unexpected")
    monkeypatch.setattr(models,"complete",call)
    a = Task(id="a",goal="word-count: three short words")
    b = Task(id="b",goal="ping",depends_on=["a"])
    with pytest.raises(ValueError):
        board.submit_plan([b,a.model_copy(update={"depends_on":("b",)})])
    assert board.get("a") is None
    ids = board.submit_plan([b,a])
    assert finished(board,"b")["status"]=="done"
    assert [r["answer"] for r in board.summary(ids)] == ["3 words","pong"]
    call.assert_not_called()


def test_gates(board):
    task=board.submit_task(Task(goal="ping"),approval_owner="U")
    assert board.get(task)["status"]=="waiting_confirm"
    assert board.command("confirm "+task,"other")=="No matching approval"
    assert board.command("confirm "+task,"U")=="Approved"
    assert finished(board,task)["answer"]=="pong"
    assert board.command("confirm "+task,"U")=="No matching approval"
    second=board.submit_task(Task(goal="ping"),approval_owner="U")
    with board.db:
        board.db.execute("UPDATE tasks SET goal='different' WHERE id=?",(second,))
    assert board.command("confirm "+second,"U")=="No matching approval"


def test_pause(tmp_path):
    file=tmp_path/"db"
    b=Board(file,1,None)
    b.command("stop all")
    b.close()
    b=Board(file,1,None)
    try:
        with pytest.raises(RuntimeError):
            b.submit("ping")
        b.command("resume")
        assert b.get(b.submit("ping"))["answer"]=="pong"
    finally:
        b.close()


def test_verification(board,monkeypatch):
    call=Mock(side_effect=["wrong","wrong","wrong","right"])
    monkeypatch.setattr(models,"complete",call)
    def attempt():
        return finished(board,board.submit_task(Task(goal="example",success_criteria=[
            Criterion(id="c",check="equals",args={"value":"right"})])))
    failed=attempt()
    assert failed["status"]=="failed" and failed["attempts"]==2
    good=attempt()
    assert good["status"]=="done" and good["result"]["evidence"][0]["passed"]


def test_budget(board,monkeypatch):
    monkeypatch.setattr(models,"settings",lambda:{"limits":{"daily_calls":1}})
    call=Mock(return_value="response")
    monkeypatch.setattr(models,"complete",call)
    assert finished(board,board.submit("first"))["status"]=="done"
    assert finished(board,board.submit("second"))["status"]=="failed"
    call.assert_called_once()

