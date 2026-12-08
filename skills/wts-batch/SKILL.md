---
name: wts-batch
description: Document a requested list of OpenAPI operations, a path prefix, or the whole API in resumable batches.
---

# Document a selection

Use the source in `.open-docs/config.json`. A missing configuration calls for an explicit `wts-init` by the developer. Parse the OpenAPI document once for selection. Enumerate the HTTP methods under each path, excluding path-level fields such as `parameters`. Use the method and path template as the operation key.

An explicit list selects exactly those keys. A prefix selects the path itself and descendants at a slash boundary. For example, `/games` selects `/games/{id}` and leaves `/games-archive` outside the selection. Sort the selection by path and then method. Report any requested key missing from the document.

Save the selection and progress in `.open-docs/batch.json`. Store `selected` as the ordered operation keys, `completed` as a mapping from key to project-relative card path, and `unresolved` as a mapping from key to reason. On resumption, load the saved selection. For older progress that lists completed keys without paths, locate the cards by their first heading. Reuse completed entries across overlapping batches when the card matches the operation and the combined card and OpenAPI examples still cover its outcomes. Queue missing cards or examples and preserve existing human edits.

Before reusing completed cards, run `python3 .open-docs/tool/build_openapi.py --check` once. Match the report to the saved selection. Review flagged examples even when they already contain both HTTP messages, using the [refresh findings guide](../wts-refresh/SKILL.md#update-the-affected-cards). An outstanding acceptance can remain after the example is correct.

Use the [conversation language](../wts-describe/SKILL.md#conversation-language) for new or revised prose, including after resumption. Process pending operations in selection order using [wts-describe](../wts-describe/SKILL.md). Before recording completion, check that a caller can reproduce every success and each documented error using the card and the matching OpenAPI examples. Save the card, then replace the progress file atomically. If interrupted between writes, inspect the existing card, preserve human edits and fill missing examples. Record removed operations and cases missing the evidence for a complete example in `unresolved` so the rest of the batch can proceed.

Run `python3 .open-docs/tool/build_openapi.py --check-examples` once for the batch. Match gaps by operation key to the saved selection and reconcile any affected completed entries with `unresolved`. If the developer explicitly requested a review decision, follow the [acceptance commands](../wts-refresh/SKILL.md#verify-and-finish) for that scope. Build once with `python3 .open-docs/tool/build_openapi.py`. Report the number completed, remaining and unresolved, the progress file and the generated HTML path.
