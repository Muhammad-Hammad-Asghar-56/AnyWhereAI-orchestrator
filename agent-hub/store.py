"""Versioned migration from the original unversioned task board."""
import json
import sqlite3

from contracts import Result, Task


def connect(path):
    db = sqlite3.connect(path, check_same_thread=False)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    try:
        with db:
            db.execute("BEGIN IMMEDIATE")
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version > 1:
                raise RuntimeError("Database requires a newer Agent Hub")
            if version == 0:
                migrate(db)
                db.execute("PRAGMA user_version=1")
        return db
    except Exception:
        db.close()
        raise


def migrate(db):
    db.execute("""CREATE TABLE IF NOT EXISTS tasks(
        id TEXT PRIMARY KEY, event TEXT UNIQUE, source TEXT, goal TEXT,
        status TEXT, answer TEXT, attempts INTEGER DEFAULT 0, delivery TEXT DEFAULT 'pending')""")
    db.execute("""CREATE TABLE IF NOT EXISTS events(
        id TEXT, state TEXT, at TEXT DEFAULT CURRENT_TIMESTAMP)""")
    db.execute("ALTER TABLE tasks ADD COLUMN parent_id TEXT REFERENCES tasks(id)")
    db.execute("ALTER TABLE tasks ADD COLUMN spec TEXT NOT NULL DEFAULT '{}'")
    db.execute("ALTER TABLE events ADD COLUMN payload TEXT NOT NULL DEFAULT '{}'")
    db.execute("""CREATE TABLE task_deps(
        task_id TEXT REFERENCES tasks(id) NOT NULL,
        depends_on_id TEXT REFERENCES tasks(id) NOT NULL,
        PRIMARY KEY(task_id, depends_on_id), CHECK(task_id <> depends_on_id))""")
    db.execute("""CREATE TABLE results(
        task_id TEXT PRIMARY KEY REFERENCES tasks(id), summary TEXT NOT NULL,
        artifacts TEXT NOT NULL DEFAULT '{}', evidence TEXT NOT NULL DEFAULT '[]')""")
    db.execute("""INSERT INTO results(task_id,summary)
                  SELECT id,answer FROM tasks WHERE answer IS NOT NULL""")
    db.execute("CREATE INDEX events_by_task ON events(id)")
    db.execute("CREATE INDEX tasks_by_status ON tasks(status)")


def insert_task(db, task: Task):
    spec = task.model_dump_json(include={"agent", "inputs", "success_criteria", "max_attempts"})
    src = task.source.model_dump_json(exclude_none=True) if task.source else "{}"
    db.execute("""INSERT INTO tasks(id,event,source,goal,status,parent_id,spec)
                  VALUES(?,?,?,?,'queued',?,?)""",
               (task.id, task.event, src, task.goal, task.parent_id, spec))
    db.executemany("INSERT INTO task_deps VALUES(?,?)",
                   [(task.id, dep) for dep in task.depends_on])
    db.execute("INSERT INTO events(id,state) VALUES(?,'queued')", (task.id,))


def save_result(db, result: Result):
    db.execute("""INSERT INTO results(task_id,summary,artifacts,evidence) VALUES(?,?,?,?)
                  ON CONFLICT(task_id) DO UPDATE SET summary=excluded.summary,
                  artifacts=excluded.artifacts,evidence=excluded.evidence""",
               (result.task_id, result.summary, json.dumps(result.artifacts), json.dumps(result.evidence)))
