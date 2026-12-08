"""Compare operation keys with the last explicitly accepted route list."""

import json
from uuid import uuid4

from openapi_reference import METHODS, pretty
from project_files import write_text_atomic


def accept_routes(path, operations):
    # A new full-list decision supersedes per-key removals recorded against an older list.
    write_text_atomic(path, pretty({"version": 1, "revision": uuid4().hex, "operations": sorted(operations)}) + "\n")


def read_route_list(path):
    try:
        content = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    try:
        saved = json.loads(content)
        if not isinstance(saved, dict) or type(saved.get("version")) is not int or saved["version"] != 1:
            raise ValueError("unsupported route list format")
        if not isinstance(saved.get("operations"), list):
            raise ValueError("expected a version 1 operation list")
        revision = saved.get("revision", "legacy")
        if not isinstance(revision, str) or not revision:
            raise ValueError("invalid route list revision")
        methods = {method.upper() for method in METHODS}
        previous = set()
        for key in saved["operations"]:
            if not isinstance(key, str):
                raise ValueError("operation keys must be strings")
            method, _, route = key.partition(" ")
            if method not in methods or not route.startswith("/") or key in previous:
                raise ValueError(f"invalid or duplicate operation key {key!r}")
            previous.add(key)
    except ValueError as error:
        raise ValueError(f"{path}: invalid route list: {error}") from error
    return revision, previous


def route_changes(roster, excluded, operations, card_paths, root):
    if roster is None:
        return None
    previous = roster[1] - excluded

    def entries(keys):
        result = []
        for key in sorted(keys):
            card = card_paths.get(key)
            result.append({"operation": key, "card": card.relative_to(root).as_posix() if card else None})
        return result

    return {"added": entries(operations.keys() - previous), "removed": entries(previous - operations.keys())}
