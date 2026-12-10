import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agents import labels


class DiffTest(unittest.TestCase):
    def test_missing_extra_and_changed(self) -> None:
        wanted = {
            "keep": {"name": "keep", "color": "111111", "description": "same"},
            "new": {"name": "new", "color": "222222", "description": ""},
            "edit": {"name": "edit", "color": "333333", "description": "new text"},
        }
        current = {
            "keep": {"name": "keep", "color": "111111", "description": "same"},
            "edit": {"name": "edit", "color": "333333", "description": "old text"},
            "old": {"name": "old", "color": "444444", "description": ""},
        }
        delta = labels.diff(wanted, current)
        self.assertEqual(delta["missing"], ["new"])
        self.assertEqual(delta["extra"], ["old"])
        self.assertEqual(delta["changed"], ["edit"])

    def test_no_delta(self) -> None:
        wanted = {"a": {"name": "a", "color": "ABCDEF", "description": "d"}}
        current = {"a": {"name": "a", "color": "abcdef", "description": "d"}}
        self.assertFalse(any(labels.diff(wanted, current).values()))


class FileTest(unittest.TestCase):
    def test_labels_file_has_only_the_task_taxonomy(self) -> None:
        data = labels.desired()
        self.assertIn("kind:epic", data)
        self.assertIn("state:ready", data)
        self.assertIn("needs-human", data)
        for redundant in ("agent-ok", "priority:P1", "area:viewer", "size:M", "kind:docs", "state:blocked", "state:claimed"):
            self.assertNotIn(redundant, data)

    def test_every_label_has_color_and_name(self) -> None:
        for name, item in labels.desired().items():
            self.assertEqual(item["name"], name)
            self.assertRegex(item["color"], r"^[0-9a-f]{6}$")


if __name__ == "__main__":
    unittest.main()
