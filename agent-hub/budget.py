import time
import threading
from contextlib import contextmanager

_local = threading.local()


@contextmanager
def active(stop, deadline):
    _local.stop, _local.deadline = stop, deadline
    try:
        yield
    finally:
        _local.stop = None


def check():
    stop = getattr(_local, "stop", None)
    if stop and (stop.is_set() or time.monotonic() >= _local.deadline):
        raise TimeoutError("Task stopped or expired")


def reserve(db, task, limits):
    """Reserve a model call transactionally before starting the request."""
    check()
    daily = limits.get("daily_calls")
    if daily is not None:
        used = db.execute("""SELECT count(*) FROM events
            WHERE state='model_call' AND at>=date('now')""").fetchone()[0]
        if used >= daily:
            raise PermissionError("Daily model limit reached")
    # No invoiced usage is reported by the CLI. Reject metered budgets without a bound.
    if "monthly_usd" in limits:
        raise PermissionError("Metered provider accounting required")
    db.execute("INSERT INTO events(id,state) VALUES(?,'model_call')", (task,))

