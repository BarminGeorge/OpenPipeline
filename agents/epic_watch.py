#!/usr/bin/env python3
"""Epic watcher: label an epic when all of its children are closed.

Triggered by ``issues: closed`` or a scheduler. It only sets
``state:epic-final``; the finalizer bot builds the PR and proof.
"""

from __future__ import annotations

import argparse
import sys

try:
    import task
except ImportError:  # pragma: no cover - module style invocation
    from agents import task


def epic_ready(epic: dict, children: list[dict], prs: list[dict]) -> bool:
    if epic.get("state_value") == "CLOSED" or epic.get("needs_human"):
        return False
    states = set(epic.get("states") or [])
    if "state:epic-final" in states or "state:rework" in states:
        return False
    if not children:
        return False
    if any(child.get("state_value") != "CLOSED" for child in children):
        return False
    if any(task.pr_refs_issue(pr, epic["number"]) for pr in prs):
        return False
    return True


def main(argv: list[str] | None = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except AttributeError:
        pass
    parser = argparse.ArgumentParser(description="Mark a finished epic for finalization.")
    parser.add_argument("--issue", type=int, help="закрытый ребёнок эпика")
    parser.add_argument("--epic", type=int, help="номер эпика")
    parser.add_argument("--repo", help="OWNER/REPO, если запуск вне репозитория")
    args = parser.parse_args(argv)

    namespace = argparse.Namespace(number=0, repo=args.repo)
    epic_number = args.epic
    if epic_number is None:
        if args.issue is None:
            parser.error("нужен --issue или --epic")
        child = task.issue_view(namespace, args.issue)
        parent = (child.get("parent") or {}).get("number")
        if not parent:
            print(f"epic-watch: #{args.issue} не ребёнок эпика")
            return 0
        epic_number = int(parent)

    epic_issue = task.issue_view(namespace, epic_number)
    epic = task.task_from_issue(epic_issue)
    if not epic["is_epic"]:
        print(f"epic-watch: #{epic_number} не эпик")
        return 0
    children = task.epic_children(namespace, epic_number)
    prs = task.open_prs(namespace)
    if not epic_ready(epic, children, prs):
        print(f"epic-watch: эпик #{epic_number} ещё не готов")
        return 0

    task.cmd_stage(
        argparse.Namespace(
            number=epic_number,
            stage="epic-final",
            note="все дети закрыты",
            force=False,
            json=False,
            repo=args.repo,
        )
    )
    print(f"epic-watch: эпик #{epic_number} помечен state:epic-final")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
