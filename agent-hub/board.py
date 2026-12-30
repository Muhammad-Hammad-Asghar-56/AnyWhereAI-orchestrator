import threading, json
from concurrent.futures import ThreadPoolExecutor
from contracts import Task, Result
import store
import runner
import time
import budget
import models
import manager
import gates
import router
from registry import Registry
from verify import verify

class Board:
    def __init__(self, path, limit, deliver, registry=None):
        self.registry = registry or Registry()
        self.db = store.connect(path)
        self.lock = threading.RLock()
        self.pool = ThreadPoolExecutor(limit)
        self.deliver = deliver
        self.limit = limit
        self.closing = False
        self.active = {}
        with self.db:
            gates.setup(self.db)
            self.paused = bool(self.db.execute("SELECT 1 FROM control WHERE key='paused' AND value=1").fetchone())
            self.db.execute("INSERT INTO events(id,state) SELECT id,'interrupted' FROM tasks WHERE status='running'")
            self.db.execute("UPDATE tasks SET status='queued' WHERE status='running'")
        self.dispatch()

    def dispatch(self, inline=None):
        with self.lock:
            if self.closing or self.paused:
                return
            with self.db:
                self.db.execute("BEGIN IMMEDIATE")
                ready = runner.claim(self.db, self.limit)
            for task in ready:
                if task != inline:
                    self.pool.submit(self.run, task)
        if inline in ready:
            self.run(inline)

    def close(self):
        with self.lock:
            self.closing = True
        self.pool.shutdown()
        self.db.close()

    def get(self, task):
        with self.lock:
            row = self.db.execute("SELECT * FROM tasks WHERE id=?",(task,)).fetchone()
            if not row:
                return None
            item = dict(row)
            item["spec"] = json.loads(item["spec"])
            item["depends_on"] = [r[0] for r in self.db.execute(
                "SELECT depends_on_id FROM task_deps WHERE task_id=?", (task,))]
            result = self.db.execute("SELECT * FROM results WHERE task_id=?", (task,)).fetchone()
            item["result"] = None if not result else dict(result, artifacts=json.loads(result["artifacts"]),
                                                          evidence=json.loads(result["evidence"]))
            return item

    def submit(self, goal, source=None, event=None):
        record = Task(goal=goal, source=source, event=event)
        return self.submit_task(router.resolve(self.registry, record))

    def submit_plan(self, tasks):
        ordered = manager.ordered(tasks, self.registry)
        with self.lock, self.db:
            if self.closing or self.paused:
                raise RuntimeError("Hub unavailable")
            for record in ordered:
                store.insert_task(self.db, record)
        self.dispatch()
        return [t.id for t in ordered]

    def summary(self, ids):
        with self.lock:
            return [{"id":t,"status":row["status"],"answer":row["answer"]}
                    for t in ids for row in [self.get(t)]]

    def submit_task(self, record: Task, *, approval_owner=None):
        task, event = record.id, record.event
        with self.lock, self.db:
            if self.closing:
                raise RuntimeError("Board shutting down")
            if self.paused:
                raise RuntimeError("Hub paused")
            if record.agent not in self.registry.agents:
                raise ValueError("Unknown or disabled agent")
            if event and (row := self.db.execute("SELECT id FROM tasks WHERE event=?",(event,)).fetchone()):
                return row[0]
            store.insert_task(self.db, record)
            if approval_owner:
                gates.park(self.db, self.get(task), approval_owner, record.goal)
        self.dispatch(task if record.goal == "ping" else None)
        return task

    def change(self, task, state, answer=None, evidence=()):
        with self.lock, self.db:
            if not self.db.execute("UPDATE tasks SET status=?,answer=? WHERE id=? AND status IN ('queued','running','waiting_confirm')",
                                   (state,answer,task)).rowcount:
                return False
            if state in ("done", "failed"):
                store.save_result(self.db, Result(task_id=task,summary=answer,evidence=evidence))
            self.db.execute("INSERT INTO events(id,state) VALUES(?,?)",(task,state))
            if state == "cancelled" and task in self.active:
                self.active[task].set()
        if state == "cancelled":
            self.dispatch()
        return True

    def command(self, text, sender=None):
        with self.lock:
            if text == "reload agents":
                self.registry.reload()
                return self.command("agents")
            if text == "agents":
                return "Enabled: " + ", ".join(self.registry.agents) + " | Disabled: " + ", ".join(self.registry.disabled)
            if text == "resume":
                with self.db:
                    self.db.execute("DELETE FROM control WHERE key='paused'")
                self.paused = False
                self.dispatch()
                return "Resumed"
            if text.startswith("confirm "):
                with self.db:
                    ok = gates.approve(self.db, self.get(text[8:].strip()), sender)
                if ok:
                    self.dispatch()
                return "Approved" if ok else "No matching approval"
            if text == "status":
                return "\n".join(f"{r[0]} {r[1]}" for r in self.db.execute(
                    "SELECT id,status FROM tasks ORDER BY rowid DESC LIMIT 8")) or "No tasks"
            if text.startswith("cancel "):
                return "Cancelled" if self.change(text[7:].strip(),"cancelled") else "No active match"
            if text == "stop all":
                with self.db:
                    self.db.execute("INSERT OR REPLACE INTO control VALUES('paused',1)")
                    self.db.execute("""INSERT INTO events(id,state) SELECT id,'cancelled'
                                       FROM tasks WHERE status IN ('queued','running','waiting_confirm')""")
                    self.db.execute("UPDATE tasks SET status='cancelled' WHERE status IN ('queued','running','waiting_confirm')")
                self.paused = True
                for token in self.active.values():
                    token.set()
                return "Paused. Pending results cancelled."
            if self.paused:
                return "Hub paused. Send resume."
            if text == "ping":
                return "pong"

    def run(self, task):
        token = threading.Event()
        with self.lock:
            self.active[task] = token
        try:
            limits = models.settings().get("limits", {})
            with budget.active(token, time.monotonic()+limits.get("seconds",150)):
                self.execute(task, limits)
        except Exception as exc:
            self.change(task,"failed",type(exc).__name__)
        finally:
            with self.lock:
                self.active.pop(task,None)
            self.dispatch()

    def execute(self, task, limits):
        def reserve():
            with self.lock, self.db:
                budget.reserve(self.db, task, limits)

        row = self.get(task)
        criteria = row["spec"].get("success_criteria", [])
        limit = min(limits.get("max_steps",3), row["spec"].get("max_attempts",3), 3 if criteria else 2)
        previous, feedback, evidence = None, "", []
        state, answer = "failed", "Model request failed. Check provider settings."
        for attempt in range(row["attempts"],limit):
            with self.lock, self.db:
                if self.get(task)["status"] != "running":
                    return
                self.db.execute("UPDATE tasks SET attempts=attempts+1 WHERE id=?",(task,))
            try:
                budget.check()
                result = router.respond(self.registry, row, reserve, feedback)
                budget.check()
                evidence = verify(criteria, result)
                with self.lock, self.db:
                    self.db.execute("INSERT INTO events(id,state,payload) VALUES(?,'verification',?)",
                                    (task, json.dumps(evidence)))
                failed = [r["id"] for r in evidence if not r["passed"]]
                if not failed:
                    state, answer = "done",result
                    break
                answer = "Verification failed. Review criteria " + ", ".join(failed)
                if previous == (failed, result):
                    break
                previous = failed, result
                feedback = "Correct the failed checks: " + json.dumps(criteria) + "\n"
            except (PermissionError, TimeoutError) as exc:
                answer = str(exc)
                break
            except Exception as exc:
                with self.lock, self.db:
                    self.db.execute("INSERT INTO events(id,state) VALUES(?,?)",(task,type(exc).__name__))
        if self.change(task,state,answer,evidence):
            source = json.loads(row["source"])
            delivery = "local"
            if source:
                try:
                    self.deliver(source,task,answer)
                    delivery = "sent"
                except Exception:
                    delivery = "failed"
            with self.lock, self.db:
                self.db.execute("UPDATE tasks SET delivery=? WHERE id=?",(delivery,task))

