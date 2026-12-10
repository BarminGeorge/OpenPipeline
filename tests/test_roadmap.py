import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agents import roadmap


def issue(
    number: int,
    title: str,
    body: str,
    state: str = "OPEN",
    labels=None,
    parent: int | None = None,
    blocked_by=None,
) -> dict:
    return {
        "number": number,
        "title": title,
        "body": body,
        "state": state,
        "labels": [{"name": name} for name in (labels or [])],
        "url": f"https://example.com/{number}",
        "parent": {"number": parent} if parent else None,
        "blockedBy": {
            "nodes": [{"number": n, "state": "OPEN"} for n in (blocked_by or [])],
            "totalCount": len(blocked_by or []),
        },
    }


def epic(number: int, body: str, state: str = "OPEN", blocked_by=None) -> dict:
    return issue(
        number,
        f"epic: e{number}",
        body,
        state=state,
        labels=["kind:epic"],
        blocked_by=blocked_by,
    )


def epic_body(
    goal: str = "goal",
    scope: str = "src/app",
    size: str = "M",
    demo: str = "",
) -> str:
    parts = ["### Goal", "", goal, ""]
    if demo:
        parts += ["### Demo", "", demo, ""]
    parts += ["### Scope", "", scope, "", "### Size", "", size, ""]
    return "\n".join(parts)


def task_body(parent: int | None = None, scope: str = "src/app/main.py") -> str:
    return "\n".join(["### Scope", "", scope, ""])


def make(*items) -> tuple[list[dict], dict[int, list[dict]]]:
    return roadmap.collect(list(items))


class CollectTest(unittest.TestCase):
    def test_demo_falls_back_to_goal(self) -> None:
        epics, _ = make(epic(1, epic_body(goal="**Карта** видна")))
        self.assertEqual(epics[0]["demo"], "Карта видна")

    def test_epic_title_prefix_is_stripped(self) -> None:
        epics, _ = make(issue(1, "[EPIC] map", epic_body(), labels=["kind:epic"]))
        self.assertEqual(epics[0]["title"], "map")

    def test_demo_wins_over_goal(self) -> None:
        epics, _ = make(epic(1, epic_body(goal="goal", demo="Демо строкой")))
        self.assertEqual(epics[0]["demo"], "Демо строкой")

    def test_children_grouped_by_epic_section(self) -> None:
        _, children = make(
            epic(1, epic_body()),
            issue(10, "task: a", task_body(), parent=1),
            issue(11, "task: b", task_body(), parent=1),
            issue(12, "task: c", task_body()),
        )
        self.assertEqual([kid["number"] for kid in children[1]], [10, 11])


class StatusTest(unittest.TestCase):
    def epic(self, closed: bool = False) -> dict:
        return {"closed": closed}

    def kid(self, closed: bool = False, state: str = "state:ready", claimed: bool = False) -> dict:
        return {"closed": closed, "state": state, "claimed": claimed}

    def test_plan_when_no_children(self) -> None:
        self.assertEqual(roadmap.status_of(self.epic(), []), "план")

    def test_detailed_when_children_untouched(self) -> None:
        self.assertEqual(roadmap.status_of(self.epic(), [self.kid(), self.kid()]), "расписан")

    def test_active_when_child_claimed(self) -> None:
        kids = [self.kid(), self.kid(claimed=True)]
        self.assertEqual(roadmap.status_of(self.epic(), kids), "в работе")

    def test_active_when_child_closed(self) -> None:
        self.assertEqual(roadmap.status_of(self.epic(), [self.kid(closed=True), self.kid()]), "в работе")

    def test_acceptance_when_all_children_closed(self) -> None:
        kids = [self.kid(closed=True), self.kid(closed=True)]
        self.assertEqual(roadmap.status_of(self.epic(), kids), "приёмка")

    def test_done_when_epic_closed(self) -> None:
        self.assertEqual(roadmap.status_of(self.epic(closed=True), [self.kid(closed=True)]), "готов")


class WaveTest(unittest.TestCase):
    def test_waves_follow_dependencies(self) -> None:
        epics, _ = make(
            epic(1, epic_body()),
            epic(2, epic_body(), blocked_by=[1]),
            epic(3, epic_body(), blocked_by=[2]),
        )
        self.assertEqual(roadmap.assign_waves(epics), {1: 1, 2: 2, 3: 3})

    def test_wave_ignores_closed_dependency(self) -> None:
        epics, _ = make(
            epic(1, epic_body(), blocked_by=[9]),
            epic(9, epic_body(), state="CLOSED"),
        )
        self.assertEqual(roadmap.assign_waves(epics), {1: 1})

    def test_cycle_does_not_hang(self) -> None:
        epics, _ = make(
            epic(1, epic_body(), blocked_by=[2]),
            epic(2, epic_body(), blocked_by=[1]),
        )
        waves = roadmap.assign_waves(epics)
        self.assertEqual(set(waves), {1, 2})

    def test_critical_path_uses_sizes_in_order(self) -> None:
        epics, _ = make(
            epic(1, epic_body(size="S")),
            epic(2, epic_body(size="L"), blocked_by=[1]),
            epic(3, epic_body(size="S")),
        )
        self.assertEqual(roadmap.critical_path(epics), [1, 2])


class FrontierTest(unittest.TestCase):
    def test_frontier_excludes_blocked(self) -> None:
        epics, _ = make(
            epic(1, epic_body()),
            epic(2, epic_body(), blocked_by=[1]),
        )
        self.assertEqual([epic["number"] for epic in roadmap.frontier(epics)], [1])

    def test_conflicts_report_shared_scope(self) -> None:
        epics, children = make(
            epic(1, epic_body(scope="src/app")),
            epic(2, epic_body(scope="src/app")),
            epic(3, epic_body(scope="src/core")),
        )
        pairs = roadmap.conflicts(epics, children)
        self.assertEqual(len(pairs), 1)
        left, right, shared = pairs[0]
        self.assertEqual({left["number"], right["number"]}, {1, 2})
        self.assertEqual(shared, "src/app")

    def test_root_file_is_not_a_conflict(self) -> None:
        epics, children = make(
            epic(1, epic_body(scope="requirements.txt")),
            epic(2, epic_body(scope="requirements.txt")),
        )
        self.assertEqual(roadmap.conflicts(epics, children), [])

    def test_no_conflict_between_disjoint_scopes(self) -> None:
        epics, children = make(
            epic(1, epic_body(scope="src/app")),
            epic(2, epic_body(scope="src/core")),
        )
        self.assertEqual(roadmap.conflicts(epics, children), [])


class RenderTest(unittest.TestCase):
    def render(self) -> str:
        epics, children = make(
            epic(1, epic_body(scope="src/app", size="L")),
            epic(2, epic_body(scope="src/core"), blocked_by=[1]),
            issue(10, "task: tile", task_body(), parent=1),
        )
        return roadmap.render(epics, children, today="2026-01-01")

    def test_has_frontier_and_table(self) -> None:
        block = self.render()
        self.assertIn("Обновлено: 2026-01-01", block)
        self.assertIn("**Сейчас:** [#1]", block)
        self.assertIn("**Заблокировано:**", block)
        self.assertIn("| эпик | демо | Size |", block)

    def test_status_and_progress_columns(self) -> None:
        block = self.render()
        self.assertIn("расписан", block)
        self.assertIn("| 0/1 |", block)

    def test_empty_repo_renders_hint(self) -> None:
        self.assertIn("эпиков пока нет", roadmap.render([], {}, today="2026-01-01"))


class BlockTest(unittest.TestCase):
    DOC = (
        "# Карта\n\n"
        f"{roadmap.MARK_BEGIN}\n\nстарое\n\n{roadmap.MARK_END}\n\n## Дальше\n"
    )

    def test_replace_keeps_outside_text(self) -> None:
        result = roadmap.replace_block(self.DOC, "новое")
        self.assertTrue(result.startswith("# Карта\n"))
        self.assertTrue(result.endswith("## Дальше\n"))
        self.assertIn("новое", result)
        self.assertNotIn("старое", result)

    def test_replace_is_idempotent(self) -> None:
        once = roadmap.replace_block(self.DOC, "блок")
        twice = roadmap.replace_block(once, "блок")
        self.assertEqual(once, twice)

    def test_extract_returns_inner_block(self) -> None:
        self.assertEqual(roadmap.extract_block(self.DOC, Path("x")).strip(), "старое")

    def test_check_ignores_timestamp(self) -> None:
        self.assertEqual(
            roadmap.normalize("Обновлено: 2026-01-01\n\n| a |"),
            roadmap.normalize("Обновлено: 2026-12-31\n\n| a |"),
        )


if __name__ == "__main__":
    unittest.main()
