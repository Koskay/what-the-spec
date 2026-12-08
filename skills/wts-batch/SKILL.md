---
name: wts-batch
description: Document a requested list of OpenAPI operations, a path prefix, or the whole API in resumable batches.
---

# Document a selection

Use the source in `.open-docs/config.json`. A missing configuration calls for an explicit `wts-init` by the developer. Parse the OpenAPI document once for selection. Enumerate the HTTP methods under each path, excluding path-level fields such as `parameters`. Use the method and path template as the operation key.

An explicit list selects exactly those keys. A prefix selects the path itself and descendants at a slash boundary. For example, `/games` selects `/games/{id}` and leaves `/games-archive` outside the selection. Sort the selection by path and then method. Report any requested key missing from the document.

Save the selection and progress in `.open-docs/batch.json`. Keep the selected operation keys, completed keys and unresolved keys with their reasons. On resumption, load the existing selection. Recheck that a completed card exists before skipping it. Preserve completed work when a requested scope overlaps a prior batch.

Process one operation at a time using the authoring workflow in [wts-describe](../wts-describe/SKILL.md). Save each card before recording the key as complete. An interruption between those writes can be recovered by matching the existing card's heading. Record a removed operation or unavailable evidence explicitly so the rest of the batch can proceed.

Report the number completed, remaining and unresolved, and the progress file. A new session can continue from that file.
