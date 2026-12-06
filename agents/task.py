#!/usr/bin/env python3
"""Task CLI for agent-driven projects.

Issue = contract, labels = state. Claim/verdict protocol is comment based:

    claim: <agent> at <UTC>; branch: <branch>
    dispatch:claim: / review:claim: / fix:claim: <agent> at <UTC>
    heartbeat: <UTC> — <note>
    release: <UTC>
    review: approve | review: changes <...>
    fix: accepted <...> | fix: rejected <...>

Commands:

    make task-ready
    make task-show N=12
    make task-promote N=12
    make task-claim N=12 AGENT=codex
    make task-heartbeat N=12 NOTE="tests pass"
    make task-review N=12
    make task-release N=12
    make task-block N=12 BY=7
    make task-human N=12 NOTE="нужно решение"
    make task-resume N=12
    make task-done N=12
    make task-deps
    make task-status
    make task-children N=10

The CLI itself accepts --repo OWNER/REPO and --json where it makes sense.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

try:
    from common import (
        AREAS,
        AUTONOMY,
        PRIORITIES,
        PRIORITY_ORDER,
        SIZES,
        SIZE_ORDER,
        STATE_LABELS,
        choice_from_sections,
        label_value,
        labels_of,
        normalize_choice,
        parse_depends,
        parse_scope,
        parse_sections,
        paths_overlap,
        section,
        state_of,
    )
except ImportError:  # pragma: no cover - module style invocation
    from agents.common import (
        AREAS,
        AUTONOMY,
        PRIORITIES,
        PRIORITY_ORDER,
        SIZES,
        SIZE_ORDER,
        STATE_LABELS,
        choice_from_sections,
        label_value,
        labels_of,
        normalize_choice,
        parse_depends,
        parse_scope,
        parse_sections,
        paths_overlap,
        section,
        state_of,
    )

try:
    from config import HUMAN
except ImportError:  # pragma: no cover - module style invocation
    from agents.config import HUMAN

DEFAULT_HUMAN = HUMAN
DEFAULT_TTL_MINUTES = 120
CLAIM_PREFIXES = ("claim:", "dispatch:claim:", "review:claim:", "fix:claim:")
HEARTBEAT_PREFIX = "heartbeat:"
RELEASE_PREFIX = "release:"


class CliError(RuntimeError):
    pass


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def iso(dt: datetime) -> str:
    return dt.isoformat(timespec="seconds")


def parse_dt(value: str) -> datetime | None:
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None


def gh(args: list[str]) -> str:
    cmd = ["gh", *args]
    env = os.environ.copy()
    env.setdefault("GH_PROMPT_DISABLED", "1")
    proc = subprocess.run(
        cmd,
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=True,
        env=env,
    )
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "").strip()
        raise CliError(f"gh {' '.join(args)} failed:\n{detail}")
    return proc.stdout.strip()


def gh_json(args: list[str]):
    out = gh(args)
    return json.loads(out) if out else None


def repo_args(args: argparse.Namespace) -> list[str]:
    return ["--repo", args.repo] if getattr(args, "repo", None) else []


def issue_list(args: argparse.Namespace, labels: list[str]) -> list[dict]:
    cmd = ["issue", "list", "--state", "open", "--limit", "200"]
    for label in labels:
        cmd += ["--label", label]
    cmd += ["--json", "number,title,labels,body,assignees,url,updatedAt", *repo_args(args)]
    return gh_json(cmd) or []


def issue_view(args: argparse.Namespace, number: int, with_comments: bool = False) -> dict:
    fields = "number,title,body,labels,assignees,url,state,updatedAt"
    if with_comments:
        fields += ",comments"
    return gh_json(["issue", "view", str(number), "--json", fields, *repo_args(args)])


def verify_lines(sections: dict[str, str]) -> list[str]:
    raw = section(sections, "Verify", "Проверка")
    lines = []
    for line in raw.splitlines():
        line = line.strip().strip("`")
        if line:
            lines.append(line)
    return lines


def parse_epic(text: str) -> int | None:
    match = re.search(r"#?(\d+)", text or "")
    return int(match.group(1)) if match else None


def autonomy_of(labels: list[str], sections: dict[str, str]) -> str:
    if "agent-ok" in labels:
        return "agent-ok"
    if "needs-human" in labels:
        return "needs-human"
    return normalize_choice(
        section(sections, "Autonomy", "Автономия"), AUTONOMY, ""
    )


def claim_state(comments: list[dict]) -> dict:
    """Return the latest claim lease built from claim/heartbeat/release comments."""
    events = []
    for comment in comments or []:
        body = (comment.get("body") or "").strip()
        lowered = body.lower()
        if any(lowered.startswith(prefix) for prefix in CLAIM_PREFIXES):
            kind = "claim"
        elif lowered.startswith(HEARTBEAT_PREFIX):
            kind = "heartbeat"
        elif lowered.startswith(RELEASE_PREFIX):
            kind = "release"
        else:
            continue
        at = parse_dt(comment.get("createdAt", "")) or datetime.min.replace(
            tzinfo=timezone.utc
        )
        author = (comment.get("author") or {}).get("login", "?")
        events.append((at, kind, author, body))
    events.sort(key=lambda event: event[0])

    active = False
    at: datetime | None = None
    author: str | None = None
    kind: str | None = None
    for event_at, event_kind, event_author, event_body in events:
        if event_kind == "claim":
            active = True
            at = event_at
            author = event_author
            kind = event_body.split(":", 1)[0] + ":"
        elif event_kind == "heartbeat" and active:
            at = event_at
        elif event_kind == "release":
            active = False
            at = event_at
    return {"active": active, "at": at, "author": author, "kind": kind}


def verdict_state(comments: list[dict]) -> dict:
    review: str | None = None
    fixes: list[str] = []
    for comment in comments or []:
        body = (comment.get("body") or "").strip()
        lowered = body.lower()
        if lowered.startswith("review:") and not lowered.startswith("review:claim"):
            if "approve" in lowered:
                review = "approve"
            elif "change" in lowered:
                review = "changes"
        elif lowered.startswith("fix:") and not lowered.startswith("fix:claim"):
            fixes.append(body)
    rounds = sum(
        1
        for comment in comments or []
        if (comment.get("body") or "").lower().strip().startswith("review:")
        and "change" in (comment.get("body") or "").lower()
        and not (comment.get("body") or "").lower().strip().startswith("review:claim")
    )
    return {"review": review, "fixes": fixes, "rounds": rounds}


def task_from_issue(issue: dict) -> dict:
    labels = labels_of(issue)
    sections = parse_sections(issue.get("body", ""))
    comments = issue.get("comments") or []
    states = [label for label in labels if label.startswith("state:")]
    depends_text = section(sections, "Depends on", "Зависит от")
    return {
        "number": issue["number"],
        "title": issue["title"],
        "url": issue.get("url"),
        "state_value": issue.get("state"),
        "labels": labels,
        "states": states,
        "state_conflict": len(states) > 1,
        "assignees": [a["login"] for a in issue.get("assignees", [])],
        "priority": label_value(labels, "priority:")
        or choice_from_sections(sections, ("Priority", "Приоритет"), PRIORITIES, "P3"),
        "size": label_value(labels, "size:")
        or choice_from_sections(sections, ("Size", "Размер"), SIZES, "M"),
        "area": label_value(labels, "area:")
        or choice_from_sections(sections, ("Area", "Область"), AREAS, "?"),
        "autonomy": autonomy_of(labels, sections),
        "state": state_of(labels),
        "goal": section(sections, "Goal", "Цель"),
        "context": section(sections, "Context", "Контекст"),
        "scope": section(sections, "Scope", "Границы"),
        "scope_paths": parse_scope(section(sections, "Scope", "Границы")),
        "non_goals": section(sections, "Non-goals", "Non goals", "Вне объёма"),
        "acceptance": section(sections, "Acceptance criteria", "Acceptance", "Критерии готовности"),
        "visual_proof": section(sections, "Visual proof", "Визуальная приёмка"),
        "verify": verify_lines(sections),
        "depends_on_text": depends_text,
        "depends_on": parse_depends(depends_text),
        "epic_text": section(sections, "Epic", "Эпик"),
        "epic": parse_epic(section(sections, "Epic", "Эпик")),
        "notes": section(sections, "Agent notes", "Заметки агента"),
        "comments": comments,
        "claim": claim_state(comments),
        "verdict": verdict_state(comments),
        "suggested_branch": suggest_branch(issue),
    }


def sort_key(task: dict) -> tuple:
    return (
        PRIORITY_ORDER.get(task["priority"], 9),
        SIZE_ORDER.get(task["size"], 9),
        task["number"],
    )


def suggest_branch(issue: dict) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", issue["title"].lower()).strip("-")
    if slug:
        return f"{issue['number']}/{slug[:40].strip('-')}"
    return str(issue["number"])


def render_task(task: dict) -> str:
    lines = [
        f"#{task['number']}  {task['priority']}/{task['size']}/{task['area']}  {task['title']}",
        f"  state: {', '.join(task['states']) or task['state']}  autonomy: {task['autonomy'] or '-'}",
    ]
    if task["verify"]:
        lines.append(f"  verify: {task['verify'][0]}")
    if task["depends_on"]:
        lines.append(f"  depends on: {', '.join(f'#{n}' for n in task['depends_on'])}")
    if task.get("epic"):
        lines.append(f"  epic: #{task['epic']}")
    claim = task.get("claim") or {}
    if claim.get("active"):
        lines.append(f"  claim: {claim.get('kind')} by {claim.get('author')} at {iso(claim['at'])}")
    if task.get("state_conflict"):
        lines.append(f"  warning: несколько state-меток: {', '.join(task['states'])}")
    return "\n".join(lines)


def dep_open(args: argparse.Namespace, number: int, cache: dict[int, bool]) -> bool:
    if number in cache:
        return cache[number]
    try:
        data = gh_json(["issue", "view", str(number), "--json", "state", *repo_args(args)])
        is_open = (data or {}).get("state") != "CLOSED"
    except CliError:
        is_open = True
    cache[number] = is_open
    return is_open


def open_dependencies(args: argparse.Namespace, task: dict, cache: dict[int, bool]) -> list[int]:
    return [number for number in task["depends_on"] if dep_open(args, number, cache)]


def project_meta() -> dict | None:
    path = Path(__file__).resolve().parent.parent / ".github" / "project.json"
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def project_item_id(meta: dict, number: int) -> str | None:
    data = gh_json(
        [
            "project",
            "item-list",
            str(meta["number"]),
            "--owner",
            meta["owner"],
            "--format",
            "json",
            "--limit",
            "100",
        ]
    )
    for item in (data or {}).get("items", []):
        if item.get("content", {}).get("number") == number:
            return item["id"]
    return None


def project_set(
    meta: dict,
    item_id: str,
    field_name: str,
    *,
    option: str | None = None,
    text: str | None = None,
    clear: bool = False,
) -> None:
    field = meta["fields"].get(field_name)
    if not field:
        return
    cmd = [
        "project",
        "item-edit",
        "--id",
        item_id,
        "--project-id",
        meta["id"],
        "--field-id",
        field["id"],
    ]
    if option is not None:
        option_id = field.get("options", {}).get(option)
        if not option_id:
            return
        cmd += ["--single-select-option-id", option_id]
    if text is not None:
        cmd += ["--text", text]
    if clear:
        cmd += ["--clear"]
    gh(cmd)


def sync_project(
    number: int,
    *,
    status: str | None = None,
    agent: str | None = None,
    branch: str | None = None,
    clear_agent: bool = False,
    clear_branch: bool = False,
) -> None:
    meta = project_meta()
    if not meta:
        return
    try:
        item_id = project_item_id(meta, number)
        if not item_id:
            return
        if status:
            project_set(meta, item_id, "Status", option=status)
        if agent:
            options = meta["fields"].get("Agent", {}).get("options", {})
            key = next((name for name in options if name.lower() == agent.lower()), None)
            if key:
                project_set(meta, item_id, "Agent", option=key)
        if branch:
            project_set(meta, item_id, "Branch", text=branch)
        if clear_agent:
            project_set(meta, item_id, "Agent", clear=True)
        if clear_branch:
            project_set(meta, item_id, "Branch", clear=True)
    except CliError as exc:
        print(f"warning: project not updated: {exc}", file=sys.stderr)


def remove_assignees(edit: list[str], assignees: list[str]) -> list[str]:
    for login in assignees:
        edit += ["--remove-assignee", login]
    return edit


def post_release(args: argparse.Namespace, number: int, note: str = "") -> None:
    suffix = f" — {note}" if note else ""
    gh(
        [
            "issue",
            "comment",
            str(number),
            "--body",
            f"release: {iso(utc_now())}{suffix}",
            *repo_args(args),
        ]
    )


def cmd_ready(args: argparse.Namespace) -> int:
    issues = issue_list(args, ["state:ready"])
    cache: dict[int, bool] = {}
    tasks = []
    for issue in issues:
        task = task_from_issue(issue)
        if task["autonomy"] != "agent-ok" or "needs-human" in task["labels"]:
            continue
        if task["state"] != "state:ready":
            continue
        if open_dependencies(args, task, cache):
            continue
        tasks.append(task)
    tasks.sort(key=sort_key)
    if args.json:
        print(json.dumps(tasks, ensure_ascii=False, indent=2))
        return 0
    if not tasks:
        print("Нет готовых задач. Проверь state:triage, agent-ok и Depends on.")
        return 0
    for task in tasks:
        print(render_task(task))
    return 0


def cmd_show(args: argparse.Namespace) -> int:
    issue = issue_view(args, args.number, with_comments=True)
    task = task_from_issue(issue)
    if args.json:
        print(json.dumps(task, ensure_ascii=False, indent=2))
        return 0
    print(f"#{task['number']} {task['title']}")
    print(f"{task['url']}")
    print(
        f"state={task['state']} priority={task['priority']} size={task['size']} "
        f"area={task['area']} autonomy={task['autonomy'] or '-'}"
    )
    print(f"states={', '.join(task['states']) or '-'} assignees={', '.join(task['assignees']) or '-'}")
    print(f"branch={task['suggested_branch']}")
    for name, key in [
        ("Goal", "goal"),
        ("Context", "context"),
        ("Scope", "scope"),
        ("Non-goals", "non_goals"),
        ("Acceptance", "acceptance"),
        ("Visual proof", "visual_proof"),
        ("Verify", "verify"),
        ("Depends on", "depends_on_text"),
        ("Agent notes", "notes"),
    ]:
        value = task[key]
        if isinstance(value, list):
            value = "\n".join(value)
        if value:
            print(f"\n--- {name} ---\n{value}")
    claim = task["claim"]
    if claim["active"]:
        print(
            f"\nclaim: {claim['kind']} by {claim['author']} at {iso(claim['at'])}"
        )
    verdict = task["verdict"]
    if verdict["review"]:
        print(f"review: {verdict['review']} (раундов changes: {verdict['rounds']})")
    return 0


def cmd_promote(args: argparse.Namespace) -> int:
    issue = issue_view(args, args.number)
    task = task_from_issue(issue)
    labels = set(labels_of(issue))
    add: list[str] = []
    remove: list[str] = []

    for prefix, value in (
        ("area", task["area"]),
        ("size", task["size"]),
        ("priority", task["priority"]),
    ):
        if value and value != "?":
            label = f"{prefix}:{value}"
            if label not in labels:
                add.append(label)

    if task["autonomy"] == "agent-ok":
        if "agent-ok" not in labels:
            add.append("agent-ok")
        if "needs-human" in labels:
            remove.append("needs-human")
        if "state:ready" not in labels:
            add.append("state:ready")
        if "state:triage" in labels:
            remove.append("state:triage")
        status = "Ready"
    elif task["autonomy"] == "needs-human":
        if "needs-human" not in labels:
            add.append("needs-human")
        if "agent-ok" in labels:
            remove.append("agent-ok")
        if "state:ready" in labels:
            remove.append("state:ready")
        if not any(label in labels for label in ("state:review", "state:blocked", "state:triage")):
            add.append("state:triage")
        status = "Todo"
    else:
        status = None

    edit = ["issue", "edit", str(args.number)]
    for label in add:
        edit += ["--add-label", label]
    for label in remove:
        edit += ["--remove-label", label]
    edit += repo_args(args)
    if add or remove:
        gh(edit)
    if status:
        sync_project(args.number, status=status)
    print(
        f"#{args.number}: added={add or '-'} removed={remove or '-'} status={status or '-'}"
    )
    return 0


def cmd_claim(args: argparse.Namespace) -> int:
    issue = issue_view(args, args.number, with_comments=True)
    labels = labels_of(issue)
    task = task_from_issue(issue)
    assignees = task["assignees"]

    if not args.force:
        if "state:blocked" in labels:
            raise CliError("Задача заблокирована (state:blocked). Сначала разбери зависимость.")
        if "state:claimed" in labels or assignees:
            raise CliError(
                f"Задача уже взята: labels={labels}, assignees={assignees}. "
                "Проверь claim-комментарий или используй --force."
            )
        if task["autonomy"] != "agent-ok":
            raise CliError("Нет agent-ok: задача не предназначена для автономного агента.")
        if "needs-human" in labels:
            raise CliError("Задача ждёт человека (needs-human). Сначала `make task-resume`.")
        if task["state"] not in ("state:ready", "state:triage"):
            raise CliError(
                f"Задача не в state:ready (сейчас {task['state']}). Сначала `make task-promote`."
            )
        claim = task["claim"]
        if claim["active"] and claim["at"]:
            age = utc_now() - claim["at"]
            if age < timedelta(minutes=args.ttl):
                raise CliError(
                    f"Свежий claim от {claim['author']} в {iso(claim['at'])}. "
                    f"TTL={args.ttl} мин, используй --force только при реальном зависании."
                )
        open_deps = open_dependencies(args, task, {})
        if open_deps:
            raise CliError(
                "Открытые зависимости: "
                + ", ".join(f"#{n}" for n in open_deps)
                + ". Заблокируй: make task-block N=%d BY=%s"
                % (args.number, ",".join(str(n) for n in open_deps))
            )

    branch = args.branch or task["suggested_branch"]
    edit = ["issue", "edit", str(args.number), "--add-label", "state:claimed", "--add-assignee", "@me"]
    for label in ("state:ready", "state:triage", "state:blocked"):
        if label in labels:
            edit += ["--remove-label", label]
    edit += repo_args(args)
    gh(edit)

    agent = args.agent or "agent"
    gh(
        [
            "issue",
            "comment",
            str(args.number),
            "--body",
            f"claim: {agent} at {iso(utc_now())}; branch: {branch}",
            *repo_args(args),
        ]
    )
    sync_project(args.number, status="In Progress", agent=agent, branch=branch)
    task["state"] = "state:claimed"
    if args.json:
        print(json.dumps({"number": args.number, "agent": agent, "branch": branch}, ensure_ascii=False))
        return 0
    print(f"Взял #{args.number} как {agent}. Ветка: {branch}")
    print(f"  git switch -c {branch}")
    print(render_task(task))
    print("\nДальше: работай только в Scope, раз в 20-30 минут heartbeat, перед PR — Verify.")
    return 0


def cmd_heartbeat(args: argparse.Namespace) -> int:
    note = args.note or "alive"
    gh(
        [
            "issue",
            "comment",
            str(args.number),
            "--body",
            f"heartbeat: {iso(utc_now())} — {note}",
            *repo_args(args),
        ]
    )
    print(f"heartbeat #{args.number}: {note}")
    return 0


def cmd_review(args: argparse.Namespace) -> int:
    issue = issue_view(args, args.number)
    labels = labels_of(issue)
    edit = ["issue", "edit", str(args.number), "--add-label", "state:review"]
    for label in ("state:claimed", "state:ready", "state:triage", "state:blocked"):
        if label in labels:
            edit += ["--remove-label", label]
    edit += repo_args(args)
    gh(edit)
    gh(
        [
            "issue",
            "comment",
            str(args.number),
            "--body",
            f"review: opened at {iso(utc_now())}",
            *repo_args(args),
        ]
    )
    sync_project(args.number, status="Review")
    print(f"#{args.number}: state:review, Project=Review")
    return 0


def cmd_release(args: argparse.Namespace) -> int:
    issue = issue_view(args, args.number)
    labels = labels_of(issue)
    edit = ["issue", "edit", str(args.number), "--add-label", "state:ready"]
    for label in ("state:claimed", "state:review", "state:blocked", "state:triage"):
        if label in labels:
            edit += ["--remove-label", label]
    remove_assignees(edit, [a["login"] for a in issue.get("assignees", [])])
    edit += repo_args(args)
    gh(edit)
    note = f" — {args.note}" if args.note else ""
    gh(
        [
            "issue",
            "comment",
            str(args.number),
            "--body",
            f"release: {iso(utc_now())}{note}",
            *repo_args(args),
        ]
    )
    sync_project(args.number, status="Ready", clear_agent=True, clear_branch=True)
    print(f"Отпустил #{args.number}, снова state:ready")
    return 0


def cmd_block(args: argparse.Namespace) -> int:
    issue = issue_view(args, args.number)
    labels = labels_of(issue)
    edit = ["issue", "edit", str(args.number), "--add-label", "state:blocked"]
    for label in ("state:ready", "state:claimed", "state:review", "state:triage"):
        if label in labels:
            edit += ["--remove-label", label]
    remove_assignees(edit, [a["login"] for a in issue.get("assignees", [])])
    edit += repo_args(args)
    gh(edit)
    deps = ", ".join(f"#{n.strip().lstrip('#')}" for n in args.by.split(",") if n.strip())
    note = f" — {args.note}" if args.note else ""
    gh(
        [
            "issue",
            "comment",
            str(args.number),
            "--body",
            f"blocked: {deps}{note}",
            *repo_args(args),
        ]
    )
    post_release(args, args.number, "blocked")
    sync_project(args.number, status="Todo", clear_agent=True, clear_branch=True)
    print(f"#{args.number} заблокирован: {deps}")
    return 0


def cmd_human(args: argparse.Namespace) -> int:
    issue = issue_view(args, args.number)
    labels = labels_of(issue)
    assignees = [a["login"] for a in issue.get("assignees", [])]
    edit = ["issue", "edit", str(args.number), "--add-label", "needs-human"]
    for label in ("state:ready", "state:claimed", "state:blocked"):
        if label in labels:
            edit += ["--remove-label", label]
    if not any(label in labels for label in ("state:review", "state:blocked")):
        edit += ["--add-label", "state:triage"]
    remove_assignees(edit, assignees)
    edit += repo_args(args)
    gh(edit)
    # Отдельный вызов: снятие и назначение человека дают новое уведомление на почту.
    gh(["issue", "edit", str(args.number), "--add-assignee", DEFAULT_HUMAN, *repo_args(args)])
    note = f" — {args.note}" if args.note else ""
    gh(
        [
            "issue",
            "comment",
            str(args.number),
            "--body",
            f"human: {iso(utc_now())}; assignee: {DEFAULT_HUMAN}{note}",
            *repo_args(args),
        ]
    )
    post_release(args, args.number, "human")
    sync_project(args.number, status="Todo", clear_agent=True, clear_branch=True)
    print(f"#{args.number}: нужен человек, назначен {DEFAULT_HUMAN}{note}")
    return 0


def cmd_resume(args: argparse.Namespace) -> int:
    issue = issue_view(args, args.number)
    labels = labels_of(issue)
    edit = ["issue", "edit", str(args.number)]
    if "needs-human" in labels:
        edit += ["--remove-label", "needs-human"]
    if "state:review" in labels:
        status = "Review"
    elif "state:blocked" in labels:
        status = "Todo"
    elif "kind:epic" in labels:
        if "state:triage" not in labels:
            edit += ["--add-label", "state:triage"]
        for label in ("state:ready", "state:claimed"):
            if label in labels:
                edit += ["--remove-label", label]
        status = "Todo"
    else:
        if "state:ready" not in labels:
            edit += ["--add-label", "state:ready"]
        for label in ("state:triage", "state:claimed"):
            if label in labels:
                edit += ["--remove-label", label]
        status = "Ready"
    remove_assignees(edit, [a["login"] for a in issue.get("assignees", [])])
    has_changes = len(edit) > 3
    edit += repo_args(args)
    if has_changes:
        gh(edit)
    note = f" — {args.note}" if args.note else ""
    gh(
        [
            "issue",
            "comment",
            str(args.number),
            "--body",
            f"resume: {iso(utc_now())}{note}",
            *repo_args(args),
        ]
    )
    sync_project(
        args.number,
        status=status,
        clear_agent=status == "Ready",
        clear_branch=status == "Ready",
    )
    print(f"#{args.number}: снова {status}{note}")
    return 0


def cmd_done(args: argparse.Namespace) -> int:
    issue = issue_view(args, args.number)
    labels = labels_of(issue)
    edit = ["issue", "edit", str(args.number)]
    for label in STATE_LABELS + ["agent-ok", "needs-human"]:
        if label in labels:
            edit += ["--remove-label", label]
    remove_assignees(edit, [a["login"] for a in issue.get("assignees", [])])
    has_changes = len(edit) > 3
    edit += repo_args(args)
    if has_changes:
        gh(edit)
    gh(
        [
            "issue",
            "comment",
            str(args.number),
            "--body",
            f"done: {iso(utc_now())}",
            *repo_args(args),
        ]
    )
    sync_project(args.number, status="Done", clear_agent=True, clear_branch=True)
    state = (issue.get("state") or "").upper()
    if state != "CLOSED":
        print(f"#{args.number}: Project=Done, но issue ещё OPEN — закрой merge с `Closes #N`.")
    else:
        print(f"#{args.number}: Project=Done")
    return 0


def cmd_deps(args: argparse.Namespace) -> int:
    issues = issue_list(args, [])
    cache: dict[int, bool] = {}
    actions = []
    for issue in issues:
        task = task_from_issue(issue)
        if not task["depends_on"]:
            continue
        open_deps = open_dependencies(args, task, cache)
        state = task["state"]
        if open_deps and state != "state:blocked" and state in ("state:ready", "state:triage"):
            actions.append(("block", task, open_deps))
        elif not open_deps and state == "state:blocked":
            actions.append(("ready", task, []))
    if not actions:
        print("Зависимости в порядке.")
        return 0
    for action, task, open_deps in actions:
        if action == "block":
            print(f"  #{task['number']}: block by {', '.join(f'#{n}' for n in open_deps)}")
        else:
            print(f"  #{task['number']}: ready (зависимости закрыты)")
    if not args.apply:
        print("Dry-run. Применить: make task-deps-apply")
        return 0
    for action, task, open_deps in actions:
        number = task["number"]
        if action == "block":
            edit = ["issue", "edit", str(number), "--add-label", "state:blocked"]
            for label in ("state:ready", "state:triage"):
                if label in task["labels"]:
                    edit += ["--remove-label", label]
            edit += repo_args(args)
            gh(edit)
            gh(
                [
                    "issue",
                    "comment",
                    str(number),
                    "--body",
                    "blocked: " + ", ".join(f"#{n}" for n in open_deps),
                    *repo_args(args),
                ]
            )
            sync_project(number, status="Todo", clear_agent=True, clear_branch=True)
        else:
            if task["autonomy"] == "agent-ok":
                edit = ["issue", "edit", str(number), "--add-label", "state:ready"]
            else:
                edit = ["issue", "edit", str(number), "--add-label", "state:triage"]
            if "state:blocked" in task["labels"]:
                edit += ["--remove-label", "state:blocked"]
            edit += repo_args(args)
            gh(edit)
            gh(
                [
                    "issue",
                    "comment",
                    str(number),
                    "--body",
                    f"unblocked: {iso(utc_now())}",
                    *repo_args(args),
                ]
            )
            sync_project(
                number,
                status="Ready" if task["autonomy"] == "agent-ok" else "Todo",
            )
    print(f"Применено действий: {len(actions)}")
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    issues = issue_list(args, [])
    counts = {label: 0 for label in STATE_LABELS}
    rows = []
    for issue in issues:
        state = state_of(labels_of(issue))
        if state in counts:
            counts[state] += 1
    for issue in issues:
        state = state_of(labels_of(issue))
        if state not in ("state:claimed", "state:review"):
            continue
        detail = issue_view(args, issue["number"], with_comments=True)
        task = task_from_issue(detail)
        claim = task["claim"]
        at = claim.get("at") or parse_dt(issue.get("updatedAt", ""))
        age = utc_now() - at if at else None
        rows.append(
            {
                "number": issue["number"],
                "title": issue["title"],
                "state": state,
                "assignees": [a["login"] for a in issue.get("assignees", [])],
                "claim_author": claim.get("author"),
                "age_minutes": int(age.total_seconds() // 60) if age else None,
                "stale": bool(age and age > timedelta(minutes=args.ttl)),
                "scope": task["scope_paths"],
                "review_rounds": task["verdict"]["rounds"],
                "epic": task["epic"],
            }
        )
    overlaps = []
    for index, left in enumerate(rows):
        for right in rows[index + 1 :]:
            if paths_overlap(left["scope"], right["scope"]):
                overlaps.append([left["number"], right["number"]])
    active = len(rows)
    max_parallel = int(os.environ.get("MAX_PARALLEL", "0"))
    over_max = bool(max_parallel and active > max_parallel)
    payload = {
        "counts": counts,
        "claimed": rows,
        "active": active,
        "max_parallel": max_parallel,
        "max_parallel_unlimited": max_parallel == 0,
        "over_max_parallel": over_max,
        "scope_overlaps": overlaps,
    }
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0
    print("Состояния:", ", ".join(f"{label}={count}" for label, count in counts.items()))
    limit = str(max_parallel) if max_parallel else "∞"
    print(f"В работе: {active}/{limit}" + (" OVER" if over_max else ""))
    for row in rows:
        age = f"{row['age_minutes']}m" if row["age_minutes"] is not None else "?"
        flag = " STALE" if row["stale"] else ""
        who = ", ".join(row["assignees"]) or row["claim_author"] or "-"
        rounds = f" changes={row['review_rounds']}" if row["review_rounds"] else ""
        print(f"  #{row['number']} {age} {who}{flag}{rounds} [{row['state']}] {row['title']}")
    for left, right in overlaps:
        print(f"  scope overlap: #{left} ↔ #{right}")
    return 0


def cmd_children(args: argparse.Namespace) -> int:
    issues = issue_list(args, [])
    kids = []
    for issue in issues:
        task = task_from_issue(issue)
        if task["epic"] == args.number:
            kids.append(task)
    kids.sort(key=sort_key)
    if args.json:
        print(json.dumps(kids, ensure_ascii=False, indent=2))
        return 0
    if not kids:
        print(f"у эпика #{args.number} нет открытых задач с заполненным Epic.")
        return 0
    for task in kids:
        print(render_task(task))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Agent pipeline task CLI")
    parser.add_argument("--repo", help="OWNER/REPO, если команда запускается вне репозитория")
    parser.add_argument("--ttl", type=int, default=DEFAULT_TTL_MINUTES, help="TTL claim в минутах")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("ready", help="список задач для захвата")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_ready)

    p = sub.add_parser("show", help="показать контракт задачи")
    p.add_argument("number", type=int)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_show)

    p = sub.add_parser("promote", help="перенести поля формы в метки и выставить state:ready")
    p.add_argument("number", type=int)
    p.set_defaults(func=cmd_promote)

    p = sub.add_parser("claim", help="взять задачу")
    p.add_argument("number", type=int)
    p.add_argument("--agent", help="имя агента для claim-комментария")
    p.add_argument("--branch", help="имя ветки (по умолчанию <N>/<slug>)")
    p.add_argument("--force", action="store_true")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_claim)

    p = sub.add_parser("heartbeat", help="отметить, что работа идёт")
    p.add_argument("number", type=int)
    p.add_argument("--note")
    p.set_defaults(func=cmd_heartbeat)

    p = sub.add_parser("review", help="перевести issue в state:review")
    p.add_argument("number", type=int)
    p.set_defaults(func=cmd_review)

    p = sub.add_parser("release", help="вернуть задачу в ready")
    p.add_argument("number", type=int)
    p.add_argument("--note")
    p.set_defaults(func=cmd_release)

    p = sub.add_parser("block", help="пометить блокировку")
    p.add_argument("number", type=int)
    p.add_argument("--by", required=True, help="номера issue через запятую")
    p.add_argument("--note")
    p.set_defaults(func=cmd_block)

    p = sub.add_parser("human", help="позвать человека и освободить задачу")
    p.add_argument("number", type=int)
    p.add_argument("--note")
    p.set_defaults(func=cmd_human)

    p = sub.add_parser("resume", help="вернуть задачу после ответа человека")
    p.add_argument("number", type=int)
    p.add_argument("--note")
    p.set_defaults(func=cmd_resume)

    p = sub.add_parser("done", help="закрыть задачу в Project после merge")
    p.add_argument("number", type=int)
    p.set_defaults(func=cmd_done)

    p = sub.add_parser("deps", help="проверить и синхронизировать Depends on")
    p.add_argument("--apply", action="store_true")
    p.set_defaults(func=cmd_deps)

    p = sub.add_parser("status", help="сводка состояний, claim, Scope и раундов")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_status)

    p = sub.add_parser("children", help="открытые задачи эпика по полю Epic")
    p.add_argument("number", type=int)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_children)

    return parser


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except AttributeError:
        pass
    args = build_parser().parse_args()
    try:
        return args.func(args)
    except CliError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
