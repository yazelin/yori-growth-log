import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from tests.test_script import GOOD as SCRIPT, ROOT
import publish_entry

MEMBERS = json.loads((ROOT / "scripts/cast.json").read_text())["members"]
DIARY = dict(short_title="測試", body_md="## 今日作品\n鼓掌。", summary="拍手。", alt="四格")

class PublishTest(unittest.TestCase):
    def test_usable_script_today_or_yesterday_and_unused(self):
        assert publish_entry.usable_script(SCRIPT, [], today="2026-12-24") == SCRIPT
        assert publish_entry.usable_script(SCRIPT, [], today="2026-12-25") == SCRIPT
        assert publish_entry.usable_script(SCRIPT, [], today="2026-12-26") is None
        assert publish_entry.usable_script(SCRIPT, [{"script_date": "2026-12-24"}], today="2026-12-24") is None
        assert publish_entry.usable_script(None, [], today="2026-12-24") is None

    def test_load(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp,"script")
            self.assertIsNone(publish_entry.load_script(path))
            for raw in ("{}", "{", json.dumps(dict(SCRIPT, kind="cabin"))):
                path.write_text(raw)
                self.assertIsNone(publish_entry.load_script(path))
            path.write_text(json.dumps(SCRIPT))
            self.assertEqual(publish_entry.load_script(path), SCRIPT)

    def test_script_to_comic_builds_2x2_prompt(self):
        c = publish_entry.script_to_comic(SCRIPT, MEMBERS)
        p = c["image_prompt"]
        assert p.startswith("Title banner text: 「請大家配合」\n")
        assert all(f"Panel {i}:" in p for i in range(1, 5))
        assert "the Director says: 「請大家配合一下。」" in p
        akai = next(m for m in MEMBERS if m["en"] == "A-Kai")
        assert p.count(akai["look"]) == 1
        for m in MEMBERS:
            for k in ("private", "private_phone"):
                if m.get(k): assert m[k] not in p
        assert "Face break:" in p.split("Panel 4:")[1]
        assert c["script_by"] == "yori" and c["script_date"] == "2026-12-24" and c["card"]["id"] == "card-001"

    def test_auto(self):
        p = publish_entry
        old = dict(id="card-000", rule="要點頭", status="懂了")
        for script in (dict(SCRIPT, callback=old), None):
            with (mock.patch.multiple(p, DRY=True, load_script=mock.Mock(return_value=script),
                  taipei_today=lambda:"2026-12-24", critique=lambda d:None, fold_craft=lambda c:c,
                  load_prefs=lambda:{}, fetch_news=mock.DEFAULT, write_comic=mock.DEFAULT, gemini_text=mock.DEFAULT) as m,
                  mock.patch.object(p.voice_gate,"gate_entry",return_value={"ok":True}),
                  mock.patch.object(p.voice_gate,"feedback",return_value=""),
                  mock.patch.object(p.gag_gate,"judge_v2",return_value={"ok":False}) as judge):
                m["gemini_text"].return_value = json.dumps(DIARY)
                m["write_comic"].return_value = dict(category="職場", image_prompt="x")
                d = p.auto_write([dict(day=999,label="x",short_title="x")])
                prompt = m["gemini_text"].call_args.args[0]
                self.assertIn("Xiao-Yun＝小芸",prompt)
                if script:
                    m["write_comic"].assert_not_called()
                    m["fetch_news"].assert_not_called()
                    judge.assert_called_once_with(d["image_prompt"],card=SCRIPT["card"],callback=old)
                    self.assertEqual((d["script_by"],d["script_date"],d["script_gate"]),("yori",SCRIPT["date"],{"ok":False}))
                    for term in (SCRIPT["card"]["rule"],old["rule"],"最後一段"):
                        self.assertIn(term,prompt)
                    self.assertNotIn("card-001",prompt)
                else:
                    m["write_comic"].assert_called_once()
                    self.assertEqual(d["script_by"],"")
                    judge.assert_not_called()

    def test_card_html_only_when_script_used(self):
        assert publish_entry.card_html({"script_by": "", "card": SCRIPT["card"]}) == ""
        h = publish_entry.card_html({"script_by": "yori", "card": SCRIPT["card"], "callback": None})
        assert "今天照優理的分鏡畫" in h and "請大家配合" in h and "懂錯了" in h and "callback" not in h
    def test_card_html_escapes(self):
        h = publish_entry.card_html({"script_by": "yori", "card": {**SCRIPT["card"], "rule": "<b>&</b>"}, "callback": {"id": "card-000", "rule": "\"x\"", "status": "懂了"}})
        assert "<b>" not in h and "&lt;b&gt;&amp;" in h and "&quot;x&quot;" in h

    def test_publish(self):
        for used in (True, False):
            with tempfile.TemporaryDirectory() as tmp, mock.patch.object(publish_entry,"ROOT",tmp), \
                 mock.patch.object(publish_entry,"taipei_today",return_value="2026-12-25"), \
                 mock.patch.object(publish_entry,"gen_image",side_effect=lambda p,f:Path(f).write_bytes(b"x")):
                root = Path(tmp)
                for folder in ("docs/entries","docs/assets","scripts"):
                    (root/folder).mkdir(parents=True)
                for name in ("docs/index.html","scripts/entry_template.html"):
                    (root/name).write_bytes((ROOT/name).read_bytes())
                (root/"docs/entries/old.html").write_text("")
                entries = root/"docs/entries.json"
                entries.write_text(json.dumps([dict(day=1,date="x",label="x",entry="docs/entries/old.html")]))
                d = dict(DIARY,image_prompt="x")
                if used:
                    d.update(script_by="yori",script_date=SCRIPT["date"],card=SCRIPT["card"],callback=None,script_gate={"ok":False})
                publish_entry.publish(d)
                e = json.loads(entries.read_text())[-1]
                for key in ("script_by","script_date","card","callback","script_gate"):
                    self.assertEqual(e[key],d.get(key,"" if key.startswith("script_") and key!="script_gate" else None))
                page = (root/e["entry"]).read_text()
                self.assertEqual("今天照優理的分鏡畫" in page,used)
                self.assertEqual("yori-card" in page,used)
                self.assertNotIn("{{CARD_HTML}}",page)
