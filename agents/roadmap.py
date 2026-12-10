#!/usr/bin/env python3
"""Render the roadmap status block from epics and their children.

The roadmap is one file: the plan (MVP boundary, constraints, risks) is written
by hand, and the status block between ``<!-- roadmap:begin -->`` and
``<!-- roadmap:end -->`` is generated from GitHub issues. Status is derived from
the data, not stored in a separate field:

- ``план``       — the epic has no children yet;
- ``расписан``   — children exist and none is closed or claimed;
- ``в работе``   — a child is closed, claimed or in review;
- ``приёмка``    — all children are closed, the epic itself is open;
- ``готов``      — the epic is closed.

Waves come from native ``blockedBy`` relations only. Scope conflicts are reported but do not
order the epics: two epics touching the same paths cannot run in parallel, the direction is
chosen by the planner.

Usage:
    python agents/roadmap.py                 # print the block
    python agents/roadmap.py --update        # rewrite the block in agents/roadmap.md
    python agents/roadmap.py --check         # fail when the block is stale
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from agents.common import (  # noqa: E402
    AREAS,
    PRIORITIES,
    PRIORITY_ORDER,
    SIZES,
    claim_label,
    choice_from_sections,
    label_value,
    labels_of,
    parse_scope,
    parse_sections,
    paths_overlap,
    section,
    state_of,
)

MARK_BEGIN = "<!-- roadmap:begin -->"
MARK_END = "<!-- roadmap:end -->"
DEFAULT_PATH = ROOT / "agents" / "roadmap.md"
# Epic size in agent sessions; used for the critical path only.
POINTS = {"S": 1, "M": 2, "L": 3}
ACTIVE_STATES = ("state:review",)


def gh_json(args: list[str]) -> list[dict]:
    proc = subprocess.run(
        ["gh", *args],
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=True,
    )
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "").strip()
        raise RuntimeError(f"gh {' '.join(args)} failed: {detail}")
    return json.loads(proc.stdout or "[]")


def fetch_issues() -> list[dict]:
    return gh_json(
        [
            "issue",
            "list",
            "--state",
            "all",
            "--limit",
            "1000",
            "--json",
            "number,title,body,state,labels,url,parent,blockedBy",
        ]
    )


def blocked_numbers(issue: dict) -> list[int]:
    nodes = (issue.get("blockedBy") or {}).get("nodes") or []
    return sorted(node["number"] for node in nodes)


def parent_number(issue: dict) -> int | None:
    parent = issue.get("parent") or {}
    return parent.get("number")


def one_line(text: str) -> str:
    """First meaningful line, without markdown noise, for a table cell."""
    for line in (text or "").splitlines():
        value = re.sub(r"^[\s#>*+\-]+", "", line).strip()
        if value:
            return re.sub(r"[`*_\[\]()]", "", value)
    return ""


def collect(issues: list[dict]) -> tuple[list[dict], dict[int, list[dict]]]:
    epics: list[dict] = []
    children: dict[int, list[dict]] = {}
    for issue in issues:
        labels = labels_of(issue)
        body = issue.get("body") or ""
        if "kind:epic" in labels:
            sections = parse_sections(body)
            epics.append(
                {
                    "number": issue["number"],
                    "title": re.sub(
                        r"^(?:\[EPIC\]|epic:)\s*", "", issue["title"], flags=re.I
                    ).strip(),
                    "url": issue.get("url") or "",
                    "closed": issue.get("state") == "CLOSED",
                    "size": label_value(labels, "size:")
                    or choice_from_sections(sections, ("Size", "Размер"), SIZES, "M"),
                    "priority": label_value(labels, "priority:")
                    or choice_from_sections(
                        sections, ("Priority", "Приоритет"), PRIORITIES, "P2"
                    ),
                    "area": label_value(labels, "area:")
                    or choice_from_sections(sections, ("Area", "Область"), AREAS, "?"),
                    "demo": one_line(section(sections, "Demo", "Демо"))
                    or one_line(section(sections, "Goal", "Цель")),
                    "scope": parse_scope(section(sections, "Scope", "Границы")),
                    "depends_on": blocked_numbers(issue),
                }
            )
            continue
        parent = parent_number(issue)
        if parent is not None:
            children.setdefault(parent, []).append(
                {
                    "number": issue["number"],
                    "closed": issue.get("state") == "CLOSED",
                    "state": state_of(labels),
                    "claimed": claim_label(labels) is not None,
                    "scope": parse_scope(section(parse_sections(body), "Scope", "Границы")),
                }
            )
    return epics, children


def status_of(epic: dict, kids: list[dict]) -> str:
    if epic["closed"]:
        return "готов"
    if not kids:
        return "план"
    if all(kid["closed"] for kid in kids):
        return "приёмка"
    if any(kid["closed"] for kid in kids) or any(
        kid["state"] in ACTIVE_STATES or kid.get("claimed") for kid in kids
    ):
        return "в работе"
    return "расписан"


def assign_waves(epics: list[dict]) -> dict[int, int]:
    """Longest-path wave over open epics; dependencies are the only edges."""
    open_by_number = {epic["number"]: epic for epic in epics if not epic["closed"]}
    waves: dict[int, int] = {}

    def calc(number: int, stack: frozenset[int] = frozenset()) -> int:
        if number in waves:
            return waves[number]
        if number in stack:  # cycle: break it instead of hanging
            return 1
        deps = [
            dep
            for dep in open_by_number[number]["depends_on"]
            if dep in open_by_number
        ]
        wave = 1 + max((calc(dep, stack | {number}) for dep in deps), default=0) if deps else 1
        waves[number] = wave
        return wave

    for number in open_by_number:
        calc(number)
    return waves


def frontier(epics: list[dict]) -> list[dict]:
    open_by_number = {epic["number"]: epic for epic in epics if not epic["closed"]}
    return [
        epic
        for epic in open_by_number.values()
        if not [dep for dep in epic["depends_on"] if dep in open_by_number]
    ]


def scope_of(epic: dict, kids: list[dict]) -> list[str]:
    scope = list(epic["scope"])
    for kid in kids:
        scope.extend(kid["scope"])
    return scope


def shared_path(left: list[str], right: list[str]) -> str:
    """The common prefix that makes two scopes overlap, empty when disjoint."""
    for first in left:
        for second in right:
            if first == second or first.startswith(second + "/"):
                return second
            if second.startswith(first + "/"):
                return first
    return ""


def conflicts(
    epics: list[dict], children: dict[int, list[dict]]
) -> list[tuple[dict, dict, str]]:
    candidates = frontier(epics)
    found: list[tuple[dict, dict, str]] = []
    for index, left in enumerate(candidates):
        left_scope = scope_of(left, children.get(left["number"], []))
        for right in candidates[index + 1 :]:
            right_scope = scope_of(right, children.get(right["number"], []))
            if not paths_overlap(left_scope, right_scope):
                continue
            shared = shared_path(left_scope, right_scope)
            # A shared root file (pyproject.toml, requirements.txt) is a one-line rebase, not
            # a reason to serialize two epics. Only directory scopes count.
            if "/" not in shared:
                continue
            found.append((left, right, shared))
    return found


def critical_path(epics: list[dict]) -> list[int]:
    open_by_number = {epic["number"]: epic for epic in epics if not epic["closed"]}
    best: dict[int, tuple[int, list[int]]] = {}

    def walk(number: int, stack: frozenset[int] = frozenset()) -> tuple[int, list[int]]:
        if number in best:
            return best[number]
        if number in stack:  # cycle: stop here
            return 0, [number]
        deps = [
            dep for dep in open_by_number[number]["depends_on"] if dep in open_by_number
        ]
        if deps:
            score, chain = max(
                (walk(dep, stack | {number}) for dep in deps), key=lambda item: item[0]
            )
        else:
            score, chain = 0, []
        result = (score + POINTS.get(open_by_number[number]["size"], 2), chain + [number])
        best[number] = result
        return result

    if not open_by_number:
        return []
    return max((walk(number) for number in open_by_number), key=lambda item: item[0])[1]


def link(epic: dict) -> str:
    return f"[#{epic['number']}]({epic['url']})" if epic["url"] else f"#{epic['number']}"


def cell(text: str) -> str:
    return " ".join((text or "").split()).replace("|", "\\|")


def short(text: str, limit: int = 90) -> str:
    value = cell(text)
    return value if len(value) <= limit else value[: limit - 1].rstrip() + "…"


def render(epics: list[dict], children: dict[int, list[dict]], today: str | None = None) -> str:
    waves = assign_waves(epics)
    by_number = {epic["number"]: epic for epic in epics}
    lines = [f"Обновлено: {today or date.today().isoformat()}", ""]

    ready = frontier(epics)
    lines.append("### Фронт работ")
    lines.append("")
    if ready:
        lines.append(
            "- **Сейчас:** "
            + ", ".join(f"{link(epic)} {epic['area']}" for epic in ready)
        )
    else:
        lines.append("- **Сейчас:** нет — все эпики закрыты или заблокированы")

    blocked = [
        epic
        for epic in epics
        if not epic["closed"] and epic["number"] not in {item["number"] for item in ready}
    ]
    if blocked:
        parts = []
        for epic in blocked:
            deps = ", ".join(
                f"#{dep}" for dep in epic["depends_on"] if dep in by_number
            )
            parts.append(f"{link(epic)} ждёт {deps}")
        lines.append("- **Заблокировано:** " + "; ".join(parts))

    pairs = conflicts(epics, children)
    if pairs:
        parts = [
            f"{link(left)} ↔ {link(right)}"
            + (f" — общий `{shared}`" if shared else "")
            for left, right, shared in pairs
        ]
        lines.append("- **Не параллельно:** " + "; ".join(parts))

    chain = critical_path(epics)
    if len(chain) > 1:
        lines.append("- **Критический путь:** " + " → ".join(f"#{number}" for number in chain))

    lines.append("")
    lines.append("### Эпики")
    lines.append("")
    lines.append("| эпик | демо | Size | зависит от | волна | статус | задачи |")
    lines.append("|---|---|---|---|---|---|---|")
    open_epics = sorted(
        (epic for epic in epics if not epic["closed"]),
        key=lambda epic: (
            waves.get(epic["number"], 0),
            PRIORITY_ORDER.get(epic["priority"], 9),
            epic["number"],
        ),
    )
    closed_epics = sorted(
        (epic for epic in epics if epic["closed"]), key=lambda epic: epic["number"], reverse=True
    )
    for epic in open_epics + closed_epics:
        kids = children.get(epic["number"], [])
        done = sum(1 for kid in kids if kid["closed"])
        deps = ", ".join(f"#{dep}" for dep in epic["depends_on"]) or "—"
        wave = str(waves[epic["number"]]) if epic["number"] in waves else "—"
        tasks = f"{done}/{len(kids)}" if kids else "—"
        lines.append(
            "| {epic} {title} | {demo} | {size} | {deps} | {wave} | {status} | {tasks} |".format(
                epic=link(epic),
                title=cell(epic["title"]),
                demo=short(epic["demo"]) or "—",
                size=epic["size"],
                deps=deps,
                wave=wave,
                status=status_of(epic, kids),
                tasks=tasks,
            )
        )
    if not epics:
        lines.append("| — | эпиков пока нет | — | — | — | — | — |")
    return "\n".join(lines)


def extract_block(text: str, path: Path) -> str:
    start = text.find(MARK_BEGIN)
    end = text.find(MARK_END)
    if start < 0 or end < 0 or end < start:
        raise SystemExit(f"roadmap: нет маркеров {MARK_BEGIN} / {MARK_END} в {path}")
    return text[start + len(MARK_BEGIN) : end]


def replace_block(text: str, block: str) -> str:
    start = text.find(MARK_BEGIN)
    end = text.find(MARK_END)
    if start < 0 or end < 0 or end < start:
        raise SystemExit("roadmap: нет маркеров, блок некуда вставлять")
    return f"{text[: start + len(MARK_BEGIN)]}\n\n{block.strip()}\n\n{text[end:]}"


def normalize(block: str) -> str:
    """Ignore the timestamp: `--check` must not fail just because a day passed."""
    lines = [
        line
        for line in block.splitlines()
        if not line.strip().lower().startswith("обновлено:")
    ]
    return "\n".join(lines).strip()


def main(argv: list[str] | None = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except AttributeError:
        pass

    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--update", action="store_true", help="переписать блок в файле")
    action.add_argument("--check", action="store_true", help="упасть, если блок устарел")
    parser.add_argument("--path", default=str(DEFAULT_PATH), help="путь к карте")
    args = parser.parse_args(argv)

    epics, children = collect(fetch_issues())
    block = render(epics, children)
    path = Path(args.path)

    if args.check:
        if not path.exists():
            print(f"roadmap: нет файла {path}")
            return 1
        current = extract_block(path.read_text(encoding="utf-8"), path)
        if normalize(current) != normalize(block):
            print("roadmap: блок статуса устарел. Обнови: python agents/roadmap.py --update")
            return 1
        print("roadmap: статус актуален")
        return 0

    if args.update:
        text = path.read_text(encoding="utf-8")
        path.write_text(replace_block(text, block), encoding="utf-8", newline="\n")
        print(f"roadmap: обновлён {path}")
        return 0

    print(block)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
