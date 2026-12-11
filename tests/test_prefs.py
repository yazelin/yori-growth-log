"""題材設定檔：check_prefs.py 的規格檢查、publish_entry.py 讀設定檔與把偏好放進四格提示。

執行：python3 -m unittest tests.test_prefs
"""
import json, os, subprocess, sys, tempfile, unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import check_prefs      # noqa: E402
import publish_entry    # noqa: E402

GOOD = {"prefer": ["上班族日常", "腦洞日常"], "avoid": [], "tone": "搞笑優先", "next_week": "", "inspirations": []}


def run_check(obj):
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as f:
        f.write(obj if isinstance(obj, str) else json.dumps(obj, ensure_ascii=False))
    try:
        return subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "check_prefs.py"), f.name],
                              capture_output=True, text=True)
    finally:
        os.unlink(f.name)


class CheckPrefsTest(unittest.TestCase):
    def test_good_file_passes(self):
        self.assertEqual(run_check(GOOD).returncode, 0)

    def test_repo_file_passes(self):
        r = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "check_prefs.py"),
                            os.path.join(ROOT, "scripts", "topic_prefs.json")], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_extra_key_fails(self):
        r = run_check({**GOOD, "readers": ["someone"]})
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("readers", r.stdout + r.stderr)

    def test_missing_key_fails(self):
        bad = dict(GOOD)
        del bad["tone"]
        self.assertNotEqual(run_check(bad).returncode, 0)

    def test_too_long_items_fail(self):
        for bad in ({**GOOD, "prefer": ["很" * 21]},
                    {**GOOD, "prefer": [f"題材{i}" for i in range(9)]},
                    {**GOOD, "tone": "笑" * 21},
                    {**GOOD, "next_week": "試" * 201},
                    {**GOOD, "inspirations": ["靈" * 61]},
                    {**GOOD, "inspirations": [f"靈感{i}" for i in range(11)]}):
            self.assertNotEqual(run_check(bad).returncode, 0, bad)

    def test_at_sign_fails(self):
        self.assertNotEqual(run_check({**GOOD, "inspirations": ["@reader 想看影印機"]}).returncode, 0)
        self.assertNotEqual(run_check({**GOOD, "inspirations": ["＠reader 想看影印機"]}).returncode, 0)
        self.assertNotEqual(run_check({**GOOD, "next_week": "回 @someone"}).returncode, 0)

    def test_wrong_types_and_bad_json_fail(self):
        self.assertNotEqual(run_check({**GOOD, "prefer": "上班族日常"}).returncode, 0)
        self.assertNotEqual(run_check({**GOOD, "avoid": [3]}).returncode, 0)
        self.assertNotEqual(run_check("{不是 json").returncode, 0)
        self.assertNotEqual(run_check("[]").returncode, 0)

    def test_limits_are_inclusive(self):
        ok = {**GOOD, "prefer": ["很" * 20] * 8, "tone": "笑" * 20, "next_week": "試" * 200,
              "inspirations": ["靈" * 60] * 10}
        self.assertEqual(run_check(ok).returncode, 0)


class LoadPrefsTest(unittest.TestCase):
    def test_missing_or_invalid_is_ignored(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertIsNone(publish_entry.load_prefs(os.path.join(d, "none.json")))
            p = os.path.join(d, "p.json")
            open(p, "w").write("{壞掉")
            self.assertIsNone(publish_entry.load_prefs(p))
            open(p, "w").write(json.dumps({**GOOD, "extra": 1}))
            self.assertIsNone(publish_entry.load_prefs(p))
            open(p, "w").write(json.dumps(GOOD, ensure_ascii=False))
            self.assertEqual(publish_entry.load_prefs(p), GOOD)


class WriteComicPromptTest(unittest.TestCase):
    COMIC = {"candidates": ["a", "b", "c"], "pick_reason": "x", "category": "檔案", "inspiration": "",
             "banner": "影印機又卡了", "image_prompt": "Panel 1 a\nPanel 2 b\nPanel 3 c\nPanel 4 d"}

    def prompt_for(self, news, prefs):
        seen = []
        def fake_ask(prompt, check, what):
            seen.append(prompt)
            return dict(self.COMIC)
        with mock.patch.object(publish_entry, "ask_json", fake_ask), \
             mock.patch.object(publish_entry.gag_gate, "judge", lambda text: None), \
             mock.patch("sys.stderr"):
            publish_entry.write_comic(news, publish_entry.CATEGORIES, "", None, (), prefs=prefs)
        return seen[0]

    def test_prefs_in_prompt(self):
        prefs = {**GOOD, "avoid": ["加班"], "next_week": "想試試茶水間的故事",
                 "inspirations": ["會議室搶白板筆", "影印機又卡紙"]}
        p = self.prompt_for(["颱風假的新聞"], prefs)
        self.assertIn("Yori 的題材偏好", p)
        self.assertIn("搞笑優先", p)
        self.assertIn("上班族日常", p)
        self.assertIn("腦洞日常", p)
        self.assertIn("加班", p)
        self.assertIn("想試試茶水間的故事", p)
        self.assertIn("- 會議室搶白板筆", p)
        self.assertIn("颱風假的新聞", p)

    def test_inspirations_without_news(self):
        p = self.prompt_for([], {**GOOD, "inspirations": ["影印機又卡紙"]})
        self.assertIn("- 影印機又卡紙", p)
        self.assertNotIn("今天沒有熱門話題清單，從生活裡自己找一個小場面", p)

    def test_no_prefs_keeps_old_prompt(self):
        p = self.prompt_for([], None)
        self.assertNotIn("Yori 的題材偏好", p)
        self.assertIn("今天沒有熱門話題清單，從生活裡自己找一個小場面", p)


if __name__ == "__main__":
    unittest.main()
