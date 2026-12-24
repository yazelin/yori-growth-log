#!/usr/bin/env python3
"""題材設定檔與分鏡檔的規格檢查。

Yori（yori-agent 的 prefs-pr）每天開 PR 更新設定或分鏡，prefs-automerge.yml 先跑這支，過了才自動合併。
這是公開 repo：讀者帳號一律不能進來，所以任何欄位含 @ 都退回。
用法：python3 scripts/check_prefs.py scripts/topic_prefs.json（沒問題回 0，有問題印出原因、回 1）
"""
import datetime, json, os, re, sys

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


SCRIPT_KEYS = ["date", "kind", "category", "title", "rule", "panels", "face_break", "technique", "card", "callback"]
SCRIPT_KINDS = ["office"]
SCRIPT_CATEGORIES = ["時事", "日常", "腦洞", "職場", "寓言"]  # 跟 publish_entry.CATEGORIES 同步
SPEAKERS = ["", "Yori", "A-Kai", "Xiao-Yun", "Sister Zhou", "the Director"]
CARD_STATUS = ["懂錯了", "半懂", "懂了"]
SCRIPT_LIMITS = {"title": 8, "rule": 40, "scene": 400, "line": 20, "face_break": 120,
                 "technique": 20, "card_id": 20, "card_rule": 40, "card_how": 60, "card_icon": 30}
SCRIPT_MAX_CHARS = 4000


def check_script(d):
    if d == {}:
        return []
    if not isinstance(d, dict) or set(d) != set(SCRIPT_KEYS):
        return ["分鏡欄位不符"]
    errs = []
    raw = json.dumps(d, ensure_ascii=False)
    if len(raw) > SCRIPT_MAX_CHARS:
        errs.append(f"分鏡超過 {SCRIPT_MAX_CHARS} 字")
    if re.search(r"[@＠]|http|www\.|://", raw, re.I):
        errs.append("分鏡含帳號標記或網址")
    try:
        date = d["date"]
        if not isinstance(date, str) or datetime.date.fromisoformat(date).isoformat() != date:
            raise ValueError
    except ValueError:
        errs.append("日期須為有效的 YYYY-MM-DD")
    if d["kind"] not in SCRIPT_KINDS or d["category"] not in SCRIPT_CATEGORIES:
        errs.append("篇型或分類不符")

    def field(obj, key, prefix=""):
        value = obj[key]
        limit = SCRIPT_LIMITS[prefix + key]
        if not isinstance(value, str) or len(value) > limit or (key not in ("line", "technique") and not value.strip()):
            errs.append(f"{prefix}{key} 格式不符或超過 {limit} 字")

    for key in ("title", "rule", "face_break", "technique"):
        field(d, key)
    panels = d["panels"]
    if not isinstance(panels, list) or len(panels) != 4:
        errs.append("分鏡須有四格")
    else:
        for n, panel in enumerate(panels, 1):
            if not isinstance(panel, dict) or set(panel) != {"scene", "speaker", "line"}:
                errs.append(f"第 {n} 格欄位不符")
                continue
            if panel["speaker"] not in SPEAKERS:
                errs.append(f"第 {n} 格說話者不在班底內")
            field(panel, "scene")
            field(panel, "line")
    for key in ("card", "callback"):
        card = d[key]
        if key == "callback" and card is None:
            continue
        fields = {"id", "rule", "status"}
        if key == "card":
            fields.update(("how", "icon"))
        if not isinstance(card, dict) or set(card) != fields:
            errs.append(f"{key} 欄位不符")
            continue
        if card["status"] not in CARD_STATUS:
            errs.append(f"{key} 狀態不符")
        for name in sorted(fields - {"status"}):
            field(card, name, "card_")
    return errs


# 優理自己做的一篇（2026-12-24 起）：形式與頁數由他決定。跟 yori-agent 的 src/piece.mjs 同步
PIECE_KEYS = ["date", "form", "title", "pages", "caption", "threads", "alt", "learned"]
PIECE_LIMITS = {"form": 20, "title": 16, "caption": 900, "threads": 450, "alt": 200, "learned": 60}
PIECE_TEXT_MAX, PIECE_PAGES_MAX = 90, 8
PAGE_BYTES_MAX = 1_500_000


def piece_page(root, date, n):
    return os.path.join(root, "docs", "assets", "pieces", date, f"p{n}.webp")


def check_piece(d, root=None):
    """root 有給就連圖檔一起查：每一頁都在、真的是 WebP、大小合理。"""
    if not isinstance(d, dict) or set(d) != set(PIECE_KEYS):
        return ["作品欄位不符"]
    errs = []
    if re.search(r"[@＠<>]|http|www\.|://", json.dumps(d, ensure_ascii=False), re.I):
        errs.append("作品含帳號標記、網址或角括號")
    try:
        ok = datetime.date.fromisoformat(d["date"]).isoformat() == d["date"]
    except (TypeError, ValueError):
        ok = False
    if not ok:
        return errs + ["日期須為有效的 YYYY-MM-DD"]
    for k, n in PIECE_LIMITS.items():
        if not isinstance(d[k], str) or not d[k].strip() or len(d[k]) > n:
            errs.append(f"{k} 要有字、最多 {n} 字")
    pages = d["pages"]
    if not isinstance(pages, list) or not 1 <= len(pages) <= PIECE_PAGES_MAX:
        return errs + [f"要有 1 到 {PIECE_PAGES_MAX} 頁"]
    for n, page in enumerate(pages, 1):
        if not isinstance(page, dict) or set(page) != {"text"} or not isinstance(page["text"], str) or len(page["text"]) > PIECE_TEXT_MAX:
            errs.append(f"第 {n} 頁的字格式不符")
        if root:
            try:
                with open(piece_page(root, d["date"], n), "rb") as f:
                    raw = f.read(PAGE_BYTES_MAX + 1)
                if raw[:4] != b"RIFF" or raw[8:12] != b"WEBP" or len(raw) > PAGE_BYTES_MAX:
                    errs.append(f"第 {n} 頁不是 WebP 或太大")
            except OSError:
                errs.append(f"第 {n} 頁少了圖")
    return errs


def main(argv):
    if len(argv) != 2:
        print("用法：check_prefs.py <topic_prefs.json 或 yori_script.json>")
        return 2
    try:
        with open(argv[1], encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError) as e:
        print(f"讀不了 {argv[1]}：{e}")
        return 1
    if str(argv[1]).endswith("yori_piece.json"):
        errs = check_piece(d, os.path.dirname(os.path.dirname(os.path.abspath(argv[1]))))
        print("\n".join(errs) or "作品檢查通過")
        return 1 if errs else 0
    script = str(argv[1]).endswith("yori_script.json")
    errs = check_script(d) if script else check(d)
    for e in errs:
        print(e)
    if not errs:
        print("分鏡檔檢查通過" if script else "題材設定檔檢查通過")
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
