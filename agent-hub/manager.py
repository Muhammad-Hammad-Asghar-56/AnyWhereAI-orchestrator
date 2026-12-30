from contracts import Task


def ordered(tasks, registry):
    """Validate a whole plan before inserting any of its nodes."""
    pending = {t.id:t for t in tasks}
    if not pending or len(pending) != len(tasks) or len(tasks) > 64:
        raise ValueError("Expected 1-64 distinct tasks")
    for t in tasks:
        if not isinstance(t, Task) or t.agent not in registry.agents:
            raise ValueError("Invalid task or agent")
        if t.parent_id or t.source or t.event:
            raise ValueError("Plan nodes must be local children")
        name, sep, _ = t.goal.removeprefix(t.agent + ":").strip().partition(":")
        if sep and any(name in a[2] for a in registry.agents.values()):
            registry.skill(t.agent, name)
    result, done = [], set()
    while pending:
        ready = [t for t in pending.values() if set(t.depends_on) <= done]
        if not ready:
            raise ValueError("Cyclic or missing dependencies")
        for task in ready:
            result.append(pending.pop(task.id))
            done.add(task.id)
    return result

