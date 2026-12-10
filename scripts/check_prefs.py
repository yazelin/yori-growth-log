#!/usr/bin/env python3
"""題材設定檔（scripts/topic_prefs.json）的規格檢查。

Yori（yori-agent 的 prefs-pr）每天開 PR 改這個檔，prefs-automerge.yml 先跑這支，過了才自動合併。
這是公開 repo：讀者帳號一律不能進來，所以任何欄位含 @ 都退回。
用法：python3 scripts/check_prefs.py scripts/topic_prefs.json（沒問題回 0，有問題印出原因、回 1）
"""
import json, re, sys

KEYS = ["prefer", "avoid", "tone", "next_week", "inspirations"]
OPTIONAL = ["pick"]   # 2026-12-10 起：Yori 每晚寫的題材單（明天想畫什麼）
PICK_RULES = {"idea": 60, "why": 100, "try": 60}
LIST_RULES = {"prefer": (8, 20), "avoid": (8, 20), "inspirations": (10, 60)}   # 最多幾項、每項最多幾字
TEXT_RULES = {"tone": 20, "next_week": 200}                                      # 最多幾字


def check_pick(p):
    """題材單：{idea, why, try, written}，idea 不能空，written 是 YYYY-MM-DD。"""
    if not isinstance(p, dict):
        return ["pick 要是物件"]
    errs = [f"pick 多了鍵：{k}" for k in p if k not in list(PICK_RULES) + ["written"]]
    for k, max_chars in PICK_RULES.items():
        v = p.get(k, "")
        if not isinstance(v, str):
            errs.append(f"pick.{k} 要是字串")
        elif len(v) > max_chars:
            errs.append(f"pick.{k} 超過 {max_chars} 字")
    if not str(p.get("idea", "")).strip():
        errs.append("pick.idea 不能是空的")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(p.get("written", ""))):
        errs.append("pick.written 要是 YYYY-MM-DD")
    return errs


def check(d):
    """回錯誤清單（空的就是沒問題）。"""
    if not isinstance(d, dict):
        return ["整份要是 JSON 物件"]
    errs = [f"多了鍵：{k}" for k in d if k not in KEYS + OPTIONAL] + [f"少了鍵：{k}" for k in KEYS if k not in d]
    if "pick" in d:
        errs += check_pick(d["pick"])
    for k, (max_items, max_chars) in LIST_RULES.items():
        v = d.get(k)
        if k not in d:
            continue
        if not isinstance(v, list) or not all(isinstance(x, str) for x in v):
            errs.append(f"{k} 要是字串清單")
            continue
        if len(v) > max_items:
            errs.append(f"{k} 有 {len(v)} 項，最多 {max_items} 項")
        errs += [f"{k} 的「{x[:10]}…」超過 {max_chars} 字" for x in v if len(x) > max_chars]
    for k, max_chars in TEXT_RULES.items():
        if k not in d:
            continue
        if not isinstance(d[k], str):
            errs.append(f"{k} 要是字串")
        elif len(d[k]) > max_chars:
            errs.append(f"{k} 超過 {max_chars} 字")
    if "@" in json.dumps(d, ensure_ascii=False) or "＠" in json.dumps(d, ensure_ascii=False):
        errs.append("含 @（不能放讀者帳號）")
    return errs


def main(argv):
    if len(argv) != 2:
        print("用法：check_prefs.py <topic_prefs.json>")
        return 2
    try:
        with open(argv[1], encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError) as e:
        print(f"讀不了 {argv[1]}：{e}")
        return 1
    errs = check(d)
    for e in errs:
        print(e)
    if not errs:
        print("題材設定檔檢查通過")
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
