"""優理的圖文日記 → Larch 作品《優理的圖文日記》。每晚發完日記後跑一次。

沿用格莉奇日記的 larch_sync：每月一張白板、月曆 miniGame 點一天翻到那天，一篇一張對話卡。
這裡換掉的部分：背景是日記頁（larch_page），四格漫畫逐句放大對到的那一格；
每句由模型看圖挑格子與優理的表情（larch_faces，快取在 larch/faces/）。

用法：python scripts/larch_yori.py [--dry-run] [--local project.json]
  --local 只產專案 JSON 給本機 larch-preview 看，不連 Larch。
"""
import argparse
import json
import logging
import os
import re
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from scripts import larch_faces, larch_page, larch_pages, larch_sync  # noqa: E402
from scripts.larch_api import Larch  # noqa: E402
from scripts.larch_panels import find_panels  # noqa: E402

CFG = json.loads((ROOT / "larch/config.json").read_text("utf-8"))

# 優理手機：常駐在畫面角落的聊天視窗（larch/hud/yori-phone.html）。人設在那個檔裡，同事設定從 scripts/cast.json 填進去。
HUD_ID = "yori-phone"
CHAT_VARS = [
    {"id": "yori_reader_name", "name": "yori_reader_name", "type": "string", "label": "讀者名字",
     "description": "優理手機第一次打開時問的名字", "defaultValue": "", "persistent": True},
    {"id": "yori_chat", "name": "yori_chat", "type": "string", "label": "優理手機對話",
     "description": "優理手機的對話紀錄（JSON）", "defaultValue": "[]", "persistent": True},
]


def phone_html():
    cast = json.loads((ROOT / "scripts/cast.json").read_text("utf-8"))
    you = lambda t: t.replace("優理", "你")
    lines = []
    for m in cast["members"]:
        line = you(f"- {m['name']}（{m['pronoun']}）：{m['role']}。{m['who']}。說話：{m['speech']}。"
                   f"習慣：{m['habits']}。和你：{m['with_yori']}。{m['pronoun']}不會{m['never']}。")
        if m.get("private"):
            line += "背景：" + m["private"].split("。")[0] + "。" + m.get("private_phone", "")
        lines.append(line)
    esc = lambda t: json.dumps(t, ensure_ascii=False)[1:-1].replace("'", "\\'")   # 放進 JS 單引號字串
    html = (ROOT / "larch/hud/yori-phone.html").read_text("utf-8")
    assert "__CAST__" in html and "__OFFICE__" in html
    return html.replace("__CAST__", esc("\n".join(lines))).replace("__OFFICE__", esc(you(cast["office"])))


def hud_plugin():
    names = [v["name"] for v in CHAT_VARS]
    return {"enabled": True, "playback": {
        "version": "1.0.0", "permissions": ["player:ui", "variables:read", "variables:write"], "defaults": {},
        "huds": [{"id": "phone", "title": "優理手機", "anchor": "top-right", "width": 88, "height": 88,
                  "offsetX": 4, "offsetY": 44, "interactive": True, "readVariables": names, "writeVariables": names,
                  "html": phone_html()}]}}

BASE = CFG["base_url"]
BG, FACE_CACHE, THUMBS = ROOT / "docs/larch/bg", ROOT / "larch/faces", ROOT / "docs/larch/thumbs"
BODY_HEADS = ("圖文短文", "Yori 的日記", "今天的日記")
POSES = {"draw", "phone", "mug", "hug"}  # 動作立繪手上沒有燈
log = logging.getLogger("larch_yori")


def body_of(md):
    for h in BODY_HEADS:
        m = re.search(rf"^## {re.escape(h)}\s*\n(.*?)(?=^## |\Z)", md, re.S | re.M)
        if m:
            return m.group(1).strip()
    return ""


def card_line(e):
    card = e.get("card")
    return f"今天的卡片：「{card['rule']}」（{card['status']}）" if card else ""


def posts():
    out = []
    for e in json.loads((ROOT / "docs/entries.json").read_text("utf-8")):
        md = (ROOT / e["entry_markdown"]).read_text("utf-8")
        body = body_of(md)
        if body and (line := card_line(e)):
            body += "\n\n" + line
        out.append({"date": e["date"], "title": e.get("short_title") or e["title"], "body": body,
                    "type": "image", "image": e["image"].removeprefix("docs/"), "day": e["day"],
                    "comic": "Four-panel" in md, "pages": e.get("pages") or [], "page_texts": e.get("page_texts") or []})
    return [p for p in out if p["body"]]


def _actor(base, face):
    a = lambda i, url, loop: {"id": i, "url": url, "name": "優理", "slot": "right", "enter": "none", "scale": 1,
                              "offsetX": 0, "offsetY": 0, "loop": loop, "loopSpeed": 0.6, "loopStrength": 0.6}
    yori = a("yori", f"{base}/larch/sprites/{face}.webp", "none")
    if face in POSES:
        return {"actors": [yori]}
    # 優理一定排第一：Larch 把第一個 actor 當主角，其他的會調暗
    return {"actors": [yori, a("lamp-halo", f"{base}/larch/sprites/fx-halo.webp", "pulse")]}


def page_lines(p):
    """多頁作品：一頁一頁念頁面上的字，最後停在末頁念內文。回 [(句, 頁碼)]，每一頁至少有一句。"""
    out = []
    for n, text in enumerate(p["page_texts"], 1):
        out.append(({"text": " ".join(text.split()) or "……", "face": "plain"}, n))
    return out + [(l, len(p["page_texts"])) for l in larch_pages.fallback_split(p["body"])]


def thumb_name(p):
    return Path(p["image"]).stem + ".webp"


def make_thumb(p):
    """月曆格子用的 200px 小圖（網站本來的縮圖是 360px，格子只顯示約 70px）。四格會放大兩倍只露第一格，所以不再更小。"""
    out = THUMBS / thumb_name(p)
    if not out.exists():
        THUMBS.mkdir(parents=True, exist_ok=True)
        im = Image.open(ROOT / "docs" / p["image"]).convert("RGB")
        im.thumbnail((200, 200), Image.LANCZOS)
        im.save(out, "WEBP", quality=80, method=6)


def build(ps, ask=True):
    """回傳 {board_id: board}。順手補還沒產的背景、還沒挑的格子與表情。"""
    keyed = list(larch_pages.post_key(ps))
    if ask:  # 標題斷行先問模型，背景才畫得出合格的斷行
        larch_page.ask_titles([p["title"] for _, p in keyed])
    boxes = {}
    for key, p in keyed:
        make_thumb(p)
        src = ROOT / "docs" / p["image"]
        # 多頁作品：每一頁各畫一張背景，不用整張那張；四格：從整張裡切格子放大
        pages = [ROOT / x for x in p["pages"]]
        for i, page in enumerate(pages, 1):
            out = BG / f"{key}-p{i}.webp"
            if not out.exists():
                BG.mkdir(parents=True, exist_ok=True)
                larch_page.render(p, out, page)
        boxes[key] = find_panels(src) if p["comic"] else pages or None
        if p["comic"] and not boxes[key]:
            log.warning("%s 找不到四格的格子，整篇只放整張", key)
        for i in [] if pages else [None] + ([1, 2, 3, 4] if boxes[key] else []):
            out = BG / (f"{key}.webp" if i is None else f"{key}-p{i}.webp")
            if not out.exists():
                BG.mkdir(parents=True, exist_ok=True)
                larch_page.render(p, out, src, i, boxes[key])

    line_cache = {}

    def lines_for(key, p):
        if key in line_cache:
            return line_cache[key]
        paged = page_lines(p) if p["pages"] else None
        lines = [l for l, _ in paged] if paged else larch_pages.fallback_split(p["body"])
        picks = larch_faces.pick(key, [l["text"] for l in lines], ROOT / "docs" / p["image"], FACE_CACHE, ask=ask,
                                 pages=[ROOT / x for x in p["pages"]] or None)
        out, drew = [], False
        for i, (l, k) in enumerate(zip(lines, picks)):
            # 0 是回到整張（四格沒畫的心得句）；第一句一定從格子開場，挑 0 或沒挑就放第 1 格
            panel = k["panel"] if i else (k["panel"] or 1)
            if paged:
                panel = paged[i][1]
            face = k["face"]
            # 模型很愛挑畫畫的動作：句子真的寫到畫畫才用，一篇最多一次
            if face == "draw":
                face = "draw" if not drew and re.search(r"[畫筆描塗繪]", l["text"]) else "plain"
                drew = drew or face == "draw"
            out.append({**l, "face": face, **({"panel": panel} if boxes[key] and panel is not None else {})})
        return line_cache.setdefault(key, out)

    larch_sync.SPEAKER = ""
    larch_sync._actor = _actor
    larch_sync.THEME_SONG = None
    cal_data = larch_sync.calendar_data
    by_key = dict(keyed)

    def calendar_data(*a):
        data = cal_data(*a)
        for day in data["days"].values():
            for q in day:  # 每篇都有圖：縮圖換成這個站的
                d = by_key[q["key"]]
                q["thumb"], q["excerpt"] = f"{CFG['base_url']}/larch/thumbs/{thumb_name(d)}", None
                q["img"], q["day"], q["comic"] = f"{CFG['base_url']}/{d['image']}", d["day"], d["comic"]
        return data
    larch_sync.calendar_data = calendar_data
    # 月曆的森林與書本走 Pages 網址（小遊戲框可以載外部圖片）；本機預覽由 prev 腳本換成預覽伺服器的路徑
    larch_sync.CAL_TPL = larch_sync.CAL_TPL.replace("__UI__", CFG["base_url"] + "/larch/ui")

    boards = larch_sync.build(ps, lines_for, ps[-1]["date"], BASE)
    by_title = {f"{p['date']} {p['title']}": k for k, p in keyed}
    for b in boards.values():
        for n in b["nodes"]:
            d = n["data"]
            d.pop("bgm", None)
            k = by_title.get(d.get("title"))
            if d.get("type") != "dialogue" or not k:
                continue
            d["visualEffects"] = [{"id": "embers", "intensity": 0.45, "speed": 0.5, "tint": "#ecc874"}]  # 螢火蟲
            for dl, l in zip(d["dialogueLines"], line_cache[k]):
                dl["text"] = dl["text"].strip()  # 原文段落裡的斷行會留在句首
                if "panel" in l:
                    dl["background"] = f"{BASE}/larch/bg/{k}" + (f"-p{l['panel']}" if l["panel"] else "") + ".webp"
            if "background" in d["dialogueLines"][0]:  # 進卡時播放器用卡片背景，第一句自己的背景不生效
                d["background"] = d["dialogueLines"][0]["background"]
        # description 是內容雜湊，plan() 拿它判斷要不要重推；上面改過節點，要重算
        b["description"] = larch_sync._board(b["name"], b["nodes"], b["edges"])["description"]
    return boards


def ui_settings():
    """標題畫面、對話框與幾項播放設定。stageFit 用 contain：背景就是日記頁本身，直式手機上也要看得到整頁。"""
    return {"titleScreenEnabled": True, "titleCoverImage": f"{BASE}/larch/cover.webp",
            "projectThumbnail": f"{BASE}/larch/thumb.webp", "backgroundShade": 0, "stageFit": "contain",
            "cgGalleryEnabled": True, "cgGallerySource": "picked"}


def ui_html(surface):
    return (ROOT / f"larch/ui/{surface}.html").read_text("utf-8")


def sync_ui(api, pid):
    """跟線上不同才寫：介面走 PUT /interface（帶 expectedHtml 當樂觀鎖），設定走 PATCH /settings 只送變的欄位。"""
    settings = api.get(f"/projects/{pid}/settings")["settings"]
    # GET /settings 不帶 customInterfaces（2026-11-03 起），介面要從整個專案讀
    proj = api.get(f"/projects/{pid}")
    ci = ((proj.get("project") or proj).get("settings") or {}).get("customInterfaces") or {}
    for surface in ("title", "dialogue"):
        have = ci.get(surface) or {}
        if have.get("html") != ui_html(surface) or not have.get("enabled"):
            api.request("PUT", f"/projects/{pid}/interface", {"surface": surface, "html": ui_html(surface), "enabled": True,
                                                               "expectedHtml": have.get("html") or "", "summary": f"更新{surface}介面"})
            log.info("已更新 %s 介面", surface)
    changes = {k: v for k, v in ui_settings().items() if settings.get(k) != v}
    if changes:
        api.patch_settings(pid, changes, "標題畫面與播放設定")
        log.info("已更新設定：%s", ", ".join(changes))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--local", help="只寫專案 JSON 到這個路徑給 larch-preview 看（放在 docs/ 底下），不連 Larch")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    ps = posts()
    boards = build(ps, ask=not args.local)
    if args.local:
        proj = {"name": "優理的圖文日記", "description": CFG.get("description"),
                "boards": [{"id": k, **v} for k, v in sorted(boards.items(), key=lambda kv: kv[0] != "board-main")],
                "settings": {**ui_settings(), "cgGalleryItems": larch_sync.cg_items(ps, BASE),
                             "customInterfaces": {s: {"enabled": True, "html": ui_html(s)} for s in ("title", "dialogue")}}}
        # 預覽伺服器把 /files/ 對到 JSON 所在的資料夾（docs/），Pages 網址換成它，還沒推上去的素材也看得到
        Path(args.local).write_text(json.dumps(proj, ensure_ascii=False).replace(BASE, "/files"), "utf-8")
        print(len(ps), "篇", sorted(boards))
        return
    today = ps[-1]["date"]  # 用最新一篇的日期：排程晚到隔天也不會把日記算錯天
    api, pid = Larch(os.environ["LARCH_AGENT_KEY"]), CFG["project_id"]
    if args.dry_run:
        todo = larch_sync.plan(boards, larch_sync.remote_descriptions(api, pid))
        print(f"要更新 {len(todo)} 張 board：{', '.join(todo) or '（沒有）'}", flush=True)
        return
    replaced = larch_sync.sync_project_meta(api, pid, CFG.get("description"), {HUD_ID: hud_plugin()}, CHAT_VARS)
    sync_ui(api, pid)
    larch_sync.sync_cg(api, pid, larch_sync.cg_items(ps, BASE))
    todo = larch_sync.plan(boards, {} if replaced else larch_sync.remote_descriptions(api, pid))
    print(f"要更新 {len(todo)} 張 board：{', '.join(todo) or '（沒有）'}", flush=True)
    url = larch_sync.apply(todo, boards, api, pid, CFG.get("share", False))
    missing = set(boards) - set(larch_sync.remote_descriptions(api, pid))
    if missing:
        raise SystemExit(f"推完少了白板：{sorted(missing)}")
    if url:
        print(f"分享連結：{url}", flush=True)
    if CFG.get("publish") and todo:  # 市集版是上架當下的快照，白板有變才重新上架，一天最多一次
        if larch_sync.published_today(api, pid, today):
            print("市集版今天已經更新過，不再上架", flush=True)
        else:
            body = larch_sync.publish_body(boards, ps, today, (ROOT / "larch/listing.md").read_text("utf-8").strip())
            api.publish(pid, {**body, "version": larch_sync.next_version(api, pid, body["version"])})
            print("已重新上架市集", flush=True)


if __name__ == "__main__":
    main()
