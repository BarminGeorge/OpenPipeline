#!/usr/bin/env python3
"""Install the agent pipeline template into an existing project.

Copies ``agents/``, ``.github/`` and the root entry points, substitutes a few
placeholders and writes ``pipeline.config.json``. Tests, the template README and
the installer itself stay in the template repository and are not copied.

Usage:
    python install.py --target ../my-project
    python install.py --target ../my-project --project "My app" --human octocat
    python install.py --target ../my-project --git-rules project
    python install.py --target ../my-project --non-interactive --force
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

TEMPLATE_ROOT = Path(__file__).resolve().parent
PAYLOAD = [
    "AGENTS.md",
    "agents",
    ".github",
    ".githooks",
]
TEXT_SUFFIXES = {"", ".md", ".py", ".yml", ".yaml", ".json", ".jsonc", ".toml", ".sh", ".ps1"}
SKIP_DIRS = {"__pycache__", ".git", "node_modules", ".venv", "target", "dist", "build", "out"}
# The git pointer is written by write_git_rules(), not copied from the template.
SKIP_PATHS = {"agents/rules/git.md"}
# Only root-level files can collide here; the payload itself never contains them.
EXCLUDE_FILES = {"install.py", "pipeline.config.json", "README.md", "LICENSE", ".gitignore"}

DEFAULTS = {
    "project": "My project",
    "human": "your-github-login",
    "default_branch": "main",
    "temp_slug": "agent-pipeline",
}


def ask(name: str, default: str) -> str:
    try:
        value = input(f"{name} [{default}]: ").strip()
    except EOFError:
        return default
    return value or default


def load_defaults() -> dict:
    path = TEMPLATE_ROOT / "pipeline.config.json"
    data = dict(DEFAULTS)
    if path.is_file():
        data.update(json.loads(path.read_text(encoding="utf-8")))
    return data


def substitute(text: str, values: dict) -> str:
    replacements = {
        "{{PROJECT_NAME}}": values["project"],
        "{{PROJECT}}": values["project"],
        "{{HUMAN}}": values["human"],
        "{{DEFAULT_BRANCH}}": values["default_branch"],
        "{{TEMP_SLUG}}": values["temp_slug"],
        "<temp_slug>": values["temp_slug"],
    }
    for old, new in replacements.items():
        text = text.replace(old, new)
    return text


def copy_file(src: Path, dst: Path, values: dict, force: bool) -> str:
    if dst.exists() and not force:
        return f"skip  {dst}"
    dst.parent.mkdir(parents=True, exist_ok=True)
    if src.suffix.lower() in TEXT_SUFFIXES:
        text = src.read_text(encoding="utf-8", errors="replace")
        dst.write_text(substitute(text, values), encoding="utf-8")
    else:
        shutil.copy2(src, dst)
    return f"copy  {dst}"


def copy_entry(entry: str, target: Path, values: dict, force: bool) -> list[str]:
    src = TEMPLATE_ROOT / entry
    if not src.exists():
        return []
    if src.is_file():
        return [copy_file(src, target / entry, values, force)]
    lines = []
    for path in sorted(src.rglob("*")):
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        if not path.is_file():
            continue
        rel = path.relative_to(TEMPLATE_ROOT)
        if rel.as_posix() in SKIP_PATHS:
            continue
        if path.parent == TEMPLATE_ROOT and path.name in EXCLUDE_FILES:
            continue
        lines.append(copy_file(path, target / rel, values, force))
    return lines


def write_git_rules(target: Path, mode: str, force: bool) -> list[str]:
    """Point agents/rules/git.md at the template default or a project copy."""
    rules = target / "agents" / "rules"
    rules.mkdir(parents=True, exist_ok=True)
    default = rules / "git.default.md"
    project = rules / "git.project.md"
    pointer = rules / "git.md"
    lines: list[str] = []

    if mode == "project" and not project.exists() and default.exists():
        project.write_text(default.read_text(encoding="utf-8"), encoding="utf-8")
        lines.append(f"write {project}")

    if force or not pointer.exists():
        target_name = "git.project.md" if mode == "project" else "git.default.md"
        pointer.write_text(
            f"# Git\n\nПравила git: [{target_name}]({target_name}).\n",
            encoding="utf-8",
        )
        lines.append(f"write {pointer}")
    return lines


def write_config(target: Path, values: dict, force: bool) -> str:
    path = target / "pipeline.config.json"
    if path.exists() and not force:
        return f"skip  {path}"
    template = TEMPLATE_ROOT / "pipeline.config.json"
    data = json.loads(template.read_text(encoding="utf-8"))
    data.update(
        {
            "project": values["project"],
            "human": values["human"],
            "default_branch": values["default_branch"],
            "temp_slug": values["temp_slug"],
        }
    )
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return f"write {path}"


def main(argv: list[str]) -> int:
    defaults = load_defaults()
    parser = argparse.ArgumentParser(description="Install the agent pipeline template.")
    parser.add_argument("--target", required=True, help="project directory")
    parser.add_argument("--project", default=defaults["project"])
    parser.add_argument("--human", default=defaults["human"])
    parser.add_argument("--branch", dest="default_branch", default=defaults["default_branch"])
    parser.add_argument("--temp-slug", default=defaults["temp_slug"])
    parser.add_argument(
        "--git-rules",
        choices=("default", "project"),
        default="default",
        help="point agents/rules/git.md at the template default or a project copy",
    )
    parser.add_argument("--force", action="store_true", help="overwrite existing files")
    parser.add_argument("--non-interactive", action="store_true")
    args = parser.parse_args(argv)

    target = Path(args.target).expanduser().resolve()
    target.mkdir(parents=True, exist_ok=True)

    values = {
        "project": args.project,
        "human": args.human,
        "default_branch": args.default_branch,
        "temp_slug": args.temp_slug,
    }
    if not args.non_interactive:
        values["project"] = ask("Имя проекта", values["project"])
        values["human"] = ask("GitHub-логин человека для assignee", values["human"])
        values["default_branch"] = ask("Основная ветка", values["default_branch"])
        values["temp_slug"] = ask("Папка во временном каталоге", values["temp_slug"])

    lines: list[str] = []
    for entry in PAYLOAD:
        lines.extend(copy_entry(entry, target, values, args.force))
    lines.extend(write_git_rules(target, args.git_rules, args.force))

    gitignore = TEMPLATE_ROOT / ".gitignore"
    dst_ignore = target / ".gitignore"
    if gitignore.is_file() and not dst_ignore.exists():
        shutil.copy2(gitignore, dst_ignore)
        lines.append(f"copy  {dst_ignore}")
    lines.append(write_config(target, values, args.force))

    for line in lines:
        print(line)

    hook = target / ".githooks" / "pre-push"
    if hook.is_file():
        try:
            hook.chmod(hook.stat().st_mode | 0o111)
        except OSError:
            pass

    print("\nДальше:")
    print(f"  cd {target}")
    print("  git config core.hooksPath .githooks")
    print("  # заполни раздел «Проект» в AGENTS.md: запуск, тесты и проверки")
    print("  # свои git-правила: agents/rules/git.project.md (--git-rules project)")
    print("  # настрой harness по agents/harness/README.md")
    print("  python -m compileall -q agents")
    print("  python agents/check_docs.py")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
