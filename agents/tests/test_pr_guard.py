import contextlib
import io
import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pr_guard

BODY = """### Goal

g

### Context

c

### Scope

src/app.ts

### Acceptance criteria

- [ ] a

### Visual proof

npm run dev

### Verify

npm test
"""

ISSUE = json.dumps(
    {
        "body": BODY,
        "labels": [{"name": "state:review"}],
        "state": "OPEN",
        "title": "task",
    }
)


def fake_run(diff_text: str, changed: str, pr_labels: list[str]):
    def run(cmd):
        if cmd[:3] == ["gh", "issue", "view"]:
            return ISSUE
        if cmd[:2] == ["gh", "pr"]:
            return json.dumps({"labels": [{"name": n} for n in pr_labels]})
        if "--name-status" in cmd:
            return changed
        if cmd[:2] == ["git", "diff"]:
            return diff_text
        raise AssertionError(f"unexpected command: {cmd}")

    return run


class GuardFlowTests(unittest.TestCase):
    def run_guard(self, diff_text="", changed="M\tsrc/app.ts", labels=None):
        env = {
            "PR_BODY": "Closes #12",
            "PR_BRANCH": "12/legend",
            "PR_NUMBER": "34",
            "BASE": "main",
        }
        with mock.patch.dict(os.environ, env, clear=False):
            with mock.patch.object(pr_guard, "run", fake_run(diff_text, changed, labels or [])):
                with contextlib.redirect_stdout(io.StringIO()):
                    return pr_guard.main()

    def test_valid_pr_passes(self):
        self.assertEqual(self.run_guard(), 0)

    def test_secret_blocks_pr(self):
        secret_line = "+key = 'AKIA" + "A" * 16 + "'"
        self.assertEqual(self.run_guard(diff_text=secret_line), 1)

    def test_scope_override_downgrades_out_of_scope(self):
        self.assertEqual(
            self.run_guard(changed="M\tREADME.md", labels=["scope:override"]),
            0,
        )

    def test_out_of_scope_blocks_without_override(self):
        self.assertEqual(self.run_guard(changed="M\tREADME.md"), 1)


class GuardTests(unittest.TestCase):
    def test_branch_issue_requires_slug(self):
        self.assertEqual(pr_guard.branch_issue("12/metrics"), 12)
        self.assertEqual(pr_guard.branch_issue("agent/12-old-name"), 12)
        self.assertIsNone(pr_guard.branch_issue("12"))

    def test_linked_issue_forms(self):
        self.assertEqual(pr_guard.linked_issue("Closes #12"), 12)
        self.assertEqual(pr_guard.linked_issue("fixes #7 and closes #8"), 7)
        self.assertIsNone(pr_guard.linked_issue("no link"))

    def test_added_assets_only_for_new_files(self):
        self.assertEqual(pr_guard.added_assets([("A", "shot.png")]), ["Добавлен внешний ассет: `shot.png`"])
        self.assertEqual(pr_guard.added_assets([("M", "shot.png")]), [])
        self.assertEqual(pr_guard.added_assets([("A", "src/main.rs")]), [])

    def test_scan_secrets_does_not_echo_value(self):
        diff = "+token = 'ghp_" + "a" * 36 + "'"
        errors = pr_guard.scan_secrets(diff)
        self.assertEqual(len(errors), 1)
        self.assertNotIn("a" * 36, errors[0])

    def test_scan_secrets_ignores_removed_lines(self):
        diff = "-token = 'ghp_" + "a" * 36 + "'"
        self.assertEqual(pr_guard.scan_secrets(diff), [])

    def test_protected_paths(self):
        self.assertTrue(pr_guard.is_protected("agents/pr_guard.py"))
        self.assertTrue(pr_guard.is_protected(".github/workflows/ci.yml"))
        self.assertFalse(pr_guard.is_protected("src/app.ts"))

    def test_required_visual_proof(self):
        self.assertIn("visual proof", pr_guard.REQUIRED_SECTIONS)
        self.assertIn("context", pr_guard.REQUIRED_SECTIONS)

    def test_none_proof_blocks_code_changes(self):
        self.assertTrue(
            pr_guard.none_violations("none — bump", [("M", "src/app.ts")])
        )
        self.assertTrue(pr_guard.none_violations("`None` — docs", [("A", "assets/tile.png")]))

    def test_none_proof_allows_non_code(self):
        self.assertEqual(pr_guard.none_violations("none — deps", [("M", "package-lock.json")]), [])
        self.assertEqual(pr_guard.none_violations("none — docs", [("M", "docs/rules/git.md")]), [])

    def test_visual_proof_allows_code(self):
        self.assertEqual(
            pr_guard.none_violations("visual\npython tools/proof.py", [("M", "src/app.ts")]),
            [],
        )


if __name__ == "__main__":
    unittest.main()

