#!/usr/bin/env python3
"""Merge bot: merge an approved PR or hand a visual/final PR to a human.

Triggered by ``state:approved``. The bot is deliberately small: it does not
decide whether the work is good, it only enforces the merge gate.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys

try:
    import common
    import task
except ImportError:  # pragma: no cover - module style invocation
    from agents import common, task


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


def checks_state(checks: list[dict] | None) -> str:
    for check in checks or []:
        status = str(check.get("status") or check.get("state") or "").upper()
        conclusion = str(check.get("conclusion") or "").upper()
        if status in PENDING_CHECK_STATES:
            return "pending"
        if status in FAILED_CHECK_STATES or conclusion in FAILED_CHECK_STATES:
            return "failed"
    return "ok"


def merge_decision(
    *,
    state: str,
    needs_human: bool,
    visual: str,
    final_pr: bool,
    mergeable: str,
    checks: str,
    draft: bool,
) -> tuple[str, str]:
    if needs_human:
        return "skip", "needs-human already set"
    if state != "state:approved":
        return "skip", f"not approved: {state}"
    if draft:
        return "skip", "PR is a draft"
    if final_pr:
        return "human", "final epic PR is merged by a human"
    if mergeable != "MERGEABLE":
        return "skip", f"not mergeable: {mergeable}"
    if checks == "failed":
        return "human", "checks are red"
    if checks == "pending":
        return "skip", "checks are pending"
    if visual == "visual":
        return "human", "visual proof is reviewed by a human"
    return "merge", "approved, mergeable and green"


def gh(args: list[str]) -> str:
    process = subprocess.run(
        ["gh", *args],
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=True,
    )
    if process.returncode != 0:
        detail = (process.stderr or process.stdout or "").strip()
        raise RuntimeError(f"gh {' '.join(args)}: {detail}")
    return process.stdout


def gh_json(args: list[str]):
    return json.loads(gh(args) or "null")


def issue_number(pr: dict) -> int | None:
    match = re.search(r"Closes\s+#(\d+)", pr.get("body") or "", re.I)
    return int(match.group(1)) if match else None


def main(argv: list[str] | None = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except AttributeError:
        pass
    parser = argparse.ArgumentParser(description="Merge an approved OpenPipeline PR.")
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--pr", type=int)
    target.add_argument("--issue", type=int)
    parser.add_argument("--repo", help="OWNER/REPO, если запуск вне репозитория")
    args = parser.parse_args(argv)

    repo = ["--repo", args.repo] if args.repo else []
    pr_number = args.pr
    if pr_number is None:
        related = task.related_prs(argparse.Namespace(repo=args.repo), args.issue)
        if not related:
            print(f"merge: у issue #{args.issue} нет открытого PR", file=sys.stderr)
            return 1
        pr_number = related[0]
    pr = gh_json(
        [
            "pr",
            "view",
            str(pr_number),
            "--json",
            "number,body,headRefName,baseRefName,mergeable,isDraft,statusCheckRollup",
            *repo,
        ]
    )
    number = issue_number(pr)
    if number is None:
        print(f"merge: PR #{pr_number} не содержит Closes #N", file=sys.stderr)
        return 1

    issue = gh_json(
        [
            "issue",
            "view",
            str(number),
            "--json",
            "number,title,body,labels,assignees,url,state,comments",
            *repo,
        ]
    )
    labels = [label["name"] for label in issue.get("labels", [])]
    task_data = task.task_from_issue(issue)
    action, reason = merge_decision(
        state=common.state_of(labels),
        needs_human="needs-human" in labels,
        visual=common.visual_mode(task_data),
        final_pr=pr["headRefName"].startswith("epic/"),
        mergeable=pr.get("mergeable", "UNKNOWN"),
        checks=checks_state(pr.get("statusCheckRollup")),
        draft=bool(pr.get("isDraft")),
    )
    print(f"merge: PR #{pr_number} #{number}: {action} — {reason}")

    namespace = argparse.Namespace(number=number, repo=args.repo)
    if action == "skip":
        return 0
    if action == "human":
        task.cmd_pr_human(
            argparse.Namespace(number=pr_number, note=reason, repo=args.repo)
        )
        return 0

    gh(
        [
            "pr",
            "merge",
            str(pr_number),
            "--squash",
            "--delete-branch",
            *repo,
        ]
    )
    if pr["baseRefName"] != "main":
        gh(["issue", "close", str(number), *repo])
    task.cmd_done(namespace)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
