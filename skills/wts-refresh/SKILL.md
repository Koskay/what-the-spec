---
name: wts-refresh
description: Refresh API documentation after OpenAPI changes. Check reviewed operations, added or removed routes and incomplete examples, then update affected cards and rebuild the HTML.
---

# Refresh affected cards

From the API project root, run `python3 .open-docs/tool/build_openapi.py --check` against the source in `.open-docs/config.json`. If configuration is missing, tell the developer to invoke `wts-init`. Exit 0 and exit 1 both produce a JSON report. Exit 1 means a reviewed contract or the route list changed, or a reviewed operation disappeared. Exit 2 means the check failed. Resolve the reported error before using its results.

## Read the report

Group work by HTTP method and path template within the requested scope. Read these report entries even when `findings` is empty.

- For each new or returning operation in `route_changes.added`, use [wts-describe](../wts-describe/SKILL.md) to create its card or revise the existing path in `card`. A null `route_changes` means the developer has yet to accept a route list.
- Combine `route_changes.removed` with `absent_reviewed_operations` by operation key. The latter still lists missing reviewed operations after the developer accepts the current route list. Report each removal once and keep its Markdown card. When only the key is given, locate an existing card by its first heading. A rename can appear as a removal and an addition.
- `findings` identifies changes since each operation's last explicit review. Open the named card and examples. If `examples` is empty, inspect the affected part of the operation.
- Read `example_coverage.gaps` even on exit 0. Use `outcome_id` and `issues` to fill the missing request or response when evidence supports it. Coverage includes operations awaiting their first review. An unreviewed operation has no contract comparison yet.

## Update the affected cards

Use the card format, evidence rules and conversation language in [wts-describe](../wts-describe/SKILL.md). Reuse the report's outcome IDs. To look up the current OpenAPI outcomes for one route, run `python3 .open-docs/tool/build_openapi.py --list-outcomes 'METHOD /path'`. Apply the following guidance to each finding.

| Finding | What to review |
| --- | --- |
| `status_added`, `status_removed` | For an added status, fill the missing request or response when `needs_example` is true. For a removed status, inspect the previously accepted exchanges. If the application still returns it, document the trigger and recommend an OpenAPI update. |
| `removed_error_code` | Match the former code to its status, media type and named examples. |
| Body field changes, including `field_enum_changed` | Compare the actual value or missing field at the reported path with the before/after declarations. Check request or response direction, media type and response status. |
| Query parameter changes | Inspect the displayed request URL for the named parameter. Check its presence against the new declaration and the intended success or error. |
| `contract_changed` | Compare the named section and its referenced definitions with the accepted snapshot. Inspect the prose and examples that depend on it. |

Preserve examples that still reproduce the intended outcome, including deliberately invalid requests that demonstrate an error. Identify stale examples supplied by the OpenAPI source for the developer. Record verified differences between behavior and the current contract as gaps.

## Verify and finish

Record a decision only when the developer explicitly requests it. Run the matching command from the project root, substituting the exact operation key. When both a removal and the full list are approved, record the individual removal first.

| Requested decision | Command |
| --- | --- |
| Accept the current contract for one reviewed operation | `python3 .open-docs/tool/build_openapi.py --accept 'METHOD /path'` |
| Confirm one missing operation and retain its card | `python3 .open-docs/tool/build_openapi.py --accept-removal 'METHOD /path'` |
| Accept the entire current list of methods and paths | `python3 .open-docs/tool/build_openapi.py --accept-routes` |

After editing cards or recording an acceptance, rerun `python3 .open-docs/tool/build_openapi.py --check` once for the selection. Use the updated `example_coverage.gaps` to verify the edits. For a coverage-only check, `python3 .open-docs/tool/build_openapi.py --check-examples` exits 1 for incomplete exchanges. A corrected card can cover every outcome while contract changes still await acceptance.

Build once with `python3 .open-docs/tool/build_openapi.py`. Return the changed card paths and `.open-docs/site/index.html`. Identify any incomplete examples, verified contract gaps and decisions still pending in the requested scope.
