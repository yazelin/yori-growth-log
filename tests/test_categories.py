"""2026-12-10 分類改版（時事、日常、腦洞、職場、寓言）：冷卻、舊分類對照、寫手回錯分類時的退回、場景提示。

執行：python3 -m pytest tests/test_categories.py -q
"""
import os, re, sys, unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import publish_entry as pe    # noqa: E402

E = lambda *cats: [{"category": c} for c in cats]


class CategoryTest(unittest.TestCase):
    def test_new_set(self):
        self.assertEqual(pe.CATEGORIES, ["時事", "日常", "腦洞", "職場", "寓言"])

    def test_legacy_mapping(self):
        for old in ["信件", "檔案", "待辦與時間", "會議與溝通", "工具與電腦"]:
            self.assertEqual(pe.norm_category(old), "職場")
        self.assertEqual(pe.norm_category("休息與心情"), "日常")
        self.assertEqual(pe.norm_category("寓言"), "寓言")
        self.assertEqual(pe.norm_category("時事"), "時事")
        self.assertIsNone(pe.norm_category("開發日誌"))
        self.assertIsNone(pe.norm_category(None))

    def test_cooldown_on_new_categories(self):
        allowed = pe.allowed_categories(E("寓言", "腦洞", "時事", "日常"))
        self.assertEqual(allowed, ["腦洞", "職場", "寓言"])   # 只看最近 COOLDOWN（2）篇
        self.assertGreaterEqual(len(allowed), len(pe.CATEGORIES) - pe.COOLDOWN)

    def test_cooldown_maps_legacy_categories(self):
        # 改版前最後兩篇是舊分類：信件→職場、休息與心情→日常，新分類也要冷卻
        self.assertEqual(pe.allowed_categories(E("信件", "休息與心情")), ["時事", "腦洞", "寓言"])
        self.assertEqual(pe.allowed_categories(E("檔案", "會議與溝通")), ["時事", "日常", "腦洞", "寓言"])

    def test_cooldown_ignores_unknown_and_empty(self):
        self.assertEqual(pe.allowed_categories(E("開發日誌", None)), pe.CATEGORIES)
        self.assertEqual(pe.allowed_categories([]), pe.CATEGORIES)

    def test_never_empty(self):
        with mock.patch.object(pe, "COOLDOWN", 10):
            self.assertEqual(pe.allowed_categories(E(*pe.CATEGORIES)), pe.CATEGORIES)

    def test_settle_fallback(self):
        allowed = ["腦洞", "職場", "寓言"]
        self.assertEqual(pe.settle_category("腦洞", allowed), "腦洞")
        self.assertEqual(pe.settle_category("工具與電腦", allowed), "職場")   # 寫手回舊名
        self.assertEqual(pe.settle_category("美食", allowed), "腦洞")        # 不認得就退回第一個
        self.assertEqual(pe.settle_category(None, allowed), "腦洞")
        with mock.patch("sys.stderr"):
            self.assertEqual(pe.settle_category("時事", allowed), "時事")    # 冷卻中照實記

    def test_index_buttons_and_legacy_map_match(self):
        html = open(os.path.join(ROOT, "docs", "index.html"), encoding="utf-8").read()
        btns = re.findall(r'<button data-cat="([^"]+)"', html)
        self.assertEqual([b for b in btns if b not in ("四格", "全部")], pe.CATEGORIES)
        for old, new in pe.LEGACY_CATEGORY.items():
            if old != new:
                self.assertIn(f"'{old}':'{new}'", html)


class WriteComicCategoryTest(unittest.TestCase):
    def run_comic(self, category, allowed, news=("今天寒流，超商關東煮賣光",)):
        seen = []
        comic = {"candidates": [], "category": category, "inspiration": "", "banner": "關東煮",
                 "image_prompt": "Panel 1\nPanel 2\nPanel 3\nPanel 4"}
        def fake_ask(prompt, check, what):
            seen.append(prompt)
            return dict(comic)
        with mock.patch.object(pe, "ask_json", fake_ask), \
             mock.patch.object(pe.gag_gate, "judge", lambda text: None), mock.patch("sys.stderr"):
            c = pe.write_comic(list(news), allowed)
        return c, seen[0]

    def test_category_fallback_in_write_comic(self):
        c, p = self.run_comic("不存在的分類", ["日常", "腦洞"])
        self.assertEqual(c["category"], "日常")
        self.assertIn("題材分類只能從這幾個選：日常、腦洞", p)

    def test_prompt_allows_any_scene_and_trending(self):
        _, p = self.run_comic("時事", pe.CATEGORIES)
        self.assertIn("場景不限辦公室", p)
        self.assertIn("夜市", p)
        self.assertIn("今天的熱門話題", p)
        self.assertIn("今天寒流，超商關東煮賣光", p)


if __name__ == "__main__":
    unittest.main()
