import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agents import epic_watch


def epic(**overrides) -> dict:
    data = {"number": 10, "state_value": "OPEN", "needs_human": False, "states": []}
    data.update(overrides)
    return data


def child(number: int, state: str = "CLOSED") -> dict:
    return {"number": number, "state_value": state}


class EpicReadyTest(unittest.TestCase):
    def test_all_children_closed(self) -> None:
        self.assertTrue(epic_watch.epic_ready(epic(), [child(1), child(2)], []))

    def test_open_child_blocks(self) -> None:
        self.assertFalse(epic_watch.epic_ready(epic(), [child(1), child(2, "OPEN")], []))

    def test_existing_final_pr_blocks(self) -> None:
        prs = [{"number": 30, "body": "Closes #10", "headRefName": "epic/10-map"}]
        self.assertFalse(epic_watch.epic_ready(epic(), [child(1)], prs))

    def test_already_labeled(self) -> None:
        self.assertFalse(
            epic_watch.epic_ready(epic(states=["state:epic-final"]), [child(1)], [])
        )

    def test_needs_human_blocks(self) -> None:
        self.assertFalse(epic_watch.epic_ready(epic(needs_human=True), [child(1)], []))


if __name__ == "__main__":
    unittest.main()
