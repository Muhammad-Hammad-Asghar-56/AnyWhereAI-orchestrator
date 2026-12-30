import json
import hashlib


def setup(db):
    db.execute("CREATE TABLE IF NOT EXISTS control(key TEXT PRIMARY KEY,value INTEGER)")
    db.execute("""CREATE TABLE IF NOT EXISTS approvals(
      task TEXT PRIMARY KEY REFERENCES tasks(id), owner TEXT, action TEXT,
      fingerprint TEXT, approved INTEGER DEFAULT 0)""")


def fingerprint(row):
    return hashlib.sha256(json.dumps([row["goal"], row["spec"], row["source"]],
                                     sort_keys=True).encode()).hexdigest()


def park(db, row, owner, action):
    db.execute("INSERT INTO approvals(task,owner,action,fingerprint) VALUES(?,?,?,?)",
               (row["id"],owner,action,fingerprint(row)))
    db.execute("UPDATE tasks SET status='waiting_confirm' WHERE id=?", (row["id"],))
    db.execute("INSERT INTO events(id,state) VALUES(?,'waiting_confirm')",(row["id"],))


def approve(db, row, owner):
    if not row or not owner or row["status"] != "waiting_confirm":
        return False
    changed = db.execute("""UPDATE approvals SET approved=1
       WHERE task=? AND owner=? AND fingerprint=? AND approved=0""",
       (row["id"],owner,fingerprint(row))).rowcount
    if changed:
        db.execute("UPDATE tasks SET status='queued' WHERE id=?", (row["id"],))
        db.execute("INSERT INTO events(id,state) VALUES(?,'approved')",(row["id"],))
    return bool(changed)

