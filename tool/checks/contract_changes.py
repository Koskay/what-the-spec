"""Compare the rest of a reviewed operation and identify affected query examples."""

from urllib.parse import parse_qsl, urlsplit

from checks.body_fields import enum_key, shape
from checks.examples import displayed_exchange


def normalized(node):
    """Ignore ordering of schema sets while preserving order inside literal JSON values."""
    if isinstance(node, list):
        return [normalized(item) for item in node]
    if not isinstance(node, dict):
        return node
    variants = node.get("anyOf")
    if (isinstance(variants, list) and variants and "type" not in node
            and all(isinstance(v, dict) and set(v) == {"type"} and isinstance(v["type"], str) for v in variants)):
        node = {k: v for k, v in node.items() if k != "anyOf"}
        node["type"] = sorted({v["type"] for v in variants})
    result = {}
    for key, value in node.items():
        if key in ("example", "value", "const", "default") or (key == "examples" and isinstance(value, list)):
            result[key] = value
        elif key == "enum" and isinstance(value, list):
            result[key] = sorted(value, key=enum_key)
        elif key in ("required", "type") and isinstance(value, list):
            result[key] = sorted(value)
        elif key in ("allOf", "oneOf", "anyOf") and isinstance(value, list):
            result[key] = sorted((normalized(v) for v in value), key=enum_key)
        elif key in ("properties", "patternProperties", "dependentSchemas", "$defs", "definitions", "content",
                     "headers", "responses", "links", "callbacks", "encoding", "examples") and isinstance(value, dict):
            result[key] = {name: normalized(child) for name, child in value.items()}
        else:
            result[key] = normalized(value)
    return result


def sections(contract, definition, path_parameters):
    result = {(name,): value for name, value in definition.items()
              if name not in ("responses", "parameters", "operationId")}
    for status, response in definition.get("responses", {}).items():
        if not str(status).startswith("x-"):
            result["responses", str(status)] = response
    for (location, name), parameter in contract.operation_parameters(definition, path_parameters).items():
        result["parameters", location, name] = {"required": False, **parameter}
    return result


def signature(contract, value):
    refs = {ref: normalized(target) for ref, target in contract.references(value).items()}
    return enum_key([normalized(value), refs])


def query_examples(operation, name, parameter, contract, old_required, new_required, removed):
    # Object parameters may serialize their property names directly in the URL.
    if parameter.get("style", "form") != "form" or "content" in parameter:
        return []
    if parameter.get("explode", True) and "object" in shape(contract, parameter.get("schema"), "request").types:
        return []
    affected = []
    for outcome in operation["outcomes"]:
        exchange = displayed_exchange(outcome)
        request = exchange.get("request", {}).get("text", "")
        line = request.partition("\n")[0].split()
        if len(line) < 2 or line[0] != operation["method"]:
            continue
        try:
            present = any(k == name for k, _ in parse_qsl(urlsplit(line[1]).query, keep_blank_values=True))
        except ValueError:
            continue
        status = outcome["status"]
        if status == "default":
            response = exchange.get("response", {}).get("text", "").partition("\n")[0].split()
            status = response[1] if len(response) >= 2 and response[0].startswith("HTTP/") else ""
        missing_matters = new_required or (old_required and status.startswith(("4", "5")))
        if (removed and present) or (not present and missing_matters):
            affected.append({"id": outcome["id"], "title": outcome["title"]})
    return sorted(affected, key=lambda e: e["id"])


def other_changes(key, operation, contract, current, reviewed, previous, detailed):
    before = sections(reviewed, *previous)
    after = sections(contract, *current)
    explained = {("responses", f["status"]) if "status" in f else ("requestBody",) for f in detailed}
    for part in sorted(before.keys() | after.keys()):
        old, new = before.get(part), after.get(part)
        if part in explained:
            continue
        if part in before and part in after and signature(reviewed, old) == signature(contract, new):
            continue
        finding = {"operation": key, "kind": "contract_changed", "section": list(part), "examples": []}
        if part[:2] == ("parameters", "query"):
            was_required = bool(old and old.get("required"))
            required = bool(new and new.get("required"))
            if old is None or new is None or required != was_required:
                kind = "query_parameter_required_changed"
                if old is None:
                    kind = "query_parameter_added"
                elif new is None:
                    kind = "query_parameter_removed"
                source = contract if new is not None else reviewed
                finding.update(kind=kind, parameter=part[2], before=None if old is None else was_required,
                               after=None if new is None else required,
                               examples=query_examples(operation, part[2], new or old, source,
                                                       was_required, required, new is None))
        yield finding
