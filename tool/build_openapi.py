"""Build the offline HTML directly from a project's OpenAPI document."""

import argparse
import json
import subprocess
import sys
from pathlib import Path

from checks.examples import example_coverage
from checks.reviewed import accept, accept_removal, check, mark_reviews, prior_review
from checks.routes import accept_routes, read_route_list
from openapi_reference import Contract, from_openapi, pretty
from operation_cards import apply_cards
from render_html import write_page


def parse_source(text, filename=""):
    try:
        return json.loads(text)
    except json.JSONDecodeError as error:
        if filename.lower().endswith(".json"):
            raise
        try:
            import yaml
        except ImportError:
            raise ValueError("Expected JSON. For a YAML source, install PyYAML in the builder's Python environment.") from error
    try:
        return yaml.safe_load(text)
    except yaml.YAMLError as error:
        raise ValueError(f"Invalid YAML: {error}") from error


def load_file(path):
    return parse_source(path.read_text(encoding="utf-8-sig"), path.name)


def configured_source(root):
    config_path = root / ".open-docs/config.json"
    config = json.loads(config_path.read_text(encoding="utf-8"))
    source = config.get("source") if isinstance(config, dict) else None
    if not isinstance(source, dict):
        raise ValueError(f"{config_path}: expected a source object")
    if isinstance(source.get("file"), str) and "argv" not in source:
        return load_file(root / source["file"])
    argv = source.get("argv")
    if ("file" in source or not isinstance(argv, list) or not argv
            or not all(isinstance(arg, str) for arg in argv)):
        raise ValueError(f"{config_path}: set source.file or source.argv")
    cwd = root / source.get("cwd", ".")
    result = subprocess.run(argv, cwd=cwd, stdout=subprocess.PIPE, check=True)
    return parse_source(result.stdout.decode("utf-8-sig"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, default=Path.cwd(),
                        help="API project root for config and default output (defaults to cwd)")
    parser.add_argument("--openapi", metavar="FILE", help="read this contract file, or - for stdin, instead of project config")
    parser.add_argument("--output", type=Path, help="defaults to .open-docs/site/index.html in the API project")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--list-outcomes", metavar="METHOD_PATH",
                        help="print the OpenAPI outcome IDs for one 'METHOD /path' instead of writing HTML")
    action.add_argument("--accept", metavar="METHOD_PATH",
                        help="explicitly save the current contract for one 'METHOD /path' as reviewed")
    action.add_argument("--accept-routes", action="store_true",
                        help="save the current set of operation keys for detecting added and removed routes")
    action.add_argument("--accept-removal", metavar="METHOD_PATH",
                        help="confirm one missing operation and retain its Markdown card")
    action.add_argument("--check", action="store_true",
                        help="report reviewed contract changes and current example coverage as JSON")
    action.add_argument("--check-examples", action="store_true",
                        help="report current outcomes missing a concrete request or response, exiting 1 for gaps")
    args = parser.parse_args()
    destination = args.output or args.project_root / ".open-docs/site/index.html"
    try:
        if args.openapi == "-":
            source = parse_source(sys.stdin.read())
        elif args.openapi:
            source = load_file(Path(args.openapi))
        else:
            source = configured_source(args.project_root)
        reference = from_openapi(source)
        by_key = {f"{op['method']} {op['path']}": op for op in reference["operations"]}
        key = args.list_outcomes if args.list_outcomes is not None else args.accept
        if key is not None and key not in by_key:
            raise ValueError(f"Unknown operation: {key}")
        if args.list_outcomes is not None:
            print(json.dumps([{k: item[k] for k in ("id", "status", "title")}
                              for item in by_key[key]["outcomes"]], ensure_ascii=False, indent=2))
            return
        state = args.project_root / ".open-docs"
        route_list = state / "reviewed-routes.json"
        if args.accept_routes:
            accept_routes(route_list, by_key)
            print(f"Accepted route list ({len(by_key)} operations): {route_list}")
            return
        if args.accept_removal is not None:
            accept_removal(state / "reviewed", args.accept_removal, by_key, read_route_list(route_list))
            print(f"Accepted removal of {args.accept_removal}")
            return
        def warn_if_absent(key):
            return not args.check_examples and not prior_review(state / "reviewed", key).get("retired")

        card_paths = apply_cards(reference, state / "cards", warn_if_absent=warn_if_absent)
        contract = Contract(source)
        if args.accept is not None:
            path = accept(state / "reviewed", contract, key, by_key[key])
            print(f"Accepted {key}: {path}")
            return
        coverage = example_coverage(by_key, card_paths, args.project_root)
        if args.check_examples:
            print(pretty(coverage))
            return int(bool(coverage["gaps"]))
        report = check(state / "reviewed", contract, by_key, card_paths)
        routes = report["route_changes"]
        routes_changed = routes is not None and bool(routes["added"] or routes["removed"])
        if args.check:
            report["example_coverage"] = coverage
            print(pretty(report))
            return int(bool(report["findings"] or report["absent_reviewed_operations"] or routes_changed))
        mark_reviews(by_key, report["findings"])
        if routes_changed:
            reference["route_changes"] = routes
        if report["absent_reviewed_operations"]:
            reference["absent_reviewed_operations"] = report["absent_reviewed_operations"]
        write_page(reference, destination)
    except (ValueError, OSError, KeyError, TypeError, subprocess.CalledProcessError) as error:
        parser.exit(2 if args.check or args.check_examples else 1, f"Could not build API reference: {error}\n")
    operations = reference["operations"]
    outcomes = sum(len(op["outcomes"]) for op in operations)
    print(f"{destination} ({len(operations)} operations, {outcomes} outcomes)")


if __name__ == "__main__":
    sys.exit(main())
