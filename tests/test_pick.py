"""Yori 的題材單（topic_prefs.json 的 pick，2026-12-10 起）：規格檢查、產線選用、寫四格時當主題材。

執行：python3 -m unittest tests.test_pick
"""
import json, os, sys, unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import check_prefs      # noqa: E402
import publish_entry    # noqa: E402

BASE = {"prefer": ["上班族日常"], "avoid": [], "tone": "搞笑優先", "next_week": "", "inspirations": []}
PICK = {"idea": "釘書機只剩最後一根針的那一刻", "why": "長尾夾那篇從小文具切入最順", "try": "第四格只放表情不放字", "written": "2026-12-10"}


class CheckPickTest(unittest.TestCase):
    def test_pick_is_optional_and_valid_pick_passes(self):
        self.assertEqual(check_prefs.check(BASE), [])
        self.assertEqual(check_prefs.check({**BASE, "pick": PICK}), [])

    def test_bad_picks_are_rejected(self):
        for bad in ({**PICK, "idea": ""}, {**PICK, "idea": "字" * 61}, {**PICK, "why": "字" * 101},
                    {**PICK, "written": "12/10"}, {**PICK, "extra": "x"}, "釘書機", {**PICK, "idea": "@someone 的點子"}):
            self.assertTrue(check_prefs.check({**BASE, "pick": bad}), bad)

    def test_other_unknown_keys_still_rejected(self):
        self.assertTrue(check_prefs.check({**BASE, "plan": {}}))


class UsablePickTest(unittest.TestCase):
    def test_today_or_yesterday_and_unused(self):
        prefs = {**BASE, "pick": PICK}
        self.assertEqual(publish_entry.usable_pick(prefs, [], today="2026-12-10"), PICK)
        self.assertEqual(publish_entry.usable_pick(prefs, [], today="2026-12-11"), PICK)

    def test_too_old_used_or_missing(self):
        prefs = {**BASE, "pick": PICK}
        self.assertIsNone(publish_entry.usable_pick(prefs, [], today="2026-12-12"))
        self.assertIsNone(publish_entry.usable_pick(prefs, [{"pick": PICK["idea"]}], today="2026-12-10"))
        self.assertIsNone(publish_entry.usable_pick(BASE, [], today="2026-12-10"))
        self.assertIsNone(publish_entry.usable_pick(None, [], today="2026-12-10"))


class WriteComicWithPickTest(unittest.TestCase):
    def test_pick_becomes_the_source_and_is_recorded(self):
        seen = []
        comic = {"candidates": ["a", "b", "c"], "pick_reason": "x", "category": "工具與電腦",
                 "inspiration": PICK["idea"], "banner": "最後一根",
                 "image_prompt": "Panel 1 a\nPanel 2 b\nPanel 3 c\nPanel 4 d"}

        def fake_ask(prompt, check, what):
            seen.append(prompt)
            return dict(comic)
        with mock.patch.object(publish_entry, "ask_json", fake_ask), \
             mock.patch.object(publish_entry.gag_gate, "judge", return_value={"ok": True, "hits": [], "runs": 2, "funny": 7}):
            c = publish_entry.write_comic(["新聞一則"], ["工具與電腦"], pick=PICK)
        self.assertIn("題材：" + PICK["idea"], seen[0])
        self.assertIn(PICK["try"], seen[0])
        self.assertNotIn("新聞一則", seen[0])
        self.assertEqual(c["pick"], PICK["idea"])
        self.assertEqual(c["inspiration"], PICK["idea"])

    def test_without_pick_nothing_changes(self):
        comic = {"candidates": [], "category": "工具與電腦", "inspiration": "新聞一則", "banner": "x",
                 "image_prompt": "Panel 1\nPanel 2\nPanel 3\nPanel 4"}
        with mock.patch.object(publish_entry, "ask_json", lambda *a: dict(comic)), \
             mock.patch.object(publish_entry.gag_gate, "judge", return_value={"ok": True, "hits": [], "runs": 2, "funny": 7}):
            c = publish_entry.write_comic(["新聞一則"], ["工具與電腦"])
        self.assertNotIn("pick", c)


if __name__ == "__main__":
    unittest.main()
