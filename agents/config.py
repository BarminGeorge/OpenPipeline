#!/usr/bin/env python3
"""Project settings for the agent pipeline.

Edit ``pipeline.config.json`` after installing the template. The CLI prints a
single value, so the Makefile can use it::

    python agents/config.py human
    python agents/config.py default_branch
    python agents/config.py json
"""

from __future__ import annotations

import json
import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = Path(os.environ.get("PIPELINE_CONFIG", PROJECT_ROOT / "pipeline.config.json"))

DEFAULTS: dict = {
    "project": "Project",
    "default_branch": "main",
    "human": "owner",
    "temp_slug": "agent-pipeline",
    "areas": ["docs", "infra", "ui", "api", "data"],
    "protected_paths": [
        "agents/config.py",
        "agents/common.py",
        "agents/task.py",
        "agents/pr_guard.py",
        "agents/check_docs.py",
        "agents/proof.py",
        "agents/labels.py",
        "agents/roadmap.py",
        "agents/merge.py",
        "agents/epic_watch.py",
        "Makefile",
        "pipeline.config.json",
    ],
    "protected_prefixes": [".github/workflows/"],
    "build_artifacts": ["target/", "dist/", "build/", "node_modules/", "out/"],
    "visual_proof_required_for": ["src/", "app/", "lib/", "assets/", "public/"],
    "reviewed_assets": [],
}


def load() -> dict:
    data = json.loads(json.dumps(DEFAULTS))
    if CONFIG_PATH.is_file():
        try:
            data.update(json.loads(CONFIG_PATH.read_text(encoding="utf-8")))
        except json.JSONDecodeError as exc:
            raise SystemExit(f"pipeline.config.json: {exc}") from exc
    return data


CONFIG = load()
PROJECT = CONFIG["project"]
DEFAULT_BRANCH = CONFIG["default_branch"]
HUMAN = (
    os.environ.get("PIPELINE_HUMAN")
    or os.environ.get("HUMAN")
    or CONFIG["human"]
)
TEMP_SLUG = CONFIG["temp_slug"]
AREAS = CONFIG["areas"]
PROTECTED_PATHS = tuple(CONFIG["protected_paths"])
PROTECTED_PREFIXES = tuple(CONFIG["protected_prefixes"])
BUILD_ARTIFACTS = tuple(CONFIG["build_artifacts"])
VISUAL_PROOF_REQUIRED_FOR = tuple(CONFIG["visual_proof_required_for"])
REVIEWED_ASSETS = tuple(CONFIG["reviewed_assets"])


def main(argv: list[str]) -> int:
    key = argv[0] if argv else "json"
    if key == "json":
        print(json.dumps(CONFIG, ensure_ascii=False, indent=2))
        return 0
    if key not in CONFIG:
        print(f"unknown key: {key}", file=__import__("sys").stderr)
        return 1
    value = CONFIG[key]
    print(value if not isinstance(value, (list, dict)) else json.dumps(value, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    import sys

    raise SystemExit(main(sys.argv[1:]))
