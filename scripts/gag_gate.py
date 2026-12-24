#!/usr/bin/env python3
"""四格閘門：畫圖前先量「遮住第四格猜不猜得到結局」。

做法：只給審稿人前三格，請他猜第四格三種收尾；再給全篇，判斷真正的收尾有沒有被猜中，並打好笑分數。
評 RUNS 次，任何一次被猜中、或分數低於 MIN_FUNNY 就算沒過。

2026-11-13 量過（每則評三次，deepseek-v4.1-flash）：
  真人畫的四格十則（Peanuts 1965 年 1 月，逐格轉寫）：30 次裡被猜中 1 次，分數平均 6.2
  同十則故意弄壞（結局提前講掉、第四格平鋪直敘）：分數平均 4.2，十則裡七則掉到 3 分
  優理第 95 到 104 天的舊稿：30 次裡被猜中 22 次，分數平均 6.6
分數只分得出「弄壞的」，分不出真人和優理；猜中率才分得開，所以門檻以猜中為主。

審稿人出錯時回 None，呼叫端當成沒審、照常往下走（這道閘門不擋發佈）。

2026-12 新判準：一眼懂、點頭度、成長。ENFORCE 只開啟已驗證能區分的項目。
優理稿一律只記錄、不退稿；一眼懂與點頭度都沒開時，備用稿沿用舊閘門。猜中次數在新判準只供參考。
2026-12-24 量測（每則審三次；真人 12 則是 xkcd 意譯，成長兩組是手寫樣本）：
  組          n   clear_rate nod_mean growth_rate guessed_rate funny_mean
  human       12  0.42       5.67     -           0.25         5.42
  yori 舊稿   13  0.54       7.15     -           0.26         6.08
  broken      12  0.08       5.08     -           0.08         3.92
  growth_pos  5   1.00       7.80     1.00        0.40         6.00
  growth_neg  5   1.00       7.20     0.00        0.60         6.00
一眼懂與點頭度分不開真人稿和優理舊稿（舊稿還比較高），只記錄不擋；只有成長分得開。
  python3 scripts/gag_gate.py --calibrate human=human.json yori=yori.json --runs 3

本機用法：
  python3 scripts/gag_gate.py --day 104          # 量某一天的舊稿
  python3 scripts/gag_gate.py --text script.txt  # 量一份分鏡
"""
import argparse, statistics
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
import json, os, re, sys, time, urllib.request
from net_retry import load_json

LLM_BASE = "https://llm-share.duotify.com/v1"
MODEL = "deepseek-v4.1-flash"   # llmshare 只用這一個模型
RUNS = 2
MIN_FUNNY = 5


def _ask(prompt, temp):
    body = {"model": MODEL, "temperature": temp, "messages": [{"role": "user", "content": prompt}]}
    req = urllib.request.Request(LLM_BASE + "/chat/completions", json.dumps(body).encode(),
        {"Content-Type": "application/json", "Authorization": "Bearer " + os.environ["LLMSHARE_API_KEY"]})
    raw = load_json(req, 300, label="四格閘門")["choices"][0]["message"]["content"]
    return json.loads(raw[raw.index("{"):raw.rindex("}") + 1], strict=False)


def _guess(script, ask):
    head = re.split(r"Panel\s*4\s*[:：]", script, maxsplit=1)[0]
    g = ask("下面是一則四格漫畫的前三格分鏡（第四格被遮住）。你是讀者，猜第四格最可能怎麼收尾，"
            "寫三個不同的猜測，每個一句話。\n\n" + head.strip() +
            '\n\n只輸出 JSON：{"guesses": ["猜測一", "猜測二", "猜測三"]}', 0.7)
    return [str(x) for x in g["guesses"]]


def judge_once(script, ask=_ask):
    guesses = _guess(script, ask)
    v = ask("你是四格漫畫編輯。下面是一則四格的完整分鏡，以及一位讀者只看前三格時對第四格的三個猜測。\n\n"
            "## 分鏡\n" + script.strip() + "\n\n## 讀者的猜測\n" + "\n".join(f"- {x}" for x in guesses) +
            "\n\n判斷兩件事：\n1. guessed：第四格真正的收尾，是否和任何一個猜測實質相同（同一個反轉、同一個揭露）。\n"
            "2. funny：沒看過這系列的陌生讀者，看完四格會笑的程度，1 到 10 的整數。"
            "1 是沒有笑點，3 是第四格只是把前面講過的再講一次或平鋪直敘，5 是看得懂哪裡想好笑但不會笑，"
            "7 是會微笑，9 是會笑出聲。\n"
            '只輸出 JSON：{"guessed": true 或 false, "hit": "被猜中的那個猜測原文（沒猜中就空字串）", '
            '"funny": 整數, "why": "一句話"}', 0)
    return {"guessed": bool(v["guessed"]), "hit": str(v.get("hit") or ""), "funny": int(v["funny"]),
            "why": str(v.get("why", "")), "guesses": guesses}


def _collect(runs, review):
    got = []
    for _ in range(runs):
        for attempt in range(2):
            try:
                got.append(review()); break
            except Exception as e:
                print(f"四格閘門審稿失敗：{e!r}"[:200], file=sys.stderr); time.sleep(8)
    return got


def judge(script, runs=RUNS, ask=_ask):
    """回 {"ok", "hits": 被猜中的猜測, "funny": 最低分, "why": [...], "runs": n}；審稿人全都出錯回 None。"""
    got = _collect(runs, lambda: judge_once(script, ask))
    if not got:
        return None
    hits = [r["hit"] or "（審稿人沒寫是哪一個）" for r in got if r["guessed"]]
    funny = min(r["funny"] for r in got)
    return {"ok": not hits and funny >= MIN_FUNNY, "hits": hits, "funny": funny,
            "why": [r["why"] for r in got], "runs": len(got)}


def feedback(v):
    lines = []
    if v["hits"]:
        lines.append("讀者只看前三格，就猜到第四格了：")
        lines += [f"- {h}" for h in v["hits"]]
    if v["funny"] < MIN_FUNNY:
        lines.append(f"編輯給的好笑分數是 {v['funny']}（滿分 10）。")
    lines += [f"編輯：{w}" for w in v["why"]]
    lines.append("寫新的一稿：前三格只鋪陳，指向結局的動作、道具、台詞全部留到第四格；"
                 "結局換到讀者想的方向以外，需要的話整個題材的切入點一起換。")
    return "\n".join(lines)


ENFORCE = {"clear": False, "nod": False, "growth": True}
MIN_NOD = 6
SEP_CLEAR = 0.3
SEP_NOD = 1.5
SEP_GROWTH_POS = 0.8
SEP_GROWTH_NEG = 0.2


def judge_v2(script, card=None, callback=None, runs=RUNS, ask=_ask):
    context = ""
    if card is not None:
        context = "\n這篇優理學到的卡片：" + json.dumps(card, ensure_ascii=False)
        if callback:
            context += "\n用上的舊卡：" + json.dumps(callback, ensure_ascii=False)
        context += "\ngrowth：優理在這篇有沒有學到或用上什麼，跟給的卡片對不對得上。"

    def review():
        guesses = _guess(script, ask)
        v = ask("你是四格漫畫編輯。完整分鏡：\n" + script + "\n讀者的猜測：\n" + "\n".join(guesses)
                + context + "\nclear：不讀小字、不推理，看第四格就知道哪裡好笑。"
                "nod：上班族讀者會不會覺得『對就是這樣』。guessed：有沒有猜中第四格的反轉。"
                "funny：陌生讀者覺得多好笑。兩項分數都從一到十，越高越好。"
                '只輸出 JSON：{"clear":布林值,"nod":整數,"growth":布林值,"guessed":布林值,'
                '"funny":整數,"why":"一句話"}', 0)
        for key in ("nod", "funny"):
            if type(v[key]) is not int or not 1 <= v[key] <= 10:
                raise ValueError(f"{key} 分數不符")
        for key in ("clear", "guessed", "growth"):
            if (key != "growth" or card is not None) and not isinstance(v[key], bool):
                raise ValueError(f"{key} 須為布林值")
        if not isinstance(v["why"], str):
            raise ValueError("缺少審稿理由")
        return v

    got = _collect(runs, review)
    if not got:
        return None
    clear = all(v["clear"] for v in got)
    nod = min(v["nod"] for v in got)
    growth = all(v["growth"] for v in got) if card is not None else None
    passed = {"clear": clear, "nod": nod >= MIN_NOD, "growth": growth is not False}   # 沒有卡片的備用稿不看成長
    return {"clear": clear, "nod": nod, "growth": growth, "runs": len(got),
            "guessed": sum(v["guessed"] for v in got), "funny": min(v["funny"] for v in got),
            "why": [v["why"] for v in got], "ok": all(passed[k] for k in passed if ENFORCE[k])}


def judge_auto(script, ask=_ask):
    gate = judge_v2 if ENFORCE["clear"] or ENFORCE["nod"] else judge   # 備用稿沒有卡片，只開成長時仍用舊閘門
    return gate(script) if ask is _ask else gate(script, ask=ask)


def feedback_auto(v):
    if "clear" not in v:
        return feedback(v)
    lines = []
    if not v["clear"]:
        lines.append("笑點看不懂。")
    if v["nod"] < MIN_NOD:
        lines.append(f"點頭度只有 {v['nod']} 分，請抓住上班族熟悉的情境。")
    if v["growth"] is False:
        lines.append("成長和卡片對不上。")
    return "\n".join(lines + v["why"] + ["第四格不靠小字、不靠推理，一眼看懂。"])


def calibrate(sets, runs=3, ask=_ask, workers=1):
    stats = {}
    for name, items in sets.items():
        with ThreadPoolExecutor(max_workers=workers) as pool:
            results = list(pool.map(lambda item: judge_v2(
                item["script"], item.get("card"), item.get("callback"), runs, ask), items))
        valid = [v for v in results if v is not None]
        growth = [v["growth"] for v in valid if v["growth"] is not None]
        total = sum(v["runs"] for v in valid)
        stats[name] = {
            "n": len(valid), "items": results,
            "clear_rate": statistics.mean(v["clear"] for v in valid) if valid else None,
            "nod_mean": statistics.mean(v["nod"] for v in valid) if valid else None,
            "growth_rate": statistics.mean(growth) if growth else None,
            "guessed_rate": sum(v["guessed"] for v in valid) / total if total else None,
            "funny_mean": statistics.mean(v["funny"] for v in valid) if valid else None,
        }
    return stats


def separates(stats):
    def gap(key, threshold):
        human = stats.get("human", {}).get(key)
        yori = stats.get("yori", {}).get(key)
        return human is not None and yori is not None and Decimal(str(human)) - Decimal(str(yori)) >= Decimal(str(threshold))

    pos = stats.get("growth_pos", {}).get("growth_rate")
    neg = stats.get("growth_neg", {}).get("growth_rate")
    return {"clear": gap("clear_rate", SEP_CLEAR), "nod": gap("nod_mean", SEP_NOD),
            "growth": pos is not None and neg is not None and pos >= SEP_GROWTH_POS and neg <= SEP_GROWTH_NEG}


def _calibrate_cli(argv):
    parser = argparse.ArgumentParser()
    parser.add_argument("--calibrate", nargs="+", required=True)
    parser.add_argument("--runs", type=int, default=3)
    args = parser.parse_args(argv)
    sets = {}
    for spec in args.calibrate:
        name, sep, path = spec.partition("=")
        if not sep or not name or not path or args.runs < 1:
            parser.error("請指定組名與檔案路徑，評稿次數至少一次")
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        sets[name] = data["items"] if isinstance(data, dict) else data   # 檔案可以帶 note
    stats = calibrate(sets, args.runs, workers=2)   # 閘道有每分鐘上限，開多會一直 429
    print(json.dumps({"stats": stats, "separates": separates(stats)}, ensure_ascii=False, indent=2))


def _selftest():
    seq = iter([{"guesses": ["a", "b", "c"]}, {"guessed": True, "hit": "b", "funny": 7, "why": "x"},
                {"guesses": ["a", "b", "c"]}, {"guessed": False, "hit": "", "funny": 6, "why": "y"}])
    v = judge("Panel 1: a Panel 2: b Panel 3: c Panel 4: d", ask=lambda p, t: next(seq))
    assert v == {"ok": False, "hits": ["b"], "funny": 6, "why": ["x", "y"], "runs": 2}, v
    seq = iter([{"guesses": ["a"]}, {"guessed": False, "funny": 4, "why": "z"}])
    v = judge("Panel 1: a Panel 4: d", runs=1, ask=lambda p, t: next(seq))
    assert v["ok"] is False and not v["hits"] and "4" in feedback(v), v
    seen = []
    def spy(p, t):
        seen.append(p)
        return {"guesses": ["a"]} if len(seen) == 1 else {"guessed": False, "funny": 8, "why": ""}
    assert judge("Panel 1: a Panel 3: c Panel 4: SECRET", runs=1, ask=spy)["ok"]
    assert "SECRET" not in seen[0] and "SECRET" in seen[1]      # 猜的時候看不到第四格
    def boom(p, t): raise RuntimeError("down")
    global time
    class _T:                                                    # 自測不真的等
        sleep = staticmethod(lambda s: None)
    real, time = time, _T
    try:
        assert judge("Panel 1: a Panel 4: d", ask=boom) is None
    finally:
        time = real
    print("selftest ok")


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["--selftest"]:
        _selftest()
    elif a[:1] == ["--calibrate"]:
        _calibrate_cli(a)
    elif a[:1] == ["--day"]:
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        es = json.load(open(os.path.join(root, "docs/entries.json")))
        e = next(x for x in (es if isinstance(es, list) else es["entries"]) if x["day"] == int(a[1]))
        print(json.dumps(judge(e["comic"]), ensure_ascii=False, indent=1))
    elif a[:1] == ["--text"]:
        print(json.dumps(judge(open(a[1], encoding="utf-8").read()), ensure_ascii=False, indent=1))
    else:
        print(__doc__)
