#!/usr/bin/env python3
"""Build a GitHub-rendered visual proof from an issue and the current diff.

The artifact is a markdown file that GitHub renders when posted as a PR or issue
comment: the Goal is rendered, fenced ``diff`` blocks are highlighted and
``mermaid`` diagrams are drawn. It is written to
``$TEMP/<temp_slug>/proof/<issue>.md`` by default and is deterministic: the same issue,
diff and input files produce the same file.

Usage:
    python tools/proof.py --issue 42 --base origin/main \
        --shot after=https://github.com/.../image.png \
        --verify verify.txt
    python tools/proof.py --issue 10 --base origin/main \
        --mermaid arch=docs/design/architecture/layers.mmd
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

try:
    from config import TEMP_SLUG
except ImportError:  # pragma: no cover - module style invocation
    from agents.config import TEMP_SLUG

SECTION_RE = re.compile(r"^###\s+(.+?)\s*$")
# Repo-relative paths that should become clickable links on GitHub.
PATH_RE = re.compile(
    r"(?<![\w/`])((?:docs|agents|\.opencode|tools|src|app|lib|tests|assets|public|\.github)/[A-Za-z0-9_./-]+"
    r"\.(?:md|rs|py|yml|yaml|json|svg|toml|lock|mmd))"
)


def run(cmd: list[str], cwd: Path) -> str:
    proc = subprocess.run(
        cmd, cwd=str(cwd), text=True, encoding="utf-8", errors="replace", capture_output=True
    )
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "").strip().splitlines()
        reason = detail[0] if detail else "unknown error"
        raise RuntimeError(f"{' '.join(cmd)}: {reason}")
    return proc.stdout


def repo_root() -> Path:
    return Path(__file__).resolve().parent.parent


def repo_slug(root: Path) -> str:
    try:
        data = json.loads(run(["gh", "repo", "view", "--json", "nameWithOwner"], root))
        return data.get("nameWithOwner", "")
    except (RuntimeError, json.JSONDecodeError):
        return ""


def git_sha(root: Path, ref: str) -> str:
    try:
        return run(["git", "rev-parse", ref], root).strip()
    except RuntimeError:
        return ""


def blob_url(slug: str, sha: str, path: str) -> str:
    if not slug or not sha:
        return ""
    return f"https://github.com/{slug}/blob/{sha}/{path}"


def parse_sections(body: str) -> dict[str, str]:
    sections: dict[str, str] = {}
    current: str | None = None
    buffer: list[str] = []
    for line in (body or "").splitlines():
        match = SECTION_RE.match(line)
        if match:
            if current is not None:
                sections[current] = "\n".join(buffer).strip()
            current = match.group(1).strip().lower()
            buffer = []
        elif current is not None:
            buffer.append(line)
    if current is not None:
        sections[current] = "\n".join(buffer).strip()
    return sections


def read_issue(root: Path, number: int) -> tuple[dict, dict[str, str], list[str]]:
    data = json.loads(
        run(["gh", "issue", "view", str(number), "--json", "title,body,labels,url,state"], root)
    )
    labels = [label["name"] for label in data.get("labels", [])]
    return data, parse_sections(data.get("body", "")), labels


def diff_data(root: Path, base: str) -> tuple[str, list[tuple[str, str]], str]:
    try:
        stat = run(["git", "diff", "--stat", f"{base}...HEAD"], root)
        raw = run(["git", "diff", f"{base}...HEAD"], root)
        names = run(["git", "diff", "--name-status", f"{base}...HEAD"], root)
    except RuntimeError:
        stat = run(["git", "diff", "--stat", "HEAD"], root)
        raw = run(["git", "diff", "HEAD"], root)
        names = run(["git", "diff", "--name-status", "HEAD"], root)
    entries: list[tuple[str, str]] = []
    for line in names.splitlines():
        parts = line.split("\t")
        if not line.strip() or len(parts) < 2:
            continue
        status = parts[0][:1]
        if status in ("R", "C") and len(parts) >= 3:
            entries.append((status, parts[1]))
            entries.append((status, parts[2]))
        else:
            entries.append((status, parts[-1]))
    return stat, entries, raw


def fix_mojibake(text: str) -> str:
    """Undo common Windows double-decoding of UTF-8 text in captured logs."""

    def score(value: str) -> int:
        cyrillic = sum(1 for char in value if "\u0400" <= char <= "\u04ff")
        broken = sum(1 for char in value if "\u2500" <= char <= "\u257f" or char == "\ufffd")
        return cyrillic - 2 * broken

    best = text
    best_score = score(text)
    for encoding in ("cp866", "cp1251", "cp437"):
        try:
            candidate = text.encode(encoding).decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError):
            continue
        candidate_score = score(candidate)
        if candidate_score > best_score:
            best, best_score = candidate, candidate_score
    return best


def parse_pairs(values: list[str] | None) -> list[tuple[str, str]]:
    pairs: list[tuple[str, str]] = []
    for value in values or []:
        if "=" in value:
            label, path = value.split("=", 1)
        else:
            label, path = Path(value).stem, value
        pairs.append((label.strip() or Path(path).stem, path))
    return pairs


def unique_shots(values: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        if value in seen:
            continue
        seen.add(value)
        result.append(value)
    return result


def is_url(value: str) -> bool:
    return value.startswith(("http://", "https://"))


def linkify_paths(text: str, slug: str, sha: str) -> str:
    if not slug or not sha:
        return text

    def repl(match: re.Match[str]) -> str:
        path = match.group(1)
        return f"[{path}]({blob_url(slug, sha, path)})"

    # Keep inline code spans and fenced blocks untouched.
    parts = re.split(r"(```.*?```|`[^`]*`)", text, flags=re.S)
    for index, part in enumerate(parts):
        if part.startswith("`"):
            continue
        parts[index] = PATH_RE.sub(repl, part)
    return "".join(parts)


def changed_entries_markdown(
    entries: list[tuple[str, str]], slug: str, sha: str
) -> str:
    lines: list[str] = []
    for status, path in entries:
        url = blob_url(slug, sha, path)
        label = f"[{path}]({url})" if url else f"`{path}`"
        lines.append(f"- `{status}` {label}")
    return "\n".join(lines)


def verify_commands(sections: dict[str, str]) -> list[str]:
    raw = sections.get("verify", "")
    return [
        line.strip()
        for line in raw.splitlines()
        if line.strip() and "proof.py" not in line
    ]


def needs_run(entries: list[tuple[str, str]]) -> bool:
    """True when the diff changes something the reader can start or execute."""
    for _, path in entries:
        if path.lower().endswith(".md"):
            continue
        if path.endswith((
            ".py", ".js", ".mjs", ".ts", ".tsx", ".jsx", ".go", ".rb", ".java",
            ".kt", ".cs", ".rs", ".c", ".cc", ".cpp", ".h", ".hpp", ".swift",
            ".php", ".sh", ".ps1", ".sql", ".toml", ".lock", ".yml", ".yaml",
        )):
            return True
        if path.startswith(("src/", "app/", "lib/", "tools/", "agents/", "public/")):
            return True
    return False


def issue_cards(sections: dict[str, str]) -> list[tuple[str, str]]:
    wanted = [
        ("Goal", "goal"),
        ("Acceptance criteria", "acceptance criteria"),
        ("Scope", "scope"),
        ("Agent notes", "agent notes"),
    ]
    cards: list[tuple[str, str]] = []
    for title, key in wanted:
        value = sections.get(key, "").strip()
        if value:
            cards.append((title, value))
    return cards


def build_markdown(
    *,
    issue: dict,
    sections: dict[str, str],
    labels: list[str],
    stat: str,
    entries: list[tuple[str, str]],
    shots: list[str],
    assets: list[tuple[str, str]],
    mermaid: list[tuple[str, str]],
    verify_text: str,
    slug: str,
    sha: str,
    raw_diff: str,
) -> str:
    number = issue.get("number", "")
    title = issue.get("title", "issue")
    url = issue.get("url", "")
    state = issue.get("state", "")
    label_text = ", ".join(f"`{label}`" for label in labels)

    parts: list[str] = [f"<!-- {TEMP_SLUG}:proof:{number} -->", f"# Visual proof #{number}: {title}"]
    parts.append(f"**issue:** [#{number}]({url}) · state: {state}" + (f" · {label_text}" if label_text else ""))

    for title_text, value in issue_cards(sections):
        rendered = linkify_paths(value, slug, sha)
        parts.append(f"## {title_text}\n\n{rendered}")

    if entries:
        changes = changed_entries_markdown(entries, slug, sha)
        parts.append(f"## Изменения\n\n{stat.strip()}\n\n{changes}".strip())

    for label, source in mermaid:
        if source.strip():
            parts.append(f"## Схема: {label}\n\n```mermaid\n{source.strip()}\n```")

    if assets:
        rows = "\n".join(
            f"- {label}: {linkify_paths(path, slug, sha)}" for label, path in assets
        )
        parts.append(f"## Ассеты\n\n{rows}")

    shot_lines = [f"![{Path(value).stem}]({value})" for value in unique_shots(shots)]
    if shot_lines:
        parts.append("## Скриншоты\n\n" + "\n\n".join(shot_lines))

    if verify_text.strip():
        parts.append(f"## Verify\n\n```text\n{verify_text.rstrip()}\n```")

    if raw_diff.strip():
        parts.append(f"## Diff\n\n```diff\n{raw_diff.rstrip()}\n```")

    commands = verify_commands(sections)
    if needs_run(entries) and commands:
        block = "\n".join(commands)
        parts.append(
            "## Как проверить\n\n"
            "Запусти команды и сверь результат с Acceptance criteria.\n\n"
            f"```powershell\n{block}\n```"
        )

    return "\n\n".join(part for part in parts if part.strip()) + "\n"


def parse_mermaid(values: list[str] | None) -> list[tuple[str, str]]:
    pairs: list[tuple[str, str]] = []
    for value in values or []:
        if "=" in value:
            label, path = value.split("=", 1)
        else:
            label, path = Path(value).stem, value
        try:
            source = Path(path).read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            print(f"proof: не удалось прочитать mermaid {path}: {exc}", file=sys.stderr)
            continue
        pairs.append((label.strip() or Path(path).stem, source))
    return pairs


def main(argv: list[str]) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except AttributeError:
        pass

    parser = argparse.ArgumentParser(description="Build a GitHub-rendered visual proof.")
    parser.add_argument("--issue", type=int, required=True, help="issue number")
    parser.add_argument("--base", default="origin/main", help="base ref (default: origin/main)")
    parser.add_argument("--out", help="output path (default: temp/<temp_slug>/proof/<issue>.md)")
    parser.add_argument("--shot", action="append", metavar="LABEL=URL", help="screenshot URL")
    parser.add_argument("--asset", action="append", metavar="LABEL=PATH", help="generated asset path")
    parser.add_argument("--mermaid", action="append", metavar="LABEL=PATH", help="mermaid diagram source")
    parser.add_argument("--verify", metavar="PATH", help="file with Verify output")
    parser.add_argument("--repo", help="repository root (default: parent of tools/)")
    args = parser.parse_args(argv)

    root = Path(args.repo).resolve() if args.repo else repo_root()

    try:
        issue, sections, labels = read_issue(root, args.issue)
    except (RuntimeError, json.JSONDecodeError) as exc:
        print(f"proof: не удалось прочитать issue #{args.issue}: {exc}", file=sys.stderr)
        return 1
    issue["number"] = args.issue

    try:
        stat, entries, raw = diff_data(root, args.base)
    except RuntimeError as exc:
        print(f"proof: не удалось получить diff: {exc}", file=sys.stderr)
        stat, entries, raw = "", [], ""

    shots: list[str] = []
    for _, value in parse_pairs(args.shot):
        if is_url(value):
            shots.append(value)
        else:
            print(
                f"proof: локальный скриншот {value} не встраивается в markdown. "
                "Прикрепи картинку к PR и передай URL.",
                file=sys.stderr,
            )
    assets = parse_pairs(args.asset)
    mermaid = parse_mermaid(args.mermaid)

    verify_text = ""
    if args.verify:
        try:
            verify_text = Path(args.verify).read_text(encoding="utf-8", errors="replace")
            verify_text = fix_mojibake(verify_text)
        except OSError as exc:
            print(f"proof: не удалось прочитать --verify: {exc}", file=sys.stderr)

    slug = repo_slug(root)
    sha = git_sha(root, "HEAD")

    out = (
        Path(args.out)
        if args.out
        else Path(tempfile.gettempdir()) / TEMP_SLUG / "proof" / f"{args.issue}.md"
    )

    page = build_markdown(
        issue=issue,
        sections=sections,
        labels=labels,
        stat=stat,
        entries=entries,
        shots=shots,
        assets=assets,
        mermaid=mermaid,
        verify_text=verify_text,
        slug=slug,
        sha=sha,
        raw_diff=raw,
    )

    try:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(page, encoding="utf-8")
    except OSError as exc:
        print(f"proof: не удалось записать {out}: {exc}", file=sys.stderr)
        return 1

    print(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
