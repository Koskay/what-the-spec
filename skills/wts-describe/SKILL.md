---
name: wts-describe
description: Write or revise a card for one OpenAPI operation, including success, reproducible errors and evidence of unhandled exceptions or undocumented responses.
---

# Describe one operation

Read the source selected in `.open-docs/config.json`. If setup is missing, direct the developer to explicitly invoke `wts-init`. Load the source with the project's parser or export command. Match the HTTP method and templated path in `paths`. If the request is ambiguous, show the matching operations.

Use the configured OpenAPI document as the sole source of the public contract. Read the operation, inherited parameters, request media types and response definitions, including references, status ranges and the default response. Use evidence from a call, test or implementation to establish a reproduction or identify a gap. An example can show one value of a field. Its type, required status and allowed values come from the schema.

Get the selected operation's outcome IDs from `python3 .open-docs/tool/build_openapi.py --list-outcomes 'METHOD /path'`, or reuse the IDs from the current batch's built reference. Write the card in the [conversation language](#conversation-language) using the [card format](CARD.md). Reuse the existing card for the method and path. Preserve human explanations that still match the evidence.

- Give the caller a simple worked example for each successful outcome and each documented error. State any setup they need, show the concrete HTTP request, then show its expected status and body. Use actual path and query values, required headers and the smallest body that triggers the case. Say where IDs or credentials come from when the caller must supply their own.
- For success, explain what the caller gets or what changes. For an error, show which input or state triggers it. Prefer the contract's example and fill missing examples using its declared shapes. Multiple examples may illustrate the same status. Treat a code seen in one response as an example value unless the contract defines it as a supported code.
- Identify an empty body explicitly. For a file response, show its content type and how to verify the downloaded bytes. Mark composed examples as illustrative and recorded exchanges as observed. If available evidence cannot establish a request or expected result, report the missing detail and leave the case unresolved.
- Compare client-visible behavior with the matching OpenAPI response, however the application produces it. A missing status belongs in a contract gap. When the status is declared but a media type, body or specific error code is undocumented, keep the declared schema intact. Show any recorded exchange as an observed example and name the missing detail in a gap. An omitted body schema leaves the body unspecified. A broad string type alone promises no particular error code.
- Write the gap in the caller's terms: what to send, what the API returned or what failure the evidence establishes, and what OpenAPI says about it. Recommend the smallest contract clarification. For a verified escaping exception with an unknown HTTP result, describe the triggering condition and ask which response the contract should specify. Keep internal symbols and evidence in optional Markdown source notes. Generic infrastructure risks alone do not establish a route-specific gap.
- Include SQL counts only for a measured call with its revision.

For a standalone card, run `python3 .open-docs/tool/build_openapi.py --check-examples`. Inspect the gaps for this operation, fill each missing side that the evidence supports and report any remaining outcome IDs. If the developer explicitly asks to accept this operation, run `python3 .open-docs/tool/build_openapi.py --accept 'METHOD /path'` after reviewing the card. Rebuild with `python3 .open-docs/tool/build_openapi.py` and return the card and HTML paths and any contract gaps needing a developer decision.

When called from [wts-refresh](../wts-refresh/SKILL.md) or [wts-batch](../wts-batch/SKILL.md), save the card and return its path and unresolved outcomes to that workflow. It handles project-wide checks, any requested acceptance and the final HTML build for the selection.

## Conversation language

Write all authored prose in the language the user is speaking to the agent. Apply this to cards, outcome explanations, finding titles, recommendations, progress reasons and handoff notes. Follow any explicit language request for a particular deliverable. Keep the card format's reserved headings, marker and fence labels exact. Preserve routes, outcome IDs, source symbols and literal API messages.
