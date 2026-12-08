"""Compare the current OpenAPI contract with the last explicit operation review."""

import hashlib
import json
from itertools import chain
from urllib.parse import unquote

from checks.body_fields import changed_fields
from checks.contract_changes import other_changes
from checks.examples import displayed_exchange, exchange_issues
from checks.routes import read_route_list, route_changes
from openapi_reference import Contract, operation_card, pretty
from project_files import write_text_atomic


def snapshot_name(key):
    return hashlib.sha256(key.encode("utf-8")).hexdigest() + ".json"


def read_snapshot(path):
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
        key = saved["key"]
        if saved["version"] not in (1, 2) or not isinstance(key, str) or path.name != snapshot_name(key):
            raise ValueError("unsupported format or mismatched operation key")
        if type(saved.get("retired", False)) is not bool or not isinstance(saved.get("excluded_from", ""), str):
            raise ValueError("invalid removal decision")
        return saved
    except (ValueError, KeyError, TypeError) as error:
        raise ValueError(f"{path}: invalid review data: {error}") from error


def prior_review(directory, key):
    try:
        return read_snapshot(directory / snapshot_name(key))
    except FileNotFoundError:
        return {}


def accept_removal(directory, key, operations, roster):
    if key in operations:
        raise ValueError(f"{key} is still present in OpenAPI")
    saved = prior_review(directory, key)
    listed = roster is not None and key in roster[1]
    if not saved and not listed:
        raise ValueError(f"No accepted operation or route list contains {key!r}")
    decision = {**saved, "version": saved.get("version", 2), "key": key, "retired": True}
    if listed:
        decision["excluded_from"] = roster[0]
    if decision != saved:
        write_text_atomic(directory / snapshot_name(key), pretty(decision) + "\n")


def operation_source(contract, key):
    method, path = key.split(" ", 1)
    item = contract.object(contract.document["paths"][path])
    return item[method.lower()], item.get("parameters", [])


def example_codes(outcome):
    parts = outcome["id"].split("/")
    codes = set()
    if not (parts[0].startswith(("4", "5")) or parts[0] == "default"):
        return codes
    card = outcome.get("card", {})
    if len(parts) >= 4 and parts[2] == "code" and any(card.get(k) for k in ("text", "request", "response")):
        codes.add(unquote(parts[3]))
    authored = card.get("response", {}).get("text", "")
    for message in (outcome.get("response", ""), authored):
        body = message.replace("\r\n", "\n").partition("\n\n")[2]
        if not body:
            continue
        try:
            value = json.loads(body)
        except ValueError:
            continue
        if isinstance(value, dict) and isinstance(value.get("code"), str):
            codes.add(value["code"])
    return codes


def example_records(operation):
    """Keep the displayed exchanges and the codes they cover at acceptance."""
    records = []
    for outcome in operation["outcomes"]:
        exchange = displayed_exchange(outcome)
        codes = example_codes(outcome)
        if exchange or codes:
            records.append({"id": outcome["id"], "title": outcome["title"], "codes": sorted(codes), **exchange})
    return records


def accept(directory, contract, key, operation):
    definition, parameters = operation_source(contract, key)
    snapshot = {"version": 2, "key": key, "operation": definition, "path_parameters": parameters,
                "references": contract.references([definition, parameters]), "examples": example_records(operation)}
    path = directory / snapshot_name(key)
    prior = prior_review(directory, key)
    if "excluded_from" in prior:
        snapshot["excluded_from"] = prior["excluded_from"]
    # YAML permits numeric response keys. JSON stores them as strings.
    write_text_atomic(path, pretty(json.loads(json.dumps(snapshot, allow_nan=False))) + "\n")
    return path


class ReviewedContract(Contract):
    """Resolve references against the models saved at acceptance, including recursive ones."""

    def __init__(self, references):
        self.references_by_id = references

    def target(self, ref):
        if ref not in self.references_by_id:
            raise ValueError(f"Reviewed snapshot is missing reference {ref}")
        return self.references_by_id[ref]


def declared_codes(contract, operation):
    result = {}
    for raw_status, raw_response in operation.get("responses", {}).items():
        status = str(raw_status)
        if status.startswith(("4", "5")) or status == "default":
            response = contract.object(raw_response)
            for mime, media in response.get("content", {}).items():
                result[status, mime] = contract.error_codes(media.get("schema"))
    return result


def changed_statuses(key, definition, baseline, reviewed, current_examples):
    def statuses(operation):
        return {str(s) for s in operation.get("responses", {}) if not str(s).startswith("x-")}

    previous = statuses(baseline["operation"])
    current = statuses(definition)
    method, path = key.split(" ", 1)
    saved_examples = baseline["examples"]
    if previous - current and baseline["version"] == 1:
        # Older snapshots saved full OpenAPI definitions but only indexed error codes.
        old = operation_card(reviewed, method, path, baseline["operation"], baseline["path_parameters"])
        recovered = {e["id"]: e for e in example_records(old)}
        for record in saved_examples:
            recovered.setdefault(record["id"], {}).update(record)
        saved_examples = recovered.values()

    for status in sorted(previous ^ current):
        added = status in current
        records = current_examples if added else saved_examples
        examples = [{k: v for k, v in e.items() if k != "codes"}
                    for e in records if e["id"].partition("/")[0] == status]
        finding = {"operation": key, "status": status, "kind": "status_added" if added else "status_removed"}
        if added:
            finding["needs_example"] = not any(not exchange_issues(e, method, status, current) for e in examples)
            examples = [{"id": e["id"], "title": e["title"]} for e in examples]
        finding["examples"] = sorted(examples, key=lambda e: e["id"])
        yield finding


def removed_codes(contract, key, current_examples, baseline, definition, reviewed):
    current = declared_codes(contract, definition)
    previous = declared_codes(reviewed, baseline["operation"])
    examples = [*baseline["examples"], *current_examples]
    statuses = {str(s) for s in definition.get("responses", {})}
    for status, mime in sorted(previous):
        if status not in statuses:
            continue  # The removed status already identifies all its former examples.
        for code in sorted(previous[status, mime] - current.get((status, mime), set())):
            affected = {}
            for record in examples:
                example_status, media, *_ = record["id"].split("/")
                if (example_status, unquote(media)) == (status, mime) and code in record["codes"]:
                    affected[record["id"]] = record["title"]
            yield {"kind": "removed_error_code", "operation": key, "status": status, "media_type": mime,
                   "code": code, "examples": [{"id": example_id, "title": title}
                                             for example_id, title in sorted(affected.items())]}


def check(directory, contract, operations, card_paths):
    findings = []
    checked = 0
    absent = []
    roster = read_route_list(directory.parent / "reviewed-routes.json")
    excluded = set()
    for path in sorted(directory.glob("*.json")):
        saved = read_snapshot(path)
        key = saved["key"]
        if roster is not None and saved.get("excluded_from") == roster[0]:
            excluded.add(key)
        if saved.get("retired"):
            continue
        try:
            if key not in operations:
                absent.append(key)
                continue
            checked += 1
            definition, parameters = operation_source(contract, key)
            reviewed = ReviewedContract(saved["references"])
            examples = example_records(operations[key])
            statuses = changed_statuses(key, definition, saved, reviewed, examples)
            codes = removed_codes(contract, key, examples, saved, definition, reviewed)
            fields = changed_fields(key, operations[key], definition, saved["operation"], contract, reviewed)
            detailed = list(chain(statuses, codes, fields))
            remaining = other_changes(key, operations[key], contract, (definition, parameters), reviewed,
                                      (saved["operation"], saved["path_parameters"]), detailed)
            for finding in chain(detailed, remaining):
                if key in card_paths:
                    finding["card"] = card_paths[key].relative_to(directory.parent.parent).as_posix()
                findings.append(finding)
        except (ValueError, KeyError, TypeError, AttributeError) as error:
            raise ValueError(f"{path}: invalid review data: {error}") from error
    findings.sort(key=lambda f: (f["operation"], f.get("status", ""), f.get("media_type", ""),
                                 f.get("field", ""), f["kind"], f.get("code", "")))
    return {"checked": checked, "unreviewed": len(operations) - checked,
            "absent_reviewed_operations": sorted(absent), "findings": findings,
            "route_changes": route_changes(roster, excluded, operations, card_paths, directory.parent.parent)}


def finding_message(finding):
    if finding["kind"] == "contract_changed":
        return f"OpenAPI changed in {' / '.join(finding['section'])}. Review the operation."
    if finding["kind"].startswith("query_parameter_"):
        name = finding["parameter"]
        if finding["kind"] == "query_parameter_removed":
            return f"OpenAPI no longer declares query parameter {name!r}."
        state = "required" if finding["after"] else "optional"
        if finding["kind"] == "query_parameter_added":
            return f"OpenAPI added {state} query parameter {name!r}."
        return f"Query parameter {name!r} is now {state}."
    if finding["kind"] == "status_added":
        message = f"OpenAPI now declares response {finding['status']}."
        if finding["needs_example"]:
            message += " Add an example showing the request that triggers it and the expected response."
        return message
    if finding["kind"] == "status_removed":
        return f"OpenAPI no longer declares response {finding['status']}."
    if finding["kind"] == "removed_error_code":
        return (f"{finding['status']} {finding['media_type']} no longer explicitly declares "
                f"the error code {finding['code']!r}.")
    scope = "Request" if finding["direction"] == "request" else f"Response {finding['status']}"
    subject = f"{scope} ({finding['media_type']}) {finding['field']}"
    before, after = finding["before"], finding["after"]
    if finding["kind"] == "field_enum_changed":
        def choices(state):
            return "unrestricted" if state["enum"] is None else json.dumps(state["enum"], ensure_ascii=False)
        return f"{subject} changed allowed values from {choices(before)} to {choices(after)}."
    if before is None:
        presence = "required" if after["required"] else "optional"
        return f"{subject} was added ({presence}, {' | '.join(after['types'])})."
    if after is None:
        return f"{subject} was removed."
    if finding["kind"] == "field_required_changed":
        return f"{subject} is now {'required' if after['required'] else 'optional'}."
    return f"{subject} changed type from {' | '.join(before['types'])} to {' | '.join(after['types'])}."


def mark_reviews(operations, findings):
    for finding in findings:
        op = operations[finding["operation"]]
        message = finding_message(finding)
        outcomes = {outcome["id"]: outcome for outcome in op["outcomes"]}
        if finding["kind"] == "status_added":
            affected = [o for o in outcomes.values() if o["status"] == finding["status"]]
        else:
            affected = [outcomes[e["id"]] for e in finding["examples"] if e["id"] in outcomes]
        for outcome in affected:
            outcome["review"] = "\n".join(filter(None, (outcome.get("review"), message)))
        labels = []
        for example in finding["examples"]:
            if finding["kind"] == "status_removed" and ("request" in example or "response" in example):
                op.setdefault("removed_examples", []).append({"status": finding["status"], **example})
                continue
            outcome = outcomes.get(example["id"])
            if outcome is None:
                labels.append(f"{example['title']} ({example['id']})")
            else:
                labels.append(outcome["title"])
        if labels:
            message += " Review: " + ", ".join(labels) + "."
        op["review"] = "\n".join(filter(None, (op.get("review"), message)))
