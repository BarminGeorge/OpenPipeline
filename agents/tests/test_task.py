import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import common
import task


def make_issue(body: str, labels=None, comments=None, number: int = 1, title: str = "task") -> dict:
    return {
        "number": number,
        "title": title,
        "body": body,
        "labels": [{"name": name} for name in (labels or [])],
        "assignees": [],
        "url": "",
        "comments": comments or [],
    }


FORM_BODY = """### Goal

На экране виден новый элемент.

### Context

- src/app.ts

### Scope

src/app.ts
Makefile

### Acceptance criteria

- [ ] Элемент виден

### Visual proof

SCREENSHOT=out.png; npm run dev

### Verify

npm test
npm run lint

### Depends on

#12, #15

### Area

ui

### Size

S

### Priority

P1

### Autonomy

agent-ok
"""


class ContractTests(unittest.TestCase):
    def test_form_values_fall_back_to_body(self):
        parsed = task.task_from_issue(make_issue(FORM_BODY))
        self.assertEqual(parsed["area"], "ui")
        self.assertEqual(parsed["size"], "S")
        self.assertEqual(parsed["priority"], "P1")
        self.assertEqual(parsed["autonomy"], "agent-ok")
        self.assertIn("SCREENSHOT", parsed["visual_proof"])
        self.assertEqual(parsed["depends_on"], [12, 15])

    def test_scope_keeps_extensionless_paths(self):
        parsed = task.task_from_issue(make_issue(FORM_BODY))
        self.assertIn("src/app.ts", parsed["scope_paths"])
        self.assertIn("Makefile", parsed["scope_paths"])

    def test_epic_field_is_parsed(self):
        parsed = task.task_from_issue(make_issue(FORM_BODY + "\n### Epic\n\n#10\n"))
        self.assertEqual(parsed["epic"], 10)

    def test_parse_epic(self):
        self.assertEqual(task.parse_epic("#42"), 42)
        self.assertEqual(task.parse_epic("42"), 42)
        self.assertIsNone(task.parse_epic(""))

    def test_labels_override_body(self):
        parsed = task.task_from_issue(
            make_issue(FORM_BODY, labels=["priority:P0", "size:L", "needs-human"])
        )
        self.assertEqual(parsed["priority"], "P0")
        self.assertEqual(parsed["size"], "L")
        self.assertEqual(parsed["autonomy"], "needs-human")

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
        issue = make_issue("", number=7, title="ui: legend")
        self.assertEqual(task.suggest_branch(issue), "7/ui-legend")


class ClaimProtocolTests(unittest.TestCase):
    def test_release_clears_claim(self):
        comments = [
            {"body": "claim: a at 2026-01-01T00:00:00+00:00", "createdAt": "2026-01-01T00:00:00Z", "author": {"login": "a"}},
            {"body": "release: 2026-01-01T00:10:00+00:00", "createdAt": "2026-01-01T00:10:00Z", "author": {"login": "a"}},
        ]
        state = task.claim_state(comments)
        self.assertFalse(state["active"])

    def test_heartbeat_extends_claim(self):
        comments = [
            {"body": "claim: a at 2026-01-01T00:00:00+00:00", "createdAt": "2026-01-01T00:00:00Z", "author": {"login": "a"}},
            {"body": "heartbeat: 2026-01-01T00:30:00+00:00 — alive", "createdAt": "2026-01-01T00:30:00Z", "author": {"login": "a"}},
        ]
        state = task.claim_state(comments)
        self.assertTrue(state["active"])
        self.assertEqual(state["at"].isoformat(), "2026-01-01T00:30:00+00:00")

    def test_dispatch_claim_is_recognized(self):
        comments = [
            {"body": "dispatch:claim: codex at 2026-01-01T00:00:00+00:00; role: author", "createdAt": "2026-01-01T00:00:00Z", "author": {"login": "a"}}
        ]
        state = task.claim_state(comments)
        self.assertTrue(state["active"])
        self.assertEqual(state["author"], "a")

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


class CommonTests(unittest.TestCase):
    def test_parse_scope_skips_prose(self):
        scope = common.parse_scope("- `src/a.ts`\nНе трогать UI\nMakefile\ndocs/")
        self.assertEqual(scope, ["src/a.ts", "Makefile", "docs"])

    def test_paths_overlap(self):
        self.assertTrue(common.paths_overlap(["src/a"], ["src/a/x.ts"]))
        self.assertFalse(common.paths_overlap(["src/a"], ["src/b"]))


if __name__ == "__main__":
    unittest.main()

