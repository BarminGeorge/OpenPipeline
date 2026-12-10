import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agents import merge


class ChecksTest(unittest.TestCase):
    def test_pending_and_failed(self) -> None:
        self.assertEqual(merge.checks_state([{"status": "IN_PROGRESS"}]), "pending")
        self.assertEqual(merge.checks_state([{"conclusion": "FAILURE"}]), "failed")
        self.assertEqual(merge.checks_state([{"conclusion": "SUCCESS"}]), "ok")
        self.assertEqual(merge.checks_state([]), "ok")


class DecisionTest(unittest.TestCase):
    def base(self, **overrides):
        values = {
            "state": "state:approved",
            "needs_human": False,
            "visual": "none",
            "final_pr": False,
            "mergeable": "MERGEABLE",
            "checks": "ok",
            "draft": False,
        }
        values.update(overrides)
        return merge.merge_decision(**values)

    def test_merges_clean_none_task(self) -> None:
        self.assertEqual(self.base()[0], "merge")

    def test_visual_goes_to_human(self) -> None:
        self.assertEqual(self.base(visual="visual")[0], "human")

    def test_final_pr_goes_to_human(self) -> None:
        self.assertEqual(self.base(final_pr=True)[0], "human")

    def test_red_checks_go_to_human(self) -> None:
        self.assertEqual(self.base(checks="failed")[0], "human")

    def test_pending_checks_wait(self) -> None:
        self.assertEqual(self.base(checks="pending")[0], "skip")

    def test_not_approved_is_skipped(self) -> None:
        self.assertEqual(self.base(state="state:review")[0], "skip")

    def test_needs_human_is_skipped(self) -> None:
        self.assertEqual(self.base(needs_human=True)[0], "skip")


if __name__ == "__main__":
    unittest.main()
