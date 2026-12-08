"""Exercise the commands agents copy from INSTALL.md against a local Git source."""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ("wts-init", "wts-describe", "wts-batch", "wts-refresh")


class InstallGuideTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        root = Path(scratch.name)
        self.source = root / "package"
        self.project = root / "consumer with spaces"
        self.project.mkdir()
        self.source.mkdir()
        for directory in ("skills", "tool", "tests"):
            shutil.copytree(ROOT / directory, self.source / directory, ignore=shutil.ignore_patterns("__pycache__"))
        subprocess.run(["git", "init", "--quiet"], cwd=self.source, check=True)
        subprocess.run(["git", "add", "."], cwd=self.source, check=True)
        self.commit_fixture("Installation fixture")
        guide = (ROOT / "INSTALL.md").read_text()
        self.recipe = guide.split("```bash\n", 1)[1].split("\n```", 1)[0]

    def commit_fixture(self, message):
        subprocess.run(
            ["git", "-c", "user.name=Test", "-c", "user.email=test@example.org",
             "-c", "commit.gpgSign=false", "-c", "core.hooksPath=/dev/null",
             "commit", "--quiet", "-m", message],
            cwd=self.source, check=True,
        )

    def install(self, directory=".agents/skills", **overrides):
        environment = {**os.environ, "WTS_REPO_URL": str(self.source),
                       "WTS_SKILLS_DIR": directory, "WTS_REF": "HEAD", **overrides}
        return subprocess.run(
            ["bash"], cwd=self.project, env=environment, input=self.recipe,
            text=True, capture_output=True,
        )

    def test_repository_tests_stay_out_of_the_receiving_project(self):
        existing = self.project / "tests/test_install.py"
        existing.parent.mkdir()
        existing.write_text("# The API project's own installation test.\n")
        original = existing.read_bytes()

        result = self.install()

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(list(self.project.rglob("test_*.py")), [existing])
        self.assertEqual(existing.read_bytes(), original)

    def test_incomplete_revision_fails_before_writing_to_the_project(self):
        for filename in ("tool/build_openapi.py", "tool/templates/api-reference.html"):
            with self.subTest(filename=filename):
                # Make an incomplete Git revision while preserving the complete fixture on disk.
                subprocess.run(["git", "rm", "--quiet", "--cached", "--", filename], cwd=self.source, check=True)
                self.commit_fixture("Incomplete release")
                result = self.install()
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(f"missing {filename}", result.stderr)
                self.assertEqual(list(self.project.iterdir()), [])
                subprocess.run(["git", "add", "--", filename], cwd=self.source, check=True)

    def test_multiple_agents_share_one_package_and_preserve_project_state(self):
        package = self.project / ".open-docs/tool"
        first = self.install()
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertEqual(list(package.parent.iterdir()), [package])
        card = package.parent / "cards" / "keep.md"
        card.parent.mkdir()
        card.write_text("Human-authored card\n")
        for registry in (".agents/skills", ".claude/skills", "custom/client/skills"):
            result = self.install(registry)
            self.assertEqual(result.returncode, 0, result.stderr)
            for name in SKILLS:
                link = self.project / registry / name
                self.assertTrue(link.is_symlink())
                self.assertFalse(Path(os.readlink(link)).is_absolute())
                self.assertTrue((link / "SKILL.md").samefile(package / "skills" / name / "SKILL.md"))
        self.assertEqual(card.read_text(), "Human-authored card\n")

    def test_foreign_skill_and_locally_modified_installation_are_preserved(self):
        registry = self.project / ".agents/skills"
        registry.mkdir(parents=True)
        foreign = registry / "wts-refresh"
        foreign.write_text("belongs to another tool")
        result = self.install()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Skill name already in use", result.stderr)
        self.assertEqual(list(registry.iterdir()), [foreign])
        self.assertFalse((self.project / ".open-docs/tool").exists())
        foreign.unlink()
        self.assertEqual(self.install().returncode, 0)
        local = registry / "wts-init" / "SKILL.md"
        local.write_text("local edits")
        self.assertNotEqual(self.install(".grok/skills").returncode, 0)
        self.assertEqual(local.read_text(), "local edits")
        self.assertFalse((self.project / ".grok").exists())

    def test_register_another_agent_after_running_the_installed_builder(self):
        self.assertEqual(self.install().returncode, 0)
        tool = self.project / ".open-docs/tool"
        subprocess.run([sys.executable, "-E", str(tool / "build_openapi.py"), "--help"],
                       cwd=self.project, capture_output=True, check=True)
        self.assertTrue((tool / "checks/__pycache__").is_dir())
        result = self.install(".claude/skills")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((self.project / ".claude/skills/wts-init/SKILL.md").samefile(tool / "skills/wts-init/SKILL.md"))

    def test_invalid_destination_and_missing_revision_fail_before_installation(self):
        for directory in ("../global/skills", "/absolute/skills", ".open-docs/tool"):
            with self.subTest(directory=directory):
                self.assertNotEqual(self.install(directory).returncode, 0)
        self.assertNotEqual(self.install(WTS_REF="absent-revision").returncode, 0)
        self.assertEqual(list(self.project.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
