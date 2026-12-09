---
name: wts-batch
description: Document a list of OpenAPI operations, a path prefix or the whole API, and resume unfinished work.
---

# Document a selection

1. **Select.** Read the configured OpenAPI source once. If configuration is missing, ask the developer to invoke `wts-init`. Select the requested method/path pairs, a slash-delimited prefix or all operations. Sort by path, then method. Report missing requested keys.
2. **Resume.** Keep progress in `.open-docs/batch.json`: ordered keys in `selected`, key → project-relative card path in `completed`, key → reason in `unresolved`. Reuse matching completed cards, including from overlapping selections. For older entries without paths, match the card’s first heading. Before reuse, run `python3 .open-docs/tool/build_openapi.py --check` once. Within the selection, queue missing cards, incomplete examples and changes flagged for review.
3. **Describe pending operations** in order with [wts-describe](../wts-describe/SKILL.md). Save each card before atomically updating progress. After an interruption, reuse the card already on disk and preserve human edits. Record removed operations and unresolved examples with their reason, then continue.
4. **Finish once for the selection.** Run the builder with `--check-examples` and reconcile progress with gaps in the selected operations. Record [acceptance](../wts-refresh/SKILL.md#verify-and-finish) only on explicit request. Build HTML once without flags. Return completed, remaining and unresolved counts, the progress file and the HTML path.
