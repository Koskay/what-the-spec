"""Review a changed operation through the CLI and the rendered reference."""

import json

from test_build_openapi import OpenApiBuildCase
from test_render_html import ReferenceData


class ContractDriftTests(OpenApiBuildCase):
    key = "POST /players"

    def setUp(self):
        super().setUp()
        self.locale = {"type": "string", "enum": ["ru", "en"]}
        self.models = self.spec["components"]["schemas"]
        self.models.update(Locale=self.locale, Player={"type": "object", "properties": {
            "locale": {"$ref": "#/components/schemas/Locale"}}})
        self.examples = {"english": {"value": {"locale": "en"}}, "russian": {"value": {"locale": "ru"}}}
        self.op = {
            "requestBody": {"content": {"application/json": {
                "schema": {"$ref": "#/components/schemas/Player"}, "examples": self.examples}}},
            "responses": {"201": {"description": "Created", "content": {"application/json": {
                "schema": {"type": "integer"}, "examples": {
                    "english": {"value": 1}, "russian": {"value": 2}}}}}}}
        self.spec["paths"] = {"/players": {"post": self.op}}

    def build(self, *args, code=0):
        result = self.run_build("--openapi", "-", *args)
        self.assertEqual(result.returncode, code, result.stderr or result.stdout)
        return result.stdout

    def rendered_operation(self):
        self.build()
        page = ReferenceData()
        page.feed(self.output.read_text())
        operation, = json.loads("".join(page.payload))["operations"]
        return operation

    def test_enum_narrowing_via_transitive_ref_marks_only_russian_exchange(self):
        self.build("--accept", self.key)
        baseline, = (self.config.parent / "reviewed").glob("*.json")
        accepted = baseline.read_bytes()
        self.locale["enum"].reverse()
        self.models["Unrelated"] = {"enum": ["unused"]}
        self.build("--check")
        self.locale["enum"].remove("ru")
        finding, = json.loads(self.build("--check", code=1))["findings"]
        self.assertEqual((finding["kind"], finding["operation"], finding["direction"], finding["field"]),
                         ("field_enum_changed", self.key, "request", "$.locale"))
        self.assertEqual((finding["before"]["enum"], finding["after"]["enum"]), (["en", "ru"], ["en"]))
        self.assertEqual([e["id"] for e in finding["examples"]], ["201/application%2Fjson/example/russian"])
        op = self.rendered_operation()
        marked, = [o for o in op["outcomes"] if o.get("review")]
        self.assertEqual(marked["id"], finding["examples"][0]["id"])
        self.assertIn("$.locale", op["review"])
        self.assertIn('"ru"', marked["review"])
        self.assertEqual(baseline.read_bytes(), accepted)
        self.build("--accept", self.key)
        self.build("--check")

    def test_enum_in_arrays_distinguishes_boolean_from_number_and_tracks_const(self):
        self.models["Locale"] = {"type": "array", "items": {"enum": [True, 1]}}
        self.examples["english"]["value"]["locale"] = [1.0]
        self.examples["russian"]["value"]["locale"] = [True]
        self.build("--accept", self.key)
        self.models["Locale"]["items"] = {"const": 1}
        finding, = json.loads(self.build("--check", code=1))["findings"]
        self.assertEqual(finding["field"], "$.locale[]")
        self.assertEqual([e["id"] for e in finding["examples"]], ["201/application%2Fjson/example/russian"])

    def test_required_query_uses_displayed_url_and_fallback_follows_nested_ref(self):
        page = {"name": "page", "in": "query", "schema": {"type": "integer"}}
        self.spec["components"]["parameters"] = {"Page": page}
        self.spec["paths"]["/players"]["parameters"] = [{"$ref": "#/components/parameters/Page"}]
        cards = self.config.parent / "cards"
        cards.mkdir()
        (cards / "players.md").write_text(
            "# POST /players\n<!-- wts-card: 1 -->\n\n## Outcome `201/application%2Fjson/example/english`\n\n"
            "```http request illustrative\nPOST /players?%70age=2\nContent-Type: application/json\n\n"
            '{"locale":"en"}\n```\n')
        self.build("--accept", self.key)
        page["required"] = True
        # A local parameter overrides a path parameter with the same name and location.
        self.op["parameters"] = [{**page, "required": False}]
        self.build("--check")
        self.op.pop("parameters")
        self.locale["maxLength"] = 2
        findings = json.loads(self.build("--check", code=1))["findings"]
        by_kind = {f["kind"]: f for f in findings}
        self.assertEqual(len(findings), 2)
        fallback = by_kind["contract_changed"]
        self.assertEqual((fallback["section"], fallback["examples"]), (["requestBody"], []))
        query = by_kind["query_parameter_required_changed"]
        self.assertEqual((query["parameter"], query["before"], query["after"]), ("page", False, True))
        self.assertEqual(query["card"], ".open-docs/cards/players.md")
        self.assertEqual([e["id"] for e in query["examples"]], ["201/application%2Fjson/example/russian"])
        op = self.rendered_operation()
        self.assertIn("requestBody", op["review"])
        marked, = [o for o in op["outcomes"] if o.get("review")]
        self.assertIn("page", marked["review"])
        self.assertNotIn("requestBody", marked["review"])
        self.assertEqual(marked["id"], query["examples"][0]["id"])
        self.build("--accept", self.key)
        self.build("--check")
        self.spec["paths"]["/players"].pop("parameters")
        finding, = json.loads(self.build("--check", code=1))["findings"]
        self.assertEqual(finding["kind"], "query_parameter_removed")
        self.assertEqual([e["id"] for e in finding["examples"]], ["201/application%2Fjson/example/english"])

    def test_new_required_query_reports_missing_url_parameter(self):
        self.build("--accept", self.key)
        self.op["parameters"] = [{"name": "client", "in": "query", "required": True, "schema": {"type": "string"}}]
        finding, = json.loads(self.build("--check", code=1))["findings"]
        self.assertEqual((finding["kind"], finding["before"], finding["after"]), ("query_parameter_added", None, True))
        self.assertEqual(len(finding["examples"]), 2)
