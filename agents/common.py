"""Shared helpers for the OpenPipeline task tooling.

Pure functions only: parsing, label/state selection and scope matching. Both
``task.py`` and ``pr_guard.py`` import this module so the issue contract is
interpreted the same way everywhere.
"""

from __future__ import annotations

import re

try:
    from config import AREAS
except ImportError:  # pragma: no cover - module style invocation
    from agents.config import AREAS

STATE_LABELS = [
    "state:triage",
    "state:ready",
    "state:review",
    "state:fix",
    "state:approved",
    "state:epic-final",
    "state:rework",
    "state:escalated",
]

STATE_PRIORITY = [
    "state:escalated",
    "state:rework",
    "state:epic-final",
    "state:approved",
    "state:review",
    "state:fix",
    "state:ready",
    "state:triage",
]

# A claim is a role label on top of the lifecycle: a task keeps state:ready
# and gets claim:author while it is being worked. No timestamps in labels;
# the TTL is measured from issue/PR activity.
CLAIM_LABELS = ["claim:author", "claim:reviewer", "claim:fixer"]
CLAIM_TTL_HOURS = {
    "claim:author": 12,
    "claim:reviewer": 12,
    "claim:fixer": 12,
}


def claim_label(labels: list[str]) -> str | None:
    return next((label for label in labels if label.startswith("claim:")), None)


def claim_role(labels: list[str]) -> str | None:
    label = claim_label(labels)
    return label.split(":", 1)[1] if label else None

PRIORITY_ORDER = {"P0": 0, "P1": 1, "P2": 2, "P3": 3}
SIZE_ORDER = {"S": 0, "M": 1, "L": 2}
PRIORITIES = ["P0", "P1", "P2", "P3"]
SIZES = ["S", "M", "L"]


def parse_sections(body: str) -> dict[str, str]:
    """Split a GitHub issue/PR body into ``### Heading`` sections."""
    sections: dict[str, str] = {}
    current: str | None = None
    buffer: list[str] = []
    for line in (body or "").splitlines():
        heading = re.match(r"^###\s+(.+?)\s*$", line)
        if heading:
            if current is not None:
                sections[current] = "\n".join(buffer).strip()
            current = heading.group(1).strip().lower()
            buffer = []
        elif current is not None:
            buffer.append(line)
    if current is not None:
        sections[current] = "\n".join(buffer).strip()
    return {
        name: re.sub(r"<!--.*?-->", "", value, flags=re.S).strip()
        for name, value in sections.items()
    }


def section(sections: dict[str, str], *names: str) -> str:
    for name in names:
        value = sections.get(name.lower())
        if value:
            return value
    return ""


def visual_mode(task: dict) -> str:
    """Read the proof mode from the first word of ``Visual proof``."""
    raw = (task.get("visual_proof") or "").strip().lower()
    if raw.startswith("none"):
        return "none"
    if raw.startswith("covered by epic"):
        return "covered"
    return "visual"


def labels_of(issue: dict) -> list[str]:
    return [label["name"] for label in issue.get("labels", [])]


def label_value(labels: list[str], prefix: str) -> str | None:
    for label in labels:
        if label.startswith(prefix):
            return label.split(":", 1)[1]
    return None


def normalize_choice(value: str, allowed: list[str], default: str) -> str:
    value = (value or "").strip().splitlines()[0].strip() if (value or "").strip() else ""
    for option in allowed:
        if value.lower() == option.lower():
            return option
    return default


def choice_from_sections(
    sections: dict[str, str],
    names: tuple[str, ...],
    allowed: list[str],
    default: str,
) -> str:
    return normalize_choice(section(sections, *names), allowed, default)


def state_of(labels: list[str]) -> str:
    states = [label for label in labels if label.startswith("state:")]
    if not states:
        return "state:triage"
    for state in STATE_PRIORITY:
        if state in states:
            return state
    return states[0]


def parse_depends(text: str) -> list[int]:
    return sorted({int(number) for number in re.findall(r"(\d+)", text or "")})


def parse_scope(text: str) -> list[str]:
    """Parse the ``Scope`` section into path patterns.

    Accepts bullets, backticks and plain lines. Lines with whitespace are
    treated as prose and skipped, so single-path entries such as ``LICENSE``
    or ``Dockerfile`` are kept.
    """
    patterns: list[str] = []
    for line in (text or "").splitlines():
        line = line.strip()
        if not line or line.startswith(("#", ">", "<!--")):
            continue
        line = re.sub(r"^[-*+]\s+", "", line).strip("` ")
        if not line or " " in line:
            continue
        patterns.append(line.rstrip("/"))
    return patterns


def allowed(path: str, patterns: list[str]) -> bool:
    for pattern in patterns:
        if path == pattern or path.startswith(pattern + "/"):
            return True
        if "*" in pattern and re.fullmatch(
            re.escape(pattern).replace(r"\*", ".*"), path
        ):
            return True
    return False


def paths_overlap(left: list[str], right: list[str]) -> bool:
    for a in left:
        for b in right:
            if a == b or a.startswith(b + "/") or b.startswith(a + "/"):
                return True
    return False
