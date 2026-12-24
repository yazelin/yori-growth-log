import unittest
from unittest import mock
from tests.test_script import ROOT
import gag_gate

V = dict(clear=False, nod=5, growth=True, guessed=True, funny=7, why="太小")
def fake(verdicts, guesses=("a", "b", "c")):
    seq = iter(x for v in verdicts for x in ({"guesses": list(guesses)}, v))
    return lambda p, t: next(seq)


class GateTest(unittest.TestCase):
    def test_v2_min_and_all(self):
        v = gag_gate.judge_v2("Panel 1: a Panel 4: d", card={"rule": "r"}, ask=fake([
            {"clear": True, "nod": 7, "growth": True, "guessed": False, "funny": 6, "why": "x"},
            {"clear": False, "nod": 5, "growth": True, "guessed": True, "funny": 7, "why": "y"}]))
        assert v["clear"] is False and v["nod"] == 5 and v["growth"] is True and v["guessed"] == 1 and v["funny"] == 6 and v["runs"] == 2

    def test_v2_ok_follows_enforce(self):
        for key in (None, "clear", "nod", "growth"):
            with mock.patch.dict(gag_gate.ENFORCE, {k: k == key for k in gag_gate.ENFORCE}):
                v = gag_gate.judge_v2("x", card={"rule":"r"}, runs=1, ask=fake([dict(V, growth=False)]))
                self.assertEqual(v["ok"], key is None)

    def test_growth_only_does_not_touch_fallback(self):
        with mock.patch.dict(gag_gate.ENFORCE, {"clear": False, "nod": False, "growth": True}):
            with mock.patch.object(gag_gate, "judge") as old:
                self.assertIs(gag_gate.judge_auto("x"), old.return_value)
            v = gag_gate.judge_v2("x", runs=1, ask=fake([V]))
            self.assertTrue(v["ok"])

    def test_prompts(self):
        for card in (None, {"rule":"新卡"}):
            spy = mock.Mock(side_effect=fake([V]))
            v = gag_gate.judge_v2("Panel 1: a Panel 4: SECRET", card, {"rule":"舊卡內容"}, 1, spy)
            first, second = [call.args[0] for call in spy.call_args_list]
            self.assertNotIn("SECRET", first)
            self.assertIn("SECRET", second)
            self.assertNotIn("卡片", first)
            self.assertEqual("卡片" in second, bool(card))
            self.assertEqual("舊卡內容" in second, bool(card))
            self.assertIs(v["growth"], True if card else None)

    @mock.patch("gag_gate.time.sleep")
    def test_errors(self, sleep):
        self.assertIsNone(gag_gate.judge_v2("x", ask=mock.Mock(side_effect=RuntimeError)))

    def test_auto(self):
        with mock.patch.object(gag_gate, "judge") as old, mock.patch.object(gag_gate, "judge_v2") as new:
            self.assertIs(gag_gate.judge_auto("x"), old.return_value)
            with mock.patch.dict(gag_gate.ENFORCE, {"clear": True}):
                self.assertIs(gag_gate.judge_auto("x"), new.return_value)

    def test_feedback_auto(self):
        old = dict(hits=["a"], funny=4, why=["x"])
        self.assertEqual(gag_gate.feedback_auto(old), gag_gate.feedback(old))
        self.assertIn("一眼", gag_gate.feedback_auto(dict(V, why=["太小"])))

    def test_calibrate_and_separates(self):
        stats = {"human": {"clear_rate": 0.9, "nod_mean": 7.0, "growth_rate": None},
                 "yori": {"clear_rate": 0.4, "nod_mean": 5.0, "growth_rate": None},
                 "growth_pos": {"growth_rate": 0.9}, "growth_neg": {"growth_rate": 0.1}}
        assert gag_gate.separates(stats) == {"clear": True, "nod": True, "growth": True}
        assert gag_gate.separates({**stats, "yori": {"clear_rate": 0.7, "nod_mean": 6.0}})["clear"] is False

        self.assertFalse(any(gag_gate.separates({}).values()))
        items = [dict(id=str(i), script="x") for i in range(2)]
        sets = {"human": items, "yori": [items[0], dict(items[1], card={"rule":"r"})]}
        result = gag_gate.calibrate(sets, 1, fake([V, dict(V, clear=True, nod=9)]*2))
        for r in result.values():
            self.assertEqual((r["n"], r["clear_rate"], r["nod_mean"], r["guessed_rate"], r["funny_mean"]), (2,.5,7,1,7))
        self.assertIsNone(result["human"]["growth_rate"])
        self.assertEqual(result["yori"]["growth_rate"], 1)
