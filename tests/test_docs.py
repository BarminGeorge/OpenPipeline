import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agents import check_docs


class DocsTests(unittest.TestCase):
    def test_extract_links_skips_external_and_anchors(self):
        text = """
[ok](docs/design/map.md)
[web](https://example.com)
[anchor](#section)
![img](assets/logo.png)
```md
[ignored](missing.md)
```
"""
        self.assertEqual(
            check_docs.extract_links(text),
            ["docs/design/map.md", "assets/logo.png"],
        )

    def test_extract_links_strips_anchor_and_query(self):
        self.assertEqual(
            check_docs.extract_links("[x](agents/rules/README.md#rules)"),
            ["agents/rules/README.md"],
        )


if __name__ == "__main__":
    unittest.main()
