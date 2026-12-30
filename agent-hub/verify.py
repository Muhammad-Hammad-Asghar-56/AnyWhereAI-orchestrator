"""Pure checks against a fixed set of acceptance criteria."""
import json


def verify(criteria, text):
    checks = criteria or [{"id":"reply", "check":"nonempty"}]
    results = []
    for criterion in checks:
        args = criterion.get("args", {})
        kind = criterion["check"]
        passed = False
        try:
            if kind == "nonempty":
                passed = bool(text.strip())
            elif kind == "contains_all":
                terms = args["needles"]
                passed = isinstance(terms, list) and bool(terms) and all(t and t in text for t in terms)
            elif kind == "equals":
                passed = text == args["value"]
            elif kind == "json_field":
                obj = json.loads(text)
                passed = isinstance(obj, dict) and args["field"] in obj
            elif kind == "max_words":
                passed = 0 < len(text.split()) <= args["limit"]
        except (ValueError, KeyError, TypeError):
            passed = False
        results.append(dict(id=criterion["id"], check=kind, passed=passed,
                            evidence={"characters":len(text), "words":len(text.split())}))
    return results

