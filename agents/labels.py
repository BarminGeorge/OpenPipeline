#!/usr/bin/env python3
"""Keep GitHub labels equal to ``.github/labels.json``.

The file is the only source of truth: a label exists because it is in the file.
``--check`` fails on any difference, ``--apply`` creates, updates and deletes.

Usage:
    python agents/labels.py --check
    python agents/labels.py --apply
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LABELS = ROOT / ".github" / "labels.json"


def run(args: list[str]) -> str:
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
    return proc.stdout


def desired() -> dict[str, dict]:
    data = json.loads(LABELS.read_text(encoding="utf-8"))
    return {item["name"]: item for item in data}


def existing() -> dict[str, dict]:
    data = json.loads(run(["label", "list", "--limit", "300", "--json", "name,color,description"]))
    return {item["name"]: item for item in data}


def diff(desired_labels: dict[str, dict], existing_labels: dict[str, dict]) -> dict[str, list[str]]:
    missing = [name for name in desired_labels if name not in existing_labels]
    extra = [name for name in existing_labels if name not in desired_labels]
    changed = [
        name
        for name, item in desired_labels.items()
        if name in existing_labels
        and (
            item["color"].lower() != existing_labels[name]["color"].lower()
            or item.get("description", "") != (existing_labels[name].get("description") or "")
        )
    ]
    return {"missing": missing, "extra": extra, "changed": changed}


def main(argv: list[str] | None = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except AttributeError:
        pass

    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--check", action="store_true", help="упасть при расхождении")
    action.add_argument("--apply", action="store_true", help="привести метки к файлу")
    args = parser.parse_args(argv)

    wanted = desired()
    current = existing()
    delta = diff(wanted, current)

    if not any(delta.values()):
        print(f"labels: ok, {len(wanted)} меток")
        return 0

    if not args.apply:
        for name in delta["missing"]:
            print(f"  создать: {name}")
        for name in delta["changed"]:
            print(f"  обновить: {name}")
        for name in delta["extra"]:
            print(f"  удалить: {name}")
        print("Применить: python agents/labels.py --apply")
        return 1

    for name in delta["missing"] + delta["changed"]:
        item = wanted[name]
        run(
            [
                "label",
                "create",
                name,
                "--color",
                item["color"],
                "--description",
                item.get("description", ""),
                "--force",
            ]
        )
        print(f"  ok: {name}")
    for name in delta["extra"]:
        run(["label", "delete", name, "--yes"])
        print(f"  удалена: {name}")
    print(f"labels: применено, {len(wanted)} меток")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
