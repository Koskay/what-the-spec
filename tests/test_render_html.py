"""Check the installed renderer's input and output boundary."""

import json
import subprocess
import sys
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class ReferenceData(HTMLParser):
    def __init__(self):
        super().__init__()
        self.inside = False
        self.payload = []

    def handle_starttag(self, tag, attrs):
        self.inside = tag == "script" and dict(attrs).get("id") == "reference-data"

    def handle_endtag(self, tag):
        if tag == "script":
            self.inside = False

    def handle_data(self, data):
        if self.inside:
            self.payload.append(data)


class RenderHtmlTests(unittest.TestCase):
    def setUp(self):
        project = tempfile.TemporaryDirectory()
        self.addCleanup(project.cleanup)
        self.project = Path(project.name)
        self.output = self.project / ".open-docs/site/index.html"
        guide = (ROOT / "tool/templates/README.md").read_text(encoding="utf-8")
        presentation = guide.split("## Presentation data", 1)[1]
        self.document = json.loads(presentation.split("```json\n", 1)[1].split("\n```", 1)[0])

    def render(self, *args):
        return subprocess.run(
            [sys.executable, str(ROOT / "tool/render_html.py"), *args], cwd=self.project,
            input=json.dumps(self.document), capture_output=True, text=True,
        )

    def test_transcripts_survive_html_embedding(self):
        self.document["operations"][0]["outcomes"][0]["response"] = (
            "HTTP/1.1 200 OK\nContent-Type: text/plain\n\nLiteral </script> & café"
        )
        result = self.render()
        self.assertEqual(result.returncode, 0, result.stderr)
        parser = ReferenceData()
        parser.feed(self.output.read_text(encoding="utf-8"))
        self.assertEqual(json.loads("".join(parser.payload)), self.document)

    def test_ambiguous_links_leave_the_existing_page_intact(self):
        self.assertEqual(self.render().returncode, 0)
        original = self.output.read_bytes()
        operation = self.document["operations"][0]
        self.document["operations"].append({**operation, "method": operation["method"].lower()})
        self.assertIn("Duplicate operation", self.render().stderr)
        self.document["operations"].pop()
        operation["outcomes"].append(operation["outcomes"][0])
        result = self.render()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("duplicate outcome id", result.stderr)
        self.assertEqual(self.output.read_bytes(), original)

    def test_implementation_source_lists_are_omitted_but_api_payloads_are_preserved(self):
        operation = self.document["operations"][0]
        operation["sources"] = ["internal/register.py"]
        outcome = operation["outcomes"][0]
        outcome["card"] = {"text": "The ID identifies the new user.", "sources": ["internal/handlers.py"]}
        outcome["response"] = 'HTTP/1.1 200 OK\n\n{"sources":["registration"]}'
        result = self.render()
        self.assertEqual(result.returncode, 0, result.stderr)
        page = self.output.read_text()
        self.assertNotIn("internal/", page)
        parser = ReferenceData()
        parser.feed(page)
        rendered = json.loads("".join(parser.payload))["operations"][0]["outcomes"][0]
        self.assertEqual(rendered["response"], outcome["response"])
        self.assertEqual(rendered["card"], {"text": outcome["card"]["text"]})


if __name__ == "__main__":
    unittest.main()
