"""Check current example coverage through the CLI and offline HTML builder."""

import json

from test_build_openapi import OpenApiBuildCase
from test_render_html import ReferenceData


class ExampleCoverageTests(OpenApiBuildCase):
    key = "PATCH /accounts/{id}"

    def build(self, *args, code=0):
        result = self.run_build("--openapi", "-", *args)
        self.assertEqual(result.returncode, code, result.stderr)
        return result.stdout

    def test_each_outcome_needs_its_own_exchange_even_after_acceptance(self):
        target = "409/application%2Fjson/code/locked"
        cards = self.config.parent / "cards"
        cards.mkdir()
        card = cards / "accounts.md"
        card.write_text(f"""# {self.key}
<!-- wts-card: 1 -->

## Outcome `204/` Account updated

```http request illustrative
PATCH /accounts/4
```

```http response illustrative
HTTP/1.1 204 No Content
```

## Outcome `{target}`

The owner locked the account.

### Case `closed` Closed account

```http request observed
PATCH /accounts/7
```

```http response observed
HTTP/1.1 409 Conflict

{{"code":"locked"}}
```
""")
        self.op["responses"]["409"] = {"description": "Conflict", "content": {
            "application/json": self.conflict, "text/plain": {"example": "Name taken"}}}
        self.spec["paths"]["/health"] = {"get": {"responses": {"200": {"description": "Healthy"}}}}
        report = json.loads(self.build("--check-examples", code=1))
        self.assertEqual((report["total"], report["covered"]), (7, 3))
        self.assertEqual([(g["operation"], g["outcome_id"], set(g["issues"])) for g in report["gaps"]], [
            ("GET /health", "200/", {"request", "response"}),
            (self.key, target, {"request", "response"}),
            (self.key, "409/text%2Fplain/value/0", {"request"}),
            (self.key, "default/", {"request", "response"})])
        self.assertNotIn("card", report["gaps"][0])
        self.assertEqual(report["gaps"][1]["card"], ".open-docs/cards/accounts.md")
        self.assertEqual(report["gaps"][2]["media_type"], "text/plain")
        self.assertFalse(self.output.exists())
        self.assertFalse((self.config.parent / "reviewed").exists())
        self.build("--accept", self.key)
        snapshot, = (self.config.parent / "reviewed").glob("*.json")
        accepted = snapshot.read_bytes()
        checked = json.loads(self.build("--check"))
        self.assertEqual(checked["findings"], [])
        self.assertEqual(checked["example_coverage"], report)
        self.build()
        parser = ReferenceData()
        parser.feed(self.output.read_text())
        operations = json.loads("".join(parser.payload))["operations"]
        rendered = {(op["method"] + " " + op["path"], o["id"]): o["example_issues"]
                    for op in operations for o in op["outcomes"] if "example_issues" in o}
        self.assertEqual(rendered, {(g["operation"], g["outcome_id"]): g["issues"] for g in report["gaps"]})
        self.assertEqual(sum(op["covered_outcomes"] for op in operations), report["covered"])
        self.assertEqual(snapshot.read_bytes(), accepted)

    def test_card_supplies_missing_side_and_template_or_range_needs_concrete_values(self):
        self.op["responses"] = {"4XX": {"description": "Client error", "content": {
            "application/json": {"examples": {"taken": {"value": {"detail": "Conflict"}}}}}}}
        # The named OpenAPI request has a body but its path still has {id}.
        report = json.loads(self.build("--check-examples", code=1))
        gap, = report["gaps"]
        self.assertEqual(set(gap["issues"]), {"request", "response"})
        self.assertIn("placeholders", gap["issues"]["request"])
        self.assertIn("concrete status", gap["issues"]["response"])
        self.build("--accept", self.key)
        cards = self.config.parent / "cards"
        cards.mkdir()
        card = cards / "accounts.md"
        card.write_text(f"""# {self.key}
<!-- wts-card: 1 -->

## Outcome `{gap['outcome_id']}`

```http request illustrative
PATCH /accounts/7
```

```http response illustrative
HTTP/1.1 409 Conflict

{{"detail":"Conflict"}}
```
""")
        self.assertEqual(json.loads(self.build("--check-examples")), {"total": 1, "covered": 1, "gaps": []})
        # The new exact key now owns 409 and its OpenAPI body example has no paired request.
        self.op["responses"]["409"] = {"description": "Conflict", "content": {
            "application/json": {"example": {"detail": "Conflict"}}}}
        report = json.loads(self.build("--check-examples", code=1))
        exact, wildcard = report["gaps"]
        self.assertEqual(set(exact["issues"]), {"request"})
        self.assertEqual(set(wildcard["issues"]), {"response"})
        card.write_text(card.read_text() + f"""
## Outcome `{exact['outcome_id']}`

```http request illustrative
PATCH /accounts/4
```
""")
        report = json.loads(self.build("--check-examples", code=1))
        self.assertEqual(report["covered"], 1)
        self.assertEqual(report["gaps"], [wildcard])
        drift = json.loads(self.build("--check", code=1))
        added, = drift["findings"]
        self.assertFalse(added["needs_example"])
        self.assertEqual(drift["example_coverage"], report)

    def test_external_examples_and_prose_are_not_transcripts(self):
        self.op["responses"] = {"default": {"description": "Other response", "content": {
            "text/plain": {"examples": {"outside": {"externalValue": "https://example.invalid/sample"}}}}}}
        gap, = json.loads(self.build("--check-examples", code=1))["gaps"]
        self.assertEqual(set(gap["issues"]), {"request", "response"})
        self.spec["paths"].clear()
        self.assertEqual(json.loads(self.build("--check-examples")), {"total": 0, "covered": 0, "gaps": []})
        self.spec["paths"] = []
        self.build("--check-examples", code=2)
