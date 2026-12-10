import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import install


class PayloadTest(unittest.TestCase):
    def test_payload_keeps_template_files_out(self) -> None:
        self.assertIn("agents", install.PAYLOAD)
        self.assertIn(".github", install.PAYLOAD)
        self.assertNotIn("tests", install.PAYLOAD)
        self.assertNotIn("AGENTS.md", install.PAYLOAD)
        self.assertNotIn(".githooks", install.PAYLOAD)
        self.assertIn("install.py", install.EXCLUDE_FILES)

    def test_install_copies_pipeline_without_tests(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            code = install.main(
                [
                    "--target",
                    tmp,
                    "--non-interactive",
                    "--project",
                    "Demo",
                    "--human",
                    "octocat",
                    "--branch",
                    "main",
                    "--temp-slug",
                    "demo",
                ]
            )
            target = Path(tmp)
            self.assertEqual(code, 0)
            self.assertTrue((target / "agents" / "planner" / "role.md").is_file())
            self.assertTrue((target / "agents" / "author" / "skills" / "author" / "SKILL.md").is_file())
            self.assertTrue((target / "agents" / "CONTRIBUTING.md").is_file())
            self.assertTrue((target / "agents" / "rules" / "git.default.md").is_file())
            pointer = (target / "agents" / "rules" / "git.md").read_text(encoding="utf-8")
            self.assertIn("git.default.md", pointer)
            self.assertFalse((target / "agents" / "rules" / "git.project.md").exists())
            self.assertTrue((target / "agents" / "harness" / "README.md").is_file())
            self.assertTrue((target / ".github" / "labels.json").is_file())
            self.assertFalse((target / "tests").exists())
            self.assertFalse((target / "README.md").exists())
            self.assertFalse((target / "LICENSE").exists())
            self.assertFalse((target / "Makefile").exists())
            self.assertFalse((target / "AGENTS.md").exists())
            self.assertFalse((target / ".githooks").exists())
            config = json.loads((target / "pipeline.config.json").read_text(encoding="utf-8"))
            self.assertEqual(config["project"], "Demo")
            self.assertEqual(config["human"], "octocat")

    def test_git_rules_project_points_at_copy(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            code = install.main(
                [
                    "--target",
                    tmp,
                    "--non-interactive",
                    "--git-rules",
                    "project",
                ]
            )
            target = Path(tmp)
            self.assertEqual(code, 0)
            pointer = (target / "agents" / "rules" / "git.md").read_text(encoding="utf-8")
            self.assertIn("git.project.md", pointer)
            rules = target / "agents" / "rules"
            self.assertEqual(
                (rules / "git.project.md").read_text(encoding="utf-8"),
                (rules / "git.default.md").read_text(encoding="utf-8"),
            )


if __name__ == "__main__":
    unittest.main()
