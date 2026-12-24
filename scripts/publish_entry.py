#!/usr/bin/env python3
"""優理成長日記：產生並發佈一篇新日記（Day 0034 起的雲端續更管線）。

兩種用法：
  python3 scripts/publish_entry.py --from-json entry.json [--image ready.png]
      發佈一篇準備好的稿（欄位見 ENTRY_FIELDS）。沒給 --image 就照 image_prompt 產圖。
  python3 scripts/publish_entry.py
      全自動：看今天新聞找靈感 → 寫稿 → codex-image-service 畫四格 → 寫檔。
  DRY_RUN=1 python3 scripts/publish_entry.py
      只把稿與圖寫進 drafts/dry-run/，不動站上任何檔。

金鑰：LLMSHARE_API_KEY（寫稿，走 llm-share.duotify.com 閘道）、CODEX_IMAGE_KEY（產圖）、
GEMINI_API_KEY（gmw_ 開頭，看新聞用 gemini-web 的 Google 搜尋；缺了或失敗就不看新聞照寫）。

2026-09-24 改版：Day 0034–0056 只餵自己的舊日記、又強制每篇接著升級前一條規則，
結果連續十幾天都在寫「寄信前還要檢查某個舊東西」，圖也全是同一張雲上書桌。
改成每天從新聞拿靈感（照格莉奇日記與 catime 的做法）、題材分類加冷卻、範本固定用
幾篇風格差異大的舊作、圖改回四格漫畫。
相依：Pillow（PNG→webp）。圖的參考錨是 scripts/style-anchor-*.jpg（已縮 1024）。
2026-12 起：有優理的分鏡就照它畫，閘門只記錄。沒有可用分鏡就照題材單或新聞寫稿。
任何一步失敗就整篇不發（exit 1），不會留半套檔案。
"""
import base64, datetime, io, json, os, re, sys, time, urllib.request, zoneinfo
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from html import escape
import voice_gate
import gag_gate
from net_retry import load_json, urlopen_retry
import check_prefs

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENTRY_FIELDS = ["short_title", "summary", "body_md", "image_prompt", "alt"]
IMG_BASE = "https://ching-tech.ddns.net/codex-image"
LLM_BASE = "https://llm-share.duotify.com/v1"
# 2026-10-01 從 kimi-k2.6 換成 deepseek-v4.1-flash：六個模型同題比較，它 36 秒寫完、引用的便條全對得上帳本；
# kimi 要 225 秒，還寫出前後矛盾的一篇（比較稿在 yaze-journal wednesday-live/素材-1007/優理寫稿比較-1001.md）
TEXT_MODEL = "deepseek-v4.1-flash"
GEMINI_WEB_BASE = os.environ.get("GEMINI_WEB_BASE_URL", "https://ching-tech.ddns.net/gemini-web").rstrip("/")
DRY = os.environ.get("DRY_RUN") == "1"
# 題材分類：最近 COOLDOWN 篇用過的分類當天不能再選。開發日誌只給 Day 0000–0024 那段舊紀錄用。
# 2026-12-10 起 Yori 不限辦公室（時事、日常、腦洞都畫），分類改成五個；舊篇資料不改，
# 冷卻時用 LEGACY_CATEGORY 把舊分類對到新分類（首頁 docs/index.html 的篩選鈕用同一張對照表）。
# 五個分類配三篇冷卻會只剩兩個能選，時事一週最多兩篇，所以冷卻改成兩篇，每天至少三個能選。
CATEGORIES = ["時事", "日常", "腦洞", "職場", "寓言"]
LEGACY_CATEGORY = {"信件": "職場", "檔案": "職場", "待辦與時間": "職場", "會議與溝通": "職場",
                   "工具與電腦": "職場", "休息與心情": "日常", "寓言": "寓言"}
COOLDOWN = 2

def norm_category(c):
    """舊分類對到新分類；新分類原樣回；不認得的（開發日誌、空值）回 None。"""
    c = LEGACY_CATEGORY.get(c, c)
    return c if c in CATEGORIES else None

def allowed_categories(entries):
    """最近 COOLDOWN 篇用過的分類（舊分類先換成新分類）以外的都能選；全部冷卻時就全開，不讓寫稿卡住。"""
    cooling = {norm_category(e.get("category")) for e in entries[-COOLDOWN:]}
    return [c for c in CATEGORIES if c not in cooling] or list(CATEGORIES)

def settle_category(c, allowed):
    """寫手回的分類：舊名換新名；不認得就用可選清單第一個。
    寫手選了冷卻中的分類時照實記（標籤要對得上內容），只印提醒；跟改版前一樣。"""
    c = norm_category(c)
    if c is None:
        return allowed[0]
    if c not in allowed:
        print(f"寫手選了冷卻中的分類「{c}」，照實記", file=sys.stderr)
    return c
VOICE_ROUNDS = 3   # 語氣閘門最多重寫幾輪（scripts/voice_gate.py）
# 範本固定用這幾篇（格式與語氣），不再餵最近三篇：餵最近的會把題材一路鎖死。
FEWSHOT_DAYS = [27, 30, 33]

def taipei_today():
    return datetime.datetime.now(zoneinfo.ZoneInfo("Asia/Taipei")).date().isoformat()

def load_entries():
    return json.load(open(os.path.join(ROOT, "docs", "entries.json")))


# 手藝經驗（2026-11-02）：寫完當天的稿，審稿一步挑毛病、寫成一句心得存進來；隔天寫四格與日記時讀。
# 每月整理日把心得折成最多八條原則。長進靠這份檔案累積，日記本身不寫創作過程。
CRAFT_PATH = os.path.join(ROOT, "scripts", "craft.json")
GAG_ROUNDS = 4
GAG_TYPES = ["期待落空", "優理一句點破", "情境本身荒謬", "優理巧妙解決", "拉遠揭露"]

# 題材偏好（2026-12-06）：Yori 的社群帳號每天整理讀者留言、週日看成績，開 PR 改 scripts/topic_prefs.json
# （prefs-automerge.yml 過了 check_prefs.py 才合併）。寫四格時當參考；檔案不在或不合規格就照舊寫。
PREFS_PATH = os.path.join(ROOT, "scripts", "topic_prefs.json")

def load_prefs(path=PREFS_PATH):
    try:
        d = json.load(open(path, encoding="utf-8"))
    except FileNotFoundError:
        print("沒有題材設定檔，照舊寫", file=sys.stderr)
        return None
    except ValueError as e:
        print(f"題材設定檔讀不懂，照舊寫：{e}", file=sys.stderr)
        return None
    errs = check_prefs.check(d)
    if errs:
        print(f"題材設定檔不合規格，照舊寫：{'；'.join(errs)}", file=sys.stderr)
        return None
    return d

def usable_pick(prefs, entries, today=None):
    """Yori 的題材單（2026-12-10 起）：今天或昨天（台北）寫的、而且還沒有哪一篇用過同一個 idea，才當今天的主題材。"""
    p = (prefs or {}).get("pick")
    if not isinstance(p, dict) or not str(p.get("idea", "")).strip():
        return None
    today = today or taipei_today()
    yday = (datetime.date.fromisoformat(today) - datetime.timedelta(days=1)).isoformat()
    if p.get("written") not in (today, yday):
        print(f"題材單是 {p.get('written')} 寫的，太舊不用", file=sys.stderr)
        return None
    if any(e.get("pick") == p["idea"] for e in entries):
        print("題材單已經畫過了，今天照舊找題材", file=sys.stderr)
        return None
    return p

def prefs_block(prefs):
    if not prefs:
        return ""
    lines = [f"語氣：{prefs['tone']}" if prefs["tone"] else "",
             f"想多畫：{'、'.join(prefs['prefer'])}" if prefs["prefer"] else "",
             f"先不畫：{'、'.join(prefs['avoid'])}" if prefs["avoid"] else "",
             f"這週想試：{prefs['next_week']}" if prefs["next_week"] else ""]
    lines = [x for x in lines if x]
    return ("## Yori 的題材偏好（看讀者反應整理的，挑題材和定語氣時參考）\n" + "\n".join(lines)) if lines else ""

def load_craft():
    try:
        return json.load(open(CRAFT_PATH))
    except FileNotFoundError:
        return {"principles": [], "notes": []}

def craft_block(craft):
    lines = [f"- {x}" for x in craft["principles"]] + \
            [f"- Day {n['day']:04d}：{n['lesson']}" for n in craft["notes"][-10:]]
    return ("## 你過去累積的手藝經驗（用在作品的寫法上，作品內容照常講故事）\n" + "\n".join(lines)) if lines else ""

def ask_json(prompt, check, what):
    for attempt in range(3):
        try:
            d = json.loads(re.sub(r"^```json\s*|\s*```$", "", gemini_text(prompt).strip()), strict=False)
            assert check(d)
            return d
        except Exception as e:
            print(f"{what}第 {attempt+1} 次失敗：{e}", file=sys.stderr)
            time.sleep(10)
    return None

def critique(d):
    """審今天的稿，回一則心得（失敗回 None，不擋發佈）。"""
    prompt = f"""你是嚴格的四格漫畫與中文編輯，拿下面的標準對照這篇日記與它的四格分鏡，找出差距。
{GAG_RULES}

## 文字的標準
{PLAIN_RULES}

## 四格分鏡
{d['image_prompt']}

## 日記
{d['body_md']}

只輸出 JSON：
{{"gag_type": "這則四格的結局類型，只能填：{'、'.join(GAG_TYPES)}",
  "comic_issues": ["四格跟哪條標準有差距（都符合就空陣列）"],
  "prose_issues": ["原文照抄，唸起來卡、不像真人講話的句子（都順就空陣列）"],
  "score": "1 到 10 的整數：陌生人看這則四格會笑的程度，加上日記讀起來順不順",
  "lesson": "挑最要緊的一個差距，寫成下次要做的一個動作（三十字內，寫要做什麼）；都符合就寫這篇最值得保留的做法"}}"""
    c = ask_json(prompt, lambda c: c.get("lesson", "").strip(), "審稿")
    if c:
        print("審稿：", json.dumps(c, ensure_ascii=False), file=sys.stderr)
    return c

def fold_craft(craft):
    """整理日：原則＋心得折成最多八條原則，心得清空。失敗就原樣保留。"""
    if not craft["notes"]:
        return craft
    prompt = ("下面是一位四格漫畫作者累積的原則與每日心得。把意思相近的合併，留下最有用的，"
              "折成最多八條具體、可照做的原則（每條三十字內，寫要做什麼）。\n"
              + craft_block(craft) + '\n只輸出 JSON：{"principles": ["原則一", "..."]}')
    r = ask_json(prompt, lambda r: 0 < len(r.get("principles", [])) <= 8, "整理手藝經驗")
    return {"principles": r["principles"], "notes": []} if r else craft

def md2html(md):
    out, ul = [], []
    def flush_ul():
        if ul:
            out.append("<ul>\n" + "\n".join(f"<li>{x}</li>" for x in ul) + "\n</ul>")
            ul.clear()
    for line in md.splitlines():
        s = line.strip()
        if not s:
            flush_ul(); continue
        if s.startswith("## "):
            flush_ul(); out.append(f"<h2>{s[3:]}</h2>")
        elif s.startswith("- "):
            ul.append(s[2:])
        else:
            flush_ul(); out.append(f"<p>{s}</p>")
    flush_ul()
    return "\n".join(out)

# ---------- llmshare 寫稿（OpenAI 協議） ----------
def gemini_text(prompt):  # 名字留著少動呼叫端；平常走 llmshare（429、5xx 先退避重試），重試完還是不行才改走 .11 的 gemini-web
    try:
        return llmshare_text(prompt)
    except Exception as e:
        if not os.environ.get("GEMINI_API_KEY"):
            raise
        print(f"llmshare 失敗（{e}），改用 gemini-web", file=sys.stderr)
        return gemini_web_text(prompt)

def gemini_web_text(prompt):
    body = {"contents": [{"parts": [{"text": prompt}]}], "generationConfig": {"temperature": 0.9}}
    req = urllib.request.Request(
        f"{GEMINI_WEB_BASE}/v1beta/models/gemini-2.5-flash:generateContent",
        json.dumps(body).encode(),
        {"Content-Type": "application/json", "x-goog-api-key": os.environ["GEMINI_API_KEY"]})
    d = load_json(req, 300, label="gemini-web 寫稿")
    return "".join(p.get("text", "") for p in d["candidates"][0]["content"]["parts"])

def llmshare_text(prompt):
    key = os.environ["LLMSHARE_API_KEY"]
    body = {"model": TEXT_MODEL, "temperature": 0.9,
            "messages": [{"role": "user", "content": prompt}]}
    req = urllib.request.Request(LLM_BASE + "/chat/completions",
        json.dumps(body).encode(),
        {"Content-Type": "application/json", "Authorization": "Bearer " + key})
    r = load_json(req, 300, label="llmshare 寫稿")
    return r["choices"][0]["message"]["content"]

def fetch_news(recent_news):
    """今天的新聞摘要清單。跟格莉奇日記、catime 同一套：失敗就回空清單，當天改自由發揮。"""
    key = os.environ.get("GEMINI_API_KEY", "")
    if not key:
        print("沒有 GEMINI_API_KEY，今天不看新聞", file=sys.stderr); return []
    # 2026-12-10：從「上班族午餐會聊的新聞」改成「今天台灣網路上大家在聊的事」，題材不限辦公室
    prompt = ("Search for what people on the Taiwanese internet are talking about today: trending topics, "
              "memes, holidays and festivals, weather, food and new products (convenience stores, drinks, "
              "snacks), sports, TV shows and movies, new gadgets, "
              "and weird or funny international news. Mostly Taiwan, a few international.\n"
              "At most ONE item about AI, big tech companies or business deals. Prefer light, relatable "
              "stories with a picture in them that could become a funny comic: a viral post, a new snack "
              "people argue about, a cold front, a holiday habit, a sports moment, a strange world record.\n"
              "AVOID: war, terrorism, political controversy, violent crime, disasters with casualties, gossip about private lives.\n"
              "Pick 5 items. For each, write a 1-sentence summary in 繁體中文 with a concrete detail. "
              "Inside the summaries, quote with 「」.\n"
              "Skip anything similar to these recent ones: " + json.dumps(recent_news[-20:], ensure_ascii=False) + "\n"
              'Output JSON only: {"news": ["摘要 1", "摘要 2", ...]}')
    body = {"contents": [{"parts": [{"text": prompt}]}], "tools": [{"google_search": {}}]}
    for attempt in range(2):
        try:
            req = urllib.request.Request(
                f"{GEMINI_WEB_BASE}/v1beta/models/gemini-2.5-flash:generateContent",
                json.dumps(body).encode(),
                {"Content-Type": "application/json", "x-goog-api-key": key})
            d = json.load(urllib.request.urlopen(req, timeout=180))
            raw = "".join(p.get("text", "") for p in d["candidates"][0]["content"]["parts"])
            m = re.search(r"\{.*\}", raw, re.S)
            news = json.loads(m.group(0), strict=False)["news"] if m else None
            if isinstance(news, list) and len(news) >= 3:  # 只回一兩則通常是把幾件事擠成一句
                return [str(x) for x in news[:5]]
        except Exception as e:
            print(f"看新聞第 {attempt+1} 次失敗：{e}", file=sys.stderr)
        time.sleep(5)
    print("今天不看新聞，自由發揮", file=sys.stderr)
    return []

# ---------- 標點修正：機械性的錯不值得讓模型重寫一輪 ----------
_CJK = r"[\u4e00-\u9fff「」（）、。，：；？！]"
_FW = {",": "，", ";": "；", ":": "：", "?": "？", "!": "！"}

def fix_punct(text):
    """破折號改逗號；中文之間的半形標點換成全形。換模型也照樣適用。"""
    text = re.sub(r"\s*(——|—)\s*", "，", text)   # ASCII 的 -- 不動，免得改壞 markdown 的 ---
    text = re.sub(r"，([。，：；？！」）])", r"\1", text)   # 破折號後面本來就接標點時，不要多一個逗號
    return re.sub(rf"(?<={_CJK})\s*([,;:?!])\s*(?={_CJK})", lambda m: _FW[m.group(1)], text)

def fix_entry(d):
    """所有中文欄位都過一次；image_prompt 是英文分鏡，不動。"""
    for k, v in d.items():
        if k != "image_prompt" and isinstance(v, str):
            d[k] = fix_punct(v)
    return d

# 2026-11-02：先寫笑點、再寫日記。Day 0057–0094 的四格是寫完日記才順手拆成四格，
# 笑點常常不成立：第四格把日記的道理講出來（Day 0077、0091）、第三格先把笑點說掉（Day 0094）、
# 四格變成一天行程的四個地點（Day 0094）、標題橫幅把笑點先講了（Day 0091）。
# 成立的那篇（Day 0087）是同一個場景、前三格不透露、第四格一句吐槽配一個畫面。
PLAIN_RULES = """白話規則：用第三人稱寫優理，代稱用中性的「他」。句子直接講人做了什麼、說了什麼、心裡怎麼想；
東西就寫東西本來的樣子。需要比喻時挑讀者一看就懂的，整篇一個就夠。每一句國中生讀得懂、唸出來像真人在講話。"""

GAG_RULES = """## 四格笑點怎麼寫
1. 四格演同一個場景裡、幾分鐘內發生的一件事。
2. 起：第一格交代情境，陌生人看畫面就懂（熱門話題、同事、地點）。
   承：第二格讓狀況越來越怪，或讓大家的期待越推越高。
   轉：第三格把局面推到最緊張，結局藏好。
   結：第四格才揭曉，用其中一種：期待落空的反轉、優理一句話點破、情境本身的荒謬露出來、優理用巧妙的方法解決、鏡頭拉遠看到真相。
   優理是細心、看得清楚的那個人：笑點來自情境、工具、制度或旁人的荒謬，優理是發現它、點破它或漂亮化解它的人。
3. 第四格讓畫面和表情帶出笑點：一個短促的反應（十字內），或乾脆只有表情。道理留給日記去講。
4. 對白用一般人在那個場合真的會說的話，具體、直白，陌生人一看就懂。
5. 標題橫幅八個字以內，只寫題目，像第一格的一句話，結局留給第四格。
6. 分鏡裡每次提到主角都直接寫「Yori」這個名字，外貌交給參考圖。Yori 是男生，英文代名詞用 he、his。別人對 Yori 說話時，中文對白用「你」。

## 範例（Day 0087，同一個座位，前三格只是在準備換駕照）
1 同事拿手機：「台灣駕照可以直接換當地駕照。」 2 優理把駕照、護照、大頭照排好。
3 同事拿起舊駕照，不安：「這張是我大學拍的，還認得出我嗎？」 4 優理看照片，認真回：「這張比較像你弟。」
好在哪裡：一個場景、前三格只鋪陳；出狀況的是那張舊照片，優理一句話點破，配一張照片就笑出來。

## 選定前的檢查
- 遮住第四格，讀者會猜錯結局嗎？會猜錯才是好結局。
- 第四格只靠畫面和一個反應就成立嗎？
- 只看四格、沒讀日記的陌生人會笑嗎？"""

def cast_names():
    """分鏡用英文名，日記要用中文名；沒給對照時 Xiao-Yun 會被寫成「小雲」。"""
    with open(os.path.join(ROOT, "scripts", "cast.json"), encoding="utf-8") as f:
        return "人物的中文名照這裡寫：" + "、".join(f"{m['en']}＝{m['name']}" for m in json.load(f)["members"]) + "、Yori＝優理。"

def cast_block():
    """固定班底（scripts/cast.json）：四格裡的同事從這幾位挑，外貌照 look 寫進分鏡。"""
    cast = json.load(open(os.path.join(ROOT, "scripts", "cast.json"), encoding="utf-8"))["members"]
    # private 欄位不給寫手：那是角色的背景，不拿來寫笑點
    lines = [f"- {m['name']}（{m['pronoun']}，分鏡裡寫 {m['en']}）：{m['role']}。{m['who']}。說話：{m['speech']}。"
             f"習慣：{m['habits']}。和優理：{m['with_yori']}。不會{m['never']}。外貌：{m['look']}" for m in cast]
    return ("## 固定班底（每則從這幾位挑一到兩位，照他們的個性演；其他人當背景路人。他們是優理的同事，"
            "下班、午餐、假日也會一起出現）\n" + "\n".join(lines)
            + "\n同事第一次出現在分鏡時，在名字後面用括號寫上他的外貌（照上面的英文原樣寫），之後只寫名字。")

def write_comic(news, allowed, recent_titles="", craft=None, recent_gags=(), prefs=None, pick=None):
    """先產四格劇本（三個候選、依 GAG_RULES 自評挑一個），再過四格閘門。回傳 dict：category, inspiration, banner, image_prompt。
    prefs 是 load_prefs() 的結果：偏好放進提示，inspirations（讀者想看的題材）當新聞以外的第二個靈感來源。"""
    ideas = (prefs or {}).get("inspirations") or []
    if pick:
        source = ("## 今天的題材（優理自己選的：看過前幾篇的反應和手藝筆記後，決定今天畫這個。三個候選都從這個題材出發）\n"
                  f"- 題材：{pick['idea']}\n"
                  + (f"- 想試的手法：{pick['try']}\n" if pick.get("try") else "")
                  + (f"- 為什麼想畫：{pick['why']}\n" if pick.get("why") else ""))
    elif news and ideas:
        source = ("## 今天的靈感（從下面兩組挑一則。優先挑今天的熱門裡有畫面、能好笑的那一則；"
                  "轉成優理和班底身邊的一個小場面，用它的一個具體細節）\n"
                  "### 今天的熱門話題\n" + "\n".join(f"- {n}" for n in news)
                  + "\n### 讀者想看的題材\n" + "\n".join(f"- {n}" for n in ideas))
    elif news:
        source = ("## 今天的熱門話題（挑一則有畫面、能好笑的當靈感，轉成優理和班底身邊的一個小場面，用它的一個具體細節）\n"
                  + "\n".join(f"- {n}" for n in news))
    elif ideas:
        source = ("## 讀者想看的題材（挑一則當靈感，轉成優理和班底身邊的一個小場面，用它的一個具體細節）\n"
                  + "\n".join(f"- {n}" for n in ideas))
    else:
        source = "今天沒有熱門話題清單，從生活裡自己找一個小場面：時事、日常或一個腦洞都可以。"
    picked = ("題材原文（原樣複製上面「題材：」後面那句）" if pick
              else "選中的那則新聞或讀者題材原文（原樣複製）" if news and ideas
              else "選中的那則新聞原文（原樣複製）" if news
              else "選中的那則讀者題材原文（原樣複製）" if ideas else "空字串")
    prompt = f"""你是四格漫畫編劇。主角優理（Yori）是個在公司上班的小學徒，細心、觀察敏銳、說話直白，常常是身邊第一個看出荒謬的人。
## 場景（2026-12-10 起）
場景不限辦公室：優理和班底可以在下班路上、午餐、超商、捷運、夜市、家裡、假日出遊，任何日常場所都行，挑最能讓今天這個題材好笑的地方。
時事只借話題本身，不把真實人物（藝人、政治人物、新聞當事人）畫進來或寫出名字，笑點落在班底自己身上。
四格照舊演同一個場景。題材可以是時事（今天大家在聊的事）、日常的小荒謬、一個腦洞，或職場。
{source}
{prefs_block(prefs)}
題材分類只能從這幾個選：{'、'.join(allowed)}
{cast_block()}
最近十四天的標題（今天找一個新題材）：
{recent_titles}

{GAG_RULES}

{craft_block(craft or {"principles": [], "notes": []})}
最近幾篇用過的結局類型：{'、'.join(recent_gags) or '無'}（今天優先用別的：{'、'.join(GAG_TYPES)}）

先想三個結局類型不同的版本，每個一句話寫在 candidates，照自我檢查挑最好笑的一個，再把它寫成完整劇本。
用繁體中文和全形標點，純文字。
只輸出 JSON（字串內的引用用「」）：
{{"candidates": ["版本一的一句話大綱", "版本二", "版本三"],
  "pick_reason": "為什麼選這個（一句話，說明遮住第四格猜不到結局）",
  "category": "分類",
  "inspiration": "{picked}",
  "banner": "標題橫幅（八字內，像第一格的一句話，結局留給第四格）",
  "image_prompt": "英文分鏡，依序 Panel 1 到 Panel 4：每格寫場景、角色動作與表情、鏡頭（特寫、中景、拉遠），對白用繁體中文寫在「」裡，每格最多一句、二十字內；第四格可以沒有對白。四格同一個場景。"}}"""
    ok = lambda c: c.get("image_prompt", "").count("Panel") >= 4 and c.get("banner", "").strip()
    # 畫圖前過四格閘門（gag_gate）：遮住第四格還猜得到結局、或分數太低就重寫，最多 GAG_ROUNDS 稿。
    # 都沒過就用被猜中最少、分數最高的那一稿，不擋發佈。
    best, extra = None, ""
    for rnd in range(1, GAG_ROUNDS + 1):
        c = ask_json(prompt + extra, ok, "寫四格" if rnd == 1 else f"重寫四格（第 {rnd} 稿）")
        if not c:
            if best:
                break
            sys.exit(1)
        if rnd == 1:
            print("四格候選：", json.dumps(c.get("candidates"), ensure_ascii=False),
                  "\n選：", c.get("pick_reason", ""), file=sys.stderr)
        v = gag_gate.judge_auto(f"Title banner text: 「{c['banner']}」\n{c['image_prompt']}")
        if v is None:                      # 審稿人出錯：當成沒審，用這一稿
            c["gag_judge"] = {"rounds": rnd, "passed": None}
            best = (None, c)
            break
        guessed = v["guessed"] if "clear" in v else len(v["hits"])
        print(f"四格閘門第 {rnd} 稿〈{c['banner']}〉：{'過' if v['ok'] else '退回'}，"
              f"被猜中 {guessed}/{v['runs']}，分數 {v['funny']}", file=sys.stderr)
        c["gag_judge"] = {"rounds": rnd, "passed": v["ok"], "guessed": guessed, "funny": v["funny"]}
        key = (not v["ok"], -v["nod"]) if "clear" in v else (guessed, -v["funny"])
        if best is None or best[0] is None or key < best[0]:
            best = (key, c)
        if v["ok"]:
            break
        extra = (f"\n\n## 上一稿被編輯退回\n標題：{c['banner']}\n{c['image_prompt']}\n"
                 + gag_gate.feedback_auto(v))
    c = best[1]
    c["gag_judge"]["rounds"] = rnd
    c["category"] = settle_category(c.get("category"), allowed)
    c["banner"] = fix_punct(c["banner"])
    c["image_prompt"] = f"Title banner text: 「{c['banner']}」\n" + c["image_prompt"]
    if pick:
        c["pick"] = pick["idea"]
        c["inspiration"] = pick["idea"]
    return c

SCRIPT_PATH = os.path.join(ROOT, "scripts", "yori_script.json")


def load_script(path=SCRIPT_PATH):
    try:
        with open(path, encoding="utf-8") as f:
            script = json.load(f)
        errors = check_prefs.check_script(script)
        if errors or not script:
            raise ValueError("、".join(errors) or "尚無分鏡")
        return script
    except (OSError, ValueError) as e:
        print(f"略過分鏡檔：{e}", file=sys.stderr)
        return None


def usable_script(script, entries, today=None):
    if not script:
        return None
    now = datetime.date.fromisoformat(today or taipei_today())
    if script["date"] not in (now.isoformat(), (now - datetime.timedelta(days=1)).isoformat()):
        return None
    if any(e.get("script_date") == script["date"] for e in entries):
        return None
    return script


def script_to_comic(script, members):
    banner = fix_punct(script["title"])
    panels = []
    for n, panel in enumerate(script["panels"], 1):
        text = f"Panel {n}: {panel['scene']}"
        if panel["line"]:
            if panel["speaker"]:
                text += f" {panel['speaker']} says:"
            text += f" 「{panel['line']}」"
        panels.append(text)
    scenes = "\n".join(panels)
    for member in members:
        name = member["en"]
        scenes = re.sub(r"\b" + re.escape(name) + r"\b", lambda m: f"{name}（{member['look']}）",
                        scenes, count=1)
    prompt = f"Title banner text: 「{banner}」\n{scenes} Face break: {script['face_break']}"
    return dict(category=script["category"], inspiration=script["rule"], banner=banner,
                image_prompt=prompt, script_by="yori", script_date=script["date"],
                technique=script["technique"], card=script["card"], callback=script["callback"])


def gate_script(comic):
    return gag_gate.judge_v2(comic["image_prompt"], card=comic["card"], callback=comic["callback"])


def auto_write(entries):
    guide = open(os.path.join(ROOT, "YORI_VOICE_GUIDE.md")).read()
    # 2026-11-13 起不寫「今天的小方法」和創作筆記的「可轉化」（都是教學用途），範本裡有的先拿掉
    fewshot = "\n\n---\n\n".join(
        re.sub(r"^- 可轉化.*\n?", "", re.sub(r"^## 今天的小方法.*?(?=^## |\Z)", "",
               open(os.path.join(ROOT, e["entry_markdown"])).read(), flags=re.S | re.M), flags=re.M)
        for e in entries if e["day"] in FEWSHOT_DAYS)
    day = entries[-1]["day"] + 1
    recent_titles = "\n".join(f"- {e['label']}：{e['short_title']}" for e in entries[-14:])
    script = usable_script(load_script(), entries)
    craft = load_craft()
    if datetime.datetime.now(zoneinfo.ZoneInfo("Asia/Taipei")).day == 1:   # 每月 1 號把審稿心得折成原則
        craft = fold_craft(craft)
    if script:
        print(f"今天照優理的分鏡畫：{script['title']}", file=sys.stderr)
        with open(os.path.join(ROOT, "scripts", "cast.json"), encoding="utf-8") as f:
            comic = script_to_comic(script, json.load(f)["members"])
        comic["script_gate"] = gate_script(comic)
    else:
        used = [e.get("inspiration") for e in entries if e.get("inspiration")]
        prefs = load_prefs()
        pick = usable_pick(prefs, entries)
        news = [] if pick else fetch_news(used)   # 照題材單畫的日子不看新聞
        allowed = allowed_categories(entries)
        recent_gags = [n.get("gag_type") for n in craft["notes"][-3:] if n.get("gag_type")]
        if pick:
            print(f"今天照優理的題材單畫：{pick['idea']}", file=sys.stderr)
        comic = write_comic(news, allowed, recent_titles, craft, recent_gags, prefs=prefs, pick=pick)
    comic_block = ("## 今天的四格（已經定稿，日記照它的劇情與對白寫）\n"
                   + (f"靈感：{comic['inspiration']}\n" if comic.get("inspiration") else "")
                   + comic["image_prompt"] + "\n" + cast_names())
    task = (f"寫 Day {day:04d} 的日記，主角作品是上面那則已定稿的四格。"
            "日記講的是今天這個場面：優理看到什麼、怎麼想、做了什麼。"
            "圖文短文寫 250 到 400 字、分三到四段，只講這個場面："
            "寫出四格裡畫不出來的部分，像是優理當下注意到哪個小地方、心裡閃過什麼念頭、差點做了什麼，"
            "還有旁人的小動作。最後一句停在場面裡的一個動作、一句話或一個反應。")
    if script:
        card = comic["card"]
        comic_block += f"\n今天優理學到的卡片：「{card['rule']}」（{card['status']}）"
        if comic["callback"]:
            comic_block += f"\n他用上的舊卡：「{comic['callback']['rule']}」"
        task += "最後一段提到優理今天學到（或以為學到）的這件事，用他自己的理解寫。"
    prompt = f"""你是優理（Yori），森林宇宙的數位學徒，Day 0025 起轉為圖文作家，
現在每天畫一則四格漫畫，題材是時事、日常和腦洞，挑最好笑的那一刻畫下來。
Day 0034 起你搬到雲上住，日記由你自己每天寫。每篇日記的主角作品是一則四格漫畫。

## 語氣規範（嚴格遵守）
{guide}

{craft_block(craft)}

## 三篇舊作（學它們的格式與語氣，題材今天另找）
{fewshot}

{comic_block}

## 最近十四天的標題（今天的標題換個新說法）
{recent_titles}

## 今天的任務
{task}
正文就三段，照這個順序：## 今日作品 → ## 圖文短文 → ## 創作筆記。
創作筆記寫三行：類型（固定寫 Four-panel comic / 四格漫畫）、情緒、畫面核心。
今日作品照四格的順序介紹，第四格只帶到畫面，留給讀者自己看圖。這篇日記是一則好笑的四格和它的場面，講到場面結束就好。
用繁體中文和全形標點，純文字。
{PLAIN_RULES}

輸出 JSON（只輸出 JSON，字串內的引用用「」）：
{{"short_title": "標題（不含 Day 編號）",
  "summary": "一到兩句摘要（會當 lede 與卡片文字）",
  "body_md": "從 ## 今日作品 開始的 markdown 正文",
  "alt": "圖片 alt 文字（中文，Day {day:04d} 開頭）"}}"""
    def write_once(p):
        for attempt in range(3):
            try:
                raw = re.sub(r"^```json\s*|\s*```$", "", gemini_text(p).strip())
                d = json.loads(raw, strict=False)
                d.update(category=comic["category"], inspiration=comic.get("inspiration", ""),
                         image_prompt=comic["image_prompt"], pick=comic.get("pick", ""),
                         script_by=comic.get("script_by", ""), script_date=comic.get("script_date", ""),
                         technique=comic.get("technique", ""), card=comic.get("card"),
                         callback=comic.get("callback"), script_gate=comic.get("script_gate"))
                assert all(k in d and str(d[k]).strip() for k in ENTRY_FIELDS)
                assert "## 今日作品" in d["body_md"]
                return fix_entry(d)
            except Exception as e:
                print(f"寫稿第 {attempt+1} 次失敗：{e}", file=sys.stderr)
                time.sleep(10)
        return None

    # 語氣閘門：程式檢查＋對抗審稿，沒過就帶著被點名的原句重寫；VOICE_ROUNDS 輪都沒過，今天不發。
    history = [open(os.path.join(ROOT, e["entry_markdown"]), encoding="utf-8").read()
               for e in entries if e.get("entry_markdown")]
    voice_rules = voice_gate.load_rules()
    extra, log = "", []
    for rnd in range(1, VOICE_ROUNDS + 1):
        d = write_once(prompt + extra)
        if not d:
            sys.exit(1)
        res = voice_gate.gate_entry(d["body_md"], history, voice_rules, summary=d["summary"])
        notes = voice_gate.feedback(res)
        log.append({"round": rnd, "ok": res["ok"], "notes": notes,
                    "error": (res.get("review") or {}).get("error") or (res.get("method_review") or {}).get("error")})
        print(f"語氣閘門第 {rnd} 輪：{'過關' if res['ok'] else '退稿'}\n{notes}", file=sys.stderr)
        if not DRY:
            voice_gate.record(res, day, voice_rules)
        if res["ok"]:
            break
        extra = ("\n\n## 上一稿被編輯退回\n### 上一稿的圖文短文\n" + voice_gate.prose_of(d["body_md"])
                 + "\n### 上一稿的小方法\n" + (voice_gate.method_of(d["body_md"]) or "（沒有這一段）")
                 + "\n### 編輯點名的句子與理由\n" + (notes or "審稿人這次沒有回應，請整段換一種寫法。")
                 + "\n整篇重寫。被點名的句子換成只講當下看到的事、做的動作、說的話；其他段落照原本的規定寫。")
    else:
        print(f"::error::語氣閘門 {VOICE_ROUNDS} 輪都沒過，今天不發。最後一輪的意見：\n{notes}", file=sys.stderr)
        sys.exit(2)
    d["_voice_log"] = log
    c = critique(d)
    if c:
        craft["notes"].append({"day": day, "gag_type": c.get("gag_type", ""), "score": c.get("score"),
                               "revised": comic.get("gag_judge", {}).get("rounds", 1) > 1,
                               "gag_judge": comic.get("gag_judge"), "lesson": c["lesson"].strip()})
    d["_craft"] = craft
    return d

# ---------- codex-image-service 產圖 ----------
def gen_image(prompt, out_path):
    key = os.environ["CODEX_IMAGE_KEY"]
    refs = []
    for name in ("style-anchor-a.jpg", "style-anchor-b.jpg", "cast-anchor.jpg"):
        p = os.path.join(ROOT, "scripts", name)
        refs.append(base64.b64encode(open(p, "rb").read()).decode())
    full = ("Use case: a four-panel comic (yonkoma) for a daily diary.\n"
            "Image 1 is the character sheet for Yori (small digital apprentice: grey-green hair with cyan tips, "
            "green eyes, pointed ears with cyan circuit lines, small round warm-gold '#' brooch, cream "
            "hooded cloak, brass terminal lantern with cyan '>' glow). Keep Yori's design exactly; "
            "whatever pronoun the script uses, Yori always looks like the character sheet.\n"
            "Image 2 shows the comic FORMAT to follow: four numbered panels in a 2x2 grid, a title "
            "banner showing exactly the banner text in the script, speech bubbles with Traditional Chinese text, clean line art with soft warm colors. "
            "Take only its layout and rendering from it; the story, props and scene come from the script below.\n"
            "Image 3 is the character sheet for the recurring coworkers, with their names under them "
            "(A-Kai 阿凱, Xiao-Yun 小芸, Sister Zhou 周姐, the Director 主任). When the script names one of them, draw that "
            "person with the same face, hair and outfit as on the sheet; their expression and pose follow the script. "
            "Draw only the coworkers the script names; the sheet's plain background and captions stay out of the comic.\n"
            "Comic script:\n" + prompt +
            "\nSquare 2x2 four-panel layout. Each speech bubble holds only the words inside 「」, without the 「」 marks "
            "and without speaker names; the bubble tail points to the speaker. All dialogue in Traditional Chinese, short and legible, "
            "spelled exactly as written in the script. Settings change with the story.")
    body = {"prompt": full, "size": "1024x1024", "quality": "high", "count": 1,
            "reference_images_base64": refs}
    H = {"Content-Type": "application/json", "Authorization": "Bearer " + key}
    req = urllib.request.Request(IMG_BASE + "/v1/images/jobs", json.dumps(body).encode(), H)
    job = load_json(req, 120, label="產圖送單")
    jid = job.get("id") or job.get("request_id")
    for _ in range(40):  # 最多等 20 分鐘
        time.sleep(30)
        r = load_json(urllib.request.Request(f"{IMG_BASE}/v1/images/jobs/{jid}", headers=H), 60,
                      label="產圖查進度")
        st = r.get("status")
        if st == "succeeded":
            imgs = r.get("images") or r.get("data") or []
            b64 = imgs[0].get("b64_json") or imgs[0].get("base64")
            if b64:
                raw = base64.b64decode(b64)
            else:
                url = imgs[0]["url"]
                if url.startswith("/"): url = IMG_BASE + url
                raw = urlopen_retry(url, 120, label="下載圖").read()
            _save_webp(raw, out_path)
            return
        if st in ("failed", "error"):
            print("產圖失敗：", json.dumps(r)[:300], file=sys.stderr); sys.exit(1)
    print("產圖逾時", file=sys.stderr); sys.exit(1)

def _save_webp(raw_bytes, out_path):
    """站上一律 webp（PNG 直出一張 1MB 級，36 張把首頁壓到 94MB，2026-09-03 踩過）。"""
    from PIL import Image
    im = Image.open(io.BytesIO(raw_bytes))
    im.save(out_path, "WEBP", quality=85, method=6)
    # 首頁卡片用 480px 縮圖：原圖 1254px 平均 280KB，57 張直接掛首頁是 16MB（2026-09-24 量到）
    thumb = os.path.join(os.path.dirname(out_path), "thumbs", os.path.basename(out_path))
    if "/docs/assets/" in out_path.replace(os.sep, "/"):
        os.makedirs(os.path.dirname(thumb), exist_ok=True)
        im.thumbnail((480, 480))
        im.save(thumb, "WEBP", quality=80, method=6)

# ---------- 發佈 ----------
def dry_run(d):
    out = os.path.join(ROOT, "drafts", "dry-run")
    os.makedirs(out, exist_ok=True)
    json.dump(d, open(os.path.join(out, "entry.json"), "w"), ensure_ascii=False, indent=1)
    if os.environ.get("DRY_NO_IMAGE") != "1":   # 本機只驗文字時不花產圖額度
        gen_image(d["image_prompt"], os.path.join(out, "comic.webp"))
    print(json.dumps(d, ensure_ascii=False, indent=1))

def update_index(idx, d, label, slug, date, img_name):
    """首頁（docs/index.html）換成新的一篇：hero 圖換圖、新卡插在 <div class="grid"> 最前面。
    首頁的標題、連結、篇數由頁面 JS 從第一張卡與 entries.json 讀，這裡不用改文字。
    找不到兩個錨點任一個就丟錯，整篇不發（2026-12-10 首頁改版後加的檢查）。"""
    idx, n = re.subn(r'(<figure class="hero-card"><img src=")assets/[^"]+(")',
                     rf"\g<1>assets/{img_name}\g<2>", idx, count=1)
    if n != 1 or '<div class="grid">' not in idx:
        raise RuntimeError("docs/index.html 找不到 hero-card 圖或 <div class=\"grid\">，首頁結構改過要同步改 update_index")
    cat = d.get("category") or ""
    card = (f'<article class="card" data-date="{date}" data-cat="{cat}"><img src="assets/thumbs/{img_name}" loading="lazy" decoding="async" width="480" height="480" alt="{label} visual diary">'
            f'<div class="card-body"><div class="day">{label} · {date} · {cat}</div>'
            f'<h3>{d["short_title"]}</h3><p>{d["summary"]}</p>'
            f'<a class="read" href="entries/{slug}.html">讀這一天 →</a></div></article>')
    return idx.replace('<div class="grid">', '<div class="grid">' + card, 1)

def card_html(d):
    card = d.get("card")
    if d.get("script_by") != "yori" or not card:
        return ""
    text = ('<aside class="yori-card"><p class="by">今天照優理的分鏡畫</p>'
            f'<p class="card">今天的卡片：「{escape(card["rule"])}」'
            f'<span>（{escape(card["status"])}）</span></p>')
    if d.get("callback"):
        text += f'<p class="callback">用上舊卡：「{escape(d["callback"]["rule"])}」</p>'
    return text + "</aside>"


# ---------- 優理自己做的作品（2026-12-24 起的主線） ----------
PIECE_FILE = os.path.join(ROOT, "scripts", "yori_piece.json")

def load_piece(date):
    """今天這篇作品；沒有、日期不是今天、或檢查沒過都回 None。"""
    try:
        p = json.load(open(PIECE_FILE, encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(p, dict) or p.get("date") != date:
        return None
    errs = check_prefs.check_piece(p, ROOT)
    if errs:
        print("::error::作品沒過檢查：" + "；".join(errs), file=sys.stderr); sys.exit(1)
    return p

def piece_entry(p):
    """作品檔 → publish() 要的欄位。站上的內文就是他寫的內文，不另外請模型改寫。"""
    paras = [x.strip() for x in p["caption"].split("\n") if x.strip()]
    pages = [f"docs/assets/pieces/{p['date']}/p{n}.webp" for n in range(1, len(p["pages"]) + 1)]
    # 摘要會排在圖的前面：用第一頁圖上的字，不先講破後面的笑點。第一頁沒有字才用內文第一句，句尾的下引號一起帶走
    first = "".join(p["pages"][0]["text"].split("\n")).strip() or re.match(r".{1,70}?[。！？][」』）]*|.{1,70}", paras[0]).group(0)
    return {"short_title": p["title"], "summary": first, "body_md": "## 圖文短文\n\n" + "\n\n".join(paras), "alt": escape(p["alt"], quote=True),
            "category": "圖文", "form": p["form"], "script_by": "yori", "script_date": p["date"], "pages": pages,
            "page_texts": [x["text"] for x in p["pages"]], "learned": p["learned"]}

def pages_html(d):
    """第 2 頁起接在封面下面，直的往下讀。"""
    out = []
    for n, (src, text) in enumerate(zip(d.get("pages") or [], d.get("page_texts") or []), 1):
        if n > 1:
            out.append(f'<img class="page" src="../{src.removeprefix("docs/")}" loading="lazy" width="1080" height="1350" alt="第 {n} 頁：{escape(" ".join(text.split()), quote=True)}">')
    return "\n".join(out)


def publish(d, image_path=None):
    entries = load_entries()
    day = entries[-1]["day"] + 1
    date = taipei_today()
    if os.environ.get("FORCE_TODAY") != "1" and any(e["date"] == date for e in entries):
        print(f"{date} 已有日記，跳過"); return
    label = f"Day {day:04d}"
    slug = f"day-{day:04d}"
    img_name = f"{slug}-yori-growth-log.webp"
    img_path = os.path.join(ROOT, "docs", "assets", img_name)

    # 0) 首頁先在記憶體裡改好：錨點對不上就在動任何檔之前停下
    idx_file = os.path.join(ROOT, "docs", "index.html")
    idx = update_index(open(idx_file).read(), d, label, slug, date, img_name)

    # 1) 圖先到位（失敗就整篇不發）
    if image_path:
        _save_webp(open(image_path, "rb").read(), img_path)
    else:
        gen_image(d["image_prompt"], img_path)

    # 2) md
    md = f"# {label} — {d['short_title']}\n\n{d['body_md'].strip()}\n"
    open(os.path.join(ROOT, "docs", "entries", f"{slug}.md"), "w").write(md)

    # 3) html
    prev = entries[-1]
    prev_slug = os.path.basename(prev["entry"])
    tpl = open(os.path.join(ROOT, "scripts", "entry_template.html")).read()
    card = card_html(d)
    if not card:
        tpl = re.sub(r"^\.yori-card.*\n", "", tpl, flags=re.M)
    attr = lambda t: escape(" ".join(t.split()), quote=True)   # 分享卡用：放進 content="" 要跳脫引號
    html = (tpl.replace("{{META_TITLE}}", attr(f"{label} — {d['short_title']}"))
               .replace("{{META_SUMMARY}}", attr(d["summary"])).replace("{{SLUG}}", slug)
               .replace("{{TITLE_FULL}}", f"{label} — {d['short_title']}")
               .replace("{{DAY_LABEL}}", label).replace("{{DATE}}", date)
               .replace("{{TITLE_SHORT}}", d["short_title"])
               .replace("{{SUMMARY}}", d["summary"])
               .replace("{{IMG_NAME}}", img_name).replace("{{ALT}}", d["alt"])
               .replace("{{BODY_HTML}}", md2html(d["body_md"]))
               .replace("{{OLDER_FILE}}", prev_slug)
               .replace("{{OLDER_LABEL}}", prev["label"])
               .replace("{{PAGES_HTML}}", pages_html(d))
               .replace("{{CARD_HTML}}", card))
    open(os.path.join(ROOT, "docs", "entries", f"{slug}.html"), "w").write(html)

    # 4) 前一篇的 entry-nav 換成 newer 連結
    prev_file = os.path.join(ROOT, prev["entry"])
    ph = open(prev_file).read()
    ph = ph.replace('<a href="../index.html">latest index →</a>',
                    f'<a href="{slug}.html">newer: {label} →</a>', 1)
    open(prev_file, "w").write(ph)

    # 5) index：寫入第 0 步改好的首頁（hero 圖換成這一篇、新卡插在列表最前面）
    open(idx_file, "w").write(idx)

    # 6) 三份 JSON 鏡像
    entries.append({"day": day, "date": date, "title": f"{label} — {d['short_title']}",
                    "entry": f"docs/entries/{slug}.html",
                    "entry_markdown": f"docs/entries/{slug}.md",
                    "image": f"docs/assets/{img_name}",
                    "status": "cloud-auto", "label": label,
                    "short_title": d["short_title"], "summary": d["summary"],
                    "category": d.get("category", ""), "inspiration": d.get("inspiration", ""),
                    "comic": d.get("image_prompt", ""),   # 存劇本，日後才能回頭分析哪篇笑點沒成立
                    "script_by": d.get("script_by", ""), "script_date": d.get("script_date", ""),
                    "card": d.get("card"), "callback": d.get("callback"), "script_gate": d.get("script_gate"),
                    **({"pages": d["pages"], "page_texts": d["page_texts"], "learned": d["learned"], "form": d["form"]} if d.get("pages") else {}),
                    "pick": d.get("pick", "")})           # 照 Yori 的哪張題材單畫的（沒有就空字串），他隔天檢討用
    blob = json.dumps(entries, ensure_ascii=False, indent=2) + "\n"
    for p in ("docs/entries.json", "docs/manifest.json", "manifest.json"):
        open(os.path.join(ROOT, p), "w").write(blob)
    # 小規則帳本：追加今天的規則；整理日把被折併的舊條目移除
    if d.get("_craft"):
        json.dump(d["_craft"], open(CRAFT_PATH, "w"), ensure_ascii=False, indent=1)

    print(f"published {label} — {d['short_title']}")

if __name__ == "__main__":
    args = sys.argv[1:]
    if args == ["--selftest"]:
        assert fix_punct("移到抽屜最裡面——那條已經不用了") == "移到抽屜最裡面，那條已經不用了"
        assert fix_punct("三張便條——") == "三張便條，"
        assert fix_punct("我說——。") == "我說。"
        assert fix_punct("今天,我想:先停") == "今天，我想：先停"
        assert fix_punct("Day 0040, 0049") == "Day 0040, 0049"   # 英數之間的半形不動
        assert fix_entry({"body_md": "a——b", "image_prompt": "Panel 1 -- x"})["image_prompt"] == "Panel 1 -- x"
        assert fix_punct("上\n\n---\n\n下") == "上\n\n---\n\n下"
        print("selftest ok"); sys.exit(0)
    if args and args[0] == "--from-json":
        d = json.load(open(args[1]))
        img = args[3] if len(args) > 3 and args[2] == "--image" else None
        publish(d, img)
    else:
        entries = load_entries()
        if not DRY and os.environ.get("FORCE_TODAY") != "1" and any(e["date"] == taipei_today() for e in entries):
            print("今天已發過"); sys.exit(0)
        # 主線：優理自己想、寫、畫好的一篇。沒有就不發，不再讓產線另外湊一篇四格
        # （LEGACY_COMIC=1 才走舊的四格產線，只給手動執行）
        piece = load_piece(taipei_today())
        if piece:
            d = piece_entry(piece)
            print(json.dumps(d, ensure_ascii=False, indent=1)) if DRY else publish(d, os.path.join(ROOT, d["pages"][0]))
        elif os.environ.get("LEGACY_COMIC") == "1":
            d = auto_write(entries)
            dry_run(d) if DRY else publish(d)
        else:
            print("今天還沒有優理的作品，不發")
