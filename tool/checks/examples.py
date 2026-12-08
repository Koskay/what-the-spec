"""Check the request and response displayed for each current OpenAPI outcome."""

import re
from urllib.parse import unquote


def displayed_exchange(outcome):
    exchange = {}
    card = outcome.get("card", {})
    for side in ("request", "response"):
        if side in card:
            exchange[side] = card[side]
        elif outcome.get(side):
            exchange[side] = {"text": outcome[side], "kind": "openapi"}
    return exchange


def exchange_issues(exchange, method, status, declared_statuses):
    issues = {}
    if "request" not in exchange:
        issues["request"] = "Missing request example."
    else:
        line = exchange["request"]["text"].splitlines()[0].split()
        if len(line) < 2 or line[0] != method:
            issues["request"] = f"Show the {method} request and its target."
        elif re.search(r"\{[^{}]+\}", line[1]):
            issues["request"] = "Replace the request target's placeholders with example values."

    if "response" not in exchange:
        issues["response"] = "Missing response example."
    else:
        line = exchange["response"]["text"].splitlines()[0]
        match = re.fullmatch(r"HTTP/\d+(?:\.\d+)?\s+([1-5]\d{2})(?:\s+.*)?", line)
        if not match:
            issues["response"] = "Show an HTTP response with a concrete status code."
        else:
            code = match[1]
            matched = next((key for key in (code, code[0] + "XX", "default") if key in declared_statuses), None)
            if matched != status:
                issues["response"] = f"HTTP {code} does not match this OpenAPI response ({status})."
    return issues


def example_coverage(operations, card_paths, root):
    """Annotate current outcomes for HTML and collect the same gaps for the CLI."""
    gaps = []
    total = 0
    for key, op in operations.items():
        outcomes = op["outcomes"]
        statuses = {o["status"] for o in outcomes}
        covered = 0
        for outcome in outcomes:
            issues = exchange_issues(displayed_exchange(outcome), op["method"], outcome["status"], statuses)
            if not issues:
                covered += 1
                continue
            outcome["example_issues"] = issues
            gap = {"operation": key, "status": outcome["status"], "outcome_id": outcome["id"],
                   "title": outcome["title"], "media_type": unquote(outcome["id"].split("/")[1]), "issues": issues}
            if key in card_paths:
                gap["card"] = card_paths[key].relative_to(root).as_posix()
            gaps.append(gap)
        op["covered_outcomes"] = covered
        total += len(outcomes)
    gaps.sort(key=lambda g: (g["operation"], g["outcome_id"]))
    return {"total": total, "covered": total - len(gaps), "gaps": gaps}
