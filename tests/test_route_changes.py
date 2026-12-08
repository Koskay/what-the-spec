"""Exercise route membership through the same CLI used by a consumer project."""

import json

from test_build_openapi import OpenApiBuildCase
from test_render_html import ReferenceData


class RouteChangeTests(OpenApiBuildCase):
    def build(self, *args, code=0):
        result = self.run_build("--openapi", "-", *args)
        self.assertEqual(result.returncode, code, result.stderr or result.stdout)
        return result.stdout

    def page(self):
        parser = ReferenceData()
        parser.feed(self.output.read_text())
        return json.loads("".join(parser.payload))

    def test_old_unreviewed_routes_stay_quiet_and_new_methods_link_to_their_cards(self):
        paths = self.spec["paths"]
        key = "PATCH /accounts/{id}"
        old = {"responses": {"204": {"description": "Done"}}}
        paths["/lookup"] = {"get": old}
        paths["/already-here"] = {"get": old}
        paths["x-metadata"] = {"owner": "api"}
        cards = self.config.parent / "cards"
        cards.mkdir()
        (cards / "lookup.md").write_text("# GET /lookup\n")
        roster = self.config.parent / "reviewed-routes.json"
        self.build("--accept", key)
        initial = json.loads(self.build("--check"))
        self.assertIsNone(initial["route_changes"])
        self.assertEqual(initial["unreviewed"], 2)
        self.build()
        self.assertNotIn("route_changes", self.page())
        self.assertFalse(roster.exists())
        self.build("--accept-routes")
        accepted = roster.read_bytes()
        self.assertEqual(json.loads(accepted)["operations"], ["GET /already-here", "GET /lookup", key])
        paths["/accounts/{id}"]["patch"]["operationId"] = "newLabelForSameOperation"
        paths["/accounts/{id}"]["description"] = "Another path-level member"
        self.assertEqual(json.loads(self.build("--check"))["route_changes"], {"added": [], "removed": []})

        paths["/accounts/{id}"]["get"] = old
        paths["/search"] = paths.pop("/lookup")
        (cards / "search.md").write_text("# GET /search\n")
        report = json.loads(self.build("--check", code=1))
        changes = {"added": [{"operation": "GET /accounts/{id}", "card": None},
                             {"operation": "GET /search", "card": ".open-docs/cards/search.md"}],
                   "removed": [{"operation": "GET /lookup", "card": ".open-docs/cards/lookup.md"}]}
        self.assertEqual(report["route_changes"], changes)
        self.assertEqual(report["findings"], [])
        self.assertEqual(report["absent_reviewed_operations"], [])
        self.build()
        self.assertEqual(self.page()["route_changes"], changes)
        output = self.output.read_bytes()
        self.build()
        self.assertEqual(self.output.read_bytes(), output)
        self.build("--accept", "GET /search")
        self.assertEqual(json.loads(self.build("--check", code=1))["route_changes"], changes)
        self.assertEqual(roster.read_bytes(), accepted)

        reviewed = self.config.parent / "reviewed"
        snapshots = {p.name: p.read_bytes() for p in reviewed.glob("*.json")}
        self.op["responses"]["201"] = {"description": "Created"}
        self.build("--accept-routes")
        self.assertEqual(snapshots, {p.name: p.read_bytes() for p in reviewed.glob("*.json")})
        report = json.loads(self.build("--check", code=1))
        self.assertEqual(report["route_changes"], {"added": [], "removed": []})
        finding, = report["findings"]
        self.assertEqual((finding["kind"], finding["operation"]), ("status_added", key))
        self.build("--accept", key)
        self.build("--check")

    def test_empty_list_detects_first_route_and_removal_of_last_route(self):
        paths = self.spec["paths"]
        paths.clear()
        self.build("--accept-routes")
        self.assertFalse((self.config.parent / "reviewed").exists())
        paths["/accounts/{id}"] = {"patch": self.op}
        key = "PATCH /accounts/{id}"
        entry = {"operation": key, "card": None}
        self.assertEqual(json.loads(self.build("--check", code=1))["route_changes"]["added"], [entry])
        self.build("--accept-routes")
        self.build("--accept", key)
        paths.clear()
        report = json.loads(self.build("--check", code=1))
        self.assertEqual(report["route_changes"], {"added": [], "removed": [entry]})
        self.assertEqual(report["absent_reviewed_operations"], [key])
        self.build()
        self.assertEqual(self.page()["route_changes"], report["route_changes"])
        self.build("--accept-routes")
        report = json.loads(self.build("--check", code=1))
        self.assertFalse(report["route_changes"]["removed"])
        self.assertEqual(report["absent_reviewed_operations"], [key])
        self.build("--accept-removal", key)
        self.build("--check")
        self.build()
        self.assertNotIn("absent_reviewed_operations", self.page())

    def test_targeted_removal_preserves_card_and_other_pending_decisions(self):
        key = "PATCH /accounts/{id}"
        paths = self.spec["paths"]
        paths["/gone"] = {"get": {"responses": {"204": {"description": "Empty"}}}}
        paths["/keep"] = {"get": {"responses": {"200": {"description": "Ready"}}}}
        cards = self.config.parent / "cards"
        cards.mkdir()
        card = cards / "accounts.md"
        card.write_text(f"# {key}\n<!-- wts-card: 1 -->\n\nExisting documentation.\n")
        original = card.read_bytes()
        for operation in (key, "GET /keep"):
            self.build("--accept", operation)
        self.build("--accept-routes")
        roster = self.config.parent / "reviewed-routes.json"
        # Lists created before targeted removal had no revision.
        old = json.loads(roster.read_text())
        old.pop("revision")
        roster.write_text(json.dumps(old))
        accepted_list = roster.read_bytes()
        snapshots = self.config.parent / "reviewed"
        before = {p: p.read_bytes() for p in snapshots.glob("*.json")}
        self.build("--accept-removal", key, code=1)
        self.build("--accept-removal", "GET /unknown", code=1)
        self.assertEqual(before, {p: p.read_bytes() for p in snapshots.glob("*.json")})
        account = paths.pop("/accounts/{id}")
        paths.pop("/gone")
        paths["/new"] = {"get": {"responses": {}}}
        paths["/keep"]["get"]["responses"]["200"]["description"] = "Updated"
        self.build("--accept-removal", key)
        after = {p: p.read_bytes() for p in snapshots.glob("*.json")}
        self.assertEqual(len([p for p in before if before[p] != after[p]]), 1)
        self.build("--accept-removal", key)
        self.assertEqual(after, {p: p.read_bytes() for p in snapshots.glob("*.json")})
        report = json.loads(self.build("--check", code=1))
        self.assertEqual(report["absent_reviewed_operations"], [])
        self.assertEqual(report["route_changes"], {"added": [{"operation": "GET /new", "card": None}],
                                                   "removed": [{"operation": "GET /gone", "card": None}]})
        finding, = report["findings"]
        self.assertEqual((finding["operation"], finding["section"]), ("GET /keep", ["responses", "200"]))
        self.build()
        self.assertEqual(self.page()["route_changes"], report["route_changes"])
        self.assertEqual(card.read_bytes(), original)
        self.assertEqual(roster.read_bytes(), accepted_list)
        # /gone only had a list entry. Confirm it independently of /new and /keep.
        self.build("--accept-removal", "GET /gone")
        self.assertEqual(json.loads(self.build("--check", code=1))["route_changes"]["removed"], [])
        paths["/accounts/{id}"] = account
        report = json.loads(self.build("--check", code=1))
        self.assertEqual(report["unreviewed"], 2)
        self.assertIn({"operation": key, "card": ".open-docs/cards/accounts.md"}, report["route_changes"]["added"])
        self.build("--accept", key)
        self.assertEqual(json.loads(self.build("--check", code=1))["route_changes"], report["route_changes"])
        self.build("--accept-routes")
        self.build("--accept", "GET /keep")
        self.build("--check")
        self.assertEqual(card.read_bytes(), original)

    def test_removed_review_can_be_confirmed_without_a_route_list(self):
        key = "PATCH /accounts/{id}"
        self.build("--accept", key)
        self.spec["paths"].clear()
        self.build("--accept-removal", key)
        report = json.loads(self.build("--check"))
        self.assertIsNone(report["route_changes"])
        self.assertEqual(report["absent_reviewed_operations"], [])
        self.build()
        self.assertNotIn("absent_reviewed_operations", self.page())

    def test_invalid_list_is_reported_without_overwriting_the_page_or_snapshot(self):
        self.build("--accept-routes")
        self.build()
        html = self.output.read_bytes()
        roster = self.config.parent / "reviewed-routes.json"
        for data in ("{", '{"version":2,"operations":[]}', '{"version":1,"operations":"GET /"}',
                     '{"version":1,"operations":["GET /","GET /"]}'):
            with self.subTest(data=data):
                roster.write_text(data)
                result = self.run_build("--openapi", "-", "--check")
                self.assertEqual(result.returncode, 2)
                self.assertIn(str(roster), result.stderr)
                self.build(code=1)
                self.assertEqual(self.output.read_bytes(), html)
                self.assertEqual(roster.read_text(), data)
