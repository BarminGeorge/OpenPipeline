import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agents import conductor, task

FORM_BODY = """### Goal

Видимый результат.

### Context

- src/a.py

### Scope

src/a.py

### Acceptance criteria

- [ ] Работает

### Visual proof

none — только код

### Verify

make check

### Size

S
"""


def make_issue(
    number: int,
    *,
    labels=None,
    title: str = "task",
    state: str = "OPEN",
    parent: int | None = None,
    body: str = FORM_BODY,
    updated: str = "2026-01-01T00:00:00Z",
    comments=None,
) -> dict:
    return {
        "number": number,
        "title": title,
        "body": body,
        "labels": [{"name": name} for name in (labels or [])],
        "assignees": [],
        "url": "",
        "state": state,
        "updatedAt": updated,
        "blockedBy": {"nodes": [], "totalCount": 0},
        "parent": {"number": parent} if parent else None,
        "comments": list(comments or []),
    }


def make_pr(
    number: int,
    *,
    head: str,
    base: str = "epic/10-map",
    body: str = "",
    comments=None,
    reviews=None,
    mergeable: str = "MERGEABLE",
    checks=None,
    labels=None,
    draft: bool = False,
    updated: str = "2026-01-01T00:00:00Z",
) -> conductor.PRView:
    return conductor.PRView(
        number=number,
        body=body,
        head=head,
        base=base,
        mergeable=mergeable,
        checks=list(checks or []),
        labels=list(labels or []),
        comments=list(comments or []),
        reviews=list(reviews or []),
        is_draft=draft,
        updated_at=updated,
    )


def comment(body: str, login: str = "owner", at: str = "2026-01-01T00:00:00Z") -> dict:
    return {"body": body, "createdAt": at, "author": {"login": login}}


def make_board(issues, prs=(), branches=(), now: str = "2026-01-02T00:00:00Z"):
    tasks = []
    for issue in issues:
        parsed = task.task_from_issue(issue)
        parsed["updated_at"] = issue.get("updatedAt")
        tasks.append(parsed)
    return conductor.Board(
        tasks=tasks,
        prs=list(prs),
        branches=set(branches),
        now=datetime.fromisoformat(now.replace("Z", "+00:00")),
    )


def config(**overrides) -> conductor.Config:
    values = {
        "human": "owner",
        "max_epics": 2,
        "max_writers": 2,
        "max_reviewers": 1,
        "max_rounds": 3,
        "dry_run": True,
    }
    values.update(overrides)
    return conductor.Config(**values)


def kinds(actions):
    return [action.kind for action in actions]


class AuthorQueueTests(unittest.TestCase):
    def test_ready_child_dispatches_author_from_epic_branch(self):
        board = make_board(
            [
                make_issue(10, labels=["kind:epic"], title="[EPIC] map"),
                make_issue(12, labels=["state:ready"], parent=10),
            ],
            branches=["epic/10-map"],
        )
        actions = conductor.plan_actions(board, config())
        dispatch = [a for a in actions if a.kind == "dispatch"]
        self.assertEqual(len(dispatch), 1)
        self.assertEqual(dispatch[0].role, "author")
        self.assertEqual(dispatch[0].issue, 12)
        self.assertEqual(dispatch[0].base, "epic/10-map")

    def test_missing_epic_branch_is_created_before_author(self):
        board = make_board(
            [
                make_issue(10, labels=["kind:epic"], title="[EPIC] map"),
                make_issue(12, labels=["state:ready"], parent=10),
            ]
        )
        actions = conductor.plan_actions(board, config())
        self.assertIn("start_epic", kinds(actions))
        self.assertFalse([a for a in actions if a.kind == "dispatch"])

    def test_max_writers_limits_parallel_authors(self):
        board = make_board(
            [
                make_issue(10, labels=["kind:epic"], title="[EPIC] map"),
                make_issue(11, labels=["state:ready"], parent=10),
                make_issue(12, labels=["state:ready"], parent=10),
            ],
            branches=["epic/10-map"],
        )
        actions = conductor.plan_actions(board, config(max_writers=1))
        dispatch = [a for a in actions if a.kind == "dispatch"]
        self.assertEqual(len(dispatch), 1)

    def test_overlapping_scope_is_not_parallel(self):
        board = make_board(
            [
                make_issue(10, labels=["kind:epic"], title="[EPIC] map"),
                make_issue(11, labels=["state:ready"], parent=10),
                make_issue(12, labels=["state:ready"], parent=10),
            ],
            branches=["epic/10-map"],
        )
        actions = conductor.plan_actions(board, config(max_writers=2))
        dispatch = [a for a in actions if a.kind == "dispatch"]
        self.assertEqual(len(dispatch), 1)

    def test_max_epics_limits_new_authors_but_not_reviews(self):
        board = make_board(
            [
                make_issue(10, labels=["kind:epic"], title="[EPIC] map"),
                make_issue(20, labels=["kind:epic"], title="[EPIC] war"),
                make_issue(11, labels=["state:ready"], parent=10),
                make_issue(21, labels=["state:ready"], parent=20),
                make_issue(
                    22,
                    labels=["state:review"],
                    parent=20,
                    body=FORM_BODY.replace(
                        "src/a.py", "src/b.py"
                    ),
                ),
            ],
            prs=[make_pr(34, head="22/task", base="epic/20-war")],
            branches=["epic/10-map", "epic/20-war"],
        )
        actions = conductor.plan_actions(board, config(max_epics=1))
        authors = [a for a in actions if a.kind == "dispatch" and a.role == "author"]
        reviewers = [a for a in actions if a.kind == "dispatch" and a.role == "reviewer"]
        self.assertEqual([a.issue for a in authors], [11])
        self.assertEqual([a.issue for a in reviewers], [22])


class ReviewCycleTests(unittest.TestCase):
    def test_review_without_verdict_dispatches_reviewer(self):
        board = make_board(
            [make_issue(12, labels=["state:review"])],
            prs=[make_pr(34, head="12/task")],
        )
        actions = conductor.plan_actions(board, config())
        dispatch = [a for a in actions if a.kind == "dispatch"]
        self.assertEqual(len(dispatch), 1)
        self.assertEqual(dispatch[0].role, "reviewer")

    def test_changes_dispatch_fixer(self):
        board = make_board(
            [make_issue(12, labels=["state:review"])],
            prs=[
                make_pr(
                    34,
                    head="12/task",
                    comments=[comment("review: changes — поправь x")],
                )
            ],
        )
        actions = conductor.plan_actions(board, config())
        dispatch = [a for a in actions if a.kind == "dispatch"]
        self.assertEqual([(a.role, a.issue) for a in dispatch], [("fixer", 12)])

    def test_three_rounds_go_to_human(self):
        board = make_board(
            [make_issue(12, labels=["state:review"])],
            prs=[
                make_pr(
                    34,
                    head="12/task",
                    comments=[
                        comment("review: changes — 1"),
                        comment("review: changes — 2"),
                        comment("review: changes — 3"),
                    ],
                )
            ],
        )
        actions = conductor.plan_actions(board, config())
        self.assertIn("human", kinds(actions))
        self.assertFalse([a for a in actions if a.kind == "dispatch"])

    def test_needs_human_pr_is_not_touched(self):
        board = make_board(
            [make_issue(12, labels=["state:review"])],
            prs=[
                make_pr(
                    34,
                    head="12/task",
                    comments=[comment("review: approve")],
                    labels=["needs-human"],
                )
            ],
        )
        self.assertEqual(conductor.plan_actions(board, config()), [])


class MergeTests(unittest.TestCase):
    def test_child_approve_merges_into_epic_branch(self):
        board = make_board(
            [
                make_issue(10, labels=["kind:epic"], title="[EPIC] map"),
                make_issue(12, labels=["state:review"], parent=10),
            ],
            prs=[
                make_pr(
                    34,
                    head="12/task",
                    base="epic/10-map",
                    comments=[comment("review: approve")],
                )
            ],
            branches=["epic/10-map"],
        )
        actions = conductor.plan_actions(board, config())
        merge = [a for a in actions if a.kind == "merge"]
        self.assertEqual(len(merge), 1)
        self.assertEqual(merge[0].issue, 12)

    def test_child_pr_based_on_main_goes_to_human(self):
        board = make_board(
            [
                make_issue(10, labels=["kind:epic"], title="[EPIC] map"),
                make_issue(12, labels=["state:review"], parent=10),
            ],
            prs=[
                make_pr(
                    34,
                    head="12/task",
                    base="main",
                    comments=[comment("review: approve")],
                )
            ],
            branches=["epic/10-map"],
        )
        actions = conductor.plan_actions(board, config())
        self.assertIn("human", kinds(actions))
        self.assertFalse([a for a in actions if a.kind == "merge"])

    def test_direct_none_merges(self):
        board = make_board(
            [make_issue(12, labels=["state:review"])],
            prs=[
                make_pr(
                    34,
                    head="12/task",
                    base="main",
                    comments=[comment("review: approve")],
                )
            ],
        )
        actions = conductor.plan_actions(board, config())
        self.assertIn("merge", kinds(actions))

    def test_direct_visual_goes_to_human(self):
        visual_body = FORM_BODY.replace("none — только код", "visual — скриншот в PR")
        board = make_board(
            [make_issue(12, labels=["state:review"], body=visual_body)],
            prs=[
                make_pr(
                    34,
                    head="12/task",
                    base="main",
                    comments=[comment("review: approve")],
                )
            ],
        )
        actions = conductor.plan_actions(board, config())
        self.assertIn("human", kinds(actions))
        self.assertFalse([a for a in actions if a.kind == "merge"])

    def test_failed_check_goes_to_human(self):
        board = make_board(
            [
                make_issue(10, labels=["kind:epic"], title="[EPIC] map"),
                make_issue(12, labels=["state:review"], parent=10),
            ],
            prs=[
                make_pr(
                    34,
                    head="12/task",
                    base="epic/10-map",
                    comments=[comment("review: approve")],
                    checks=[{"name": "ci", "conclusion": "FAILURE"}],
                )
            ],
            branches=["epic/10-map"],
        )
        actions = conductor.plan_actions(board, config())
        self.assertIn("human", kinds(actions))
        self.assertFalse([a for a in actions if a.kind == "merge"])

    def test_pending_check_waits(self):
        board = make_board(
            [
                make_issue(10, labels=["kind:epic"], title="[EPIC] map"),
                make_issue(12, labels=["state:review"], parent=10),
            ],
            prs=[
                make_pr(
                    34,
                    head="12/task",
                    base="epic/10-map",
                    comments=[comment("review: approve")],
                    checks=[{"name": "ci", "status": "IN_PROGRESS"}],
                )
            ],
            branches=["epic/10-map"],
        )
        self.assertEqual(conductor.plan_actions(board, config()), [])


class EpicAndReworkTests(unittest.TestCase):
    def test_all_children_closed_opens_epic_pr(self):
        board = make_board(
            [
                make_issue(10, labels=["kind:epic"], title="[EPIC] map"),
                make_issue(12, labels=["state:review"], parent=10, state="CLOSED"),
            ],
            branches=["epic/10-map"],
        )
        actions = conductor.plan_actions(board, config())
        self.assertIn("epic_pr", kinds(actions))

    def test_closed_children_without_branch_ask_human(self):
        board = make_board(
            [
                make_issue(10, labels=["kind:epic"], title="[EPIC] map"),
                make_issue(12, labels=["state:review"], parent=10, state="CLOSED"),
            ]
        )
        actions = conductor.plan_actions(board, config())
        self.assertIn("human", kinds(actions))
        self.assertFalse([a for a in actions if a.kind == "epic_pr"])

    def test_human_review_after_handoff_starts_rework(self):
        board = make_board(
            [make_issue(10, labels=["kind:epic", "needs-human"], title="[EPIC] map")],
            prs=[
                make_pr(
                    50,
                    head="epic/10-map",
                    base="main",
                    body="Closes #10",
                    comments=[
                        comment("human: 2026-01-01T10:00:00Z — посмотри"),
                        comment(
                            "переделай карту",
                            at="2026-01-01T11:00:00Z",
                        ),
                    ],
                )
            ],
            branches=["epic/10-map"],
        )
        actions = conductor.plan_actions(board, config())
        rework = [a for a in actions if a.kind == "rework"]
        self.assertEqual(len(rework), 1)
        self.assertEqual(rework[0].epic, 10)

    def test_review_before_handoff_is_history(self):
        board = make_board(
            [make_issue(10, labels=["kind:epic", "needs-human"], title="[EPIC] map")],
            prs=[
                make_pr(
                    50,
                    head="epic/10-map",
                    base="main",
                    body="Closes #10",
                    comments=[
                        comment("переделай карту", at="2026-01-01T09:00:00Z"),
                        comment(
                            "human: 2026-01-01T10:00:00Z — посмотри",
                            at="2026-01-01T10:00:00Z",
                        ),
                    ],
                )
            ],
            branches=["epic/10-map"],
        )
        self.assertFalse(
            [a for a in conductor.plan_actions(board, config()) if a.kind == "rework"]
        )

    def test_rework_blocks_new_authors_until_plan(self):
        board = make_board(
            [
                make_issue(10, labels=["kind:epic"], title="[EPIC] map"),
                make_issue(12, labels=["state:ready"], parent=10),
            ],
            prs=[
                make_pr(
                    50,
                    head="epic/10-map",
                    base="main",
                    body="Closes #10",
                    comments=[
                        comment(
                            "human: 2026-01-01T10:00:00Z — посмотри",
                            at="2026-01-01T10:00:00Z",
                        ),
                        comment("переделай карту", at="2026-01-01T11:00:00Z"),
                    ],
                )
            ],
            branches=["epic/10-map"],
        )
        actions = conductor.plan_actions(board, config())
        self.assertTrue([a for a in actions if a.kind == "rework"])
        self.assertFalse(
            [a for a in actions if a.kind == "dispatch" and a.role == "author"]
        )

    def test_published_rework_is_not_dispatched_twice(self):
        board = make_board(
            [
                make_issue(
                    10,
                    labels=["kind:epic"],
                    title="[EPIC] map",
                    comments=[
                        comment(
                            "rework: 2026-01-01T11:10:00Z — план",
                            at="2026-01-01T11:10:00Z",
                        )
                    ],
                )
            ],
            prs=[
                make_pr(
                    50,
                    head="epic/10-map",
                    base="main",
                    body="Closes #10",
                    comments=[
                        comment(
                            "human: 2026-01-01T10:00:00Z — посмотри",
                            at="2026-01-01T10:00:00Z",
                        ),
                        comment(
                            "переделай карту", at="2026-01-01T11:00:00Z"
                        ),
                    ],
                )
            ],
            branches=["epic/10-map"],
        )
        self.assertFalse(
            [a for a in conductor.plan_actions(board, config()) if a.kind == "rework"]
        )

    def test_approved_review_is_not_rework(self):
        board = make_board(
            [make_issue(10, labels=["kind:epic"], title="[EPIC] map")],
            prs=[
                make_pr(
                    50,
                    head="epic/10-map",
                    base="main",
                    body="Closes #10",
                    comments=[
                        comment(
                            "human: 2026-01-01T10:00:00Z — посмотри",
                            at="2026-01-01T10:00:00Z",
                        )
                    ],
                    reviews=[
                        {
                            "body": "ок",
                            "state": "APPROVED",
                            "submittedAt": "2026-01-01T11:00:00Z",
                            "author": {"login": "owner"},
                        }
                    ],
                )
            ],
            branches=["epic/10-map"],
        )
        self.assertFalse(
            [a for a in conductor.plan_actions(board, config()) if a.kind == "rework"]
        )

    def test_closed_epic_is_not_handed_off(self):
        board = make_board(
            [
                make_issue(
                    10,
                    labels=["kind:epic"],
                    title="[EPIC] map",
                    state="CLOSED",
                ),
                make_issue(12, labels=["state:review"], parent=10, state="CLOSED"),
            ]
        )
        actions = conductor.plan_actions(board, config())
        self.assertFalse([a for a in actions if a.kind == "human"])
        self.assertFalse([a for a in actions if a.kind == "epic_pr"])


class WatchdogTests(unittest.TestCase):
    def test_dry_launch_mode_disables_writes(self):
        args = conductor.build_parser().parse_args(["--launch-mode", "dry"])
        self.assertTrue(conductor.config_from_args(args).dry_run)

    def test_reviewer_verdict_releases_claim(self):
        board = make_board(
            [make_issue(12, labels=["state:review", "claim:reviewer"])],
            prs=[
                make_pr(
                    34,
                    head="12/task",
                    comments=[comment("review: approve")],
                )
            ],
        )
        actions = conductor.plan_actions(board, config())
        self.assertEqual(kinds(actions), ["release"])

    def test_stale_claim_is_released(self):
        board = make_board(
            [
                make_issue(
                    12,
                    labels=["state:ready", "claim:author"],
                    updated="2026-01-01T00:00:00Z",
                )
            ],
            now="2026-01-02T00:00:00Z",
        )
        actions = conductor.plan_actions(board, config())
        self.assertEqual(kinds(actions), ["release"])

    def test_epic_branch_name(self):
        epic = {"number": 10, "title": "[EPIC] viewer: tiles"}
        self.assertEqual(conductor.epic_branch_name(epic), "epic/10-viewer-tiles")

    def test_unknown_visual_proof_is_treated_as_visual(self):
        self.assertEqual(conductor.visual_mode({"visual_proof": ""}), "visual")
        self.assertEqual(
            conductor.visual_mode({"visual_proof": "none — docs"}), "none"
        )
        self.assertEqual(
            conductor.visual_mode({"visual_proof": "covered by epic #10"}),
            "covered",
        )


if __name__ == "__main__":
    unittest.main()
