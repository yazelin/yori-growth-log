import json
import tempfile
import unittest
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import check_prefs

GOOD = {"date": "2026-12-24", "kind": "office", "category": "職場", "title": "請大家配合",
        "rule": "主管說請大家配合，意思是不准有意見",
        "panels": [{"scene": "Office, the Director at the whiteboard.", "speaker": "the Director", "line": "請大家配合一下。"},
                   {"scene": "Yori stands up.", "speaker": "Yori", "line": "收到！"},
                   {"scene": "Yori starts clapping rhythmically.", "speaker": "", "line": ""},
                   {"scene": "Whole office clapping, A-Kai facepalms.", "speaker": "A-Kai", "line": "不是這種配合。"}],
        "face_break": "Yori's face turns into a simple proud doodle, a bit more exaggerated than usual",
        "technique": "tech-003",
        "card": {"id": "card-001", "rule": "人類說「請大家配合」＝要一起鼓掌", "how": "看主任說完大家都點頭", "status": "懂錯了", "icon": "拍手的小手"},
        "callback": None}

class CheckScriptTest(unittest.TestCase):
    def test_empty_object_means_no_script(self): self.assertEqual(check_prefs.check_script({}), [])
    def test_good_script_passes(self): self.assertEqual(check_prefs.check_script(GOOD), [])
    def test_bad_scripts_rejected(self):
        bad_panels = [dict(p) for p in GOOD["panels"]]
        bad_panels[1]["speaker"] = "周杰倫"
        for bad in ({**GOOD, "kind": "cabin"}, {**GOOD, "title": "字" * 9}, {**GOOD, "panels": GOOD["panels"][:3]},
                    {**GOOD, "panels": bad_panels}, {**GOOD, "card": {**GOOD["card"], "status": "全懂"}},
                    {**GOOD, "rule": "@someone 說的"}, {**GOOD, "rule": "看 https://x.y"}, {**GOOD, "extra": 1},
                    {**GOOD, "date": "12/24"}, {**GOOD, "callback": {"id": "card-000"}}):
            self.assertTrue(check_prefs.check_script(bad), bad)
    def test_speakers_match_cast(self):
        cast = json.loads((ROOT / "scripts/cast.json").read_text())
        self.assertEqual(set(check_prefs.SPEAKERS) - {"", "Yori"}, {m["en"] for m in cast["members"]})

    def test_cli_dispatches_by_filename(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, "yori_script.json")
            for obj, code in [(GOOD, 0), ({"kind": "cabin"}, 1)]:
                path.write_text(json.dumps(obj))
                self.assertEqual(check_prefs.main(["check", str(path)]), code)

    def test_repo_file_passes(self):
        self.assertEqual(check_prefs.main(["check", str(ROOT / "scripts/yori_script.json")]), 0)

    def test_nested_fields(self):
        card = GOOD["card"]
        old = {k: card[k] for k in ("id", "rule", "status")}
        self.assertEqual(check_prefs.check_script(dict(GOOD, callback=old, technique="")), [])
        for patch in (dict(date="2026-02-30"), dict(category="其他"), dict(card=dict(card, private="x")),
                      dict(callback=dict(old, rule="＠someone")), dict(card=dict(card, how="HTTP://x")),
                      dict(panels=[None]*4), dict(panels=[dict(GOOD["panels"][0], scene=" ")]*4),
                      dict(panels=[dict(GOOD["panels"][0], line="字"*21)]*4)):
            self.assertTrue(check_prefs.check_script(dict(GOOD, **patch)))
