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
        REVIEWED_ASSETS,
        VISUAL_PROOF_REQUIRED_FOR,
    )
except ImportError:  # pragma: no cover - module style invocation
    from agents.config import (
        BUILD_ARTIFACTS,
        DEFAULT_BRANCH,
        PROTECTED_PATHS,
        PROTECTED_PREFIXES,
        REVIEWED_ASSETS,
        VISUAL_PROOF_REQUIRED_FOR,
    )

ALLOWED_STATES = {"state:ready", "state:review"}
REQUIRED_SECTIONS = ("goal", "context", "scope", "acceptance criteria", "visual proof", "verify")
# An epic has no Verify of its own; its coarse Scope is only read by the roadmap.
REQUIRED_EPIC_SECTIONS = ("goal", "context", "acceptance criteria", "visual proof")

ASSET_SUFFIXES = (
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".bmp", ".tiff", ".glb",
    ".zip", ".7z", ".tar", ".gz", ".tgz", ".exe", ".dll", ".so", ".dylib",
    ".bin", ".dat", ".woff", ".woff2", ".ttf", ".otf", ".pdf",
    ".mp3", ".ogg", ".wav", ".mp4", ".webm",
)

# Assets produced by a reviewed generator (tile pipeline, atlas export) are
# configured in ``pipeline.config.json`` as ``reviewed_assets``: prefixes that
# may receive new binary files without tripping the guard.
REVIEWED_ASSET_SUFFIXES = (
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".glb", ".ogg", ".wav",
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


def is_epic_branch(number: int, branch: str) -> bool:
    return re.match(rf"^epic/{number}(?:-|$)", branch or "") is not None


def linked_issue(body: str) -> int | None:
    match = re.search(
        r"(?im)\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?)\s*#(\d+)", body or ""
    )
    return int(match.group(1)) if match else None


# Scope in an issue is an expectation, not a contract: when the diff grows
# beyond it, the author explains why in the PR instead of editing the issue.
DEVIATION_HEADING = re.compile(
    r"(?im)^#{2,3}\s*(?:scope changes|изменения scope|отклонения scope)\s*$"
)
DEVIATION_EMPTY = {"", "-", "—", "–", "нет", "no", "none", "n/a"}


def deviation_reason(body: str) -> str:
    """Reason from the PR body for a diff that went beyond the expected scope."""
    match = DEVIATION_HEADING.search(body or "")
    if not match:
        return ""
    rest = (body or "")[match.end() :]
    stop = re.search(r"(?m)^#{1,3}\s", rest)
    section = rest[: stop.start()] if stop else rest
    section = re.sub(r"<!--.*?-->", "", section, flags=re.S)
    text = " ".join(section.split())
    if text.strip("`*_ -—–").lower() in DEVIATION_EMPTY:
        return ""
    return text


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


def is_reviewed_asset(path: str) -> bool:
    lowered = path.lower()
    return matches_any(lowered, REVIEWED_ASSETS) and lowered.endswith(REVIEWED_ASSET_SUFFIXES)


def added_assets(entries: list[tuple[str, str]]) -> list[str]:
    errors = []
    for status, path in entries:
        if status != "A":
            continue
        lowered = path.lower()
        if lowered.endswith(ASSET_SUFFIXES) and not is_reviewed_asset(path):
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

    try:
        issue = json.loads(
            run(["gh", "issue", "view", str(issue_number), "--json", "body,labels,state,title"])
        )
    except RuntimeError as exc:
        print(f"::error::Не удалось прочитать issue #{issue_number}: {exc}")
        return 1

    issue_labels = set(labels_of(issue))
    is_epic = "kind:epic" in issue_labels
    sections = parse_sections(issue.get("body", ""))

    if is_epic:
        warnings.append(
            "PR эпика: проверены ветка, поля, защищённые пути, ассеты и секреты; "
            "Scope детей проверяется в их PR."
        )
        if not is_epic_branch(issue_number, branch):
            failures.append(
                f"Ветка `{branch}` не соответствует эпику #{issue_number}: "
                f"нужна `epic/{issue_number}-<slug>`."
            )
    else:
        branch_number = branch_issue(branch)
        if branch_number != issue_number:
            failures.append(
                f"Ветка `{branch}` не соответствует issue #{issue_number}: нужна `{issue_number}/<slug>`."
            )

    required = REQUIRED_EPIC_SECTIONS if is_epic else REQUIRED_SECTIONS
    for name in required:
        if not sections.get(name):
            failures.append(f"В issue #{issue_number} пустое поле `{name}`.")

    if not is_epic and not (issue_labels & ALLOWED_STATES):
        failures.append(
            f"Issue #{issue_number} не в работе: нет state:ready/claimed/review "
            f"(сейчас {sorted(issue_labels)})."
        )
    if "needs-human" in issue_labels:
        warnings.append(f"Issue #{issue_number} помечен needs-human.")

    scope = [] if is_epic else parse_scope(sections.get("scope", ""))
    if not is_epic and not scope:
        failures.append(f"В issue #{issue_number} не удалось разобрать Scope.")

    entries: list[tuple[str, str]] = []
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
        if scope and not allowed(path, scope):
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
        failures.extend(protected_failures)
        failures.extend(asset_failures)
        if scope_failures and deviation_reason(body):
            warnings.append("Diff шире ожидаемого Scope — причина указана в PR:")
            warnings.extend(scope_failures)
        elif scope_failures:
            failures.append(
                "Diff выходит за ожидаемый Scope. Не правь issue: добавь в PR раздел "
                "`## Изменения Scope` с причиной."
            )
            failures.extend(scope_failures)

    failures.extend(secret_failures)
    failures.extend(proof_failures)

    for message in warnings:
        print(f"::warning::{message}")
    for message in failures:
        print(f"::error::{message}")

    if failures:
        print(f"\nPR guard: {len(failures)} ошибок.")
        return 1

    kind = "эпик" if is_epic else "issue"
    print(f"PR guard: ok, {kind} #{issue_number}, изменено файлов: {len(entries)}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
