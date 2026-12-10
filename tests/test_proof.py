import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agents import proof


def base_issue(**overrides) -> dict:
    issue = {"number": 1, "title": "task", "url": "https://example.com/1", "state": "OPEN"}
    issue.update(overrides)
    return issue


class ProofMarkdownTest(unittest.TestCase):
    def test_needs_run_ignores_markdown(self) -> None:
        self.assertFalse(proof.needs_run([("M", "docs/design/x.md")]))
        self.assertTrue(proof.needs_run([("M", "src/app/main.py")]))

    def test_linkify_skips_code_spans(self) -> None:
        text = "файл `docs/x.md` и docs/x.md"
        rendered = proof.linkify_paths(text, "owner/repo", "abc")
        self.assertIn("`docs/x.md`", rendered)
        self.assertIn("[docs/x.md](https://github.com/owner/repo/blob/abc/docs/x.md)", rendered)

    def test_changed_entries_markdown_links_paths(self) -> None:
        rendered = proof.changed_entries_markdown([("M", "docs/x.md")], "owner/repo", "abc")
        self.assertIn("[docs/x.md](https://github.com/owner/repo/blob/abc/docs/x.md)", rendered)

    def test_unique_shots_drops_duplicates(self) -> None:
        self.assertEqual(proof.unique_shots(["a", "a", "b"]), ["a", "b"])

    def test_fix_mojibake_reverses_cp866(self) -> None:
        correct = "docs: ok, проверено файлов: 56."
        broken = correct.encode("utf-8").decode("cp866")
        self.assertEqual(proof.fix_mojibake(broken), correct)

    def test_build_markdown_omits_empty_sections(self) -> None:
        page = proof.build_markdown(
            issue=base_issue(),
            sections={"goal": "Сделать X."},
            labels=[],
            stat="",
            entries=[],
            shots=[],
            assets=[],
            mermaid=[],
            verify_text="",
            slug="",
            sha="",
            raw_diff="",
        )
        self.assertIn("## Goal", page)
        self.assertNotIn("## Скриншоты", page)
        self.assertNotIn("## Diff", page)
        self.assertNotIn("## Как проверить", page)

    def test_build_markdown_adds_diff_and_run_only_for_code(self) -> None:
        page = proof.build_markdown(
            issue=base_issue(),
            sections={"goal": "X", "verify": "python -m unittest discover -s tests\npython agents/check_docs.py"},
            labels=[],
            stat=" src/x.py | 1 +",
            entries=[("M", "src/x.py")],
            shots=[],
            assets=[],
            mermaid=[],
            verify_text="",
            slug="owner/repo",
            sha="abc",
            raw_diff="+x",
        )
        self.assertIn("## Diff", page)
        self.assertIn("```diff", page)
        self.assertIn("## Как проверить", page)
        self.assertIn("python -m unittest discover -s tests", page)
        self.assertIn("python agents/check_docs.py", page)


if __name__ == "__main__":
    unittest.main()
