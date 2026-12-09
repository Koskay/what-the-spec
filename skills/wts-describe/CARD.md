# Operation card format

Save one Markdown file in `.open-docs/cards/` per HTTP method and path template. The builder reads the heading to identify the operation. Put the format marker directly on the next line. The following card illustrates the syntax.

~~~~markdown
# GET /accounts/{id}
<!-- wts-card: 1 -->

Returns the current display name for the account identified by the path ID.

## Outcome `200/application%2Fjson` Account found

The creation response supplied account ID 42. Its current display name is Alex.

```http request illustrative
GET /accounts/42
```

```http response illustrative
HTTP/1.1 200 OK
Content-Type: application/json

{"id":42,"name":"Alex"}
```

## Outcome `404/application%2Fjson` Unknown account

Account 999 does not exist. The lookup returns 404.

```http request observed
GET /accounts/999
```

```http response observed
HTTP/1.1 404 Not Found
Content-Type: application/json

{"detail":"Account 999 was not found"}
```

## Undocumented response `Missing body for 404`

OpenAPI lists 404 for an unknown account and leaves the body unspecified. A recorded lookup of account 999 returned JSON with a detail field.

### Recommendation

Document application/json and the detail string if clients can rely on this response format.

### Sources

- tests/accounts.http — unknown account example
~~~~

- Copy the exact outcome ID from `build_openapi.py --list-outcomes 'METHOD /path'`. Use one section per ID. An optional title after the closing backtick names the example in the outcome list.
- A finished example shows any prerequisite, the request to send and the expected response. Supply each HTTP fence that the matching OpenAPI example leaves missing. Use `observed` for a recorded message and `illustrative` for a composed one. Keep the status line for an empty response and describe binary bodies in the text.
- When several causes share one OpenAPI outcome ID, document the first in the outcome section. Start each additional example under it with `` ### Case `stable-slug` Short title ``. Give that case its own setup, request and response fences. Each case appears separately in the outcome list. When OpenAPI already gives a cause its own ID, use that ID directly.
- Use `` ## Unhandled exception `short title` `` for a verified failure without an established HTTP result. Use `` ## Undocumented response `short title` `` for a known HTTP response with a missing contract detail. Give the finding a caller-facing title, explain the trigger and the specific omission, then add a `### Recommendation`. A recommendation can ask the API owner to decide what clients can rely on.
- A finding may include project-relative paths in a `### Sources` list for future verification. These notes stay in the authored Markdown.
- Cards from before the format marker are displayed as operation notes. When revising one, preserve its human explanations and move them into the appropriate sections.
