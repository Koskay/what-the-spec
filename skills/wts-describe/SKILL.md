---
name: wts-describe
description: Write or revise the developer-facing card for one OpenAPI operation, including the successful effect, declared errors, and reproducible examples.
---

# Describe one operation

Read the source selected in `.open-docs/config.json`. If setup is missing, direct the developer to explicitly invoke `wts-init`. Load the source with the project's parser or export command. Match the HTTP method and templated path in `paths`. If the request is ambiguous, show the matching operations.

Read the operation, path-level parameters, referenced schemas and existing examples. Follow the selected route into the handler or tests only as far as necessary to establish the behavior. If only a contract is available, describe the documented behavior and identify any effect that needs confirmation.

Write an English Markdown card under `.open-docs/cards/`. Use the exact method and path as the first heading, for example `# POST /games/{id}/buy-ins`. Reuse the existing card with that heading. For a new card, choose a descriptive unused filename. Preserve existing human explanations where they still match the evidence.

- Explain the successful effect and the meaning of the response. A returned ID should identify the resource it names.
- For each declared error case, give the triggering state, request and expected response. Distinguish different causes that share an HTTP status. Prefer examples supplied by the contract. Label newly composed examples as illustrative until observed.
- If the implementation handles an error missing from OpenAPI, identify the gap for the developer. Treat undocumented effects and unmeasured SQL counts as unknown.
- Give project-relative source paths and symbols for behavioral claims. These pointers let a future reviewer revisit the explanation.

Return the card path and any unresolved contract gaps. Writing a card leaves its last reviewed OpenAPI snapshot intact.
