#!/usr/bin/env python3
"""Task CLI for OpenPipeline workers.

Issue = contract, labels = state. A claim is a role label, not a comment:

    claim:author | claim:reviewer | claim:fixer

A claim sits on top of the lifecycle: the task keeps ``state:ready`` while it
is worked on. Stale claims are released by ``task stale`` on a schedule, using
issue/PR activity as the clock. Only verdicts stay in comments:

    review: approve | review: changes <...>
    fix: accepted <...> | fix: rejected <...>

Commands:

    python agents/task.py ready
    python agents/task.py show 12
    python agents/task.py promote 12
    python agents/task.py claim 12 --role author
    python agents/task.py stage 12 review
    python agents/task.py release 12
    python agents/task.py block 12 --by 7
    python agents/task.py human 12 --note "нужно решение"
    python agents/task.py pr-human 34 --note "готово к ревью"
    python agents/task.py resume 12
    python agents/task.py done 12
    python agents/task.py status
    python agents/task.py children 10
    python agents/task.py table 10 --auto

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
        PRIORITIES,
        PRIORITY_ORDER,
        SIZES,
        SIZE_ORDER,
        CLAIM_LABELS,
        CLAIM_TTL_HOURS,
        STATE_LABELS,
        claim_role,
        choice_from_sections,
        label_value,
        labels_of,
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
        PRIORITIES,
        PRIORITY_ORDER,
        SIZES,
        SIZE_ORDER,
        CLAIM_LABELS,
        CLAIM_TTL_HOURS,
        STATE_LABELS,
        claim_role,
        choice_from_sections,
        label_value,
        labels_of,
        parse_depends,
        parse_scope,
        parse_sections,
        paths_overlap,
        section,
        state_of,
    )

try:
    from config import HUMAN, PROJECT, TEMP_SLUG
except ImportError:  # pragma: no cover - module style invocation
    from agents.config import HUMAN, PROJECT, TEMP_SLUG

DEFAULT_HUMAN = HUMAN

STAGES = {
    "ready": {"from": {"state:triage"}, "to": "state:ready", "status": "Ready"},
    "review": {"from": {"state:ready", "state:fix"}, "to": "state:review", "status": "Review"},
    "fix": {"from": {"state:review"}, "to": "state:fix", "status": "In Progress"},
    "approved": {"from": {"state:review"}, "to": "state:approved", "status": "Review"},
    "epic-final": {"from": None, "to": "state:epic-final", "status": "Review"},
    "rework": {"from": None, "to": "state:rework", "status": "In Progress"},
    "escalated": {"from": {"state:review"}, "to": "state:escalated", "status": "In Progress"},
}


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
    cmd += [
        "--json",
        "number,title,labels,body,assignees,url,updatedAt,blockedBy,parent",
        *repo_args(args),
    ]
    return gh_json(cmd) or []


def issue_view(args: argparse.Namespace, number: int, with_comments: bool = False) -> dict:
    fields = "number,title,body,labels,assignees,url,state,updatedAt,blockedBy,parent"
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


def pr_refs_issue(pr: dict, number: int) -> bool:
    body = pr.get("body") or ""
    head = pr.get("headRefName") or ""
    if re.search(rf"Closes\s+#{number}\b", body, re.I):
        return True
    return head == str(number) or head.startswith(f"{number}/") or head.startswith(f"{number}-")


def dispatch_table_marker(number: int) -> str:
    return f"<!-- {TEMP_SLUG}:dispatch-table:{number} -->"


def dispatch_table_body(number: int, body: str) -> str:
    table = body.strip()
    return (
        f"{dispatch_table_marker(number)}\n\n"
        f"### Диспетчеризация эпика #{number}\n\n"
        f"{table}\n"
    )


TABLE_HEADER = "| # | Этап | PR | Заметка |"
TABLE_SEPARATOR = "|---|---|----|---------|"


def escape_cell(text: str) -> str:
    return (text or "").replace("\n", " ").replace("|", "\\|").strip()


def split_row(line: str) -> list[str]:
    inner = line.strip()
    if inner.startswith("|"):
        inner = inner[1:]
    if inner.endswith("|"):
        inner = inner[:-1]
    return [cell.strip().replace("\\|", "|") for cell in re.split(r"(?<!\\)\|", inner)]


def extract_inner_table(body: str) -> str:
    lines = [line for line in (body or "").splitlines() if line.lstrip().startswith("|")]
    return "\n".join(lines)


def parse_table_notes(table: str) -> dict[int, str]:
    notes: dict[int, str] = {}
    for line in table.splitlines():
        if not line.strip().startswith("|"):
            continue
        cells = split_row(line)
        if not cells:
            continue
        head = cells[0].lstrip("#").strip()
        if not head.isdigit():
            continue
        notes[int(head)] = cells[-1] if len(cells) >= 2 else ""
    return notes


def update_table_note(table: str, issue: int, note: str) -> tuple[str, bool]:
    rows = []
    found = False
    for line in table.splitlines():
        stripped = line.strip()
        if stripped.startswith("|"):
            cells = split_row(stripped)
            head = cells[0].lstrip("#").strip() if cells else ""
            if head.isdigit() and int(head) == issue and len(cells) >= 2:
                cells[-1] = escape_cell(note)
                line = "| " + " | ".join(cells) + " |"
                found = True
        rows.append(line)
    return "\n".join(rows), found


def derive_stage(task: dict) -> str:
    """Single column for where the task is; the role is part of the stage."""
    if task.get("needs_human"):
        return "human"
    if task.get("blocked_by"):
        return "blocked"
    if task.get("state_value") == "CLOSED":
        return "done"
    states = set(task.get("states") or [])
    verdict = task.get("verdict") or {}
    if "state:escalated" in states:
        return "human"
    if "state:epic-final" in states:
        return "epic-final"
    if "state:rework" in states:
        return "rework"
    if "state:approved" in states:
        return "merge"
    if "state:fix" in states:
        return "fix"
    if "state:review" in states:
        return "fix" if verdict.get("review") == "changes" else "review"
    claim = task.get("claim")
    if claim in ("author", "fixer"):
        return "author"
    if claim == "reviewer":
        return "review"
    return "queued"


def render_table_row(task: dict, note: str, pr: int | None) -> str:
    cells = [
        f"#{task['number']}",
        derive_stage(task),
        f"#{pr}" if pr else "—",
        escape_cell(note),
    ]
    return "| " + " | ".join(cells) + " |"


def render_table(tasks: list[dict], notes: dict[int, str], prs: list[dict]) -> str:
    rows = [TABLE_HEADER, TABLE_SEPARATOR]
    for task in tasks:
        pr = next(
            (pr["number"] for pr in prs if pr_refs_issue(pr, task["number"])),
            None,
        )
        rows.append(render_table_row(task, notes.get(task["number"], ""), pr))
    return "\n".join(rows)


def autonomy_of(labels: list[str]) -> str:
    """Agents take any ready task unless a human explicitly reserved it."""
    return "needs-human" if "needs-human" in labels else "agent-ok"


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


def open_blockers(issue: dict) -> list[int]:
    """Numbers of open issues that block this one (native GitHub relations)."""
    nodes = (issue.get("blockedBy") or {}).get("nodes") or []
    return sorted(node["number"] for node in nodes if node.get("state") == "OPEN")


def blocked_numbers(issue: dict) -> list[int]:
    """All blockers, open or closed: the native relation is the source."""
    nodes = (issue.get("blockedBy") or {}).get("nodes") or []
    return sorted(node["number"] for node in nodes)


def parent_epic(issue: dict) -> int | None:
    parent = issue.get("parent") or {}
    return parent.get("number")


def task_from_issue(issue: dict) -> dict:
    labels = labels_of(issue)
    sections = parse_sections(issue.get("body", ""))
    comments = issue.get("comments") or []
    states = [label for label in labels if label.startswith("state:")]
    return {
        "number": issue["number"],
        "title": issue["title"],
        "url": issue.get("url"),
        "state_value": issue.get("state"),
        "labels": labels,
        "states": states,
        "state_conflict": len(states) > 1,
        "needs_human": "needs-human" in labels,
        "is_epic": "kind:epic" in labels,
        "blocked_by": open_blockers(issue),
        "assignees": [a["login"] for a in issue.get("assignees", [])],
        # Priority belongs to epics: the work order is the roadmap, not a task.
        "priority": (
            label_value(labels, "priority:")
            or choice_from_sections(sections, ("Priority", "Приоритет"), PRIORITIES, "P3")
            if "kind:epic" in labels
            else None
        ),
        "size": label_value(labels, "size:")
        or choice_from_sections(sections, ("Size", "Размер"), SIZES, "M"),
        "area": label_value(labels, "area:")
        or choice_from_sections(sections, ("Area", "Область"), AREAS, "?"),
        "autonomy": autonomy_of(labels),
        "state": state_of(labels),
        "goal": section(sections, "Goal", "Цель"),
        "context": section(sections, "Context", "Контекст"),
        "scope": section(sections, "Scope", "Границы"),
        "scope_paths": parse_scope(section(sections, "Scope", "Границы")),
        "non_goals": section(sections, "Non-goals", "Non goals", "Вне объёма"),
        "acceptance": section(sections, "Acceptance criteria", "Acceptance", "Критерии готовности"),
        "visual_proof": section(sections, "Visual proof", "Визуальная приёмка"),
        "verify": verify_lines(sections),
        "depends_on": blocked_numbers(issue),
        "epic": parent_epic(issue),
        "notes": section(sections, "Agent notes", "Заметки агента"),
        "comments": comments,
        "claim": claim_role(labels),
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
    rank = f"{task['priority']}/" if task["priority"] else ""
    lines = [
        f"#{task['number']}  {rank}{task['size']}/{task['area']}  {task['title']}",
        f"  state: {', '.join(task['states']) or task['state']}  autonomy: {task['autonomy'] or '-'}",
    ]
    if task["verify"]:
        lines.append(f"  verify: {task['verify'][0]}")
    if task["depends_on"]:
        lines.append(f"  depends on: {', '.join(f'#{n}' for n in task['depends_on'])}")
    if task.get("epic"):
        lines.append(f"  epic: #{task['epic']}")
    if task.get("claim"):
        lines.append(f"  claim: {task['claim']}")
    if task.get("needs_human"):
        lines.append("  waiting: human (needs-human)")
    if task.get("state_conflict"):
        lines.append(f"  warning: несколько state-меток: {', '.join(task['states'])}")
    return "\n".join(lines)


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
            "1000",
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
    number: int | None = None,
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
    if number is not None:
        cmd += ["--number", str(number)]
    if clear:
        cmd += ["--clear"]
    gh(cmd)


def project_add(meta: dict, number: int) -> str | None:
    url = f"https://github.com/{meta['owner']}/{meta['repo']}/issues/{number}"
    data = gh_json(
        [
            "project",
            "item-add",
            str(meta["number"]),
            "--owner",
            meta["owner"],
            "--url",
            url,
            "--format",
            "json",
        ]
    )
    return (data or {}).get("id")


def sync_project(
    number: int,
    *,
    status: str | None = None,
    agent: str | None = None,
    branch: str | None = None,
    size: str | None = None,
    area: str | None = None,
    priority: str | None = None,
    wave: int | None = None,
    clear_priority: bool = False,
    ensure: bool = False,
    clear_agent: bool = False,
    clear_branch: bool = False,
) -> None:
    meta = project_meta()
    if not meta:
        return
    try:
        item_id = project_item_id(meta, number)
        if not item_id and ensure:
            item_id = project_add(meta, number)
        if not item_id:
            return
        if status:
            project_set(meta, item_id, "Status", option=status)
        if size and size != "?":
            project_set(meta, item_id, "Size", option=size)
        if area and area != "?":
            project_set(meta, item_id, "Area", option=area)
        if priority:
            project_set(meta, item_id, "Priority", option=priority)
        elif clear_priority:
            project_set(meta, item_id, "Priority", clear=True)
        if wave is not None:
            project_set(meta, item_id, "Wave", number=wave)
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
    tasks = []
    for issue in issues:
        task = task_from_issue(issue)
        if task["autonomy"] != "agent-ok":
            continue
        if task["state"] != "state:ready":
            continue
        if task["claim"]:
            continue
        if task["blocked_by"]:
            continue
        tasks.append(task)
    tasks.sort(key=sort_key)
    if args.json:
        print(json.dumps(tasks, ensure_ascii=False, indent=2))
        return 0
    if not tasks:
        print("Нет готовых задач. Проверь state:triage, state:ready и blocked-by.")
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
        f"state={task['state']} priority={task['priority'] or '-'} size={task['size']} "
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
        ("Agent notes", "notes"),
    ]:
        value = task[key]
        if isinstance(value, list):
            value = "\n".join(value)
        if value:
            print(f"\n--- {name} ---\n{value}")
    if task["claim"]:
        print(f"\nclaim: {task['claim']}")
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

    if task["is_epic"]:
        # Epics never enter the author queue; they only go to the board.
        sync_project(
            args.number,
            status="Todo",
            size=task["size"],
            area=task["area"],
            priority=task["priority"],
            ensure=True,
        )
        print(f"#{args.number}: эпик — очередь не трогаем, поля Project обновлены")
        return 0

    if task["autonomy"] == "needs-human":
        if "needs-human" not in labels:
            add.append("needs-human")
        if "state:ready" in labels:
            remove.append("state:ready")
        if not any(label in labels for label in ("state:review", "state:triage")):
            add.append("state:triage")
        status = "Todo"
    else:
        if "state:ready" not in labels:
            add.append("state:ready")
        if "state:triage" in labels:
            remove.append("state:triage")
        if "needs-human" in labels:
            remove.append("needs-human")
        status = "Ready"

    edit = ["issue", "edit", str(args.number)]
    for label in add:
        edit += ["--add-label", label]
    for label in remove:
        edit += ["--remove-label", label]
    edit += repo_args(args)
    if add or remove:
        gh(edit)
    sync_project(
        args.number,
        status=status,
        size=task["size"],
        area=task["area"],
        ensure=True,
    )
    print(
        f"#{args.number}: added={add or '-'} removed={remove or '-'} status={status or '-'}"
    )
    return 0


def cmd_claim(args: argparse.Namespace) -> int:
    role = args.role
    if role not in ("author", "fixer", "reviewer"):
        raise CliError("--role: author, fixer или reviewer.")
    issue = issue_view(args, args.number)
    labels = set(labels_of(issue))
    task = task_from_issue(issue)
    existing = task["claim"]

    if existing and not args.force:
        raise CliError(
            f"Задача уже взята: claim:{existing}. "
            f"Освободи: python agents/task.py release {args.number}"
        )
    if task["autonomy"] != "agent-ok":
        raise CliError("needs-human: задачу не отдают автономному агенту.")
    if task["blocked_by"]:
        raise CliError(
            "Открытые зависимости: "
            + ", ".join(f"#{n}" for n in task["blocked_by"])
            + ". Сначала закрой их."
        )
    if task["is_epic"]:
        raise CliError("Эпик ведут события и finalizer: claim на эпик не ставится.")
    if role == "reviewer":
        if "state:review" not in labels:
            raise CliError("reviewer берёт задачу только в state:review.")
    elif role == "fixer":
        if not ({"state:fix", "state:review"} & labels):
            raise CliError("fixer берёт задачу только в state:fix или state:review.")
    elif "state:ready" not in labels:
        raise CliError(
            f"Задача не в state:ready (сейчас {task['state']}). Сначала `python agents/task.py promote {args.number}`."
        )

    branch = args.branch or task["suggested_branch"]
    label = f"claim:{role}"
    edit = ["issue", "edit", str(args.number), "--add-label", label, "--add-assignee", "@me"]
    if existing and existing != role:
        edit += ["--remove-label", f"claim:{existing}"]
    edit += repo_args(args)
    gh(edit)

    agent = args.agent or role
    sync_project(
        args.number,
        status="In Progress",
        agent=agent,
        branch=branch if role in ("author", "fixer") else None,
    )
    task["claim"] = role
    if args.json:
        print(json.dumps({"number": args.number, "role": role, "branch": branch}, ensure_ascii=False))
        return 0
    print(f"Взял #{args.number} как {role}.")
    if role in ("author", "fixer"):
        print(f"  git switch -c {branch}")
    print(render_task(task))
    print(f"\nОсвободить: python agents/task.py release {args.number}")
    return 0


def cmd_review(args: argparse.Namespace) -> int:
    issue = issue_view(args, args.number)
    labels = labels_of(issue)
    edit = ["issue", "edit", str(args.number), "--add-label", "state:review"]
    for label in ("state:ready", "state:fix", "state:triage", *CLAIM_LABELS):
        if label in labels:
            edit += ["--remove-label", label]
    edit += repo_args(args)
    gh(edit)
    sync_project(args.number, status="Review", clear_agent=True, clear_branch=True)
    print(f"#{args.number}: state:review, Project=Review")
    return 0


def cmd_stage(args: argparse.Namespace) -> int:
    stage = args.stage
    config = STAGES[stage]
    issue = issue_view(args, args.number)
    labels = set(labels_of(issue))
    task = task_from_issue(issue)

    if stage in ("epic-final", "rework") and not task["is_epic"]:
        raise CliError(f"state:{stage} ставится только на эпик.")
    if stage == "epic-final":
        kids = epic_children(args, args.number)
        open_kids = [kid for kid in kids if kid["state_value"] != "CLOSED"]
        if open_kids and not args.force:
            raise CliError(
                "У эпика остались открытые дети: "
                + ", ".join(f"#{kid['number']}" for kid in open_kids)
            )
    if stage == "escalated" and not args.force:
        if task["verdict"]["rounds"] < 3:
            raise CliError("state:escalated ставится после трёх раундов review: changes.")

    allowed = config["from"]
    if allowed is not None and task["state"] not in allowed and not args.force:
        raise CliError(
            f"Переход {task['state']} -> {config['to']} запрещён. "
            "Сначала проверь текущую метку или используй --force."
        )

    edit = ["issue", "edit", str(args.number), "--add-label", config["to"]]
    for label in [*STATE_LABELS, *CLAIM_LABELS]:
        if label in labels:
            edit += ["--remove-label", label]
    if stage == "escalated":
        edit += ["--add-label", "needs-human"]
    edit += repo_args(args)
    gh(edit)
    sync_project(
        args.number,
        status=config["status"],
        clear_agent=True,
        clear_branch=True,
    )
    if args.note:
        gh(
            [
                "issue",
                "comment",
                str(args.number),
                "--body",
                f"stage: {stage} — {args.note}",
                *repo_args(args),
            ]
        )
    if args.json:
        print(
            json.dumps(
                {"number": args.number, "stage": stage, "label": config["to"]},
                ensure_ascii=False,
            )
        )
    else:
        print(f"#{args.number}: {config['to']}")
    return 0


def cmd_release(args: argparse.Namespace) -> int:
    issue = issue_view(args, args.number)
    labels = labels_of(issue)
    edit = ["issue", "edit", str(args.number)]
    for label in CLAIM_LABELS:
        if label in labels:
            edit += ["--remove-label", label]
    state = state_of(labels)
    keep = {
        "state:review",
        "state:fix",
        "state:approved",
        "state:epic-final",
        "state:rework",
        "state:escalated",
    }
    if state not in keep and "state:ready" not in labels:
        edit += ["--add-label", "state:ready"]
        if "state:triage" in labels:
            edit += ["--remove-label", "state:triage"]
        state = "state:ready"
    remove_assignees(edit, [a["login"] for a in issue.get("assignees", [])])
    edit += repo_args(args)
    if len(edit) > 3:
        gh(edit)
    status = {
        "state:review": "Review",
        "state:approved": "Review",
        "state:epic-final": "Review",
        "state:fix": "In Progress",
        "state:escalated": "In Progress",
        "state:rework": "In Progress",
    }.get(state, "Ready")
    sync_project(
        args.number,
        status=status,
        clear_agent=True,
        clear_branch=True,
    )
    print(f"Отпустил #{args.number}, state: {state}")
    return 0


def cmd_block(args: argparse.Namespace) -> int:
    issue = issue_view(args, args.number)
    labels = labels_of(issue)
    numbers = parse_depends(args.by)
    if not numbers:
        raise CliError("BY пустой: перечисли номера блокеров через запятую.")
    had_claim = any(label in labels for label in CLAIM_LABELS)
    edit = [
        "issue",
        "edit",
        str(args.number),
        "--add-blocked-by",
        ",".join(str(n) for n in numbers),
    ]
    for label in CLAIM_LABELS:
        if label in labels:
            edit += ["--remove-label", label]
    edit = remove_assignees(edit, [a["login"] for a in issue.get("assignees", [])])
    edit += repo_args(args)
    gh(edit)
    if had_claim:
        post_release(args, args.number, "blocked")
    note = f" — {args.note}" if args.note else ""
    deps = ", ".join(f"#{n}" for n in numbers)
    print(f"#{args.number} заблокирован: {deps}{note}")
    return 0


def human_message(note: str | None, fallback: str) -> str:
    return (note or "").strip() or fallback


def post_human_note(args: argparse.Namespace, number: int, message: str, *, pr: bool) -> None:
    # Причина пишется до метки: notify-human читает её и цитирует человеку.
    gh(
        [
            "pr" if pr else "issue",
            "comment",
            str(number),
            "--body",
            f"human: {iso(utc_now())} — {message}",
            *repo_args(args),
        ]
    )


def cmd_human(args: argparse.Namespace) -> int:
    issue = issue_view(args, args.number)
    labels = labels_of(issue)
    assignees = [a["login"] for a in issue.get("assignees", [])]
    message = human_message(args.note, "посмотри задачу — нужно твоё решение.")
    post_human_note(args, args.number, message, pr=False)
    edit = ["issue", "edit", str(args.number), "--add-label", "needs-human"]
    state = state_of(labels)
    keep = {
        "state:review",
        "state:fix",
        "state:approved",
        "state:epic-final",
        "state:rework",
        "state:escalated",
    }
    for label in CLAIM_LABELS:
        if label in labels:
            edit += ["--remove-label", label]
    if state not in keep:
        for label in ("state:ready", "state:triage"):
            if label in labels:
                edit += ["--remove-label", label]
        edit += ["--add-label", "state:triage"]
    remove_assignees(edit, assignees)
    edit += repo_args(args)
    gh(edit)
    # Отдельный вызов: снятие и назначение человека дают новое уведомление на почту.
    gh(["issue", "edit", str(args.number), "--add-assignee", DEFAULT_HUMAN, *repo_args(args)])
    post_release(args, args.number, "human")
    sync_project(args.number, status="Todo", clear_agent=True, clear_branch=True)
    print(f"#{args.number}: нужен человек, назначен {DEFAULT_HUMAN} — {message}")
    return 0


def cmd_pr_human(args: argparse.Namespace) -> int:
    message = human_message(args.note, "посмотри PR — нужно твоё решение.")
    post_human_note(args, args.number, message, pr=True)
    gh(
        [
            "pr",
            "edit",
            str(args.number),
            "--add-assignee",
            DEFAULT_HUMAN,
            "--add-label",
            "needs-human",
            *repo_args(args),
        ]
    )
    print(f"#{args.number}: PR передан человеку, назначен {DEFAULT_HUMAN} — {message}")
    return 0


def related_prs(args: argparse.Namespace, number: int) -> list[int]:
    prs = gh_json(
        [
            "pr",
            "list",
            "--state",
            "open",
            "--limit",
            "100",
            "--json",
            "number,body,headRefName",
            *repo_args(args),
        ]
    ) or []
    return [pr["number"] for pr in prs if pr_refs_issue(pr, number)]


def clear_pr_human(args: argparse.Namespace, pr_number: int) -> None:
    pr = gh_json(
        ["pr", "view", str(pr_number), "--json", "labels,assignees", *repo_args(args)]
    ) or {}
    labels = [label["name"] for label in pr.get("labels", [])]
    assignees = [a["login"] for a in pr.get("assignees", [])]
    edit = ["pr", "edit", str(pr_number)]
    if "needs-human" in labels:
        edit += ["--remove-label", "needs-human"]
    remove_assignees(edit, assignees)
    if len(edit) > 3:
        gh(edit + repo_args(args))


def cmd_resume(args: argparse.Namespace) -> int:
    issue = issue_view(args, args.number)
    labels = labels_of(issue)
    edit = ["issue", "edit", str(args.number)]
    if "needs-human" in labels:
        edit += ["--remove-label", "needs-human"]
    if "state:review" in labels:
        status = "Review"
    elif "kind:epic" in labels:
        if "state:triage" not in labels:
            edit += ["--add-label", "state:triage"]
        for label in ("state:ready", "state:review", *CLAIM_LABELS):
            if label in labels:
                edit += ["--remove-label", label]
        status = "Todo"
    else:
        if "state:ready" not in labels:
            edit += ["--add-label", "state:ready"]
        for label in ("state:triage", *CLAIM_LABELS):
            if label in labels:
                edit += ["--remove-label", label]
        status = "Ready"
    remove_assignees(edit, [a["login"] for a in issue.get("assignees", [])])
    has_changes = len(edit) > 3
    edit += repo_args(args)
    if has_changes:
        gh(edit)
    cleared = related_prs(args, args.number)
    for pr_number in cleared:
        clear_pr_human(args, pr_number)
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
    if cleared:
        print(f"  снят needs-human/assignee с PR: {', '.join(f'#{n}' for n in cleared)}")
    return 0


def cmd_done(args: argparse.Namespace) -> int:
    issue = issue_view(args, args.number)
    labels = labels_of(issue)
    edit = ["issue", "edit", str(args.number)]
    for label in STATE_LABELS + CLAIM_LABELS + ["needs-human"]:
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


STATE_STATUS = {
    "state:triage": "Todo",
    "state:ready": "Ready",
    "state:review": "Review",
}


def cmd_project_sync(args: argparse.Namespace) -> int:
    """Make the Project a view of the issues: items and fields from the body."""
    issues = issue_list(args, [])
    rows = []
    for issue in issues:
        task = task_from_issue(issue)
        status = "In Progress" if task["claim"] else STATE_STATUS.get(task["state"], "Todo")
        rows.append((task, status))
    if not args.apply:
        for task, status in rows:
            kind = "epic" if task["is_epic"] else "task"
            print(
                f"  #{task['number']} [{kind}] {status} "
                f"size={task['size']} area={task['area']} "
                f"priority={task['priority'] or '-'} {task['title']}"
            )
        print(f"Dry-run. Применить: python agents/task.py project-sync --apply (записей: {len(rows)})")
        return 0
    for task, status in rows:
        sync_project(
            task["number"],
            status=status,
            size=task["size"],
            area=task["area"],
            priority=task["priority"],
            clear_priority=not task["is_epic"],
            ensure=True,
        )
    print(f"Project синхронизирован: {len(rows)} записей")
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    issues = issue_list(args, [])
    counts = {label: 0 for label in STATE_LABELS}
    for issue in issues:
        state = state_of(labels_of(issue))
        if state in counts:
            counts[state] += 1

    rows = []
    epics = []
    for issue in issues:
        task = task_from_issue(issue)
        if task["is_epic"]:
            epics.append({"number": issue["number"], "title": issue["title"]})
            continue
        role = task["claim"]
        if not role:
            continue
        updated = parse_dt(issue.get("updatedAt", ""))
        age = utc_now() - updated if updated else None
        ttl_hours = CLAIM_TTL_HOURS.get(f"claim:{role}", 12)
        row = {
            "number": issue["number"],
            "title": issue["title"],
            "state": task["state"],
            "role": role,
            "assignees": [a["login"] for a in issue.get("assignees", [])],
            "age_minutes": int(age.total_seconds() // 60) if age else None,
            "stale": bool(age and age > timedelta(hours=ttl_hours)),
            "scope": task["scope_paths"],
            "review_rounds": task["verdict"]["rounds"],
            "epic": task["epic"],
        }
        rows.append(row)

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
        "epics": epics,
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
        who = ", ".join(row["assignees"]) or "-"
        rounds = f" changes={row['review_rounds']}" if row["review_rounds"] else ""
        print(
            f"  #{row['number']} {row['role']} {age} {who}{flag}{rounds} "
            f"[{row['state']}] {row['title']}"
        )
    for epic in epics:
        print(f"  epic #{epic['number']} {epic['title']}")
    for left, right in overlaps:
        print(f"  scope overlap: #{left} ↔ #{right}")
    return 0


def cmd_stale(args: argparse.Namespace) -> int:
    """Release claims that have no activity for their role TTL."""
    issues = issue_list(args, [])
    prs = gh_json(
        [
            "pr",
            "list",
            "--state",
            "open",
            "--limit",
            "200",
            "--json",
            "number,body,headRefName,updatedAt",
            *repo_args(args),
        ]
    ) or []
    actions = []
    for issue in issues:
        role = claim_role(labels_of(issue))
        if not role:
            continue
        last = parse_dt(issue.get("updatedAt", ""))
        for pr in prs:
            if pr_refs_issue(pr, issue["number"]):
                at = parse_dt(pr.get("updatedAt", ""))
                if at and (last is None or at > last):
                    last = at
        if last is None:
            continue
        ttl = timedelta(hours=CLAIM_TTL_HOURS.get(f"claim:{role}", 12))
        age = utc_now() - last
        if age <= ttl:
            continue
        actions.append((issue, role, last, age))
    if not actions:
        print("Протухших claims нет.")
        return 0
    for issue, role, last, age in actions:
        print(
            f"  #{issue['number']} claim:{role} без активности "
            f"{int(age.total_seconds() // 3600)}ч (последняя {iso(last)})"
        )
    if not args.apply:
        print("Dry-run. Применить: python agents/task.py stale --apply")
        return 0
    for issue, role, last, _age in actions:
        labels = labels_of(issue)
        edit = ["issue", "edit", str(issue["number"])]
        for label in CLAIM_LABELS:
            if label in labels:
                edit += ["--remove-label", label]
        has_state = any(label in STATE_LABELS for label in labels)
        if "kind:epic" not in labels and not has_state:
            edit += ["--add-label", "state:ready"]
            if "state:triage" in labels:
                edit += ["--remove-label", "state:triage"]
        remove_assignees(edit, [a["login"] for a in issue.get("assignees", [])])
        edit += repo_args(args)
        gh(edit)
        gh(
            [
                "issue",
                "comment",
                str(issue["number"]),
                "--body",
                f"released: stale claim:{role}, последняя активность {iso(last)}",
                *repo_args(args),
            ]
        )
        sync_project(
            issue["number"],
            status="Review" if "state:review" in labels else "Ready",
            clear_agent=True,
            clear_branch=True,
        )
    print(f"Снято claim: {len(actions)}")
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
        print(f"у эпика #{args.number} нет открытых подзадач (native parent).")
        return 0
    for task in kids:
        print(render_task(task))
    return 0


def api_repo(args: argparse.Namespace) -> str:
    return getattr(args, "repo", None) or "{owner}/{repo}"


def table_comment(args: argparse.Namespace, comments: list[dict]) -> dict | None:
    marker = dispatch_table_marker(args.number)
    return next(
        (comment for comment in comments if marker in (comment.get("body") or "")),
        None,
    )


def epic_children(args: argparse.Namespace, epic: int) -> list[dict]:
    kids = []
    fields = "number,title,body,labels,assignees,url,updatedAt,state,comments,blockedBy,parent"
    for state in ("open", "closed"):
        cmd = [
            "issue",
            "list",
            "--state",
            state,
            "--limit",
            "200",
            "--json",
            fields,
            *repo_args(args),
        ]
        for issue in gh_json(cmd) or []:
            task = task_from_issue(issue)
            if task["epic"] == epic:
                kids.append(task)
    kids.sort(key=sort_key)
    return kids


def open_prs(args: argparse.Namespace) -> list[dict]:
    return (
        gh_json(
            [
                "pr",
                "list",
                "--state",
                "open",
                "--limit",
                "200",
                "--json",
                "number,body,headRefName",
                *repo_args(args),
            ]
        )
        or []
    )


def write_table(args: argparse.Namespace, body: str) -> dict:
    content = dispatch_table_body(args.number, body)
    repo = api_repo(args)
    comments = gh_json(["api", f"repos/{repo}/issues/{args.number}/comments", "--paginate"]) or []
    target = table_comment(args, comments)
    if target:
        created = False
        url = target.get("html_url")
        if (target.get("body") or "") != content:
            updated = gh_json(
                [
                    "api",
                    "-X",
                    "PATCH",
                    f"repos/{repo}/issues/comments/{target['id']}",
                    "-f",
                    f"body={content}",
                ]
            )
            url = (updated or {}).get("html_url") or url
    else:
        created = True
        response = gh_json(
            [
                "api",
                f"repos/{repo}/issues/{args.number}/comments",
                "-f",
                f"body={content}",
            ]
        )
        url = (response or {}).get("html_url")
    return {"number": args.number, "created": created, "url": url}


def cmd_table(args: argparse.Namespace) -> int:
    if args.auto:
        repo = api_repo(args)
        comments = (
            gh_json(["api", f"repos/{repo}/issues/{args.number}/comments", "--paginate"]) or []
        )
        target = table_comment(args, comments)
        notes = parse_table_notes(extract_inner_table((target or {}).get("body") or ""))
        body = render_table(epic_children(args, args.number), notes, open_prs(args))
    elif args.body_file:
        body = Path(args.body_file).read_text(encoding="utf-8")
    elif args.body is not None:
        body = args.body
    else:
        body = sys.stdin.read()
    if not body.strip():
        raise CliError("Пустая таблица: передай --auto, --body или --body-file.")
    payload = write_table(args, body)
    if args.json:
        print(json.dumps(payload, ensure_ascii=False))
        return 0
    action = "создана" if payload["created"] else "обновлена"
    print(f"таблица эпика #{args.number} {action}: {payload['url'] or '-'}")
    return 0


def cmd_note(args: argparse.Namespace) -> int:
    repo = api_repo(args)
    comments = gh_json(["api", f"repos/{repo}/issues/{args.number}/comments", "--paginate"]) or []
    target = table_comment(args, comments)
    if not target:
        raise CliError(
            f"таблица эпика #{args.number} не найдена; сначала python agents/task.py table {args.number} --auto"
        )
    inner = extract_inner_table(target.get("body") or "")
    updated, found = update_table_note(inner, args.issue, args.note)
    if not found:
        raise CliError(f"#{args.issue} нет в таблице эпика #{args.number}")
    content = dispatch_table_body(args.number, updated)
    url = target.get("html_url")
    if content != (target.get("body") or ""):
        response = gh_json(
            [
                "api",
                "-X",
                "PATCH",
                f"repos/{repo}/issues/comments/{target['id']}",
                "-f",
                f"body={content}",
            ]
        )
        url = (response or {}).get("html_url") or url
    payload = {"number": args.number, "issue": args.issue, "note": args.note, "url": url}
    if args.json:
        print(json.dumps(payload, ensure_ascii=False))
        return 0
    print(f"заметка #{args.issue} в таблице эпика #{args.number} обновлена: {url or '-'}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=f"{PROJECT} agent task CLI")
    parser.add_argument("--repo", help="OWNER/REPO, если команда запускается вне репозитория")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("ready", help="список задач для захвата")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_ready)

    p = sub.add_parser("show", help="показать контракт задачи")
    p.add_argument("number", type=int)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_show)

    p = sub.add_parser("promote", help="выставить state:ready и обновить поля Project")
    p.add_argument("number", type=int)
    p.set_defaults(func=cmd_promote)

    p = sub.add_parser("claim", help="взять задачу")
    p.add_argument("number", type=int)
    p.add_argument(
        "--role",
        choices=["author", "fixer", "reviewer"],
        default="author",
        help="кто берёт: метка claim:<role>",
    )
    p.add_argument("--agent", help="имя агента для Project Agent")
    p.add_argument("--branch", help="имя ветки (по умолчанию <N>/<slug>)")
    p.add_argument("--force", action="store_true")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_claim)

    p = sub.add_parser("stage", help="перевести задачу в следующий stage")
    p.add_argument("number", type=int)
    p.add_argument("stage", choices=list(STAGES))
    p.add_argument("--note", help="комментарий к переходу")
    p.add_argument("--force", action="store_true")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_stage)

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

    p = sub.add_parser("pr-human", help="позвать человека в PR")
    p.add_argument("number", type=int)
    p.add_argument("--note")
    p.set_defaults(func=cmd_pr_human)

    p = sub.add_parser("resume", help="вернуть задачу после ответа человека")
    p.add_argument("number", type=int)
    p.add_argument("--note")
    p.set_defaults(func=cmd_resume)

    p = sub.add_parser("done", help="закрыть задачу в Project после merge")
    p.add_argument("number", type=int)
    p.set_defaults(func=cmd_done)

    p = sub.add_parser("status", help="сводка состояний, claim, Scope и раундов")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_status)

    p = sub.add_parser("stale", help="снять claims без активности дольше TTL")
    p.add_argument("--apply", action="store_true")
    p.set_defaults(func=cmd_stale)

    p = sub.add_parser("project-sync", help="добавить открытые issues в Project и выставить поля")
    p.add_argument("--apply", action="store_true")
    p.set_defaults(func=cmd_project_sync)

    p = sub.add_parser("children", help="открытые подзадачи эпика (native parent)")
    p.add_argument("number", type=int)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_children)

    p = sub.add_parser("table", help="создать или обновить таблицу эпика комментарием")
    p.add_argument("number", type=int)
    p.add_argument("--auto", action="store_true", help="построить таблицу из детей эпика")
    p.add_argument("--body", help="markdown таблицы")
    p.add_argument("--body-file", help="файл с markdown таблицы")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_table)

    p = sub.add_parser("note", help="обновить заметку одной строки таблицы эпика")
    p.add_argument("number", type=int, help="эпик")
    p.add_argument("--issue", type=int, required=True, help="ребёнок эпика")
    p.add_argument("--note", required=True, help="текст заметки")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_note)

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
