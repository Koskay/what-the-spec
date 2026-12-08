"""Fill the offline API reference template with a prepared presentation document."""

import argparse
import json
import sys
from pathlib import Path

from project_files import write_text_atomic

TEMPLATE = Path(__file__).parent / "templates" / "api-reference.html"
DATA_TAG = '<script type="application/json" id="reference-data">'


def check_fields(record, location, required, optional=()):
    if not isinstance(record, dict):
        raise ValueError(f"{location} must be an object")
    for field in required:
        value = record.get(field)
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{location}.{field} must be a nonempty string")
    for field in optional:
        if record.get(field) is not None and not isinstance(record[field], str):
            raise ValueError(f"{location}.{field} must be a string")


def check_contract(contract, where):
    check_fields(contract, where, ("summary",), ("definition",))
    sections = contract.get("sections", [])
    if not isinstance(sections, list):
        raise ValueError(f"{where}.sections must be an array")
    for section in sections:
        check_fields(section, where, ("label",), ("type", "flags"))
        fields = section.get("fields", [])
        if not isinstance(fields, list):
            raise ValueError(f"{where}.fields must be an array")
        for field in fields:
            check_fields(field, where, ("name", "type"), ("flags",))


def validate(document):
    check_fields(document, "reference", ("title",))
    if not isinstance(document.get("operations"), list):
        raise ValueError("reference.operations must be an array")
    keys = set()
    for i, operation in enumerate(document["operations"]):
        check_fields(operation, f"operations[{i}]", ("method", "path"),
                     ("group", "title", "summary", "review", "card_text"))
        if "request_contract" in operation:
            check_contract(operation["request_contract"], f"operations[{i}].request_contract")
        key = f"{operation['method'].upper()} {operation['path']}"
        removed = operation.get("removed_examples", [])
        if not isinstance(removed, list):
            raise ValueError(f"{key}.removed_examples must be an array")
        for sample in removed:
            check_fields(sample, key, ("id", "title", "status"))
            for side in ("request", "response"):
                if side in sample:
                    check_fields(sample[side], key, ("kind", "text"))
                    if sample[side]["kind"] not in ("openapi", "observed", "illustrative"):
                        raise ValueError(f"{key}: unknown {side} example kind")
        if key in keys:
            raise ValueError(f"Duplicate operation: {key}")
        keys.add(key)
        gaps = operation.get("gaps", [])
        if not isinstance(gaps, list):
            raise ValueError(f"{key}.gaps must be an array")
        for gap in gaps:
            check_fields(gap, key, ("kind", "title", "text", "recommendation"))
            if gap["kind"] not in ("Unhandled exception", "Undocumented response"):
                raise ValueError(f"{key}: unknown contract gap kind {gap['kind']!r}")
        if not isinstance(operation.get("outcomes"), list):
            raise ValueError(f"{key}.outcomes must be an array")
        ids = set()
        for j, outcome in enumerate(operation["outcomes"]):
            where = f"{key}.outcomes[{j}]"
            check_fields(outcome, where, ("id", "title"),
                         ("description", "request", "response", "review", "example_kind"))
            if "card" in outcome:
                card = outcome["card"]
                check_fields(card, where, (), ("text",))
                for field in ("request", "response"):
                    if field in card:
                        check_fields(card[field], where, ("kind", "text"))
                        if card[field]["kind"] not in ("observed", "illustrative"):
                            raise ValueError(f"{where}.{field}: expected an observed or illustrative example")
            if "response_contract" in outcome:
                check_contract(outcome["response_contract"], f"{where}.response_contract")
            if outcome["id"] in ids:
                raise ValueError(f"{where}: duplicate outcome id {outcome['id']!r}")
            ids.add(outcome["id"])
            status = outcome.get("status")
            if type(status) not in (str, int) or not str(status).strip():
                raise ValueError(f"{where}.status must be an HTTP status or OpenAPI response key")
            if outcome.get("example_kind") not in (None, "observed", "illustrative", "openapi"):
                raise ValueError(f"{where}.example_kind must be observed, illustrative or openapi")
    if "route_changes" in document:
        changes = document["route_changes"]
        for kind in ("added", "removed"):
            if not isinstance(changes, dict) or not isinstance(changes.get(kind), list):
                raise ValueError(f"route_changes.{kind} must be an array")
            for entry in changes[kind]:
                check_fields(entry, f"route_changes.{kind}", ("operation",), ("card",))
                if (entry["operation"] in keys) != (kind == "added"):
                    raise ValueError(f"route_changes.{kind}: inconsistent operation {entry['operation']!r}")


def render_html(document):
    validate(document)
    operations = []
    for operation in document["operations"]:
        public = {k: v for k, v in operation.items() if k != "sources"}
        if "gaps" in public:
            public["gaps"] = [{k: v for k, v in gap.items() if k != "sources"} for gap in public["gaps"]]
        public["outcomes"] = []
        for outcome in operation["outcomes"]:
            if "card" in outcome:
                card = {k: v for k, v in outcome["card"].items() if k != "sources"}
                outcome = {**outcome, "card": card}
            public["outcomes"].append(outcome)
        operations.append(public)
    # A script data block is raw text in HTML, even when its type is JSON.
    payload = json.dumps({**document, "operations": operations}, separators=(",", ":"), allow_nan=False).replace("<", r"\u003c")
    template = TEMPLATE.read_text(encoding="utf-8")
    if template.count(DATA_TAG + "</script>") != 1:
        raise ValueError("API reference template must contain one empty reference-data block")
    return template.replace(DATA_TAG, DATA_TAG + payload, 1)


def write_page(document, destination):
    write_text_atomic(destination, render_html(document))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", nargs="?", type=Path, help="presentation JSON (defaults to stdin)")
    parser.add_argument("--output", type=Path, default=Path(".open-docs/site/index.html"))
    args = parser.parse_args()
    try:
        if args.input:
            with args.input.open(encoding="utf-8") as source:
                document = json.load(source)
        else:
            document = json.load(sys.stdin)
        write_page(document, args.output)
    except (ValueError, OSError) as error:
        parser.exit(1, f"Could not render API reference: {error}\n")
    print(args.output)


if __name__ == "__main__":
    main()
