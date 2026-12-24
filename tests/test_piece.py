"""優理自己做的作品：檢查、上站、Larch 逐頁。"""
import copy, json, os, sys, tempfile, unittest
from pathlib import Path
from unittest import mock

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import check_prefs, larch_yori, publish_entry  # noqa: E402

PIECE = {"date": "2026-12-25", "form": "多頁故事", "title": "欠了三年的好", "alt": "一個人 \"看\" 手機", "learned": "已讀也是一種回答。",
         "pages": [{"text": "耶誕夜，十一點四十"}, {"text": ""}, {"text": "「我到家了」"}],
         "caption": "我看了很久。\n\n他後來有回。", "threads": "短文"}


def site(tmp):
    root = Path(tmp)
    for f in ("docs/entries", "docs/assets", "scripts"):
        (root / f).mkdir(parents=True)
    for f in ("docs/index.html", "scripts/entry_template.html"):
        (root / f).write_bytes((ROOT / f).read_bytes())
    (root / "docs/entries/old.html").write_text("")
    (root / "docs/entries.json").write_text(json.dumps([dict(day=1, date="x", label="x", entry="docs/entries/old.html")]))
    (root / "scripts/yori_piece.json").write_text(json.dumps(PIECE))
    d = root / "docs/assets/pieces/2026-12-25"
    d.mkdir(parents=True)
    for n in (1, 2, 3):
        Image.new("RGB", (1080, 1350), (n * 60, 90, 90)).save(d / f"p{n}.webp", "WEBP")
    return root


class PieceTest(unittest.TestCase):
    def test_check(self):
        self.assertEqual(check_prefs.check_piece(PIECE), [])
        def bad(**kw):
            return check_prefs.check_piece({**copy.deepcopy(PIECE), **kw})
        for kw in (dict(title="字" * 17), dict(caption=""), dict(date="2026-02-30"), dict(date=3), dict(pages=[]), dict(pages=[{"text": "a"}] * 9),
                   dict(pages=[{"text": "a", "art": "b"}]), dict(threads="看 @someone"), dict(caption="<b>"), dict(alt="https://x"), dict(extra=1)):
            self.assertTrue(bad(**kw), kw)

    def test_check_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = site(tmp)
            self.assertEqual(check_prefs.check_piece(PIECE, str(root)), [])
            (root / "docs/assets/pieces/2026-12-25/p2.webp").write_text("<script>")
            (root / "docs/assets/pieces/2026-12-25/p3.webp").unlink()
            self.assertEqual(len(check_prefs.check_piece(PIECE, str(root))), 2)

    def test_publish_and_larch(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = site(tmp)
            with mock.patch.object(publish_entry, "ROOT", tmp), mock.patch.object(publish_entry, "PIECE_FILE", str(root / "scripts/yori_piece.json")), \
                 mock.patch.object(publish_entry, "taipei_today", return_value="2026-12-25"):
                self.assertIsNone(publish_entry.load_piece("2026-12-26"))
                d = publish_entry.piece_entry(publish_entry.load_piece("2026-12-25"))
                publish_entry.publish(d, os.path.join(tmp, d["pages"][0]))
            e = json.loads((root / "docs/entries.json").read_text())[-1]
            self.assertEqual((e["short_title"], e["category"], e["form"], len(e["pages"])), ("欠了三年的好", "圖文", "多頁故事", 3))
            self.assertEqual(e["summary"], "耶誕夜，十一點四十")
            page = (root / e["entry"]).read_text()
            self.assertEqual(page.count('class="page"'), 2)
            self.assertNotIn("{{", page)
            self.assertIn("&quot;看&quot;", page)
            with mock.patch.object(larch_yori, "ROOT", root):
                (root / "docs/entries.json").write_text(json.dumps([e]))
                p = larch_yori.posts()[0]
            got = [(l["text"], n) for l, n in larch_yori.page_lines(p)]
            self.assertEqual(got[:3], [("耶誕夜，十一點四十", 1), ("……", 2), ("「我到家了」", 3)])
            self.assertTrue(all(n == 3 for _, n in got[3:]) and len(got) > 3)

    def test_summary(self):
        s = lambda text, cap: publish_entry.piece_entry({**PIECE, "pages": [{"text": text}], "caption": cap})["summary"]
        self.assertEqual(s("「我到了。」\n\n其實還有四站。", "阿德沒有車。"), "「我到了。」其實還有四站。")
        self.assertEqual(s("", "他回：「在找停車位。」後來呢。"), "他回：「在找停車位。」")


if __name__ == "__main__":
    unittest.main()
