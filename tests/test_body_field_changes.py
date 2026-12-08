"""Exercise body field drift through acceptance, the CLI report and HTML build."""

import json

from test_build_openapi import OpenApiBuildCase
from test_render_html import ReferenceData


class BodyFieldTests(OpenApiBuildCase):
    def setUp(self):
        super().setUp()
        self.key = "PATCH /accounts/{id}"
        self.models = self.spec["components"]["schemas"]
        self.inputs = {"type": "object", "properties": {
            "retired": {"type": "string"}, "label": {"type": "string"}, "score": {"type": "number"}}}
        self.outputs = {"type": "object", "properties": {"id": {"type": "integer"}}}
        self.models.update(Input=self.inputs, Output=self.outputs)
        self.op["requestBody"] = {"content": {"application/json": self.media("Input", {
            "old": {"retired": "yes", "score": 1.5}, "current": {"label": "ready", "score": 2}})}}
        self.op["responses"] = {"200": {"description": "Updated", "content": {
            "application/json": self.media("Output", {"old": {"id": 1}, "current": {"id": 2, "url": "/2"}})}}}

    @staticmethod
    def media(model, examples):
        return {"schema": {"$ref": "#/components/schemas/" + model},
                "examples": {k: {"value": v} for k, v in examples.items()}}

    def accept(self):
        r = self.run_build("--openapi", "-", "--accept", self.key)
        self.assertEqual(r.returncode, 0, r.stderr)

    def report(self):
        r = self.run_build("--openapi", "-", "--check")
        self.assertEqual(r.returncode, 1, r.stderr)
        return json.loads(r.stdout)["findings"]

    def test_added_removed_required_and_retyped_fields_are_scoped_to_the_right_examples(self):
        self.accept()
        baseline, = (self.config.parent / "reviewed").glob("*.json")
        original = baseline.read_bytes()
        del self.inputs["properties"]["retired"]
        self.inputs["properties"]["score"]["type"] = "integer"
        self.inputs["properties"]["nickname"] = {"type": "string"}
        self.inputs["required"] = ["label"]
        self.outputs["properties"].update(id={"type": "number"}, url={"type": "string"})
        self.outputs["required"] = ["url"]
        findings = self.report()
        self.assertEqual({
            (f["direction"], f["field"], f["kind"]): [e["id"].split("/")[-1] for e in f["examples"]]
            for f in findings
        }, {
            ("request", "$.label", "field_required_changed"): ["old"],
            ("request", "$.retired", "field_removed"): ["old"],
            ("request", "$.nickname", "field_added"): [],
            ("request", "$.score", "field_type_changed"): ["old"],
            ("response", "$.id", "field_type_changed"): [],
            ("response", "$.url", "field_added"): ["old"],
        })
        url = next(f for f in findings if f["field"] == "$.url")
        self.assertEqual((url["status"], url["media_type"], url["before"]), ("200", "application/json", None))
        self.assertEqual(url["after"], {"types": ["string"], "required": True})
        run = self.run_build("--openapi", "-")
        self.assertEqual(run.returncode, 0, run.stderr)
        parser = ReferenceData()
        parser.feed(self.output.read_text())
        op, = json.loads("".join(parser.payload))["operations"]
        annotated, = [o for o in op["outcomes"] if "review" in o]
        self.assertTrue(annotated["id"].endswith("/old"))
        self.assertIn("$.nickname", op["review"])
        self.assertNotIn("$.nickname", annotated["review"])
        self.assertEqual(baseline.read_bytes(), original)
        self.accept()
        self.assertEqual(self.run_build("--openapi", "-", "--check").returncode, 0)

    def test_nested_array_missing_parent_empty_list_and_observed_markdown(self):
        self.models["Entry"] = {"type": "object", "properties": {"a.b": {"type": "string"}}}
        self.outputs["properties"] = {"rows": {"type": "array", "items": {"$ref": "#/components/schemas/Entry"}}}
        content = self.op["responses"]["200"]["content"]
        content["application/json"] = self.media("Output", {
            "absent": {}, "empty": {"rows": []}, "mixed": {"rows": [{"a.b": "A"}, {}]}})
        cards = self.config.parent / "cards"
        cards.mkdir()
        (cards / "accounts.md").write_text(f"""# {self.key}
<!-- wts-card: 1 -->

## Outcome `200/application%2Fjson/example/empty`

### Case `recorded` Recorded account

```http request observed
PATCH /accounts/1
Content-Type: application/json

{{}}
```

```http response observed
HTTP/1.1 200 OK
Content-Type: application/json; charset=utf-8

{{"rows":[{{}}]}}
```
""")
        self.accept()
        self.models["Entry"]["required"] = ["a.b"]
        finding, = self.report()
        self.assertEqual(finding["field"], '$.rows[]["a.b"]')
        self.assertEqual(finding["card"], ".open-docs/cards/accounts.md")
        self.assertEqual([e["id"] for e in finding["examples"]], [
            "200/application%2Fjson/example/empty/case/recorded", "200/application%2Fjson/example/mixed"])

    def test_relaxing_request_validation_can_change_an_intentional_error(self):
        self.inputs["required"] = ["label"]
        self.op["responses"]["422"] = {"description": "Missing label", "content": {
            "application/json": self.media("Output", {"old": {"id": 3}})}}
        self.accept()
        self.inputs["required"] = []
        finding, = self.report()
        self.assertEqual(finding["kind"], "field_required_changed")
        self.assertEqual([e["id"] for e in finding["examples"]], ["422/application%2Fjson/example/old"])

    def test_composed_referenced_fields_direction_and_nullability(self):
        self.models["Base"] = {"type": "object", "properties": {
            "result": {"readOnly": True, "type": "integer"},
            "secret": {"writeOnly": True, "type": "string"},
            "note": {"anyOf": [{"type": "null"}, {"type": "string"}]}}}
        layered = {"allOf": [{"$ref": "#/components/schemas/Base"}, {"required": ["note"]}]}
        self.models["Input"] = self.models["Output"] = layered
        self.accept()
        layered["allOf"].reverse()
        props = self.models["Base"]["properties"]
        props["note"] = {"type": ["string", "null"]}
        self.assertEqual(self.run_build("--openapi", "-", "--check").returncode, 0)
        props["result"]["type"] = "string"
        props["secret"]["type"] = "integer"
        del layered["allOf"][0]["required"]
        findings = self.report()
        self.assertEqual({(f["direction"], f["kind"], f["field"]) for f in findings}, {
            ("request", "field_required_changed", "$.note"), ("response", "field_required_changed", "$.note"),
            ("request", "field_type_changed", "$.secret"), ("response", "field_type_changed", "$.result")})

    def test_field_change_is_scoped_to_the_response_status_and_content_type(self):
        self.models["Other"] = {"type": "object", "properties": {"id": {"type": "integer"}}}
        self.op["responses"]["202"] = {"description": "Pending", "content": {
            "application/json": self.media("Other", {"old": {"id": 42}})}}
        self.op["responses"]["200"]["content"]["application/problem+json"] = self.media("Other", {"old": {"id": 42}})
        self.accept()
        del self.outputs["properties"]["id"]
        finding, = self.report()
        self.assertEqual((finding["status"], finding["media_type"], finding["field"]), ("200", "application/json", "$.id"))
        self.assertEqual([e["id"] for e in finding["examples"]], [
            "200/application%2Fjson/example/current", "200/application%2Fjson/example/old"])

    def test_a_map_of_referenced_models_checks_only_values_that_exist(self):
        self.models["Entry"] = {"type": "object", "properties": {"caption": {"type": "string"}}}
        self.models["Output"] = {"type": "object", "additionalProperties": {"$ref": "#/components/schemas/Entry"}}
        self.op["responses"]["200"]["content"]["application/json"] = self.media("Output", {
            "empty": {}, "valid": {"first": {"caption": "A"}}, "missing": {"first": {}}})
        self.accept()
        self.models["Entry"]["required"] = ["caption"]
        change, = self.report()
        self.assertEqual(change["field"], "$.*.caption")
        self.assertEqual([e["id"] for e in change["examples"]], ["200/application%2Fjson/example/missing"])
