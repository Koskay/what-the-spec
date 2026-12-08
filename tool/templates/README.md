# Render the API reference

## Build from a contract

The builder reads an OpenAPI 3.0 or 3.1 document and writes a standalone `.open-docs/site/index.html`. Run it from the API project root. Each of these commands selects one source:

```sh
python3 .open-docs/tool/build_openapi.py --openapi contracts/openapi.json
make -s export-openapi | python3 .open-docs/tool/build_openapi.py --openapi -
python3 .open-docs/tool/build_openapi.py
```

The last command reads `.open-docs/config.json`. Set `source.file` to a project-relative contract path, or set `source.cwd` and `source.argv` to run an existing offline exporter. Run configured commands only from projects you trust. For example, a FastAPI service with an installed package and a local virtual environment can export its contract without starting a web server:

```json
{
  "source": {
    "cwd": "services/game-ledger",
    "argv": [".venv/bin/python", "-B", "-c", "import json; from game_ledger.main import create_app; print(json.dumps(create_app().openapi()))"]
  }
}
```

To use this checkout directly, run `python3 tool/build_openapi.py --project-root /path/to/api-project`. An explicit `--output PATH` overrides the destination. JSON uses the Python standard library. YAML requires PyYAML in the builder's Python environment. Bundle external references into the source document first.

The page lists methods and path templates, declared statuses, media types and schemas. Each named response example gets its own outcome. Error codes declared by an enum or constant on the response's `code` property are also shown when they lack an example. Each request and response panel displays the OpenAPI types and required fields alongside the example. Open **View OpenAPI source** for nested schemas, constraints and referenced models. A missing schema is identified even when a card contains an observed body. The builder reads the OpenAPI document and Markdown cards offline.

Request and response examples with the same key are paired when the key identifies a single request media type. Independent request samples stay in the request definition. For contracts that supply `x-path-parameters`, `x-invalid-request` or `x-request-bytes-hex` on a response example, the request uses those explicit values. Binary bytes are marked as hex. Examples carry OpenAPI provenance. The builder does not derive SQL counts or infer runtime effects.

## Check a reviewed operation

Use `--accept 'METHOD /path'` after reviewing that operation. It writes one snapshot under `.open-docs/reviewed/` containing the operation, its path parameters, referenced definitions and example IDs. Repeating the command replaces that operation's snapshot. Both acceptance and checking accept the same configured source, file or stdin as a build.

Use `--check` to print the JSON report. Exit status 0 means the supported checks found no changes against accepted snapshots. Status 1 indicates route list changes, contract findings or a missing reviewed operation. Status 2 indicates a command, input or snapshot error. The report includes the number of operations still awaiting their first review and the current `example_coverage`.

Use `--accept-routes` to save the full sorted set of current operation keys in `.open-docs/reviewed-routes.json`. Before the first explicit acceptance, `route_changes` is `null`. Afterward it contains `added` and `removed` arrays. Each entry gives the exact operation key and the current Markdown card path, or `null` if no card exists. Builds, checks and single-operation acceptance preserve this list. Accepting the list preserves the individual snapshots, including those reported in `absent_reviewed_operations` if a reviewed operation is still missing.

Use `--accept-removal 'METHOD /path'` to confirm one absent key from an accepted operation or route list. The command records the decision under `.open-docs/reviewed/` and keeps its Markdown card. A second confirmation is safe. This clears the key from both removal reports. If it reappears, review it again with `--accept 'METHOD /path'`. With list tracking active, it also appears in `route_changes.added` until the developer accepts the current list.

Response keys are compared exactly, including ranges such as `4XX` and the `default` response. A `status_added` finding sets `needs_example` when none of that status's outcomes pairs a request and response from OpenAPI or the card. A `status_removed` finding lists examples from the accepted version. Expand a former example in the HTML review notice to read the saved exchange. Older snapshots can recover examples from their saved OpenAPI document and any previously indexed error example IDs. Card-only transcripts become available with the next explicit acceptance.

For statuses that remain declared, removed error codes are matched to examples by status, media type and response code value. When an example also disappears, its last reviewed title and ID remain in the report. A regular build displays the same findings in HTML. Only an explicit acceptance updates the reviewed version.

Body field findings compare the accepted and current schemas for each shared media type and response status. They include a field path and its before and after types and required status. For example, `$.players[].name` identifies a field inside each player in a list. The checker follows local references, nested objects, arrays and homogeneous maps. A new or removed object is reported at its own path.

The example list identifies current, parseable JSON request or response bodies affected by a change. A `field_enum_changed` finding gives the old and new allowed values from `enum` or `const`. A null `enum` in the report means the field had no finite list of allowed values. An omitted optional parent or an empty array contributes no nested objects to check. Relaxing a request rule can flag an error example that used the former restriction. For polymorphic object alternatives, the checker compares their combined field declarations and leaves branch-specific example attribution to the reviewer. Recursive references are expanded once along each path.

Query findings cover added and removed parameters and changes in requiredness. They use the effective parameter after path-level inheritance and operation-level overrides. For a named query parameter using form serialization, the checker reads the displayed request URL and identifies the examples affected by its presence or absence. Other encodings and exploded objects may require manual example review.

If a changed section has no detailed finding, `contract_changed` identifies the operation and the section to inspect, such as `requestBody`, `responses / 200` or `parameters / header / X-Region`. This also covers changes in referenced definitions, such as a new string pattern. The example list for a section-level finding is empty. Operation matching uses the HTTP method and path template, so changing only `operationId` keeps the review current.

## Check example coverage

Run `python3 .open-docs/tool/build_openapi.py --check-examples` to check current outcomes independently of review history. The command prints `total`, `covered` and `gaps`, with exit status 0 for full coverage, 1 for gaps and 2 for an input or build error. Each gap identifies the operation, status, media type, exact outcome ID, affected sides and the card path when present. Adding the missing side clears the gap on the next check or build. Accepting a snapshot alone leaves coverage unchanged.

Coverage uses the request and response displayed for the same outcome, including each named OpenAPI example, declared error code and authored case. Prose, schema definitions, external example links and samples from a sibling outcome cannot supply a missing transcript. A request needs the operation's method and a target with concrete values. A response needs a numeric HTTP status matching its OpenAPI key. An exact response key takes precedence over its range, then `default`. These checks use the HTTP start lines. Body validity, authentication and the steps that trigger a particular result still require review.

## Render prepared data

From the root of an API project with What the Spec? installed, pass prepared presentation data to the template with Python 3:

```sh
python3 .open-docs/tool/render_html.py reference.json
```

Open `.open-docs/site/index.html` directly in a browser. The page embeds its CSS, JavaScript and data. The command also accepts JSON on stdin and an optional `--output PATH`. From this repository use `python3 tool/render_html.py`.

## Presentation data

The builder merges Markdown cards from the API project's `.open-docs/cards/` into this data in memory. Use `--list-outcomes 'METHOD /path'` to get the operation's exact OpenAPI outcome IDs. A matching card can supply missing request and response examples. When different causes share one ID, nested case sections add a separate selectable example for each cause. Each contract gap includes the trigger and a suggested change. Source lists stay in the authored file. If a card or annotation loses its match, the build reports its file and target on stderr and keeps the authored file intact.

```json
{
  "title": "Accounts API",
  "operations": [
    {
      "method": "POST",
      "path": "/users",
      "group": "Users",
      "title": "Create a user",
      "summary": "Register an email address and get the user ID back.",
      "outcomes": [
        {
          "id": "created",
          "status": 201,
          "title": "Account created",
          "description": "Submit an unused address. The returned ID identifies the new account.",
          "request": "POST /users\nContent-Type: application/json\n\n{\"email\":\"alex@example.com\"}",
          "response": "HTTP/1.1 201 Created\nContent-Type: application/json\n\n{\"id\":42,\"email\":\"alex@example.com\"}",
          "example_kind": "illustrative"
        },
        {
          "id": "email-already-registered",
          "status": 409,
          "title": "Email already registered",
          "description": "Submit the request again. The existing account keeps its ID.",
          "request": "POST /users\nContent-Type: application/json\n\n{\"email\":\"alex@example.com\"}",
          "response": "HTTP/1.1 409 Conflict\nContent-Type: application/json\n\n{\"code\":\"email_already_registered\"}",
          "example_kind": "illustrative"
        }
      ]
    }
  ]
}
```

- The document requires `title` and an `operations` array. Each operation requires `method`, the exact OpenAPI path template in `path`, and an `outcomes` array. Both arrays may be empty while documentation is in progress.
- Operation links use the HTTP method and path template. Each outcome requires a stable `id` unique within its operation, a `title` and a `status`. The status can be a number or an OpenAPI response key such as `2XX` or `default`. Several outcomes can share a status.
- Supply `request` and `response` as separate HTTP transcripts. Include headers and bodies as recorded. A response consisting of `HTTP/1.1 204 No Content` documents an empty response body. Omitting `response` shows that an example is missing. Set `example_kind` to `illustrative` for a composed example or `observed` for a recorded exchange.
- An operation can include `group`, `title` and `summary`. An outcome can include a `description` with the triggering state and effect.
- To display a finding, supply its text in `review` on the affected operation or outcome. Building the page writes only the HTML output. Reviewed contracts stay under the developer's explicit control.
