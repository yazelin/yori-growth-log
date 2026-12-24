"""首頁改版（2026-12-10）後，每晚發佈對 docs/index.html 的那一步還接得上。

拿 repo 裡現在的 docs/index.html、entries.json 複製到暫存資料夾，整段跑一次 publish()（給現成的圖，不產圖），
確認 hero 圖換成新的一篇、新卡在列表最前面、頁面 JS 讀得到的錨點都還在。

執行：python3 -m pytest tests/test_publish_index.py -q
"""
import io, json, os, re, shutil, sys, tempfile, unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import publish_entry    # noqa: E402

ENTRY = {"short_title": "測試用的一篇", "summary": "只在測試裡出現的摘要。", "body_md": "第一段。\n\n第二段。",
         "image_prompt": "Panel 1 test", "alt": "測試圖", "category": "檔案"}


def _png():
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", (64, 64), "white").save(buf, "PNG")
    return buf.getvalue()


class PublishIndexTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        entries = json.load(open(os.path.join(ROOT, "docs", "entries.json")))
        last = entries[-1]
        for rel in ("docs/index.html", "docs/entries.json", "scripts/entry_template.html", last["entry"]):
            os.makedirs(os.path.join(self.tmp, os.path.dirname(rel)), exist_ok=True)
            shutil.copy(os.path.join(ROOT, rel), os.path.join(self.tmp, rel))
        os.makedirs(os.path.join(self.tmp, "docs", "assets", "thumbs"), exist_ok=True)
        self.next_day = last["day"] + 1
        self.slug = f"day-{self.next_day:04d}"
        self.img = os.path.join(self.tmp, "ready.png")
        open(self.img, "wb").write(_png())

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def _publish(self):
        with mock.patch.object(publish_entry, "ROOT", self.tmp), \
             mock.patch.object(publish_entry, "taipei_today", lambda: "2099-01-01"), \
             mock.patch.dict(os.environ, {"FORCE_TODAY": "1"}):
            publish_entry.publish(dict(ENTRY), self.img)
        return open(os.path.join(self.tmp, "docs", "index.html")).read()

    def test_hero_and_first_card_become_the_new_entry(self):
        before = open(os.path.join(self.tmp, "docs", "index.html")).read()
        n_before = before.count('<article class="card"')
        idx = self._publish()
        img_name = f"{self.slug}-yori-growth-log.webp"
        hero = re.search(r'<figure class="hero-card"><img src="([^"]+)"', idx).group(1)
        self.assertEqual(hero, f"assets/{img_name}")
        first = re.search(r'<div class="grid"><article class="card"[^>]*>.*?</article>', idx).group(0)
        self.assertIn(f'href="entries/{self.slug}.html"', first)
        self.assertIn(f"assets/thumbs/{img_name}", first)
        self.assertIn("<h3>測試用的一篇</h3>", first)
        self.assertIn('data-cat="檔案"', first)
        self.assertEqual(idx.count('<article class="card"'), n_before + 1)
        # 圖、縮圖、整篇 html 都有寫出來
        for rel in (f"docs/assets/{img_name}", f"docs/assets/thumbs/{img_name}", f"docs/entries/{self.slug}.html"):
            self.assertTrue(os.path.exists(os.path.join(self.tmp, rel)), rel)

    def test_page_script_anchors_still_present(self):
        idx = self._publish()
        # 頁面 JS 用這些 id 填最新一篇標題、連結與連載篇數；少了就會顯示空白
        for anchor in ('id="hero-link"', 'id="latest-title"', 'id="latest-go"', 'id="stats"', "fetch('entries.json'",
                       'class="cat-bar"', 'data-cat="四格"', "instagram.com/yori.j303", "threads.com/@yori.j303"):
            self.assertIn(anchor, idx)
        self.assertNotRegex(idx, r"Day 0000–\d{4} entries")   # 舊版的英文篇數徽章已拿掉，篇數改由 JS 算

    def test_entry_has_share_card(self):
        """貼到 FB、LINE 要有標題、摘要與圖；摘要裡的引號不能弄壞標籤。"""
        with mock.patch.dict(ENTRY, {"summary": '他說"好"，就走了。'}):
            self._publish()
        h = open(os.path.join(self.tmp, "docs", "entries", f"{self.slug}.html")).read()
        head = h[:h.index("</head>")]
        self.assertNotIn("{{", head)
        self.assertIn('<meta property="og:description" content="他說&quot;好&quot;，就走了。">', head)
        self.assertIn(f'assets/{self.slug}-yori-growth-log.webp">', head)
        self.assertIn(f'<link rel="canonical" href="https://yazelin.github.io/yori-growth-log/entries/{self.slug}.html">', head)

    def test_missing_anchor_stops_before_writing_any_file(self):
        p = os.path.join(self.tmp, "docs", "index.html")
        open(p, "w").write("<html><body>改壞的首頁</body></html>")
        with self.assertRaises(RuntimeError):
            self._publish()
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "docs", "assets", f"{self.slug}-yori-growth-log.webp")))
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "docs", "entries", f"{self.slug}.html")))


if __name__ == "__main__":
    unittest.main()
