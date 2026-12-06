#!/usr/bin/env python3
"""Validates that a pull request follows the agent task contract.

Runs from a *trusted* checkout of the base branch (see
``.github/workflows/pr-guard.yml``) so a PR cannot weaken the guard by editing
this file in the same pull request.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from fnmatch import fnmatch

try:
    from common import allowed, labels_of, parse_scope, parse_sections
except ImportError:  # pragma: no cover - module style invocation
    from agents.common import allowed, labels_of, parse_scope, parse_sections

try:
    from config import (
        BUILD_ARTIFACTS,
        DEFAULT_BRANCH,
        PROTECTED_PATHS,
        PROTECTED_PREFIXES,
        VISUAL_PROOF_REQUIRED_FOR,
    )
except ImportError:  # pragma: no cover - module style invocation
    from agents.config import (
        BUILD_ARTIFACTS,
        DEFAULT_BRANCH,
        PROTECTED_PATHS,
        PROTECTED_PREFIXES,
        VISUAL_PROOF_REQUIRED_FOR,
    )

ALLOWED_STATES = {"state:ready", "state:claimed", "state:review"}
REQUIRED_SECTIONS = ("goal", "context", "scope", "acceptance criteria", "visual proof", "verify")

ASSET_SUFFIXES = (
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".bmp", ".tiff",
    ".zip", ".7z", ".tar", ".gz", ".tgz", ".exe", ".dll", ".so", ".dylib",
    ".bin", ".dat", ".woff", ".woff2", ".ttf", ".otf", ".pdf",
    ".mp3", ".ogg", ".wav", ".mp4", ".webm",
)

SECRET_PATTERNS = (
    ("private key", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA |PGP )?PRIVATE KEY-----")),
    ("AWS access key", re.compile(r"AKIA[0-9A-Z]{16}")),
    ("GitHub token", re.compile(r"gh[pousr]_[A-Za-z0-9]{30,}")),
    ("GitHub fine-grained token", re.compile(r"github_pat_[A-Za-z0-9_]{20,}")),
    ("OpenAI key", re.compile(r"sk-[A-Za-z0-9]{20,}")),
    ("Slack token", re.compile(r"xox[baprs]-[A-Za-z0-9-]{10,}")),
    ("credential assignment", re.compile(
        r"(?i)(?:api[_-]?key|secret|token|password)\s*[:=]\s*['\"][^'\"]{20,}['\"]"
    )),
)


def run(cmd: list[str]) -> str:
    proc = subprocess.run(cmd, text=True, encoding="utf-8", errors="replace", capture_output=True)
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "").strip()
        raise RuntimeError(f"{' '.join(cmd)} failed: {detail}")
    return proc.stdout.strip()


def branch_issue(branch: str) -> int | None:
    match = re.match(r"^(?:agent/)?(\d+)[/-].+$", branch or "")
    return int(match.group(1)) if match else None


def linked_issue(body: str) -> int | None:
    match = re.search(
        r"(?im)\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?)\s*#(\d+)", body or ""
    )
    return int(match.group(1)) if match else None


def is_protected(path: str) -> bool:
    return path in PROTECTED_PATHS or path.startswith(PROTECTED_PREFIXES)


def changed_entries(base: str) -> list[tuple[str, str]]:
    out = run(["git", "diff", "--name-status", f"origin/{base}...HEAD"])
    entries: list[tuple[str, str]] = []
    for line in out.splitlines():
        if not line.strip():
            continue
        parts = line.split("\t")
        status = parts[0][0]
        if status in ("R", "C") and len(parts) >= 3:
            entries.append((status, parts[1]))
            entries.append((status, parts[2]))
        else:
            entries.append((status, parts[-1]))
    return entries


def added_assets(entries: list[tuple[str, str]]) -> list[str]:
    errors = []
    for status, path in entries:
        if status != "A":
            continue
        lowered = path.lower()
        if lowered.endswith(ASSET_SUFFIXES):
            errors.append(f"Добавлен внешний ассет: `{path}`")
    return errors


def scan_secrets(diff_text: str) -> list[str]:
    errors = []
    for line in diff_text.splitlines():
        if not line.startswith("+") or line.startswith("+++"):
            continue
        for name, pattern in SECRET_PATTERNS:
            if pattern.search(line):
                errors.append(f"Похоже на секрет в diff ({name}); значение не выводится.")
                break
    return errors


def matches_any(path: str, patterns: tuple[str, ...]) -> bool:
    for pattern in patterns:
        base = pattern.rstrip("/")
        if path == base or path.startswith(base + "/"):
            return True
        if fnmatch(path, pattern) or fnmatch(path, base + "/**"):
            return True
    return False


def is_build_artifact(path: str) -> bool:
    return matches_any(path, BUILD_ARTIFACTS)


def none_violations(proof: str, entries: list[tuple[str, str]]) -> list[str]:
    """Reject ``Visual proof: none`` for changes that have a visible artifact.

    ``none`` is only honest when there is nothing to show. Source and asset
    changes always have something to visualize, so they must use ``visual`` or
    belong to an epic (``covered by epic #N``). Paths are configured in
    ``pipeline.config.json``.
    """
    first = (proof or "").strip().lstrip("`*_ ").lower()
    if not first.startswith("none"):
        return []
    errors = []
    for _status, path in entries:
        if matches_any(path, VISUAL_PROOF_REQUIRED_FOR):
            errors.append(f"`Visual proof: none` при изменении кода/ассета: `{path}`")
    return errors


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except AttributeError:
        pass

    body = os.environ.get("PR_BODY", "")
    branch = os.environ.get("PR_BRANCH", "")
    base = os.environ.get("BASE", DEFAULT_BRANCH)
    number = os.environ.get("PR_NUMBER", "")

    failures: list[str] = []
    warnings: list[str] = []

    issue_number = linked_issue(body)
    if issue_number is None:
        print("::error::В PR нет ссылки `Closes #<issue>`. Issue — контракт задачи.")
        return 1

    branch_number = branch_issue(branch)
    if branch_number != issue_number:
        failures.append(
            f"Ветка `{branch}` не соответствует issue #{issue_number}: нужна `{issue_number}/<slug>`."
        )

    try:
        issue = json.loads(
            run(["gh", "issue", "view", str(issue_number), "--json", "body,labels,state,title"])
        )
    except RuntimeError as exc:
        print(f"::error::Не удалось прочитать issue #{issue_number}: {exc}")
        return 1

    issue_labels = set(labels_of(issue))
    sections = parse_sections(issue.get("body", ""))

    for name in REQUIRED_SECTIONS:
        if not sections.get(name):
            failures.append(f"В issue #{issue_number} пустое поле `{name}`.")

    if not (issue_labels & ALLOWED_STATES):
        failures.append(
            f"Issue #{issue_number} не в работе: нет state:ready/claimed/review "
            f"(сейчас {sorted(issue_labels)})."
        )
    if "needs-human" in issue_labels:
        warnings.append(f"Issue #{issue_number} помечен needs-human.")

    scope = parse_scope(sections.get("scope", ""))
    if not scope:
        failures.append(f"В issue #{issue_number} не удалось разобрать Scope.")

    entries: list[tuple[str, str]] = []
    if scope:
        try:
            entries = changed_entries(base)
        except RuntimeError as exc:
            failures.append(f"Не удалось получить diff: {exc}")

    scope_failures: list[str] = []
    protected_failures: list[str] = []
    asset_failures: list[str] = []
    for _status, path in entries:
        if is_build_artifact(path):
            failures.append(f"В diff попал артефакт сборки: {path}")
            continue
        if not allowed(path, scope):
            scope_failures.append(f"Файл вне Scope: `{path}`")
        if is_protected(path):
            protected_failures.append(f"Изменён защищённый файл пайплайна: `{path}`")
    asset_failures = added_assets(entries)
    proof_failures = none_violations(sections.get("visual proof", ""), entries)

    try:
        diff_text = run(["git", "diff", f"origin/{base}...HEAD"])
    except RuntimeError:
        diff_text = ""
    secret_failures = scan_secrets(diff_text)

    override = False
    if number:
        try:
            pr = json.loads(run(["gh", "pr", "view", number, "--json", "labels"]))
            pr_labels = set(labels_of(pr))
            override = "scope:override" in pr_labels
        except RuntimeError:
            pass

    if override:
        warnings.append("Включён scope:override — Scope и защищённые пути проверены вручную.")
        warnings.extend(scope_failures)
        warnings.extend(protected_failures)
        warnings.extend(asset_failures)
    else:
        failures.extend(scope_failures)
        failures.extend(protected_failures)
        failures.extend(asset_failures)

    failures.extend(secret_failures)
    failures.extend(proof_failures)

    for message in warnings:
        print(f"::warning::{message}")
    for message in failures:
        print(f"::error::{message}")

    if failures:
        print(f"\nPR guard: {len(failures)} ошибок.")
        return 1

    print(f"PR guard: ok, issue #{issue_number}, изменено файлов: {len(entries)}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
