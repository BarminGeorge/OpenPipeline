import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agents import common, task


def make_issue(
    body: str,
    labels=None,
    comments=None,
    number: int = 1,
    title: str = "task",
    state: str = "OPEN",
    blocked_by=None,
    parent: int | None = None,
) -> dict:
    return {
        "number": number,
        "title": title,
        "body": body,
        "labels": [{"name": name} for name in (labels or [])],
        "assignees": [],
        "url": "",
        "state": state,
        "comments": comments or [],
        "blockedBy": {
            "nodes": [{"number": n, "state": "OPEN"} for n in (blocked_by or [])],
            "totalCount": len(blocked_by or []),
        },
        "parent": {"number": parent} if parent else None,
    }


def comment(body: str, at: str = "2026-01-01T00:00:00Z", login: str = "x") -> dict:
    return {"body": body, "createdAt": at, "author": {"login": login}}


FORM_BODY = """### Goal

На экране видна легенда.

### Context

- src/app/map.py

### Scope

src/app/map.py
Dockerfile

### Acceptance criteria

- [ ] Легенда видна

### Visual proof

python app.py --shot out.png

### Verify

python -m unittest discover -s tests

### Area

ui

### Size

S

### Priority

P1
"""


class ContractTests(unittest.TestCase):
    def test_form_values_fall_back_to_body(self):
        parsed = task.task_from_issue(make_issue(FORM_BODY, blocked_by=[12, 15]))
        self.assertEqual(parsed["area"], "ui")
        self.assertEqual(parsed["size"], "S")
        self.assertIsNone(parsed["priority"])
        self.assertEqual(parsed["autonomy"], "agent-ok")
        self.assertIn("python app.py", parsed["visual_proof"])
        self.assertEqual(parsed["depends_on"], [12, 15])

    def test_epic_keeps_priority(self):
        parsed = task.task_from_issue(make_issue(FORM_BODY, labels=["kind:epic"]))
        self.assertEqual(parsed["priority"], "P1")
        self.assertTrue(parsed["is_epic"])

    def test_scope_keeps_extensionless_paths(self):
        parsed = task.task_from_issue(make_issue(FORM_BODY))
        self.assertIn("src/app/map.py", parsed["scope_paths"])
        self.assertIn("Dockerfile", parsed["scope_paths"])

    def test_parent_sets_epic(self):
        parsed = task.task_from_issue(make_issue(FORM_BODY, parent=10))
        self.assertEqual(parsed["epic"], 10)
        self.assertIsNone(task.task_from_issue(make_issue(FORM_BODY))["epic"])

    def test_body_epic_and_depends_are_ignored(self):
        body = FORM_BODY + "\n### Epic\n\n#10\n\n### Depends on\n\n#7\n"
        parsed = task.task_from_issue(make_issue(body))
        self.assertIsNone(parsed["epic"])
        self.assertEqual(parsed["depends_on"], [])

    def test_needs_human_flag(self):
        parsed = task.task_from_issue(make_issue(FORM_BODY, labels=["needs-human"]))
        self.assertTrue(parsed["needs_human"])
        self.assertFalse(task.task_from_issue(make_issue(FORM_BODY))["needs_human"])

    def test_labels_override_body(self):
        parsed = task.task_from_issue(
            make_issue(FORM_BODY, labels=["size:L", "needs-human"])
        )
        self.assertIsNone(parsed["priority"])
        self.assertEqual(parsed["size"], "L")
        self.assertEqual(parsed["autonomy"], "needs-human")

    def test_autonomy_defaults_to_agent(self):
        parsed = task.task_from_issue(make_issue(FORM_BODY))
        self.assertEqual(parsed["autonomy"], "agent-ok")

    def test_claim_label_sets_claim(self):
        parsed = task.task_from_issue(
            make_issue(FORM_BODY, labels=["state:ready", "claim:author"])
        )
        self.assertEqual(parsed["claim"], "author")
        self.assertIsNone(task.task_from_issue(make_issue(FORM_BODY))["claim"])

    def test_state_priority_wins_over_multiple_labels(self):
        parsed = task.task_from_issue(
            make_issue(FORM_BODY, labels=["state:ready", "state:review"])
        )
        self.assertEqual(parsed["state"], "state:review")
        self.assertTrue(parsed["state_conflict"])

    def test_sort_key_orders_by_priority_then_size(self):
        low = {"priority": "P3", "size": "S", "number": 1}
        high = {"priority": "P1", "size": "L", "number": 99}
        self.assertLess(task.sort_key(high), task.sort_key(low))

    def test_suggest_branch(self):
        issue = make_issue("", number=7, title="ui: легенда слоёв")
        self.assertEqual(task.suggest_branch(issue), "7/ui")


class DispatchTableTests(unittest.TestCase):
    def test_marker_is_stable(self):
        self.assertEqual(
            task.dispatch_table_marker(10),
            f"<!-- {task.TEMP_SLUG}:dispatch-table:10 -->",
        )

    def test_body_wraps_table_once(self):
        body = task.dispatch_table_body(10, "| # | Этап |\n|---|---|\n| 12 | queued |\n")
        self.assertIn(task.dispatch_table_marker(10), body)
        self.assertIn("### Диспетчеризация эпика #10", body)
        self.assertEqual(body.count(f"{task.TEMP_SLUG}:dispatch-table"), 1)
        self.assertTrue(body.endswith("\n"))

    def test_body_strips_surrounding_whitespace(self):
        body = task.dispatch_table_body(10, "\n\n| # |\n\n")
        self.assertTrue(body.endswith("|\n"))

    def test_pr_refs_issue(self):
        self.assertTrue(task.pr_refs_issue({"body": "Closes #12", "headRefName": "x"}, 12))
        self.assertTrue(task.pr_refs_issue({"body": "", "headRefName": "12"}, 12))
        self.assertTrue(task.pr_refs_issue({"body": "", "headRefName": "12/docs"}, 12))
        self.assertTrue(task.pr_refs_issue({"body": "", "headRefName": "12-docs"}, 12))
        self.assertFalse(task.pr_refs_issue({"body": "Closes #120", "headRefName": "x"}, 12))
        self.assertFalse(task.pr_refs_issue({"body": "", "headRefName": "31/docs"}, 12))


class ClaimProtocolTests(unittest.TestCase):
    def test_claim_role_from_label(self):
        self.assertEqual(common.claim_role(["state:ready", "claim:author"]), "author")
        self.assertIsNone(common.claim_role(["state:ready"]))

    def test_claim_label_is_first_claim(self):
        self.assertEqual(common.claim_label(["claim:fixer", "claim:author"]), "claim:fixer")

    def test_ttl_per_role(self):
        self.assertIn("claim:author", common.CLAIM_TTL_HOURS)
        self.assertNotIn("claim:dispatcher", common.CLAIM_TTL_HOURS)

    def test_verdicts_and_rounds(self):
        comments = [
            {"body": "review: changes — fix this", "createdAt": "2026-01-01T00:00:00Z", "author": {"login": "r"}},
            {"body": "fix: accepted — done", "createdAt": "2026-01-01T00:10:00Z", "author": {"login": "f"}},
            {"body": "review: approve", "createdAt": "2026-01-01T00:20:00Z", "author": {"login": "r"}},
        ]
        verdict = task.verdict_state(comments)
        self.assertEqual(verdict["review"], "approve")
        self.assertEqual(verdict["rounds"], 1)
        self.assertEqual(len(verdict["fixes"]), 1)


class DerivedTableTests(unittest.TestCase):
    def test_derive_stage(self):
        cases = [
            (["state:ready"], "OPEN", [], "queued"),
            (["state:ready", "claim:author"], "OPEN", [], "author"),
            (["state:ready", "claim:fixer"], "OPEN", [], "author"),
            (["state:review", "claim:reviewer"], "OPEN", [], "review"),
            (["needs-human"], "OPEN", [], "human"),
            (["state:review"], "OPEN", [], "review"),
            (["state:review"], "OPEN", [comment("review: changes — x")], "fix"),
            (["state:review"], "OPEN", [comment("review: approve")], "review"),
            (["state:approved"], "OPEN", [comment("review: approve")], "merge"),
            (["state:fix"], "OPEN", [], "fix"),
            (["state:escalated", "needs-human"], "OPEN", [], "human"),
            (["state:epic-final", "kind:epic"], "OPEN", [], "epic-final"),
            (["state:rework", "kind:epic"], "OPEN", [], "rework"),
        ]
        for labels, state, comments, expected in cases:
            parsed = task.task_from_issue(
                make_issue(FORM_BODY, labels=labels, comments=comments, state=state)
            )
            self.assertEqual(task.derive_stage(parsed), expected)

    def test_derive_stage_done(self):
        parsed = task.task_from_issue(make_issue(FORM_BODY, state="CLOSED"))
        self.assertEqual(task.derive_stage(parsed), "done")

    def test_render_row_is_four_columns(self):
        parsed = task.task_from_issue(
            make_issue(FORM_BODY, labels=["state:review", "claim:reviewer"])
        )
        row = task.render_table_row(parsed, "", 34)
        self.assertEqual(len(task.split_row(row)), 4)
        self.assertIn("| review |", row)
        self.assertIn("#34", row)

    def test_render_and_parse_note_roundtrip(self):
        parsed = task.task_from_issue(make_issue(FORM_BODY, number=12))
        row = task.render_table_row(parsed, "a | b", 34)
        self.assertTrue(row.startswith("| #12 |"))
        self.assertEqual(task.parse_table_notes(row)[12], "a | b")

    def test_update_table_note(self):
        table = "\n".join(
            [
                task.TABLE_HEADER,
                task.TABLE_SEPARATOR,
                task.render_table_row(
                    task.task_from_issue(make_issue(FORM_BODY, number=12)), "", None
                ),
            ]
        )
        updated, found = task.update_table_note(table, 12, "ready")
        self.assertTrue(found)
        self.assertEqual(task.parse_table_notes(updated)[12], "ready")
        _, missing = task.update_table_note(table, 99, "x")
        self.assertFalse(missing)


class CommonTests(unittest.TestCase):
    def test_parse_scope_skips_prose(self):
        scope = common.parse_scope("- `src/a.py`\nНе трогать UI\nDockerfile\ndocs/")
        self.assertEqual(scope, ["src/a.py", "Dockerfile", "docs"])

    def test_paths_overlap(self):
        self.assertTrue(common.paths_overlap(["src/a"], ["src/a/map.py"]))
        self.assertFalse(common.paths_overlap(["src/a"], ["src/b"]))


class DependencyTests(unittest.TestCase):
    def test_open_blockers_ignore_closed(self):
        issue = {
            "blockedBy": {
                "nodes": [
                    {"number": 1, "state": "OPEN"},
                    {"number": 2, "state": "CLOSED"},
                ]
            }
        }
        self.assertEqual(task.open_blockers(issue), [1])

    def test_blocked_relation_sets_stage(self):
        parsed = task.task_from_issue(
            make_issue(FORM_BODY, labels=["state:ready"], blocked_by=[7])
        )
        self.assertEqual(task.derive_stage(parsed), "blocked")


if __name__ == "__main__":
    unittest.main()
