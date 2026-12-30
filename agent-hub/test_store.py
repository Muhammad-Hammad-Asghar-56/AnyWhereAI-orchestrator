import sqlite3
from contextlib import closing

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

import main
import store
from board import Board
from contracts import Task


@pytest.mark.parametrize("invalid", [
    {"goal": "   "}, {"goal": "x"*16001}, {"source": {"channel": "C"}},
    {"id": "self", "depends_on": ["self"]}, {"depends_on": ["a","a"]},
    {"success_criteria": [{"id": "1", "check": ""}]}, {"unexpected": True},
])
def test_invalid(invalid):
    with pytest.raises(ValidationError):
        Task.model_validate({"goal":"example", **invalid})


def test_legacy(tmp_path):
    path = tmp_path / "legacy.db"
    with closing(sqlite3.connect(path)) as db:
        db.executescript("""
        CREATE TABLE tasks(id TEXT PRIMARY KEY,event TEXT UNIQUE,source TEXT,goal TEXT,
          status TEXT,answer TEXT,attempts INTEGER DEFAULT 0,delivery TEXT DEFAULT 'pending');
        CREATE TABLE events(id TEXT,state TEXT,at TEXT DEFAULT CURRENT_TIMESTAMP);
        INSERT INTO tasks VALUES('old','evt','{}','ping','done','pong',1,'local');
        INSERT INTO events(id,state) VALUES('old','done');
        """)
    with closing(store.connect(path)) as db, db:
        store.insert_task(db, Task(id="child",goal="review",parent_id="old",depends_on=["old"]))
    with closing(store.connect(path)) as db:
        assert db.execute("SELECT summary FROM results").fetchone()[0] == "pong"
        assert db.execute("SELECT count(*) FROM events").fetchone()[0] == 2
        assert tuple(db.execute("SELECT * FROM task_deps").fetchone()) == ("child","old")
        assert not db.execute("PRAGMA foreign_key_check").fetchall()


def test_api(tmp_path, monkeypatch):
    monkeypatch.setenv("HUB_TOKEN","test-only")
    b = Board(tmp_path/"db",1,None)
    monkeypatch.setattr(main,"board",b,raising=False)
    t = b.submit("ping",event="e")
    assert b.submit("ping",event="e") == t
    with b.db:
        store.insert_task(b.db,Task(id="waiting",goal="wait"))
    client = TestClient(main.app)
    try:
        assert client.get("/tasks/"+t).status_code == 401
        assert client.post("/tasks/waiting/cancel").status_code == 401
        client.headers["Authorization"] = "Bearer test-only"
        assert client.get("/tasks/"+t).json()["result"]["summary"] == "pong"
        assert client.post("/tasks",json={"goal":"ping"}).status_code == 403
        assert client.post("/tasks/waiting/cancel").json()["cancelled"]
        assert client.get("/tasks/waiting").json()["status"] == "cancelled"
    finally:
        client.close()
        b.pool.shutdown()
        b.db.close()
