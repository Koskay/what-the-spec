"""Read the small set of Markdown sections shared by the authoring skill and HTML build."""

import re
import sys

OUTCOME = re.compile(r"## Outcome `([^`]+)`(?: (\S.*))?")
CASE = re.compile(r"### Case `([a-z0-9]+(?:-[a-z0-9]+)*)` (\S.*)")
FINDING = re.compile(r"## (Unhandled exception|Undocumented response) `([^`]+)`")
FENCE = re.compile(r"^(`{3,}|~{3,})(.*)$")
HTTP = re.compile(r"http (request|response) (illustrative|observed)")


def legacy_notes(lines):
    """Keep free-form Markdown, skipping old source sections outside fenced examples."""
    notes = []
    fence = ""
    sources_level = 0
    for line in lines:
        marker = FENCE.fullmatch(line)
        if fence:
            if marker and marker[1].startswith(fence) and not marker[2].strip():
                fence = ""
        elif marker:
            fence = marker[1]
        else:
            heading = re.fullmatch(r"(#{1,6})\s+(.*?)\s*", line)
            if heading:
                level = len(heading[1])
                if not sources_level or level <= sources_level:
                    sources_level = level if level in (2, 3) and heading[2] == "Sources" else 0
        if not sources_level:
            notes.append(line)
    return "\n".join(notes).strip()


def markdown_blocks(lines):
    """Keep headings inside fenced examples out of the section parser."""
    lines = iter(enumerate(lines, 3))
    for number, line in lines:
        opener = FENCE.fullmatch(line)
        if not opener:
            yield number, None, line
            continue
        fence, info = opener.groups()
        body = []
        for _, closing in lines:
            if closing.rstrip().startswith(fence) and set(closing.rstrip()) == {fence[0]}:
                break
            body.append(closing)
        else:
            raise ValueError(f"line {number}: unclosed code fence")
        if HTTP.fullmatch(info.strip()):
            yield number, info.strip(), "\n".join(body)
        else:
            if info.strip().startswith("http "):
                raise ValueError(f"line {number}: use http request|response illustrative|observed")
            yield number, None, "\n".join([line, *body, closing])


def parse_card(text):
    lines = text.splitlines()
    if not lines or not re.fullmatch(r"# [A-Z]+ /\S*", lines[0]):
        raise ValueError("first line must be '# METHOD /path'")
    card = {"text": [], "sources": [], "outcomes": {}, "gaps": []}
    marker = lines[1].strip() if len(lines) > 1 else ""
    if marker != "<!-- wts-card: 1 -->":
        if marker.startswith("<!-- wts-card:"):
            raise ValueError(f"unsupported card format: {marker}")
        card["text"] = legacy_notes(lines[1:])
        return lines[0][2:], card
    current = card
    outcome = None
    entries = [card]
    section = "text"
    for number, label, line in markdown_blocks(lines[2:]):
        if label:
            _, direction, kind = label.split()
            if current is card or "kind" in current or direction in current:
                raise ValueError(f"line {number}: expected one {direction} per Outcome section")
            if not line.strip():
                raise ValueError(f"line {number}: empty {direction} example")
            current[direction] = {"text": line, "kind": kind}
            continue

        if match := OUTCOME.fullmatch(line):
            target, title = match.groups()
            if target in card["outcomes"]:
                raise ValueError(f"line {number}: duplicate outcome {target}")
            current = outcome = {"text": [], "sources": [], "cases": {}}
            if title:
                outcome["title"] = title
            card["outcomes"][target] = outcome
            entries.append(current)
            section = "text"
        elif match := CASE.fullmatch(line):
            slug, title = match.groups()
            if outcome is None or slug in outcome["cases"]:
                raise ValueError(f"line {number}: case {slug!r} needs an outcome and a unique ID")
            current = {"text": [], "sources": [], "title": title}
            outcome["cases"][slug] = current
            entries.append(current)
            section = "text"
        elif line.startswith("### Case "):
            raise ValueError(f"line {number}: expected '### Case `lowercase-slug` Title'")
        elif match := FINDING.fullmatch(line):
            kind, title = match.groups()
            current = {"text": [], "sources": []}
            current.update(kind=kind, title=title, recommendation=[])
            card["gaps"].append(current)
            entries.append(current)
            outcome = None
            section = "text"
        elif re.match(r"^## (Outcome|Unhandled exception|Undocumented response)\b", line):
            raise ValueError(f"line {number}: wrap the outcome ID or finding title in backticks")
        elif line == "## Sources":
            current, section = card, "sources"
            outcome = None
        elif line == "### Sources":
            section = "sources"
        elif line == "### Recommendation" and "kind" in current:
            section = "recommendation"
        elif section == "sources":
            if line.strip():
                if not line.startswith("- ") or not line[2:].strip():
                    raise ValueError(f"line {number}: expected '- project-relative path and symbol'")
                current["sources"].append(line[2:].strip())
        else:
            current[section].append(line)

    for entry in entries:
        entry["text"] = "\n".join(entry["text"]).strip()
    for outcome in card["outcomes"].values():
        for slug, case in outcome["cases"].items():
            if "request" not in case or "response" not in case:
                raise ValueError(f"case {slug!r}: include both the request and the expected response")
    for gap in card["gaps"]:
        gap["recommendation"] = "\n".join(gap["recommendation"]).strip()
        if not gap["text"] or not gap["recommendation"]:
            raise ValueError(f"{gap['title']}: include the trigger and a recommendation")
    return lines[0][2:], card


def apply_cards(reference, directory, *, warn_if_absent=None):
    operations = {f"{op['method']} {op['path']}": op for op in reference["operations"]}
    seen = {}
    for path in sorted(directory.rglob("*.md")):
        try:
            key, card = parse_card(path.read_text(encoding="utf-8-sig"))
        except ValueError as error:
            raise ValueError(f"{path}: {error}") from error
        if key in seen:
            raise ValueError(f"Duplicate card for {key}: {seen[key]} and {path}")
        seen[key] = path
        if key not in operations:
            if warn_if_absent is None or warn_if_absent(key):
                print(f"{path}: {key} is absent from OpenAPI; card retained on disk", file=sys.stderr)
            continue
        op = operations[key]
        op["card_text"] = card["text"]
        op["gaps"] = card["gaps"]
        expanded = []
        for outcome in op["outcomes"]:
            expanded.append(outcome)
            annotation = card["outcomes"].pop(outcome["id"], None)
            if annotation is None:
                continue
            outcome["title"] = annotation.pop("title", outcome["title"])
            cases = annotation.pop("cases")
            outcome["card"] = annotation
            for slug, case in cases.items():
                example = {"id": f"{outcome['id']}/case/{slug}", "status": outcome["status"],
                           "title": case.pop("title"), "card": case}
                if "response_contract" in outcome:
                    example["response_contract"] = outcome["response_contract"]
                expanded.append(example)
        op["outcomes"] = expanded
        for target in card["outcomes"]:
            print(f"{path}: {key} has no outcome {target!r}; annotation retained on disk", file=sys.stderr)
    return seen
