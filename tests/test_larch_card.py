import unittest
from tests.test_script import ROOT
import larch_yori
import larch_pages

class CardTest(unittest.TestCase):
    def test_card_line(self):
        assert larch_yori.card_line({}) == ""
        assert larch_yori.card_line({"card": {"rule": "請大家配合＝要鼓掌", "status": "懂錯了"}}) == "今天的卡片：「請大家配合＝要鼓掌」（懂錯了）"
    def test_card_is_last_split_line(self):
        body = "第一段。\n\n第二段。" + "\n\n" + larch_yori.card_line({"card": {"rule": "r", "status": "半懂"}})
        assert larch_pages.fallback_split(body)[-1]["text"].strip() == "今天的卡片：「r」（半懂）"

    def test_posts_appends_card_only_to_nonempty_body(self):
        import json
        import tempfile
        from pathlib import Path
        from unittest import mock

        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(larch_yori, "ROOT", Path(tmp)):
            docs = Path(tmp, "docs")
            docs.mkdir()
            (docs / "post.md").write_text("## 圖文短文\n第二段。")
            (docs / "empty.md").write_text("## 今日作品\n第一段。")
            post = dict(date="2026-12-24", title="測試", day=1, image="docs/test.webp",
                        entry_markdown="docs/post.md")
            card = dict(rule="要鼓掌", status="半懂")
            entries = [post, dict(post, card=card), dict(post, card=card, entry_markdown="docs/empty.md")]
            (docs / "entries.json").write_text(json.dumps(entries))
            self.assertEqual([p["body"] for p in larch_yori.posts()],
                             ["第二段。", "第二段。\n\n今天的卡片：「要鼓掌」（半懂）"])
