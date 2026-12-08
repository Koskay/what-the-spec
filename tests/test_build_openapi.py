"""Exercise the OpenAPI build from a consumer project's command line."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from test_render_html import ReferenceData

BUILD = Path(__file__).resolve().parents[1] / "tool/build_openapi.py"


class OpenApiBuildCase(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.config = self.root / ".open-docs/config.json"
        self.config.parent.mkdir()
        self.output = self.root / ".open-docs/site/index.html"
        self.op = {
            "parameters": [{"in": "path", "name": "id", "required": True, "schema": {"type": "integer"}}],
            "requestBody": {"content": {"application/json": {"examples": {
                "taken": {"value": {"name": "Ada"}}, "other": {"value": {"name": "Chris"}},
            }}}},
            "responses": {
                "204": {"description": "Updated"},
                "409": {"$ref": "#/components/responses/Conflict"},
                "default": {"description": "Other response"},
            },
        }
        self.conflict = {"schema": {"$ref": "#/components/schemas/Problem"}, "examples": {
            "taken": {"value": {"code": "taken"}, "x-path-parameters": {"id": 4}},
        }}
        self.spec = {
            "openapi": "3.1.0", "info": {"title": "Accounts"},
            "paths": {"/accounts/{id}": {
                "parameters": [{"in": "path", "name": "id", "schema": {"type": "string"}}],
                "patch": self.op, "x-owner": {}, "summary": "Accounts",
            }},
            "components": {
                "responses": {"Conflict": {"description": "Conflict", "content": {"application/json": self.conflict}}},
                "schemas": {
                    "Problem": {"properties": {"code": {"$ref": "#/components/schemas/Code"},
                                               "cause": {"$ref": "#/components/schemas/Problem"}}},
                    "Code": {"enum": ["taken", "locked"]},
                },
            },
        }

    def run_build(self, *args):
        return subprocess.run([sys.executable, "-B", str(BUILD), *args], cwd=self.root,
                              input=json.dumps(self.spec), capture_output=True, text=True)


class OpenApiBuildTests(OpenApiBuildCase):
    def test_removed_code_from_shared_ref_marks_only_its_example_until_explicit_acceptance(self):
        key = "PATCH /accounts/{id}"
        reviewed = self.config.parent / "reviewed"
        self.spec["paths"]["/other/{id}"] = {"patch": self.op}
        self.spec["components"]["schemas"]["Unrelated"] = {"enum": ["unrelated"]}
        result = self.run_build("--openapi", "-", "--check")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["unreviewed"], 2)
        self.assertFalse(reviewed.exists())
        self.assertFalse(self.output.exists())

        result = self.run_build("--openapi", "-", "--accept", key)
        self.assertEqual(result.returncode, 0, result.stderr)
        baseline, = reviewed.glob("*.json")
        original = baseline.read_bytes()
        refs = json.loads(original)["references"]
        self.assertEqual(set(refs), {"#/components/responses/Conflict", "#/components/schemas/Problem",
                                     "#/components/schemas/Code"})
        self.spec["components"]["schemas"]["Code"]["enum"].reverse()
        self.spec["components"]["schemas"]["Unrelated"]["enum"].clear()
        self.assertEqual(self.run_build("--openapi", "-", "--check").returncode, 0)

        self.spec["components"]["schemas"]["Code"]["enum"].remove("taken")
        result = self.run_build("--openapi", "-", "--check")
        self.assertEqual(result.returncode, 1, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual((report["checked"], report["unreviewed"]), (1, 1))
        finding, = report["findings"]
        sample, = finding["examples"]
        self.assertEqual((finding["operation"], finding["status"], finding["code"]), (key, "409", "taken"))
        self.assertEqual(sample["id"], "409/application%2Fjson/example/taken")
        self.assertFalse(self.output.exists())
        result = self.run_build("--openapi", "-")
        self.assertEqual(result.returncode, 0, result.stderr)
        parser = ReferenceData()
        parser.feed(self.output.read_text())
        op, other = json.loads("".join(parser.payload))["operations"]
        self.assertIn("taken", op["review"])
        self.assertEqual([o["id"] for o in op["outcomes"] if o.get("review")], [sample["id"]])
        self.assertNotIn("review", other)
        html = self.output.read_bytes()
        self.assertEqual(self.run_build("--openapi", "-").returncode, 0)
        self.assertEqual(self.output.read_bytes(), html)
        self.assertEqual(baseline.read_bytes(), original)
        self.assertEqual(json.loads(self.run_build("--openapi", "-", "--check").stdout), report)
        self.assertEqual(self.run_build("--openapi", "-", "--accept", key).returncode, 0)
        self.assertEqual(self.run_build("--openapi", "-", "--check").returncode, 0)

    def test_review_retains_missing_authored_case_and_ignores_example_payload_refs(self):
        key = "PATCH /accounts/{id}"
        self.conflict["examples"]["taken"]["value"]["$ref"] = "#/literal-client-data"
        target = "409/application%2Fjson/code/locked"
        cards = self.config.parent / "cards"
        cards.mkdir()
        (cards / "account.md").write_text(f"""# {key}
<!-- wts-card: 1 -->

## Outcome `{target}` Locked account

### Case `closed` Owner closed the account

```http request illustrative
PATCH /accounts/4
```

```http response illustrative
HTTP/1.1 409 Conflict
Content-Type: application/json

{{"code":"locked"}}
```
""")
        result = self.run_build("--openapi", "-", "--accept", key)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.spec["components"]["schemas"]["Code"]["enum"].remove("locked")
        result = self.run_build("--openapi", "-", "--check")
        self.assertEqual(result.returncode, 1, result.stderr)
        finding, = json.loads(result.stdout)["findings"]
        self.assertEqual(finding["card"], ".open-docs/cards/account.md")
        self.assertEqual([e["id"] for e in finding["examples"]], [target + "/case/closed"])
        self.assertEqual(self.run_build("--openapi", "-").returncode, 0)
        parser = ReferenceData()
        parser.feed(self.output.read_text())
        op, = json.loads("".join(parser.payload))["operations"]
        self.assertIn("Owner closed the account", op["review"])
        self.assertNotIn(target, [o["id"] for o in op["outcomes"]])

    def test_missing_reviewed_operation_and_invalid_snapshot_are_distinguishable(self):
        key = "PATCH /accounts/{id}"
        result = self.run_build("--openapi", "-", "--accept", key)
        self.assertEqual(result.returncode, 0, result.stderr)
        baseline, = (self.config.parent / "reviewed").glob("*.json")
        original = baseline.read_bytes()
        del self.spec["paths"]["/accounts/{id}"]
        result = self.run_build("--openapi", "-", "--check")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(json.loads(result.stdout)["absent_reviewed_operations"], [key])
        self.assertEqual(self.run_build("--openapi", "-").returncode, 0)
        parser = ReferenceData()
        parser.feed(self.output.read_text())
        self.assertEqual(json.loads("".join(parser.payload))["absent_reviewed_operations"], [key])
        self.assertEqual(baseline.read_bytes(), original)

        html = self.output.read_bytes()
        baseline.write_text("{")
        self.assertEqual(self.run_build("--openapi", "-", "--check").returncode, 2)
        self.assertNotEqual(self.run_build("--openapi", "-").returncode, 0)
        self.assertEqual(self.output.read_bytes(), html)
        self.assertEqual(baseline.read_text(), "{")

    def test_contract_examples_and_referenced_error_without_example(self):
        result = self.run_build("--openapi", "-")
        self.assertEqual(result.returncode, 0, result.stderr)
        parser = ReferenceData()
        parser.feed(self.output.read_text())
        operation, = json.loads("".join(parser.payload))["operations"]
        self.assertIn("path · id: integer", operation["request_contract"]["summary"])
        self.assertNotIn('"type": "string"', operation["request_contract"]["definition"])
        self.assertEqual([item["status"] for item in operation["outcomes"]], ["204", "409", "409", "default"])
        empty, taken, locked, _ = operation["outcomes"]
        self.assertNotIn("response", empty)
        self.assertEqual(taken["example_kind"], "openapi")
        self.assertIn("PATCH /accounts/4", taken["request"])
        self.assertIn('"name": "Ada"', taken["request"])
        self.assertEqual(locked["title"], "locked")
        self.assertNotIn("request", locked)
        self.assertNotIn("response", locked)
        self.assertIn('"cause"', locked["response_contract"]["definition"])

    def test_observed_exchange_does_not_supply_missing_schema_or_expand_accepted_media(self):
        self.spec["components"]["schemas"]["Input"] = {
            "type": "object", "required": ["name"],
            "properties": {"name": {"type": "string", "minLength": 1},
                           "numbers": {"type": "array", "items": {"type": "integer"}}},
        }
        self.op["requestBody"] = {"required": True, "content": {
            "application/json": {"schema": {"$ref": "#/components/schemas/Input"}}}}
        self.op["responses"]["415"] = {"description": "Use application/json"}
        cards = self.config.parent / "cards"
        cards.mkdir()
        (cards / "account.md").write_text("""# PATCH /accounts/{id}
<!-- wts-card: 1 -->

## Outcome `415/`

```http request observed
PATCH /accounts/4
Content-Type: text/plain

Ada
```

```http response observed
HTTP/1.1 415 Unsupported Media Type
Content-Type: application/json

{"detail":"Use application/json"}
```
""")
        result = self.run_build("--openapi", "-")
        self.assertEqual(result.returncode, 0, result.stderr)
        parser = ReferenceData()
        parser.feed(self.output.read_text())
        operation, = json.loads("".join(parser.payload))["operations"]
        request = operation["request_contract"]
        parameters, body = request["sections"]
        self.assertEqual(parameters["fields"][0]["type"], "integer")
        self.assertEqual(body["label"], "application/json")
        self.assertEqual(body["fields"], [{"name": "name", "type": "string", "flags": "required"},
                                          {"name": "numbers", "type": "array of integer", "flags": ""}])
        self.assertIn('"minLength": 1', request["definition"])
        conflict = next(o for o in operation["outcomes"] if o["status"] == "415")
        declared = conflict["response_contract"]
        self.assertEqual(declared["sections"], [{"label": "No response body declared in OpenAPI."}])
        self.assertEqual(json.loads(declared["definition"]), self.op["responses"]["415"])
        self.assertIn('"detail"', conflict["card"]["response"]["text"])

    def test_two_causes_of_one_status_have_separate_request_response_pairs(self):
        target = "409/application%2Fjson/example/taken"
        cards = self.config.parent / "cards"
        cards.mkdir()
        path = cards / "accounts.md"
        path.write_text(f"""# PATCH /accounts/{{id}}
<!-- wts-card: 1 -->

## Outcome `{target}` Name already in use

Use a name already assigned to another account.

### Case `reserved` Name reserved by the directory

Choose the reserved name Admin.

```http request illustrative
PATCH /accounts/4
Content-Type: application/json

{{"name":"Admin"}}
```

```http response illustrative
HTTP/1.1 409 Conflict
Content-Type: application/json

{{"code":"taken"}}
```

### Sources

- private_directory.py — reserved_names
""")
        result = self.run_build("--openapi", "-")
        self.assertEqual(result.returncode, 0, result.stderr)
        parser = ReferenceData()
        parser.feed(self.output.read_text())
        op, = json.loads("".join(parser.payload))["operations"]
        original, extra = op["outcomes"][1:3]
        self.assertEqual((original["id"], original["title"]), (target, "Name already in use"))
        self.assertIn("Ada", original["request"])
        self.assertEqual((extra["id"], extra["status"]), (target + "/case/reserved", original["status"]))
        self.assertEqual(extra["title"], "Name reserved by the directory")
        self.assertIn('{"name":"Admin"}', extra["card"]["request"]["text"])
        self.assertIn("HTTP/1.1 409", extra["card"]["response"]["text"])
        self.assertEqual(extra["response_contract"], original["response_contract"])
        self.assertNotIn("request", extra)
        self.assertNotIn("private_directory.py", self.output.read_text())

        path.write_text(path.read_text().split("```http response")[0])
        result = self.run_build("--openapi", "-")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("case 'reserved': include both", result.stderr)

    def test_export_and_file_source_produce_identical_html_and_fail_atomically(self):
        service = self.root / "example service"
        service.mkdir()
        source = service / "contract.json"
        source.write_text(json.dumps(self.spec))
        self.config.write_text(json.dumps({"source": {"file": "example service/contract.json"}}))
        result = self.run_build()
        self.assertEqual(result.returncode, 0, result.stderr)
        expected = self.output.read_bytes()

        argv = [sys.executable, "-c", 'print(open("contract.json").read())']
        self.config.write_text(json.dumps({"source": {"cwd": "example service", "argv": argv}}))
        source.write_text(json.dumps(self.spec, sort_keys=True))
        result = self.run_build()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.output.read_bytes(), expected)

        self.conflict["schema"]["$ref"] = "#/missing"
        source.write_text(json.dumps(self.spec))
        result = self.run_build()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("#/missing", result.stderr)
        self.assertEqual(self.output.read_bytes(), expected)
        source.unlink()
        self.assertNotEqual(self.run_build().returncode, 0)
        self.assertEqual(self.output.read_bytes(), expected)
        self.assertFalse((self.config.parent / "reviewed").exists())

    def test_card_enriches_one_of_two_conflicts_and_keeps_gaps_outside_responses(self):
        key = "PATCH /accounts/{id}"
        listing = self.run_build("--openapi", "-", "--list-outcomes", key)
        self.assertEqual(listing.returncode, 0, listing.stderr)
        targets = json.loads(listing.stdout)
        target = next(item["id"] for item in targets if item["title"] == "locked")
        self.assertFalse(self.output.exists())
        cards = self.config.parent / "cards"
        cards.mkdir()
        card = cards / "update.md"
        card.write_text(f"""# {key}
<!-- wts-card: 1 -->

An administrator updates this account.

## Outcome `{target}`

The account owner locked the record.

```http request illustrative
PATCH /accounts/4

## A heading inside a body
```

## Unhandled exception `DirectoryUnavailable`

The account directory is offline and the route propagates the error.

### Recommendation

Define a temporary-unavailability response and publish it in OpenAPI.

### Sources

- directory.py — lookup
""")
        def build():
            result = self.run_build("--openapi", "-")
            self.assertEqual(result.returncode, 0, result.stderr)
            parser = ReferenceData()
            parser.feed(self.output.read_text())
            return json.loads("".join(parser.payload))["operations"][0]
        op = build()
        self.assertEqual([item["id"] for item in op["outcomes"]], [item["id"] for item in targets])
        self.assertEqual(op["gaps"][0]["title"], "DirectoryUnavailable")
        self.assertNotIn("directory.py", self.output.read_text())
        authored, = [item["card"] for item in op["outcomes"] if "card" in item]
        self.assertEqual(authored["request"]["kind"], "illustrative")
        self.assertIn("## A heading inside a body", authored["request"]["text"])
        self.assertIn('"code": "taken"', op["outcomes"][1]["response"])
        original = self.output.read_bytes()
        build()
        self.assertEqual(self.output.read_bytes(), original)
        card.write_text(card.read_text().replace("### Sources\n\n- directory.py — lookup", ""))
        build()
        self.assertEqual(self.output.read_bytes(), original)
        card.write_text(card.read_text().replace("Define a temporary-unavailability response and publish it in OpenAPI.", ""))
        result = self.run_build("--openapi", "-")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("DirectoryUnavailable", result.stderr)
        self.assertEqual(self.output.read_bytes(), original)
        card.write_text(f"# {key}\n\nHuman-authored notes.\n## Sources\nOlder citation style.\n## Usage\nKeep this.")
        self.assertEqual(build()["card_text"], "Human-authored notes.\n## Usage\nKeep this.")


if __name__ == "__main__":
    unittest.main()
