#!/usr/bin/env python3
"""Checks that relative Markdown links in the docs resolve to existing paths.

Only local links are checked; http(s), mailto and pure anchors are ignored.
Run from the repository root or pass file paths explicitly.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")
SKIP_PREFIXES = ("http://", "https://", "mailto:", "tel:", "#", "data:")
EXCLUDE_DIRS = {"node_modules", ".git", "target", "dist", "build"}


def extract_links(text: str) -> list[str]:
    links: list[str] = []
    in_fence = False
    for line in text.splitlines():
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        for match in LINK_RE.finditer(line):
            target = match.group(1).strip()
            if target.startswith("<") and target.endswith(">"):
                target = target[1:-1].strip()
            target = target.split("#", 1)[0].split("?", 1)[0].strip()
            if not target or target.startswith(SKIP_PREFIXES):
                continue
            if any(token in target for token in ("{{", "}}", "$", "\\", " ")):
                continue
            links.append(target)
    return links


def markdown_files(root: Path) -> list[Path]:
    files = [root / "README.md", root / "AGENTS.md", root / "CONTRIBUTING.md"]
    for pattern in ("docs/**/*.md", "agents/**/*.md", ".github/**/*.md"):
        files.extend(root.glob(pattern))
    return sorted(
        {
            path
            for path in files
            if path.is_file() and not any(part in EXCLUDE_DIRS for part in path.parts)
        }
    )


def check_file(path: Path) -> list[str]:
    errors: list[str] = []
    text = path.read_text(encoding="utf-8", errors="replace")
    for target in extract_links(text):
        resolved = (path.parent / target).resolve()
        if not resolved.exists():
            errors.append(f"{path}: битая ссылка -> {target}")
    return errors


def main(argv: list[str]) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except AttributeError:
        pass
    root = Path.cwd()
    files = [Path(arg) for arg in argv] if argv else markdown_files(root)
    errors: list[str] = []
    for path in files:
        errors.extend(check_file(path))
    for error in errors:
        print(f"error: {error}", file=sys.stderr)
    if errors:
        print(f"docs: {len(errors)} битых ссылок.", file=sys.stderr)
        return 1
    print(f"docs: ok, проверено файлов: {len(files)}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
