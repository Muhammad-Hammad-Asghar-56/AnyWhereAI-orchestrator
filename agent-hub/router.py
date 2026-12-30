import models


def resolve(registry, record):
    name, sep, rest = record.goal.partition(":")
    if sep and name in registry.agents:
        return record.model_copy(update={"agent":name})
    if sep and name in registry.disabled:
        raise ValueError("Agent disabled")
    return record


def respond(registry, row, reserve, feedback=""):
    role = row["spec"].get("agent", "manager")
    agent, prompt, skills = registry.agents[role]
    goal = row["goal"].removeprefix(role + ":").strip()
    name, sep, text = goal.partition(":")
    if sep and name in skills:
        return registry.skill(role, name).run({"text":text.strip()})["summary"]
    if sep and any(name in entry[2] for entry in registry.agents.values()):
        raise PermissionError("Skill not granted")
    if goal == "ping":
        return "pong"
    reserve()
    request = prompt + " Never claim actions were executed.\n" + feedback + goal
    if agent.model == "inherit":
        return models.complete(request)
    return models.complete(request, dict(models.settings(), provider=agent.model))

