"""Exercise response status drift through the consumer CLI and generated page."""

import json

from test_build_openapi import OpenApiBuildCase
from test_render_html import ReferenceData


class ResponseStatusTests(OpenApiBuildCase):
    key = "PATCH /accounts/{id}"

    def build(self, *args, code=0):
        run = self.run_build("--openapi", "-", *args)
        self.assertEqual(run.returncode, code, run.stderr)
        return run.stdout

    def test_added_and_removed_statuses_show_the_accepted_card_example_until_accepted(self):
        responses = self.op["responses"]
        conflict = responses.pop("409")
        responses["415"] = {"description": "Unsupported media type"}
        cards = self.config.parent / "cards"
        cards.mkdir()
        card = cards / "accounts.md"
        request = "PATCH /accounts/4\nContent-Type: text/plain\n\nAda"
        response = "HTTP/1.1 415 Unsupported Media Type"
        card.write_text(f"""# {self.key}
<!-- wts-card: 1 -->

## Outcome `415/`

### Case `plain-text` Plain text update

```http request illustrative
{request}
```

```http response illustrative
{response}
```
""")
        self.build("--accept", self.key)
        snapshot, = (self.config.parent / "reviewed").glob("*.json")
        original = snapshot.read_bytes()
        del responses["415"]
        responses["409"] = conflict
        responses["4XX"] = {"description": "Other client errors"}
        responses["x-team"] = "billing"
        # A reviewer may already have cleaned up the card before opening the report.
        card.write_text(f"# {self.key}\n")
        report = self.build("--check", code=1)
        added, removed, wildcard = json.loads(report)["findings"]
        self.assertEqual([(f["kind"], f["status"]) for f in (added, removed, wildcard)],
                         [("status_added", "409"), ("status_removed", "415"), ("status_added", "4XX")])
        self.assertEqual(removed["card"], ".open-docs/cards/accounts.md")
        self.assertFalse(added["needs_example"])
        self.assertEqual([e["id"] for e in added["examples"]], ["409/application%2Fjson/example/taken"])
        self.assertTrue(wildcard["needs_example"])
        self.assertEqual(wildcard["examples"], [])
        old, = removed["examples"]
        self.assertEqual(old, {"id": "415//case/plain-text", "title": "Plain text update",
                               "request": {"kind": "illustrative", "text": request},
                               "response": {"kind": "illustrative", "text": response}})

        self.build()
        parser = ReferenceData()
        parser.feed(self.output.read_text())
        op, = json.loads("".join(parser.payload))["operations"]
        self.assertIn("415", op["review"])
        self.assertEqual(op["removed_examples"], [{"status": "415", **old}])
        for outcome in op["outcomes"]:
            self.assertNotEqual(outcome["status"], "415")
            self.assertEqual("review" in outcome, outcome["status"] in ("409", "4XX"))
            self.assertEqual("Add an example" in outcome.get("review", ""), outcome["status"] == "4XX")
        first_html = self.output.read_bytes()
        self.build()
        self.assertEqual(self.output.read_bytes(), first_html)
        self.assertEqual(snapshot.read_bytes(), original)
        self.assertEqual(self.build("--check", code=1), report)
        self.build("--accept", self.key)
        self.assertEqual(json.loads(self.build("--check"))["findings"], [])
        self.build()
        parser = ReferenceData()
        parser.feed(self.output.read_text())
        accepted, = json.loads("".join(parser.payload))["operations"]
        self.assertNotIn("removed_examples", accepted)
        self.assertNotIn("review", accepted)
        self.assertFalse(any("review" in o for o in accepted["outcomes"]))

    def test_status_with_only_a_response_needs_a_matching_request_for_the_same_outcome(self):
        self.build("--accept", self.key)
        self.op["responses"]["202"] = {"description": "Queued", "content": {
            "application/json": {"examples": {"queued": {"value": {"state": "pending"}}}}}}
        finding, = json.loads(self.build("--check", code=1))["findings"]
        self.assertTrue(finding["needs_example"])
        cards = self.config.parent / "cards"
        cards.mkdir()
        (cards / "accounts.md").write_text(f"""# {self.key}
<!-- wts-card: 1 -->

## Outcome `202/application%2Fjson/example/queued`

```http request illustrative
PATCH /accounts/4
Content-Type: application/json

{{"name": "Ada"}}
```
""")
        finding, = json.loads(self.build("--check", code=1))["findings"]
        self.assertFalse(finding["needs_example"])

    def test_legacy_snapshot_recovers_shared_openapi_examples_without_duplicate_code_findings(self):
        self.build("--accept", self.key)
        path, = (self.config.parent / "reviewed").glob("*.json")
        legacy = json.loads(path.read_text())
        legacy["version"] = 1
        example_id = "409/application%2Fjson/example/taken"
        legacy["examples"] = [{"id": example_id, "title": "Duplicate name", "codes": ["taken"]},
                              {"id": example_id + "/case/old", "title": "Former card case", "codes": ["taken"]}]
        path.write_text(json.dumps(legacy))
        del self.op["responses"]["409"]
        del self.op["responses"]["default"]
        del self.spec["components"]["responses"]["Conflict"]
        self.op["responses"]["x-info"] = {"owner": "test"}
        removed, fallback = json.loads(self.build("--check", code=1))["findings"]
        self.assertEqual((removed["kind"], removed["status"]), ("status_removed", "409"))
        sample, old_case = removed["examples"]
        self.assertEqual((sample["id"], sample["title"]), (example_id, "Duplicate name"))
        self.assertEqual(sample["response"]["kind"], "openapi")
        self.assertIn("PATCH /accounts/4", sample["request"]["text"])
        self.assertEqual(old_case, {"id": example_id + "/case/old", "title": "Former card case"})
        self.assertEqual((fallback["status"], fallback["examples"]), ("default", []))
