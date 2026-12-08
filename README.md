# What the Spec?

OpenAPI tells you that a buy-in can return `409`. A developer integrating the API also needs to know what triggers that conflict, how to reproduce it, and what happens to the player's balance. **What the Spec?** pairs an operation's OpenAPI contract with an explanation written by a coding agent that can read the implementation.

For example, a game offers red and white chips. Requesting a blue chip illustrates one specific conflict:

```http
POST /games/1/buy-ins
Content-Type: application/json

{"player_id": 1, "chips": {"blue": 1}}
```

The expected response is `409` with `{"code": "unknown_chip_color", "details": {"color": "blue"}}`. If a later contract drops that code, the card needs a review even if `409` remains valid for other reasons.

**Project status.** The four agent skills and project-local installation are available. You can configure a source and author cards. The standalone contract checker and HTML renderer are planned. The checks below describe their intended behavior.

## Get started

1. Open your **API project** in your coding agent. Ask it to install What the Spec? from this repository. Include the Git URL and the [installation guide](INSTALL.md).
2. Invoke `wts-init` yourself (`$wts-init` in Codex or `/wts-init` in Claude Code). It records how your project obtains its current OpenAPI document.
3. Try one operation. For example, ask *“Describe `POST /games/{id}/buy-ins`. What changes after a successful call, and how do I reproduce each documented error?”* The agent saves the card in `.open-docs/cards/`.

## Choose a skill

| Skill | When to use it | Result |
| --- | --- | --- |
| [`wts-init`](skills/wts-init/SKILL.md) | First use in this project | Configures an existing OpenAPI file or the project's export command. |
| [`wts-describe`](skills/wts-describe/SKILL.md) | You need to understand one operation | Explains its effects, prerequisites and examples, with pointers to the implementation. |
| [`wts-batch`](skills/wts-batch/SKILL.md) | You want a list, a path prefix such as `/games`, or the entire API | Selects operations from OpenAPI and saves each completed card. A later session can resume the batch. |
| [`wts-refresh`](skills/wts-refresh/SKILL.md) | The checker has flagged existing cards | Uses the report to revisit the affected explanations and examples. This workflow requires the planned checker. |

## What will the checker catch?

The checker will compare each current operation, identified by **HTTP method and path template**, with its last reviewed contract. It will follow schema references so a change to a shared model reaches every affected card.

| Change in OpenAPI | What the report should show |
| --- | --- |
| A new operation appears, or an existing one disappears | The added or removed method and path. |
| A request field becomes required or a response field changes type | The affected operation and field, including fields defined in referenced schemas. |
| A response status or declared error code is added or removed | The status or code that changed and any documented example that still uses a removed outcome. |
| A new declared error has no reproduction example | The operation and the outcome that needs an example. |

Building the HTML will use the same findings as the command-line check. A developer will be able to inspect the change before accepting a new baseline for that operation. A behavior change that leaves OpenAPI identical requires a review of the implementation. SQL counts, when available, belong to a measured request and its revision.

## What lives in your project?

The shared skill instructions and tool files live in `.open-docs/tool/`. The agent discovers the skills through its usual project skills directory. Source configuration, authored cards and batch progress live alongside the tool. The checker and renderer will use `.open-docs/reviewed/` for confirmed contracts and `.open-docs/site/index.html` for the generated documentation.
