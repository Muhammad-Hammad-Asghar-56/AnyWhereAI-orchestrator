"""Only reviewed, versioned executors are callable. Plugins supply data, never Python."""
import json
from dataclasses import dataclass

import yaml
from jsonschema import Draft202012Validator
from referencing import Registry as OfflineRegistry


def words(text):
    count = len(text.split())
    return {"summary": f"{count} word" + ("" if count == 1 else "s")}


EXECUTORS = {("hub.words", "1.0.0"): words}


def read(root, path):
    file = (root / path).resolve()
    if not file.is_relative_to(root.resolve()) or file.stat().st_size > 256_000:
        raise ValueError("Unsafe resource")
    text = file.read_text(encoding="utf-8").strip()
    if not text:
        raise ValueError("Empty resource")
    return text


@dataclass(frozen=True)
class Skill:
    guidance: str
    executor: object
    request: Draft202012Validator
    response: Draft202012Validator

    def run(self, data):
        self.request.validate(data)
        output = self.executor(**data)
        self.response.validate(output)
        return output

    @classmethod
    def load(cls, root):
        pin = yaml.safe_load(read(root, "upstream.yaml"))
        if set(pin) != {"executor", "version"}:
            raise ValueError("Unsupported executor settings")
        executor = EXECUTORS[pin["executor"], pin["version"]]
        schemas = json.loads(read(root, "schema.json"))
        validators = []
        for key in ("input", "output"):
            schema = schemas[key]
            Draft202012Validator.check_schema(schema)
            if schema.get("type") != "object" or schema.get("additionalProperties") is not False:
                raise ValueError("Expected closed object schema")
            validators.append(Draft202012Validator(schema, registry=OfflineRegistry()))
        skill = cls(read(root, "SKILL.md"), executor, *validators)
        cases = json.loads(read(root, "tests/cases.json"))
        if not isinstance(cases, list) or not cases:
            raise ValueError("Missing test cases")
        for case in cases:
            if skill.run(case["input"]) != case["output"]:
                raise ValueError("Contract test failed")
        return skill

