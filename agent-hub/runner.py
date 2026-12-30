"""Select work inside the board's SQLite write transaction."""


def claim(db, limit):
    while True:
        blocked = db.execute("""
            SELECT DISTINCT t.id FROM tasks t
            JOIN task_deps d ON d.task_id=t.id JOIN tasks p ON p.id=d.depends_on_id
            WHERE t.status='queued' AND p.status IN ('failed','cancelled','blocked')
        """).fetchall()
        if not blocked:
            break
        db.executemany("UPDATE tasks SET status='blocked' WHERE id=?", blocked)
        db.executemany("INSERT INTO events(id,state) VALUES(?,'blocked')", blocked)

    free = limit - db.execute("SELECT count(*) FROM tasks WHERE status='running'").fetchone()[0]
    ready = db.execute("""
        SELECT t.id FROM tasks t WHERE t.status='queued' AND NOT EXISTS (
            SELECT 1 FROM task_deps d JOIN tasks p ON p.id=d.depends_on_id
            WHERE d.task_id=t.id AND p.status <> 'done'
        ) ORDER BY t.rowid LIMIT ?
    """, (max(free,0),)).fetchall()
    db.executemany("UPDATE tasks SET status='running' WHERE id=?", ready)
    db.executemany("INSERT INTO events(id,state) VALUES(?,'running')", ready)
    return [row[0] for row in ready]
