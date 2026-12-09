---
name: wts-describe
description: Explain one OpenAPI operation in a card with its purpose, observable effects and reproducible outcomes.
---

# Describe one operation

1. **Find the operation.** Match the requested method and path in the OpenAPI source from `.open-docs/config.json`. If setup is missing, ask the developer to invoke `wts-init`. Get its outcome IDs with `python3 .open-docs/tool/build_openapi.py --list-outcomes 'METHOD /path'` or reuse the batch’s IDs.
2. **Find the rules.** Start with a normal call. What does the caller get, and what changes? Follow the operation through checks, called code and error handling wherever they live. Use route tests or recorded calls to connect each meaningful input or prior state to its result. Look for different results under the same status. Compare them with the declared outcomes, including referenced schemas.
3. **Write the card.** Follow [CARD.md](CARD.md) for syntax and HTTP examples. Open with the purpose and observable effect. Give each case a concrete title and explain the condition and consequence in a sentence or two. Show shared setup once. Preserve accurate human edits. If only the schema is available, state what it guarantees. For an unexplained outcome, identify the missing fact. For a verified mismatch, say exactly what to clarify in OpenAPI.
4. **Check this operation.** Read the summary and case titles together. Could a caller predict the result? Check each example against its stated condition. In batch or refresh mode, return the card path and unresolved outcomes. For a standalone card, run the builder with `--check-examples`, fill supported gaps for this operation, then run it without flags to build HTML. Return both paths and remaining gaps. Use `--accept 'METHOD /path'` only on explicit request.

## Conversation language

Write in the user's language unless they request another. Preserve format markers, identifiers and literal API messages.
