import contextlib
import io
import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agents import pr_guard

BODY = """### Goal

g

### Context

c

### Scope

src/app/map.py

### Acceptance criteria

- [ ] a

### Visual proof

python app.py

### Verify

python -m unittest discover -s tests
"""

def make_issue(body: str) -> str:
    return json.dumps(
        {
            "body": body,
            "labels": [{"name": "state:review"}],
            "state": "OPEN",
            "title": "task",
        }
    )


ISSUE = make_issue(BODY)
ASSET_ISSUE = make_issue(BODY.replace("src/app/map.py", "assets/generated/"))

EPIC_BODY = """### Goal

g

### Context

c

### Acceptance criteria

- [ ] a

### Visual proof

visual
python agents/proof.py --issue 72 --base origin/main
"""

EPIC_ISSUE = json.dumps(
    {
        "body": EPIC_BODY,
        "labels": [{"name": "kind:epic"}, {"name": "state:triage"}],
        "state": "OPEN",
        "title": "epic",
    }
)


def fake_run(diff_text: str, changed: str, pr_labels: list[str], issue_json: str = ISSUE):
    def run(cmd):
        if cmd[:3] == ["gh", "issue", "view"]:
            return issue_json
        if cmd[:2] == ["gh", "pr"]:
            return json.dumps({"labels": [{"name": n} for n in pr_labels]})
        if "--name-status" in cmd:
            return changed
        if cmd[:2] == ["git", "diff"]:
            return diff_text
        raise AssertionError(f"unexpected command: {cmd}")

    return run


class GuardFlowTests(unittest.TestCase):
    def run_guard(
        self,
        diff_text="",
        changed="M\tsrc/app/map.py",
        labels=None,
        issue=ISSUE,
        body="Closes #12",
        branch="12/legend",
    ):
        env = {
            "PR_BODY": body,
            "PR_BRANCH": branch,
            "PR_NUMBER": "34",
            "BASE": "main",
        }
        with mock.patch.dict(os.environ, env, clear=False):
            with mock.patch.object(pr_guard, "run", fake_run(diff_text, changed, labels or [], issue)):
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

    def test_reviewed_png_passes_guard(self):
        with mock.patch.object(pr_guard, "REVIEWED_ASSETS", ("assets/generated/",)):
            self.assertEqual(
                self.run_guard(
                    changed="A\tassets/generated/europe/0_0.png",
                    issue=ASSET_ISSUE,
                ),
                0,
            )

    def test_reviewed_glb_passes_guard(self):
        with mock.patch.object(pr_guard, "REVIEWED_ASSETS", ("assets/generated/",)):
            self.assertEqual(
                self.run_guard(
                    changed="A\tassets/generated/europe/0_0.glb",
                    issue=ASSET_ISSUE,
                ),
                0,
            )

    def test_new_png_outside_allowlist_blocks_guard(self):
        with mock.patch.object(pr_guard, "REVIEWED_ASSETS", ("assets/generated/",)):
            self.assertEqual(
                self.run_guard(
                    changed="A\tassets/overview.png",
                    issue=ASSET_ISSUE,
                ),
                1,
            )

    def test_new_glb_outside_allowlist_blocks_guard(self):
        with mock.patch.object(pr_guard, "REVIEWED_ASSETS", ("assets/generated/",)):
            self.assertEqual(
                self.run_guard(
                    changed="A\tassets/europe/0_0.glb",
                    issue=ASSET_ISSUE,
                ),
                1,
            )

    def test_out_of_scope_passes_with_reason(self):
        body = (
            "Closes #12\n\n## Изменения Scope\n\n"
            "Вынес общий парсер в общий модуль: иначе он дублировался в двух местах."
        )
        self.assertEqual(self.run_guard(changed="M\tREADME.md", body=body), 0)

    def test_out_of_scope_blocks_with_placeholder_reason(self):
        body = "Closes #12\n\n## Изменения Scope\n\n— нет —\n"
        self.assertEqual(self.run_guard(changed="M\tREADME.md", body=body), 1)

    def test_reason_does_not_unblock_protected_paths(self):
        body = "Closes #12\n\n## Изменения Scope\n\nПришлось."
        self.assertEqual(self.run_guard(changed="M\tagents/task.py", body=body), 1)

    def test_epic_pr_passes_without_scope(self):
        self.assertEqual(
            self.run_guard(
                changed="M\tdocs/design/ui/index.html",
                issue=EPIC_ISSUE,
                body="Closes #72",
                branch="epic/72-ui-concepts",
            ),
            0,
        )

    def test_epic_pr_requires_epic_branch(self):
        self.assertEqual(
            self.run_guard(
                issue=EPIC_ISSUE,
                body="Closes #72",
                branch="72/ui-concepts",
            ),
            1,
        )

    def test_epic_pr_blocks_protected_paths(self):
        self.assertEqual(
            self.run_guard(
                changed="M\tagents/task.py",
                issue=EPIC_ISSUE,
                body="Closes #72",
                branch="epic/72-ui-concepts",
            ),
            1,
        )


class GuardTests(unittest.TestCase):
    def test_branch_issue_requires_slug(self):
        self.assertEqual(pr_guard.branch_issue("12/metrics"), 12)
        self.assertEqual(pr_guard.branch_issue("agent/12-old-name"), 12)
        self.assertIsNone(pr_guard.branch_issue("12"))

    def test_epic_branch(self):
        self.assertTrue(pr_guard.is_epic_branch(72, "epic/72-ui-concepts"))
        self.assertFalse(pr_guard.is_epic_branch(72, "epic/720-ui"))
        self.assertFalse(pr_guard.is_epic_branch(72, "72/ui-concepts"))

    def test_linked_issue_forms(self):
        self.assertEqual(pr_guard.linked_issue("Closes #12"), 12)
        self.assertEqual(pr_guard.linked_issue("fixes #7 and closes #8"), 7)
        self.assertIsNone(pr_guard.linked_issue("no link"))

    def test_added_assets_only_for_new_files(self):
        self.assertEqual(pr_guard.added_assets([("A", "shot.png")]), ["Добавлен внешний ассет: `shot.png`"])
        self.assertEqual(pr_guard.added_assets([("M", "shot.png")]), [])
        self.assertEqual(pr_guard.added_assets([("A", "src/main.py")]), [])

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
        self.assertFalse(pr_guard.is_protected("src/app/map.py"))

    def test_required_visual_proof(self):
        self.assertIn("visual proof", pr_guard.REQUIRED_SECTIONS)
        self.assertIn("context", pr_guard.REQUIRED_SECTIONS)

    def test_none_proof_blocks_code_changes(self):
        self.assertTrue(
            pr_guard.none_violations("none — bump", [("M", "src/app/map.py")])
        )
        self.assertTrue(pr_guard.none_violations("`None` — docs", [("A", "assets/tile.png")]))

    def test_none_proof_allows_non_code(self):
        self.assertEqual(pr_guard.none_violations("none — deps", [("M", "requirements.lock")]), [])
        self.assertEqual(pr_guard.none_violations("none — docs", [("M", "agents/rules/git.md")]), [])

    def test_visual_proof_allows_code(self):
        self.assertEqual(
            pr_guard.none_violations("visual\npython agents/proof.py", [("M", "src/app/map.py")]),
            [],
        )


class DeviationTest(unittest.TestCase):
    def test_heading_variants(self):
        for heading in ("## Scope changes", "### Изменения Scope", "## Отклонения Scope"):
            reason = pr_guard.deviation_reason(f"{heading}\n\nнужен общий код")
            self.assertEqual(reason, "нужен общий код", heading)

    def test_missing_section_is_empty(self):
        self.assertEqual(pr_guard.deviation_reason("Closes #1\n\n## Что сделано\n\n-"), "")

    def test_comment_only_is_empty(self):
        self.assertEqual(pr_guard.deviation_reason("## Изменения Scope\n\n<!-- нет -->\n"), "")

    def test_placeholder_is_empty(self):
        self.assertEqual(pr_guard.deviation_reason("## Изменения Scope\n\n— нет —\n"), "")

    def test_stops_at_next_heading(self):
        body = "## Изменения Scope\n\nпричина\n\n## Чеклист\n\n- [ ] python -m unittest discover -s tests"
        self.assertEqual(pr_guard.deviation_reason(body), "причина")


if __name__ == "__main__":
    unittest.main()
