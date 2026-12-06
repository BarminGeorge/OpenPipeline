#!/usr/bin/env python3
"""Build a self-contained visual proof HTML from an issue and the current diff.

The artifact is written to ``$TEMP/<temp_slug>/proof/<issue>.html`` by default
(``temp_slug`` comes from ``pipeline.config.json``). It is deterministic: the
same issue, diff and input files produce the same page. Images are embedded as
``data:`` URIs, so the file opens offline.

Usage:
    python tools/proof.py --issue 42 --base origin/main \
        --shot before=before.png --shot after=after.png \
        --asset tile=tile.png --verify verify.txt
"""

from __future__ import annotations

import argparse
import base64
import html
import json
import mimetypes
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
try:
    from agents.config import DEFAULT_BRANCH, TEMP_SLUG
except ImportError:  # pragma: no cover - standalone copy
    DEFAULT_BRANCH, TEMP_SLUG = "main", "agent-pipeline"

IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".svg", ".ico"}
SECTION_RE = re.compile(r"^###\s+(.+?)\s*$")

CSS = """
:root { color-scheme: light dark; --fg:#1c1c1e; --muted:#6b6b70; --line:#d8d8dc; --bg:#ffffff; --card:#f6f6f8; --accent:#2f6fdd; }
@media (prefers-color-scheme: dark) {
  :root { --fg:#ececf1; --muted:#a0a0a8; --line:#33333a; --bg:#141417; --card:#1d1d22; --accent:#6fa8ff; }
}
* { box-sizing: border-box; }
body { margin:0; padding:32px; font:15px/1.55 -apple-system,Segoe UI,Roboto,sans-serif; color:var(--fg); background:var(--bg); }
main { max-width:1100px; margin:0 auto; }
h1 { font-size:24px; margin:0 0 4px; }
h2 { font-size:18px; margin:32px 0 12px; padding-bottom:6px; border-bottom:1px solid var(--line); }
h3 { font-size:14px; margin:18px 0 6px; color:var(--muted); text-transform:uppercase; letter-spacing:.04em; }
a { color:var(--accent); }
.muted { color:var(--muted); }
.labels { margin:8px 0 0; display:flex; gap:6px; flex-wrap:wrap; }
.label { font-size:12px; padding:2px 8px; border:1px solid var(--line); border-radius:999px; color:var(--muted); }
.grid { display:grid; grid-template-columns:repeat(auto-fit,minmax(280px,1fr)); gap:12px; }
.card { background:var(--card); border:1px solid var(--line); border-radius:10px; padding:14px 16px; }
.card h3 { margin-top:0; }
pre { margin:0; padding:12px; background:var(--card); border:1px solid var(--line); border-radius:8px; overflow:auto; white-space:pre-wrap; word-break:break-word; }
code { font-family:ui-monospace,SFMono-Regular,Consolas,monospace; font-size:13px; }
figure { margin:0; background:var(--card); border:1px solid var(--line); border-radius:10px; padding:10px; }
figure img { display:block; width:100%; height:auto; border-radius:6px; background:#0000; }
figcaption { margin-top:8px; font-size:13px; color:var(--muted); word-break:break-word; }
table { width:100%; border-collapse:collapse; }
th, td { text-align:left; padding:6px 8px; border-bottom:1px solid var(--line); font-size:13px; vertical-align:top; }
details { margin-top:8px; }
summary { cursor:pointer; color:var(--accent); }
.empty { color:var(--muted); font-style:italic; }
"""


def esc(value: object) -> str:
    return html.escape("" if value is None else str(value))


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


def parse_pairs(values: list[str] | None) -> list[tuple[str, Path]]:
    pairs: list[tuple[str, Path]] = []
    for value in values or []:
        if "=" in value:
            label, path = value.split("=", 1)
        else:
            label, path = Path(value).stem, value
        pairs.append((label.strip() or Path(path).stem, Path(path)))
    return pairs


def data_uri(path: Path) -> str | None:
    if not path.is_file() or path.suffix.lower() not in IMAGE_SUFFIXES:
        return None
    mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{encoded}"


def figure_html(label: str, path: Path) -> str:
    uri = data_uri(path)
    if uri:
        body = f'<img alt="{esc(label)}" src="{uri}">'
    else:
        body = f'<p class="empty">Файл не найден или не изображение: {esc(path)}</p>'
    return f"<figure>{body}<figcaption>{esc(label)} — {esc(path.name)}</figcaption></figure>"


def asset_row(label: str, path: Path) -> str:
    if path.is_file():
        size = f"{path.stat().st_size:,}".replace(",", " ")
        mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    else:
        size, mime = "—", "—"
    return (
        f"<tr><td>{esc(label)}</td><td><code>{esc(path)}</code></td>"
        f"<td>{esc(mime)}</td><td>{esc(size)}</td></tr>"
    )


def changed_groups(entries: list[tuple[str, str]]) -> str:
    if not entries:
        return '<p class="empty">Diff пустой.</p>'
    groups: dict[str, list[str]] = {}
    for status, path in entries:
        top = path.split("/", 1)[0] if "/" in path else path
        groups.setdefault(top, []).append(f"{status} {path}")
    items = "".join(
        f"<h3>{esc(top)}</h3><pre>{esc(chr(10).join(paths))}</pre>"
        for top, paths in sorted(groups.items())
    )
    return items


def section_block(sections: dict[str, str], name: str) -> str:
    value = sections.get(name.lower(), "").strip()
    if not value:
        return '<p class="empty">—</p>'
    return f"<pre>{esc(value)}</pre>"


def build_html(
    *,
    issue: dict,
    sections: dict[str, str],
    labels: list[str],
    stat: str,
    entries: list[tuple[str, str]],
    shots: list[tuple[str, Path]],
    assets: list[tuple[str, Path]],
    changed_images: list[tuple[str, Path]],
    verify_text: str,
    repro: str,
    raw_diff: str,
) -> str:
    label_html = "".join(f'<span class="label">{esc(label)}</span>' for label in labels)
    figures = "".join(figure_html(label, path) for label, path in shots)
    figures += "".join(figure_html(label, path) for label, path in changed_images)
    asset_rows = ""
    for label, path in assets:
        if data_uri(path):
            figures += figure_html(label, path)
        else:
            asset_rows += asset_row(label, path)
    shots_block = (
        f'<div class="grid">{figures}</div>'
        if figures
        else '<p class="empty">Скриншотов нет. Для UI добавь --shot before=... --shot after=....</p>'
    )
    assets_block = (
        f"<table><thead><tr><th>Что</th><th>Путь</th><th>MIME</th><th>Размер, байт</th></tr></thead>"
        f"<tbody>{asset_rows}</tbody></table>"
        if asset_rows
        else ('<p class="empty">Файлов-ассетов нет.</p>' if not assets else "")
    )
    verify_block = (
        f"<pre>{esc(verify_text)}</pre>" if verify_text.strip() else '<p class="empty">Лог Verify не передан (--verify).</p>'
    )

    title = esc(issue.get("title", "issue"))
    url = esc(issue.get("url", ""))
    number = esc(issue.get("number", ""))
    state = esc(issue.get("state", ""))

    return f"""<!doctype html>
<html lang="ru">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Visual proof #{number}: {title}</title>
<style>{CSS}</style>
</head>
<body>
<main>
<header>
  <h1>Visual proof #{number}: {title}</h1>
  <p class="muted"><a href="{url}">issue #{number}</a> · state: {state}</p>
  <p class="labels">{label_html}</p>
</header>

<h2>Задача</h2>
<div class="grid">
  <div class="card"><h3>Goal</h3>{section_block(sections, "Goal")}</div>
  <div class="card"><h3>Acceptance criteria</h3>{section_block(sections, "Acceptance criteria")}</div>
  <div class="card"><h3>Scope</h3>{section_block(sections, "Scope")}</div>
  <div class="card"><h3>Epic</h3>{section_block(sections, "Epic")}</div>
  <div class="card"><h3>Depends on</h3>{section_block(sections, "Depends on")}</div>
  <div class="card"><h3>Agent notes</h3>{section_block(sections, "Agent notes")}</div>
</div>

<h2>Изменения</h2>
<pre>{esc(stat) or "—"}</pre>
{changed_groups(entries)}

<h2>Скриншоты</h2>
{shots_block}

<h2>Ассеты</h2>
{assets_block}

<h2>Verify</h2>
{verify_block}

<h2>Пересборка</h2>
<pre><code>{esc(repro)}</code></pre>

<h2>Raw diff</h2>
<details><summary>Показать полный diff</summary><pre>{esc(raw_diff)}</pre></details>
</main>
</body>
</html>
"""


def main(argv: list[str]) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except AttributeError:
        pass

    parser = argparse.ArgumentParser(description="Build a self-contained visual proof HTML.")
    parser.add_argument("--issue", type=int, required=True, help="issue number")
    parser.add_argument("--base", default=f"origin/{DEFAULT_BRANCH}", help="base ref (default: origin/<default_branch>)")
    parser.add_argument("--out", help="output HTML path (default: temp/<temp_slug>/proof/<issue>.html)")
    parser.add_argument("--shot", action="append", metavar="LABEL=PATH", help="before/after screenshot")
    parser.add_argument("--asset", action="append", metavar="LABEL=PATH", help="generated asset")
    parser.add_argument("--shot-dir", help="directory with *.png screenshots to include")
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

    shots = parse_pairs(args.shot)
    if args.shot_dir:
        for path in sorted(Path(args.shot_dir).glob("*.png")):
            shots.append((path.stem, path))
    assets = parse_pairs(args.asset)
    changed_images = [
        (f"changed {path}", root / path)
        for status, path in entries
        if status in ("A", "M") and Path(path).suffix.lower() in IMAGE_SUFFIXES and (root / path).is_file()
    ]

    verify_text = ""
    if args.verify:
        try:
            verify_text = Path(args.verify).read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            print(f"proof: не удалось прочитать --verify: {exc}", file=sys.stderr)

    out = (
        Path(args.out)
        if args.out
        else Path(tempfile.gettempdir()) / TEMP_SLUG / "proof" / f"{args.issue}.html"
    )

    repro = (
        f"python tools/proof.py --issue {args.issue} --base {args.base}"
        + "".join(f' --shot "{label}={path}"' for label, path in parse_pairs(args.shot))
        + "".join(f' --asset "{label}={path}"' for label, path in parse_pairs(args.asset))
        + (f' --verify "{args.verify}"' if args.verify else "")
    )

    page = build_html(
        issue=issue,
        sections=sections,
        labels=labels,
        stat=stat,
        entries=entries,
        shots=shots,
        assets=assets,
        changed_images=changed_images,
        verify_text=verify_text,
        repro=repro,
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
