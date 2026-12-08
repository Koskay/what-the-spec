# What the Spec?

**What the Spec?** shows what an API call accepts, what it returns and how to reproduce each outcome. The published OpenAPI document defines the public contract. A coding agent adds worked examples and flags any confirmed behavior the contract leaves unspecified. It saves its findings in a Markdown card alongside your code.

## Example card

Imagine you're building a sign-up form. After a successful submission you need the new user's ID. If someone submits the form twice, you need to know what response the form should handle. Here's an illustrative card for `POST /users`.

Start with an email address that nobody has registered. Send the following request twice.

```http
POST /users
Content-Type: application/json

{"email": "alex@example.com"}
```

| Call | What happens | Expected response |
| --- | --- | --- |
| First submission | The API creates a user. The returned `id` identifies that user. | `201 Created` · `{"id": 42, "email": "alex@example.com"}` |
| Same request again | The email already belongs to the first user. The API leaves that account unchanged, and the form can prompt the person to sign in. | `409 Conflict` · `{"code": "email_already_registered"}` |

The offline HTML reference shows each request and response schema alongside a concrete example. The agent explains how to reproduce a success or error and labels recorded exchanges. For example, an API can declare 415 and return a JSON error in practice. If OpenAPI omits the body, the page shows that omission beside the recorded response. Reviewed operations show changes to response statuses, body fields and previously declared error codes. [Card format](skills/wts-describe/CARD.md)

## Build from OpenAPI

From the API project root, run the builder with Python 3 and an OpenAPI 3.0 or 3.1 contract:

```sh
python3 .open-docs/tool/build_openapi.py --openapi contracts/openapi.json
```

Open `.open-docs/site/index.html` in a browser. You can also pipe a project's offline export into the command with `--openapi -`. If `.open-docs/config.json` already identifies a source file or export command, run the builder without arguments. The build works independently of the agent skills. [Source configuration, examples and supported inputs](tool/templates/README.md)

## Get started

1. Open your **API project** in your coding agent. Ask it to install What the Spec? from this repository. Include the Git URL and the [installation guide](INSTALL.md).
2. Invoke `wts-init` yourself (`$wts-init` in Codex or `/wts-init` in Claude Code). It records how your project obtains its current OpenAPI document.
3. Invoke `wts-describe` with a method and path from your API. For the sign-up example, ask *“Describe `POST /users`. What changes after a successful call, and how do I reproduce each documented error?”* The agent saves the card in `.open-docs/cards/`.

## Choose a skill

| Skill | When to use it | Result |
| --- | --- | --- |
| [`wts-init`](skills/wts-init/SKILL.md) | First use in this project | Configures an existing OpenAPI file or the project's export command. |
| [`wts-describe`](skills/wts-describe/SKILL.md) | You need to understand one operation | Shows how to reproduce each outcome and explains effects or prerequisites beyond the schemas. |
| [`wts-batch`](skills/wts-batch/SKILL.md) | You want a list, a path prefix such as `/users`, or the entire API | Selects operations from OpenAPI and saves each completed card. A later session can resume the batch. |
| [`wts-refresh`](skills/wts-refresh/SKILL.md) | The checker has flagged existing cards | Uses the report to revisit the affected explanations and examples. |

## Which outcomes still need an example?

Run `python3 .open-docs/tool/build_openapi.py --check-examples` at any time, including before the first review. The JSON report counts covered outcomes and lists each gap by operation and outcome ID. In the HTML, select **Only routes with incomplete examples**, then choose a marked outcome to see what it needs.

Each outcome needs its own request and expected response. If OpenAPI gives two reasons for a `409`, a worked example for one leaves the other open. A Markdown card can supply the request for a response example already in OpenAPI. A status line such as `HTTP/1.1 204 No Content` is sufficient for an empty response. The checker inspects the examples offline. The agent still needs to establish which inputs or prior state actually produce each outcome.

## How will I know when a card is out of date?

Suppose `POST /users` still returns `409`, but its shared error schema drops `email_already_registered`. The checker flags the operation and its duplicate-email example in the CLI report and the generated HTML. To start tracking this operation, review its current contract and explicitly accept it once:

```sh
python3 .open-docs/tool/build_openapi.py --accept 'POST /users'
```

After a contract change, use the configured OpenAPI file or export command to check reviewed operations and rebuild the page:

```sh
python3 .open-docs/tool/build_openapi.py --check
python3 .open-docs/tool/build_openapi.py
```

The JSON report matches operations by **HTTP method and path template** and follows local `$ref` links. Body findings identify the field, its media type, the response status where applicable, and the examples to review. Query parameter findings use the URL in the displayed request.

| Change | What you see |
| --- | --- |
| OpenAPI adds a `409` response | The new status is marked. If it has no example pairing a request with its response, the card calls for one. |
| OpenAPI removes a `415` response | The card flags the removal. Expand a previously accepted example to see the request and response it documented. |
| An optional `nickname` field is added | The operation lists the addition. Existing examples that omit it remain valid. |
| A request now requires `locale` | Examples that send a JSON object without `locale` are marked for review. |
| The request field `locale` used to allow `"en"` and `"ru"` and now allows only `"en"` | The example sending `{"locale":"ru"}` is marked. The example sending `{"locale":"en"}` still matches. |
| The query parameter `page` becomes required | An example calling `GET /users` is marked. An example calling `GET /users?page=2` already supplies it. |
| A response drops `avatar` from each player | An example returning a player with `avatar` is marked. An empty list still matches. |
| A field changes from `number` to `integer` | An example containing `1.5` is marked. One containing `2` still matches. |

For error responses and `default`, the checker also compares string codes explicitly declared by `enum` or `const` on the top-level `code` field. If a change has no specific finding, the CLI and HTML flag the affected part of the operation for review. For example, changing only `maxLength` in a referenced request model flags the request body.

You can then use `wts-refresh` to revisit the flagged examples. The finding stays visible across builds until you explicitly accept the updated contract for that operation.

The checker can only see changes expressed in OpenAPI. For example, the sign-up handler could start treating `Alex@example.com` and `alex@example.com` as the same address while the contract stays identical. When changing a rule like that, rerun `wts-describe` for `POST /users` to review the card against the handler and record any errors that OpenAPI omits. SQL counts, when available, belong to a measured request and its revision.

## Which routes are new?

After configuring the source, run `python3 .open-docs/tool/build_openapi.py --accept-routes` to save the current list of methods and paths. Existing routes can still be waiting for their first card. If the API later adds `GET /users` alongside an existing `POST /users`, `--check` flags only the new operation. The HTML links to it and shows whether it has a Markdown card. A path rename appears as one removal and one addition.

Run `--accept-routes` again when you want to accept the **whole current list**. Each operation's statuses, schemas and examples still use its own explicit `--accept 'METHOD /path'` for comparison.

To confirm one intentional removal, use its exact method and path template:

```sh
python3 .open-docs/tool/build_openapi.py --accept-removal 'GET /users/{id}'
```

The next check clears that removal and keeps all other changes pending. The Markdown card stays on disk. If the route returns, it needs a fresh operation review and appears as an addition when route-list tracking is active.

## What lives in your project?

Installation copies only the contents of `tool/` and the four skills into the API project. The What the Spec? test suite lives in this repository under `tests/`.

The shared skill instructions and tool files live in `.open-docs/tool/`. The agent discovers the skills through its usual project skills directory. Source configuration, authored cards and batch progress live alongside the tool. The HTML output defaults to `.open-docs/site/index.html`. Explicitly accepted operation snapshots live in `.open-docs/reviewed/` and the accepted route list lives in `.open-docs/reviewed-routes.json`.
