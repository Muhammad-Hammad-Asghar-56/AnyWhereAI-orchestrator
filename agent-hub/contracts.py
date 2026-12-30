from typing import Annotated
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Source(Record):
    channel: Text
    thread: Text
    sender: Text | None = None


class Criterion(Record):
    id: Text
    check: Text
    args: dict = Field(default_factory=dict)


class Task(Record):
    id: Text = Field(default_factory=lambda: uuid4().hex)
    goal: Text = Field(max_length=16000)
    source: Source | None = None
    event: Text | None = None
    parent_id: Text | None = None
    depends_on: tuple[Text, ...] = ()
    success_criteria: tuple[Criterion, ...] = ()
    agent: Text = "manager"
    inputs: dict = Field(default_factory=dict)
    max_attempts: int = Field(default=3, ge=1)

    @model_validator(mode="after")
    def validate_links(self):
        if self.id == self.parent_id or self.id in self.depends_on:
            raise ValueError("Task cannot reference itself")
        for values in (self.depends_on, [c.id for c in self.success_criteria]):
            if len(values) != len(set(values)):
                raise ValueError("Duplicate dependency or criterion")
        return self


class Result(Record):
    task_id: Text
    summary: Text
    artifacts: dict = Field(default_factory=dict)
    evidence: tuple[dict, ...] = ()
