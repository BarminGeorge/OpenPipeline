#!/usr/bin/env python3
"""Deterministic conductor for the OpenPipeline pull pipeline.

The conductor is the only component that moves work between roles. It is not
an LLM session: it reads GitHub state, decides the next transitions, claims the
issue, starts a harness worker and records the result. Roles are stateless
workers; labels, claims and PR verdicts are the state.

Run one tick:

    python agents/conductor.py --once --dry-run

Run as a service (Task Scheduler / NSSM):

    python agents/conductor.py --interval 60

The harness launcher is pluggable: ``PIPELINE_LAUNCH_MODE`` is ``dry`` (plan
only, no GitHub writes), ``command`` (run ``PIPELINE_LAUNCH_COMMAND``) or
``webhook`` (POST to ``PIPELINE_LAUNCH_WEBHOOK``). ``dry`` is the safe default:
it never claims work and then fails to start a worker. The job file is always
written before waking a worker, so the harness can read it even when the
wake-up payload is small.
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import io
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

try:
    import task as task_cli
    from common import CLAIM_TTL_HOURS, paths_overlap
except ImportError:  # pragma: no cover - module style invocation
    from agents import task as task_cli
    from agents.common import CLAIM_TTL_HOURS, paths_overlap

try:
    from config import HUMAN
except ImportError:  # pragma: no cover - module style invocation
    from agents.config import HUMAN


AGENT_DIR = Path(__file__).resolve().parent
REPO_ROOT = AGENT_DIR.parent
DEFAULT_STATE = AGENT_DIR / ".conductor" / "state.sqlite"
DEFAULT_JOBS = AGENT_DIR / ".conductor" / "jobs"

SERVICE_PREFIXES = (
    "dispatch:",
    "rework:",
    "merge:",
    "release:",
    "human:",
    "conductor:",
)
FAILED_CHECK_STATES = {
    "FAILURE",
    "CANCELLED",
    "TIMED_OUT",
    "ACTION_REQUIRED",
    "ERROR",
    "STARTUP_FAILURE",
}
PENDING_CHECK_STATES = {
    "PENDING",
    "IN_PROGRESS",
    "QUEUED",
    "EXPECTED",
    "WAITING",
    "REQUESTED",
}


class ConductorError(RuntimeError):
    pass


def log(message: str) -> None:
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    print(f"{stamp} {message}", file=sys.stderr, flush=True)


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass(frozen=True)
class Config:
    repo: str | None = None
    human: str = "BarminGeorge"
    interval: int = 60
    max_epics: int = 2
    max_writers: int = 2
    max_reviewers: int = 1
    max_rounds: int = 3
    dry_run: bool = False
    state_path: Path = DEFAULT_STATE
    jobs_dir: Path = DEFAULT_JOBS
    launch_mode: str = "dry"
    launch_command: str = ""
    launch_webhook: str = ""
    launch_token: str = ""
    notifier_token: str = ""


@dataclass
class PRView:
    number: int
    body: str = ""
    head: str = ""
    base: str = ""
    mergeable: str = "UNKNOWN"
    checks: list[dict] = field(default_factory=list)
    labels: list[str] = field(default_factory=list)
    comments: list[dict] = field(default_factory=list)
    reviews: list[dict] = field(default_factory=list)
    is_draft: bool = False
    url: str = ""
    updated_at: str = ""

    @property
    def verdict(self) -> dict:
        return task_cli.verdict_state([*self.comments, *self.reviews])

    def has_label(self, name: str) -> bool:
        return name in self.labels


@dataclass
class Board:
    tasks: list[dict] = field(default_factory=list)
    prs: list[PRView] = field(default_factory=list)
    branches: set[str] = field(default_factory=set)
    now: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    @property
    def open_tasks(self) -> list[dict]:
        return [t for t in self.tasks if t.get("state_value") != "CLOSED"]

    @property
    def epics(self) -> list[dict]:
        return [t for t in self.tasks if t.get("is_epic")]

    @property
    def by_number(self) -> dict[int, dict]:
        return {t["number"]: t for t in self.tasks}

    @property
    def prs_by_number(self) -> dict[int, PRView]:
        return {pr.number: pr for pr in self.prs}

    def children(self, epic: int) -> list[dict]:
        return [t for t in self.tasks if t.get("epic") == epic]

    def pr_for(self, issue: int) -> PRView | None:
        for pr in self.prs:
            if task_cli.pr_refs_issue(
                {"body": pr.body, "headRefName": pr.head}, issue
            ):
                return pr
        return None

    def final_pr(self, epic: int) -> PRView | None:
        pattern = re.compile(rf"Closes\s+#{epic}\b", re.I)
        for pr in self.prs:
            if (
                pr.head == f"epic/{epic}"
                or pr.head.startswith(f"epic/{epic}-")
                or pattern.search(pr.body or "")
            ):
                return pr
        return None

    def branch_for_epic(self, epic: int) -> str | None:
        exact = f"epic/{epic}"
        prefix = f"{exact}-"
        for branch in sorted(self.branches):
            if branch == exact or branch.startswith(prefix):
                return branch
        return None


@dataclass
class Action:
    kind: str
    issue: int | None = None
    pr: int | None = None
    epic: int | None = None
    role: str | None = None
    base: str | None = None
    note: str = ""
    reason: str = ""

    def __str__(self) -> str:
        parts = [self.kind]
        if self.role:
            parts.append(self.role)
        if self.issue:
            parts.append(f"#{self.issue}")
        if self.pr:
            parts.append(f"pr #{self.pr}")
        if self.epic:
            parts.append(f"epic #{self.epic}")
        if self.base:
            parts.append(f"base {self.base}")
        if self.reason:
            parts.append(self.reason)
        return " ".join(parts)


def visual_mode(task: dict) -> str:
    raw = (task.get("visual_proof") or "").strip()
    first = raw.splitlines()[0].strip().lower() if raw else ""
    if first.startswith("visual"):
        return "visual"
    if first.startswith("none"):
        return "none"
    if first.startswith("covered by epic"):
        return "covered"
    # Unknown proof is treated as visual: a human accepts it rather than the
    # conductor merging something nobody can see.
    return "visual"


def task_sort_key(task: dict) -> tuple:
    return (
        task_cli.PRIORITY_ORDER.get(task.get("priority"), 9),
        task_cli.SIZE_ORDER.get(task.get("size"), 9),
        task["number"],
    )


def entry_time(entry: dict) -> datetime | None:
    return task_cli.parse_dt(
        entry.get("createdAt") or entry.get("submittedAt") or ""
    )


def is_stale(task: dict, board: Board) -> bool:
    role = task.get("claim")
    if not role:
        return False
    ttl = CLAIM_TTL_HOURS.get(f"claim:{role}", 12)
    stamp = task_cli.parse_dt(task.get("updated_at") or "")
    pr = board.pr_for(task["number"])
    if pr:
        at_pr = task_cli.parse_dt(pr.updated_at or "")
        if at_pr and (stamp is None or at_pr > stamp):
            stamp = at_pr
    if not stamp:
        return False
    return (board.now - stamp).total_seconds() > ttl * 3600


def checks_state(pr: PRView) -> str:
    states = [
        str(
            check.get("conclusion")
            or check.get("status")
            or check.get("state")
            or ""
        ).upper()
        for check in pr.checks
    ]
    if any(state in FAILED_CHECK_STATES for state in states):
        return "failed"
    if any(state in PENDING_CHECK_STATES for state in states):
        return "pending"
    return "ok"


def merge_readiness(pr: PRView) -> tuple[str, str]:
    if pr.is_draft:
        return "human", "PR ещё draft"
    if pr.has_label("needs-human"):
        return "human", "PR помечен needs-human"
    if pr.mergeable == "CONFLICTING":
        return "human", "конфликт с базой"
    if pr.mergeable != "MERGEABLE":
        return "wait", ""
    state = checks_state(pr)
    if state == "failed":
        return "human", "проверки красные"
    if state == "pending":
        return "wait", ""
    return "ready", ""


def overlaps_any(task: dict, others: list[dict]) -> bool:
    scope = task.get("scope_paths") or []
    if not scope:
        return False
    return any(
        paths_overlap(scope, other.get("scope_paths") or []) for other in others
    )


def human_reviews(pr: PRView, human: str) -> list[dict]:
    entries = [*pr.comments, *pr.reviews]
    last_handoff: datetime | None = None
    for entry in entries:
        if (entry.get("body") or "").strip().lower().startswith("human:"):
            at = entry_time(entry)
            if at and (last_handoff is None or at > last_handoff):
                last_handoff = at

    found: list[dict] = []
    for entry in entries:
        login = (entry.get("author") or {}).get("login")
        if login != human:
            continue
        body = (entry.get("body") or "").strip()
        state = (entry.get("state") or "").upper()
        if state == "APPROVED":
            continue
        if not body and state != "CHANGES_REQUESTED":
            continue
        lowered = body.lower()
        if lowered.startswith("review: approve"):
            continue
        if any(lowered.startswith(prefix) for prefix in SERVICE_PREFIXES):
            continue
        at = entry_time(entry)
        if last_handoff and at and at <= last_handoff:
            continue
        found.append(entry)
    return found


def rework_published(epic: dict, after: datetime | None) -> bool:
    """True when a rework plan was already published after the last review."""
    for entry in epic.get("comments") or []:
        body = (entry.get("body") or "").strip().lower()
        if not (
            body.startswith("rework:")
            or ("rework:" in body and "true" in body)
            or body.startswith("dispatch:claim:")
        ):
            continue
        at = entry_time(entry)
        if at and (after is None or at > after):
            return True
    return False


def review_excerpt(entries: list[dict], limit: int = 4000) -> str:
    chunks = [
        (entry.get("body") or "").strip()
        for entry in entries
        if (entry.get("body") or "").strip()
    ]
    return "\n\n".join(chunks)[:limit]


def epic_branch_name(epic: dict) -> str:
    title = re.sub(r"^\s*\[EPIC\]\s*", "", epic["title"], flags=re.I)
    suggested = task_cli.suggest_branch(
        {"number": epic["number"], "title": title}
    )
    slug = suggested.split("/", 1)[1] if "/" in suggested else ""
    return f"epic/{epic['number']}-{slug}" if slug else f"epic/{epic['number']}"


def _dedupe(actions: list[Action]) -> list[Action]:
    seen: set[tuple] = set()
    result: list[Action] = []
    for action in actions:
        key = (action.kind, action.issue, action.pr, action.epic, action.role)
        if key in seen:
            continue
        seen.add(key)
        result.append(action)
    return result


def plan_actions(board: Board, cfg: Config) -> list[Action]:
    """Decide the next transitions from a read-only board snapshot.

    The function is pure: it never calls GitHub or a harness. Tests build a
    :class:`Board` by hand and assert the plan.
    """
    actions: list[Action] = []
    open_tasks = board.open_tasks
    epics = board.epics

    # Stale claims are released before anything can be re-dispatched.
    for task in board.tasks:
        if task.get("claim") and is_stale(task, board):
            actions.append(
                Action(
                    "release",
                    issue=task["number"],
                    reason=f"claim:{task['claim']} старше TTL",
                )
            )

    # A reviewer can finish without releasing the claim; the verdict is the
    # signal. Releasing here lets the next tick start the fixer or the merge.
    for task in open_tasks:
        if task.get("claim") != "reviewer":
            continue
        pr = board.pr_for(task["number"])
        if pr and pr.verdict["review"] in ("approve", "changes"):
            actions.append(
                Action(
                    "release",
                    issue=task["number"],
                    reason="reviewer вернул вердикт",
                )
            )

    # A human review on the final epic PR wakes the planner (rework).
    rework_epics: set[int] = set()
    for epic in epics:
        pr = board.final_pr(epic["number"])
        if not pr:
            continue
        reviews = human_reviews(pr, cfg.human)
        if not reviews:
            continue
        last_review = max(
            (entry_time(entry) for entry in reviews if entry_time(entry)),
            default=None,
        )
        if rework_published(epic, last_review):
            continue
        rework_epics.add(epic["number"])
        actions.append(
            Action(
                "rework",
                epic=epic["number"],
                pr=pr.number,
                note=review_excerpt(reviews),
            )
        )

    ordering = sorted(epics, key=task_sort_key)
    active = [
        epic
        for epic in ordering
        if any(
            child.get("state_value") != "CLOSED"
            and not child.get("needs_human")
            and not child.get("blocked_by")
            for child in board.children(epic["number"])
        )
    ]
    allowed = {epic["number"] for epic in active[: cfg.max_epics]}

    # The epic branch must exist before an author branches from it.
    for epic in active[: cfg.max_epics]:
        if board.branch_for_epic(epic["number"]):
            continue
        ready = [
            child
            for child in board.children(epic["number"])
            if child.get("state_value") != "CLOSED"
            and child.get("state") == "state:ready"
            and not child.get("claim")
            and not child.get("needs_human")
            and not child.get("blocked_by")
        ]
        if ready:
            actions.append(
                Action(
                    "start_epic",
                    epic=epic["number"],
                    base=epic_branch_name(epic),
                )
            )

    writers = sum(
        1 for task in open_tasks if task.get("claim") in ("author", "fixer")
    )
    reviewers = sum(
        1 for task in open_tasks if task.get("claim") == "reviewer"
    )
    busy = [
        task
        for task in open_tasks
        if task.get("claim") in ("author", "fixer")
        or (
            task.get("state") == "state:review"
            and board.pr_for(task["number"]) is not None
        )
    ]

    for task in open_tasks:
        if task.get("is_epic") or task.get("claim"):
            continue
        if task.get("needs_human") or task.get("blocked_by"):
            continue
        if task.get("state") != "state:review":
            continue
        pr = board.pr_for(task["number"])
        if pr is None:
            actions.append(
                Action(
                    "human",
                    issue=task["number"],
                    note="state:review, но открытого PR нет",
                )
            )
            continue
        if pr.has_label("needs-human"):
            continue

        verdict = pr.verdict
        if verdict["review"] == "approve":
            readiness, why = merge_readiness(pr)
            if task.get("epic"):
                expected = board.branch_for_epic(task["epic"])
                if expected and pr.base != expected:
                    actions.append(
                        Action(
                            "human",
                            issue=task["number"],
                            pr=pr.number,
                            note=f"PR идёт в {pr.base}, а должен в {expected}",
                        )
                    )
                elif readiness == "ready":
                    actions.append(
                        Action(
                            "merge",
                            issue=task["number"],
                            pr=pr.number,
                            reason="подзадача одобрена",
                        )
                    )
                elif readiness == "human":
                    actions.append(
                        Action("human", issue=task["number"], pr=pr.number, note=why)
                    )
            elif visual_mode(task) == "none":
                if readiness == "ready":
                    actions.append(
                        Action(
                            "merge",
                            issue=task["number"],
                            pr=pr.number,
                            reason="прямая none одобрена",
                        )
                    )
                elif readiness == "human":
                    actions.append(
                        Action("human", issue=task["number"], pr=pr.number, note=why)
                    )
            else:
                actions.append(
                    Action(
                        "human",
                        issue=task["number"],
                        pr=pr.number,
                        note="нужна визуальная приёмка",
                    )
                )
        elif verdict["review"] == "changes":
            if verdict["rounds"] >= cfg.max_rounds:
                actions.append(
                    Action(
                        "human",
                        issue=task["number"],
                        pr=pr.number,
                        note=f"{verdict['rounds']} раундов review: changes",
                    )
                )
            elif writers < cfg.max_writers:
                actions.append(
                    Action(
                        "dispatch",
                        role="fixer",
                        issue=task["number"],
                        pr=pr.number,
                        base=pr.base,
                    )
                )
                writers += 1
        elif reviewers < cfg.max_reviewers:
            actions.append(
                Action(
                    "dispatch",
                    role="reviewer",
                    issue=task["number"],
                    pr=pr.number,
                )
            )
            reviewers += 1

    for task in sorted(
        [task for task in open_tasks if task.get("state") == "state:ready"],
        key=task_sort_key,
    ):
        if writers >= cfg.max_writers:
            break
        if (
            task.get("claim")
            or task.get("needs_human")
            or task.get("blocked_by")
            or task.get("is_epic")
        ):
            continue
        if task.get("epic") and task["epic"] not in allowed:
            continue
        if task.get("epic") in rework_epics:
            continue
        if overlaps_any(task, busy):
            continue
        base = "main"
        if task.get("epic"):
            branch = board.branch_for_epic(task["epic"])
            if branch is None:
                continue
            base = branch
        actions.append(
            Action(
                "dispatch",
                role="author",
                issue=task["number"],
                base=base,
            )
        )
        writers += 1
        busy.append(task)

    for epic in epics:
        if epic.get("state_value") == "CLOSED":
            continue
        children = board.children(epic["number"])
        if not children or any(
            child.get("state_value") != "CLOSED" for child in children
        ):
            continue
        if board.final_pr(epic["number"]):
            continue
        branch = board.branch_for_epic(epic["number"])
        if branch is None:
            actions.append(
                Action(
                    "human",
                    issue=epic["number"],
                    note="все дети закрыты, но ветка эпика не найдена",
                )
            )
        else:
            actions.append(
                Action("epic_pr", epic=epic["number"], base=branch)
            )

    return _dedupe(actions)


class Ledger:
    """Small SQLite ledger: notification marks and dispatch failure counts."""

    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(path), timeout=30)
        self.conn.execute(
            "CREATE TABLE IF NOT EXISTS marks (key TEXT PRIMARY KEY, at TEXT NOT NULL)"
        )
        self.conn.execute(
            "CREATE TABLE IF NOT EXISTS failures (issue INTEGER PRIMARY KEY, count INTEGER NOT NULL, at TEXT NOT NULL)"
        )
        self.conn.commit()

    def seen(self, key: str) -> bool:
        row = self.conn.execute(
            "SELECT 1 FROM marks WHERE key = ?", (key,)
        ).fetchone()
        return row is not None

    def mark_once(self, key: str) -> bool:
        with self.conn:
            cursor = self.conn.execute(
                "INSERT OR IGNORE INTO marks(key, at) VALUES (?, ?)",
                (key, now_iso()),
            )
            return cursor.rowcount == 1

    def fail(self, issue: int) -> int:
        with self.conn:
            self.conn.execute(
                "INSERT INTO failures(issue, count, at) VALUES (?, 1, ?) "
                "ON CONFLICT(issue) DO UPDATE SET count = count + 1, at = excluded.at",
                (issue, now_iso()),
            )
            row = self.conn.execute(
                "SELECT count FROM failures WHERE issue = ?", (issue,)
            ).fetchone()
        return int(row[0]) if row else 1

    def clear_fail(self, issue: int) -> None:
        with self.conn:
            self.conn.execute("DELETE FROM failures WHERE issue = ?", (issue,))


class GitHub:
    """Thin read/write adapter over ``gh``. All writes go through task.py."""

    def __init__(self, cfg: Config):
        self.cfg = cfg

    def repo_args(self) -> list[str]:
        return ["--repo", self.cfg.repo] if self.cfg.repo else []

    def repo_slug(self) -> str:
        if self.cfg.repo:
            return self.cfg.repo
        data = task_cli.gh_json(["repo", "view", "--json", "nameWithOwner"]) or {}
        slug = data.get("nameWithOwner")
        if not slug:
            raise ConductorError("не удалось определить OWNER/REPO")
        return slug

    def list_issues(self, state: str) -> list[dict]:
        fields = (
            "number,title,body,labels,assignees,url,state,updatedAt,"
            "blockedBy,parent"
        )
        return (
            task_cli.gh_json(
                [
                    "issue",
                    "list",
                    "--state",
                    state,
                    "--limit",
                    "200",
                    "--json",
                    fields,
                    *self.repo_args(),
                ]
            )
            or []
        )

    def list_prs(self) -> list[dict]:
        fields = (
            "number,body,headRefName,baseRefName,mergeable,"
            "statusCheckRollup,updatedAt,labels,isDraft,url"
        )
        return (
            task_cli.gh_json(
                [
                    "pr",
                    "list",
                    "--state",
                    "open",
                    "--limit",
                    "200",
                    "--json",
                    fields,
                    *self.repo_args(),
                ]
            )
            or []
        )

    def list_epic_branches(self) -> set[str]:
        slug = self.repo_slug()
        refs = (
            task_cli.gh_json(
                ["api", f"repos/{slug}/git/matching-refs/heads/epic/"]
            )
            or []
        )
        return {
            str(ref["ref"]).removeprefix("refs/heads/")
            for ref in refs
            if ref.get("ref")
        }

    def issue_comments(self, number: int) -> list[dict]:
        data = (
            task_cli.gh_json(
                [
                    "issue",
                    "view",
                    str(number),
                    "--json",
                    "comments",
                    *self.repo_args(),
                ]
            )
            or {}
        )
        return list(data.get("comments") or [])

    def pr_comments(self, number: int) -> tuple[list[dict], list[dict]]:
        data = (
            task_cli.gh_json(
                [
                    "pr",
                    "view",
                    str(number),
                    "--json",
                    "comments,reviews",
                    *self.repo_args(),
                ]
            )
            or {}
        )
        comments = list(data.get("comments") or [])
        reviews = list(data.get("reviews") or [])
        try:
            slug = self.repo_slug()
            inline = (
                task_cli.gh_json(
                    ["api", f"repos/{slug}/pulls/{number}/comments?per_page=100"]
                )
                or []
            )
        except task_cli.CliError:
            inline = []
        for item in inline:
            comments.append(
                {
                    "body": item.get("body") or "",
                    "createdAt": item.get("created_at") or "",
                    "author": {"login": (item.get("user") or {}).get("login") or ""},
                }
            )
        return comments, reviews

    def board(self) -> Board:
        issues = self.list_issues("open") + self.list_issues("closed")
        tasks: list[dict] = []
        for issue in issues:
            task = task_cli.task_from_issue(issue)
            task["updated_at"] = issue.get("updatedAt")
            tasks.append(task)

        # Rework idempotency needs the epic's own comments (`rework:` plan).
        for task in tasks:
            if task.get("is_epic") and task.get("state_value") != "CLOSED":
                task["comments"] = self.issue_comments(task["number"])

        needed: set[int] = set()
        for task in tasks:
            if (
                task.get("state") == "state:review"
                and task.get("state_value") != "CLOSED"
            ):
                needed.add(task["number"])
        for task in tasks:
            if task.get("is_epic"):
                needed.add(task["number"])

        prs: list[PRView] = []
        for raw in self.list_prs():
            labels = [label["name"] for label in raw.get("labels", [])]
            pr = PRView(
                number=int(raw["number"]),
                body=raw.get("body") or "",
                head=raw.get("headRefName") or "",
                base=raw.get("baseRefName") or "",
                mergeable=raw.get("mergeable") or "UNKNOWN",
                checks=list(raw.get("statusCheckRollup") or []),
                labels=labels,
                is_draft=bool(raw.get("isDraft")),
                url=raw.get("url") or "",
                updated_at=raw.get("updatedAt") or "",
            )
            relevant = any(
                task_cli.pr_refs_issue(
                    {"body": pr.body, "headRefName": pr.head}, number
                )
                for number in needed
            ) or any(
                pr.head == f"epic/{task['number']}"
                or pr.head.startswith(f"epic/{task['number']}-")
                for task in tasks
                if task.get("is_epic")
            )
            if relevant:
                pr.comments, pr.reviews = self.pr_comments(pr.number)
            prs.append(pr)

        return Board(
            tasks=tasks,
            prs=prs,
            branches=self.list_epic_branches(),
        )

    def ensure_branch(self, name: str) -> bool:
        slug = self.repo_slug()
        existing = (
            task_cli.gh_json(
                ["api", f"repos/{slug}/git/matching-refs/heads/{name}"]
            )
            or []
        )
        if existing:
            return False
        sha = task_cli.gh(
            ["api", f"repos/{slug}/git/ref/heads/main", "--jq", ".object.sha"]
        )
        task_cli.gh(
            [
                "api",
                "-X",
                "POST",
                f"repos/{slug}/git/refs",
                "-f",
                f"ref=refs/heads/{name}",
                "-f",
                f"sha={sha}",
            ]
        )
        return True

    def merge_pr(self, pr: int, issue: int, base: str) -> None:
        task_cli.gh(
            [
                "pr",
                "merge",
                str(pr),
                "--squash",
                "--delete-branch",
                *self.repo_args(),
            ]
        )
        if base != "main":
            task_cli.gh(["issue", "close", str(issue), *self.repo_args()])
        task_cli.gh(
            [
                "issue",
                "comment",
                str(issue),
                "--body",
                f"merge: conductor at {now_iso()}; pr: #{pr}",
                *self.repo_args(),
            ]
        )

    def comment(self, number: int, body: str, pr: bool = False) -> None:
        task_cli.gh(
            [
                "pr" if pr else "issue",
                "comment",
                str(number),
                "--body",
                body,
                *self.repo_args(),
            ]
        )


class Launcher:
    """Write a job packet and wake a harness worker."""

    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.jobs_dir = cfg.jobs_dir

    def dispatch(self, job: dict) -> Path:
        self.jobs_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        name = (
            f"{job['role']}-{job.get('issue') or 0}-"
            f"{job.get('pr') or 0}-{stamp}.json"
        )
        path = self.jobs_dir / name
        payload = {**job, "job_path": str(path)}
        prompt = payload.get("prompt") or ""
        payload["prompt"] = prompt.replace("{job}", str(path))
        path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )

        if self.cfg.dry_run or self.cfg.launch_mode == "dry":
            return path
        if self.cfg.launch_mode == "command":
            if not self.cfg.launch_command:
                raise ConductorError("PIPELINE_LAUNCH_COMMAND пуст")
            command = self.cfg.launch_command.format(
                job=str(path),
                role=payload["role"],
                issue=payload.get("issue") or "",
                pr=payload.get("pr") or "",
                base=payload.get("base") or "",
                repo=payload.get("repo") or "",
            )
            process = subprocess.run(
                command,
                shell=True,
                text=True,
                capture_output=True,
            )
            if process.returncode != 0:
                detail = (process.stderr or process.stdout or "").strip()
                raise ConductorError(f"launch command failed: {detail}")
            return path
        if self.cfg.launch_mode == "webhook":
            if not self.cfg.launch_webhook:
                raise ConductorError("PIPELINE_LAUNCH_WEBHOOK пуст")
            data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            headers = {"Content-Type": "application/json"}
            if self.cfg.launch_token:
                headers["Authorization"] = f"Bearer {self.cfg.launch_token}"
            request = urllib.request.Request(
                self.cfg.launch_webhook,
                data=data,
                headers=headers,
                method="POST",
            )
            try:
                with urllib.request.urlopen(request, timeout=15) as response:
                    response.read()
            except (urllib.error.URLError, OSError) as exc:
                raise ConductorError(f"launch webhook: {exc}") from exc
            return path
        raise ConductorError(f"неизвестный PIPELINE_LAUNCH_MODE: {self.cfg.launch_mode}")


class Notifier:
    """Comment as a second actor so GitHub actually notifies the human.

    Harness workers and ``gh`` run as the owner, so a self-mention is silent. When a
    machine-user/App token is configured, the conductor posts the mention as
    that actor; otherwise ``notify-human.yml`` remains the fallback.
    """

    def __init__(self, cfg: Config, ledger: Ledger):
        self.cfg = cfg
        self.ledger = ledger

    def post(self, number: int, note: str, pr: bool) -> None:
        if not self.cfg.notifier_token:
            return
        key = f"notify:{'pr' if pr else 'issue'}:{number}:{note}"
        if not self.ledger.mark_once(key):
            return
        env = os.environ.copy()
        env["GH_TOKEN"] = self.cfg.notifier_token
        command = [
            "gh",
            "pr" if pr else "issue",
            "comment",
            str(number),
            "--body",
            f"@{self.cfg.human}, {note}",
        ]
        command += ["--repo", self.cfg.repo] if self.cfg.repo else []
        process = subprocess.run(
            command, text=True, capture_output=True, env=env
        )
        if process.returncode != 0:
            log(f"notifier: {(process.stderr or process.stdout).strip()}")


class Conductor:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.ledger = Ledger(cfg.state_path)
        self.github = GitHub(cfg)
        self.launcher = Launcher(cfg)
        self.notifier = Notifier(cfg, self.ledger)

    def tick(self) -> list[Action]:
        board = self.github.board()
        actions = plan_actions(board, self.cfg)
        if not actions:
            log("tick: no actions")
            return []
        for action in actions:
            if self.cfg.dry_run:
                log(f"dry-run: {action}")
                continue
            try:
                self.apply(action, board)
            except Exception as exc:  # keep the service alive
                log(f"error: {action}: {exc}")
        return actions

    def apply(self, action: Action, board: Board) -> None:
        if action.kind == "release":
            self.release(action)
        elif action.kind == "start_epic":
            created = self.github.ensure_branch(action.base or "")
            log(f"start_epic: {action.base} created={created}")
        elif action.kind == "dispatch":
            self.dispatch(action, board)
        elif action.kind == "merge":
            self.merge(action, board)
        elif action.kind == "human":
            self.handoff(action)
        elif action.kind == "epic_pr":
            self.open_epic_pr(action, board)
        elif action.kind == "rework":
            self.rework(action, board)
        else:
            raise ConductorError(f"unknown action: {action.kind}")

    def release(self, action: Action) -> None:
        namespace = argparse.Namespace(
            number=action.issue, note=action.reason, repo=self.cfg.repo
        )
        with contextlib.redirect_stdout(io.StringIO()):
            task_cli.cmd_release(namespace)
        self.github.comment(
            action.issue,
            f"release: {now_iso()} — {action.reason}",
        )
        log(f"released #{action.issue}: {action.reason}")

    def dispatch(self, action: Action, board: Board) -> None:
        task = board.by_number.get(action.issue or 0)
        if task is None:
            raise ConductorError(f"issue #{action.issue} не найден в board")
        pr = board.prs_by_number.get(action.pr or 0)

        branch = None
        if action.role == "author":
            branch = task_cli.suggest_branch(
                {"number": task["number"], "title": task["title"]}
            )
        elif action.role == "fixer" and pr:
            branch = pr.head

        namespace = argparse.Namespace(
            number=task["number"],
            role=action.role,
            agent="conductor",
            branch=branch,
            force=False,
            json=True,
            repo=self.cfg.repo,
        )
        with contextlib.redirect_stdout(io.StringIO()):
            task_cli.cmd_claim(namespace)

        job = {
            "role": action.role,
            "issue": task["number"],
            "pr": action.pr,
            "base": action.base or "main",
            "branch": branch,
            "repo": self.github.repo_slug(),
            "mode": "work",
            "note": action.reason,
            "prompt": self.prompt(
                action.role,
                task["number"],
                action.pr,
                action.base or "main",
                action.reason,
            ),
        }
        try:
            path = self.launcher.dispatch(job)
            self.ledger.clear_fail(task["number"])
            log(f"dispatch {action.role} #{task['number']}: {path}")
        except Exception:
            attempts = self.ledger.fail(task["number"])
            with contextlib.redirect_stdout(io.StringIO()):
                task_cli.cmd_release(
                    argparse.Namespace(
                        number=task["number"],
                        note="launch failed",
                        repo=self.cfg.repo,
                    )
                )
            if attempts >= 3:
                self.handoff(
                    Action(
                        "human",
                        issue=task["number"],
                        pr=action.pr,
                        note="Harness не запускает воркера: 3 неудачных попытки",
                    )
                )
            raise

    def merge(self, action: Action, board: Board) -> None:
        pr = board.prs_by_number.get(action.pr or 0)
        if pr is None:
            raise ConductorError(f"PR #{action.pr} не найден в board")
        self.github.merge_pr(pr.number, action.issue, pr.base)
        with contextlib.redirect_stdout(io.StringIO()):
            task_cli.cmd_done(
                argparse.Namespace(number=action.issue, repo=self.cfg.repo)
            )
        log(f"merged #{action.issue} via pr #{pr.number}")

    def handoff(self, action: Action) -> None:
        note = action.note or "нужно решение человека"
        if action.pr:
            with contextlib.redirect_stdout(io.StringIO()):
                task_cli.cmd_pr_human(
                    argparse.Namespace(
                        number=action.pr, note=note, repo=self.cfg.repo
                    )
                )
            self.notifier.post(action.pr, note, pr=True)
            log(f"human: pr #{action.pr} — {note}")
            return
        if action.issue:
            with contextlib.redirect_stdout(io.StringIO()):
                task_cli.cmd_human(
                    argparse.Namespace(
                        number=action.issue, note=note, repo=self.cfg.repo
                    )
                )
            self.notifier.post(action.issue, note, pr=False)
            log(f"human: #{action.issue} — {note}")

    def open_epic_pr(self, action: Action, board: Board) -> None:
        epic = board.by_number.get(action.epic or 0)
        if epic is None:
            raise ConductorError(f"эпик #{action.epic} не найден в board")
        if board.final_pr(epic["number"]):
            return
        body = self.build_epic_body(epic, action.base or "")
        handle = tempfile.NamedTemporaryFile(
            "w", encoding="utf-8", suffix=".md", delete=False
        )
        try:
            handle.write(body)
            handle.close()
            url = task_cli.gh(
                [
                    "pr",
                    "create",
                    "--base",
                    "main",
                    "--head",
                    action.base or "",
                    "--title",
                    epic["title"],
                    "--body-file",
                    handle.name,
                    *self.github.repo_args(),
                ]
            )
            data = task_cli.gh_json(
                [
                    "pr",
                    "view",
                    url,
                    "--json",
                    "number",
                    *self.github.repo_args(),
                ]
            ) or {}
        finally:
            Path(handle.name).unlink(missing_ok=True)
        number = data.get("number")
        if not number:
            raise ConductorError(f"не удалось определить номер PR: {url}")
        self.handoff(
            Action(
                "human",
                pr=int(number),
                note="дети обработаны, нужна визуальная приёмка эпика",
            )
        )
        log(f"epic PR #{number} for #{epic['number']}")

    def build_epic_body(self, epic: dict, branch: str) -> str:
        if not branch:
            raise ConductorError("пустая ветка эпика")
        self.git(["fetch", "origin"], REPO_ROOT)
        count = self.git(
            ["rev-list", "--count", f"origin/main..origin/{branch}"], REPO_ROOT
        ).strip()
        if count == "0":
            raise ConductorError("ветка эпика не отличается от main")

        worktree = Path(tempfile.mkdtemp(prefix="civ-conductor-"))
        try:
            self.git(
                ["worktree", "add", "--detach", str(worktree), f"origin/{branch}"],
                REPO_ROOT,
            )
            proof = worktree / "proof.md"
            process = subprocess.run(
                [
                    sys.executable,
                    str(REPO_ROOT / "tools" / "proof.py"),
                    "--issue",
                    str(epic["number"]),
                    "--base",
                    "origin/main",
                    "--repo",
                    str(worktree),
                    "--out",
                    str(proof),
                ],
                text=True,
                capture_output=True,
            )
            if process.returncode != 0:
                detail = (process.stderr or process.stdout or "").strip()
                raise ConductorError(f"proof.py: {detail}")
            rendered = proof.read_text(encoding="utf-8")
        finally:
            self.git(
                ["worktree", "remove", "--force", str(worktree)],
                REPO_ROOT,
                check=False,
            )
            shutil.rmtree(worktree, ignore_errors=True)
        return f"Closes #{epic['number']}\n\n{rendered}"

    def rework(self, action: Action, board: Board) -> None:
        digest = hashlib.sha1(action.note.encode("utf-8")).hexdigest()
        key = f"rework:{action.epic}:{action.pr}:{digest}"
        if self.ledger.seen(key):
            return
        job = {
            "role": "planner",
            "issue": action.epic,
            "pr": action.pr,
            "base": "main",
            "repo": self.github.repo_slug(),
            "mode": "rework",
            "note": action.note,
            "prompt": self.prompt(
                "planner",
                action.epic,
                action.pr,
                "main",
                action.note,
                mode="rework",
            ),
        }
        self.launcher.dispatch(job)
        self.ledger.mark_once(key)
        log(f"rework planner for epic #{action.epic}")

    def prompt(
        self,
        role: str,
        issue: int | None,
        pr: int | None,
        base: str,
        note: str,
        mode: str = "work",
    ) -> str:
        lines = [
            f"Ты {role} в OpenPipeline. Один job — один переход.",
            f"mode: {mode}",
            f"issue: #{issue}",
        ]
        if pr:
            lines.append(f"pr: #{pr}")
        lines.append(f"base: {base}")
        if note:
            lines.append(f"note: {note}")
        lines += [
            f"Прочитай job-файл ({{job}}), agents/{role}/role.md и agents/rules/agent-pipeline.md.",
            f"Скиллы роли: agents/{role}/skills/ и agents/shared/skills/.",
            "Сделай работу и заверши сессию. Не запускай другие роли: переходы делает кондуктор.",
        ]
        return "\n".join(lines)

    @staticmethod
    def git(
        args: list[str], cwd: Path, check: bool = True
    ) -> str:
        process = subprocess.run(
            ["git", *args],
            cwd=str(cwd),
            text=True,
            capture_output=True,
        )
        if check and process.returncode != 0:
            detail = (process.stderr or process.stdout or "").strip()
            raise ConductorError(f"git {' '.join(args)}: {detail}")
        return process.stdout


def env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def config_from_args(args: argparse.Namespace) -> Config:
    launch_mode = args.launch_mode or os.environ.get("PIPELINE_LAUNCH_MODE", "dry")
    return Config(
        repo=args.repo or os.environ.get("PIPELINE_CONDUCTOR_REPO") or None,
        human=os.environ.get("PIPELINE_HUMAN", HUMAN),
        interval=args.interval
        if args.interval is not None
        else env_int("PIPELINE_CONDUCTOR_INTERVAL", 60),
        max_epics=args.max_epics
        if args.max_epics is not None
        else env_int("PIPELINE_CONDUCTOR_MAX_EPICS", 2),
        max_writers=args.max_writers
        if args.max_writers is not None
        else env_int("PIPELINE_CONDUCTOR_MAX_WRITERS", 2),
        max_reviewers=args.max_reviewers
        if args.max_reviewers is not None
        else env_int("PIPELINE_CONDUCTOR_MAX_REVIEWERS", 1),
        max_rounds=args.max_rounds
        if args.max_rounds is not None
        else env_int("PIPELINE_CONDUCTOR_MAX_ROUNDS", 3),
        # dry is a safe default: it must not claim work and then fail to start
        # a worker. Set command or webhook to run for real.
        dry_run=args.dry_run or launch_mode == "dry",
        state_path=Path(
            args.state
            or os.environ.get("PIPELINE_CONDUCTOR_STATE", str(DEFAULT_STATE))
        ),
        jobs_dir=Path(
            args.jobs
            or os.environ.get("PIPELINE_CONDUCTOR_JOBS", str(DEFAULT_JOBS))
        ),
        launch_mode=launch_mode,
        launch_command=args.launch_command
        or os.environ.get("PIPELINE_LAUNCH_COMMAND", ""),
        launch_webhook=args.launch_webhook
        or os.environ.get("PIPELINE_LAUNCH_WEBHOOK", ""),
        launch_token=os.environ.get("PIPELINE_LAUNCH_TOKEN", ""),
        notifier_token=args.notifier_token
        or os.environ.get("PIPELINE_NOTIFIER_TOKEN", ""),
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="OpenPipeline pull-pipeline conductor")
    parser.add_argument("--repo", help="OWNER/REPO, если запуск вне репозитория")
    parser.add_argument("--once", action="store_true", help="один тик и выход")
    parser.add_argument("--dry-run", action="store_true", help="только показать план")
    parser.add_argument("--interval", type=int, help="секунд между тиками")
    parser.add_argument("--max-epics", type=int, help="сколько эпиков вести одновременно")
    parser.add_argument("--max-writers", type=int, help="author + fixer одновременно")
    parser.add_argument("--max-reviewers", type=int, help="reviewer одновременно")
    parser.add_argument("--max-rounds", type=int, help="раундов review: changes до человека")
    parser.add_argument("--state", help="путь к SQLite")
    parser.add_argument("--jobs", help="каталог job-файлов")
    parser.add_argument(
        "--launch-mode", choices=("dry", "command", "webhook"), help="как будить harness"
    )
    parser.add_argument("--launch-command", help="команда с {job}, {role}, {issue}, {pr}")
    parser.add_argument("--launch-webhook", help="URL webhook harness")
    parser.add_argument("--notifier-token", help="PAT machine user для @-упоминаний")
    return parser


def main(argv: list[str] | None = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except AttributeError:
        pass
    args = build_parser().parse_args(argv)
    cfg = config_from_args(args)
    conductor = Conductor(cfg)

    if args.once:
        actions = conductor.tick()
        print(
            json.dumps([str(action) for action in actions], ensure_ascii=False, indent=2)
        )
        return 0

    log(
        "conductor started: "
        f"repo={cfg.repo or 'current'} max_epics={cfg.max_epics} "
        f"max_writers={cfg.max_writers} launch={cfg.launch_mode}"
    )
    while True:
        try:
            conductor.tick()
        except KeyboardInterrupt:
            log("conductor stopped")
            return 0
        except Exception as exc:
            log(f"tick failed: {exc}")
        try:
            time.sleep(max(5, cfg.interval))
        except KeyboardInterrupt:
            log("conductor stopped")
            return 0


if __name__ == "__main__":
    raise SystemExit(main())
