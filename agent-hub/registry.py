from typing import Literal, Annotated
import yaml
from pydantic import StringConstraints
from contracts import Record, Text
from skill_base import Skill, read
from models import ROOT

Name = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9-]{0,62}$")]


class Permissions(Record):
    # The text-only executor has no host capabilities. Reject all additional grants.
    paths: tuple[()] = ()
    commands: tuple[()] = ()
    secrets: tuple[()] = ()
    network: Literal["none"] = "none"


class Agent(Record):
    name: Name
    role: Text
    prompt: Literal["prompt.md"]
    model: Literal["inherit", "codex", "gemini", "claude", "grok"] = "inherit"
    skills: tuple[Name, ...] = ()
    permissions: Permissions
    enabled: bool = True


class Registry:
    def __init__(self, root=ROOT):
        self.root = root
        self.reload()

    def reload(self):
        agents, disabled = {}, {}
        base = self.root / "agents"
        for folder in sorted(base.iterdir()):
            if not folder.is_dir():
                continue
            try:
                if folder.resolve().parent != base.resolve():
                    raise ValueError("External agent folder")
                agent = Agent.model_validate(yaml.safe_load(read(folder, "agent.yaml")))
                if agent.name != folder.name or not agent.enabled or len(set(agent.skills)) != len(agent.skills):
                    raise ValueError("Disabled or invalid agent")
                prompt = read(folder, agent.prompt)
                skills = {}
                for name in agent.skills:
                    path = folder / "skills" / name
                    if not path.exists():
                        path = self.root / "skills" / name
                    if not path.resolve().is_relative_to(self.root.resolve()):
                        raise ValueError("External skill")
                    skills[name] = Skill.load(path)
                agents[agent.name] = (agent, prompt, skills)
            except Exception as exc:
                disabled[folder.name] = type(exc).__name__
        self.agents, self.disabled = agents, disabled

    def skill(self, agent, name):
        if agent not in self.agents or name not in self.agents[agent][2]:
            raise PermissionError("Skill unavailable for this agent")
        return self.agents[agent][2][name]

