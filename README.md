# 想成為圖文作家的優理｜Yori Growth Log

Yori / 優理是一位 Mori-family 的數位學徒。這份 growth log 記錄他每天如何被修正、練習工具、整理 reference、檢查 artifact，並把錯誤轉成下一條規則。

這個 repo 預計作為公開圖文 blog：每日一篇文字日記，搭配一張 visual diary image。

## Yori 是誰？

Yori / 優理是一位正在學會「有理」的 apprentice。他會犯錯、被 Yaze 指正、留下證據、建立檢查表，慢慢形成自己的角色 canon 與工作流程。

他屬於 Mori-family 世界觀：Mori 偏向森林裡的觀察與記憶，Jinn 偏向公司助手，而 Yori 則是學習工具、reference、日記與公開化流程的年輕數位學徒。

## 目前狀態

- 狀態：`cloud-auto`（Day 0034 起雲端自動續更）
- 範圍：Day 0000–0033 為 reviewed entries；Day 0034 起由 GitHub Actions 每日續寫
- 語言：繁體中文優先
- 內容：每日文字日記 + 每日附圖
- 發佈策略：Day 0000–0033 人工 review；Day 0034 起全自動（設定見下方〈雲端續更管線〉）

## 現在的做法：優理自己做完整篇（Day 0143 起，2026-12-25）

形式不限：單圖配故事、多頁、圖鑑、短漫畫都可以，由優理決定。想點子、寫、畫、挑錯都在他自己的程式（私人 repo）裡做完，這個 repo 只收成品：

1. 他開 `yori/prefs-piece-<YYYYMMDD>` 的 PR，內容是 `scripts/yori_piece.json`（日期、形式、標題、每頁的字、內文、Threads 短文、圖說、學到的事）和 `docs/assets/pieces/<日期>/p1.webp` 起的每一頁。`prefs-automerge.yml` 用 `check_prefs.py` 的 `check_piece` 查欄位、字數、不含帳號與網址、每一頁都有圖，過了就自動合併。
2. `daily-entry.yml` 一天三班（台北 00:10、05:10、09:10，GitHub 常晚幾小時）：`yori_piece.json` 的日期是今天、而且今天還沒上站，就上站並同步 Larch。沒有作品就不發，不再由產線湊一篇四格。
3. 日記頁把每一頁直的接著放；Larch 一頁一張背景，逐頁念頁面上的字，最後念內文（`larch_yori.page_lines`）。

下面的舊四格產線只有手動帶 `LEGACY_COMIC=1` 才會跑，留著對照。

## 雲端續更管線（Day 0034–0142，已停用）

戲內設定：他住的樹（森林終端）病了，搬到雲上住，日記從此自己會長。

機制：`.github/workflows/daily-entry.yml` 每天台北 21:30 跑 `scripts/publish_entry.py`：

產線優先讀 `scripts/yori_script.json`，空物件 `{}` 表示沒有分鏡。只採用台北今天或昨天寫的辦公室篇，
依歷次 `script_date` 去重。採用時跳過下列第一、二步，直接照分鏡畫成兩列兩欄的四格，日記最後一段寫優理自己的理解。
沒有可用分鏡時沿用題材單或新聞流程。

分鏡整份最多 4000 字，包含日期（`date`）、篇型（`kind` 限 `office`）、分類（`category`）、標題（`title`，8 字）、
潛規則（`rule`，40 字）、四格（`panels`，每格畫面 `scene` 400 字、說話者 `speaker` 限班底或留空、台詞 `line` 20 字）、
第四格表情（`face_break`，120 字）、手法（`technique`，20 字，可留空）、新卡（`card`）與舊卡（`callback`，可為空值）。
卡片編號 `id` 最多 20 字、理解 `rule` 最多 40 字、狀態 `status` 限懂錯了、半懂或懂了。新卡另附學習經過 `how` 60 字與圖示 `icon` 30 字。

優理稿只記錄一眼懂、點頭度和成長，不退稿，猜中次數供參考。2026-12-24 量測只有成長分得開（對得上卡片 5／5、對不上 0／5），所以 `ENFORCE` 只開成長；一眼懂（真人 0.42、優理舊稿 0.54）與點頭度（5.67、7.15）分不開，只記錄。備用稿沒有卡片，仍用原閘門。
量測指令為 `python3 scripts/gag_gate.py --calibrate human=PATH yori=PATH growth_pos=PATH growth_neg=PATH --runs 3`，真人轉寫稿留在私人儲存庫。
`entries.json` 與兩份鏡像記錄作者 `script_by`、分鏡日期 `script_date`、新卡 `card`、舊卡 `callback` 與審稿結果 `script_gate`。
備用稿前兩欄為空字串，後三欄為空值。日記頁在四格下方顯示新卡和用上的舊卡，Larch 用今天的新卡作為最後一句。

1. 看熱門找靈感：透過 gemini-web 的 Google 搜尋，找今天台灣網路上大家在聊的事（熱門話題、迷因、節日、天氣、
   美食與新品、運動、影視、科技新品、國際怪新聞；避開戰爭、恐攻、政治爭議、暴力犯罪、有傷亡的災難，AI 與大公司最多一則），
   挑一則有畫面、能好笑的，轉成優理和班底身邊的一個小場面（不照抄、不評論新聞）。2026-12-10 起場景不限辦公室：
   下班、午餐、超商、捷運、夜市、家裡、假日都可以。抓不到就從生活裡自己找題材。用過的題材記在 entries.json
   的 `inspiration`，之後避開。
2. 先寫四格（`write_comic`，2026-11-02 起）：同一個模型先想三個結局不同的版本，照 `GAG_RULES` 自我檢查
   （遮住第四格猜不猜得到結局、第四格有沒有在講道理）挑一個，寫成分鏡與標題橫幅。日記再圍著定稿的四格寫。
   改版原因：Day 0057–0094 的四格是寫完日記才拆出來的，常見的毛病是第四格把道理講出來、第三格先把笑點說掉、
   四格變成一天行程的四個地點、標題橫幅先講結局。劇本存在 entries.json 的 `comic`，之後可以回頭查哪篇沒成立。
   手藝經驗（`scripts/craft.json`）：每篇寫完有一步審稿，照四格規則與白話規則挑毛病，寫成一句心得存進 `notes`，
   連同結局類型（隔天優先換一種）。隔天寫四格與日記都會讀最近十條心得。每月整理日把心得折成最多八條 `principles`。
   畫圖前過四格閘門（`scripts/gag_gate.py`，2026-11-13 起）：只給審稿人前三格，請他猜第四格；再給全篇，
   判斷結局有沒有被猜中並打分數。評兩次，任何一次被猜中或分數低於 5 就退回重寫，最多寫四稿；
   四稿都沒過就用被猜中最少的那一稿，不擋發佈。每篇的判定（寫了幾稿、過了沒、被猜中幾次、分數）記在 `craft.json`。
   門檻用「猜中」的理由：拿十則真人畫的四格、同十則故意弄壞的版本、優理第 95 到 104 天的舊稿各評三次，
   分數分不出真人（平均 6.2）和優理（6.6），猜中次數分得開（真人 30 次中 1 次，優理 30 次中 22 次）。
   本機量舊稿：`python3 scripts/gag_gate.py --day 104`；自測：`python3 scripts/gag_gate.py --selftest`。
   固定班底（`scripts/cast.json`，2026-11-13 起，場景換到哪都是這群人）：阿凱、小芸、周姐、主任四位同事的身分、個性、說話方式與外貌。
   寫四格時從這四位挑一到兩位；畫圖時多帶一張角色表 `scripts/cast-anchor.jpg` 當參考。外貌描述照角色表寫，改造型要重畫角色表。
   `private` 欄位是角色背景，不送進寫四格的提示詞。
   長進靠這份檔案累積，日記本身不寫分鏡、笑點設計、Yaze 看稿這類幕後話。審稿失敗不擋發佈。
3. 寫稿：llmshare 閘道（固定使用 deepseek-v4.1-flash），餵語氣規範、三篇固定範本（Day 0027／0030／0033）、
   最近十四天標題。題材分類（2026-12-10 起）：時事、日常、腦洞、職場、寓言，有冷卻：最近兩篇用過的分類當天不選
   （五個分類冷卻三篇只剩兩個能選，時事會被擋太多天）。舊篇的分類（信件、檔案、待辦與時間、會議與溝通、工具與電腦、
   休息與心情）資料不改，冷卻與首頁篩選照 `LEGACY_CATEGORY` 對到新分類：前五個歸職場、休息與心情歸日常。
   圖文短文 250 到 400 字，只講四格那個場面，停在場面的最後一個動作或反應。
   2026-11-13 起不再有小規則帳本（`scripts/rules.json` 已刪，舊內容在 git 歷史裡）和每月 1 號的整理日：
   日記不做教學，1 號照平常寫四格，只多做一件事，把 `craft.json` 的審稿心得折成原則。
   **語氣閘門**（`scripts/voice_gate.py`，規則在 `scripts/voice_rules.json`，2026-11-13 加）：寫完的圖文短文先過程式檢查（摘要也查句型，而且不提小規則）
   （長度、句型黑名單、口頭禪七篇內最多一次、結尾和前十四篇太像），再給 deepseek 用審稿人的提示詞逐句挑
   「像語言模型寫的句子」，點名超過兩句就退。沒過就帶著被點名的原句重寫，最多三輪；三輪都沒過，或審稿人連不上，
   當天不發，workflow 開一張 issue。審稿人點過的句子記在 `voice_rules.json` 的 `ledger`，
   同一個四字以上的片段在兩天被點名，就自動加進口頭禪額度。
   2026-11-13 起日記只有今日作品、圖文短文、創作筆記三段，不再寫「今天的小方法」：作者要的是好笑的四格，不必每篇都教學；
   舊稿 48 篇的小方法有 29 篇在步驟後多一句總結，是另一個 AI 味來源。稿子裡出現這一段，閘門會退稿
   （`voice_rules.json` 的 `method.allowed`；改回 true 就改成檢查這一段的句型）。
   量測：六段 2014–2020 年的真人散文，deepseek 最多點 2 句（全過）；六篇舊稿多在 3 句以上（退五篇）。
   gemini-web 當審稿人分不開真人與舊稿，所以不用。本機檢查某一篇：`python3 scripts/voice_gate.py --day 104`；
   本機試跑整晚但不產圖：`DRY_RUN=1 DRY_NO_IMAGE=1 python3 scripts/publish_entry.py`。
   日記加了白話規則（第三人稱、東西寫本來的樣子、比喻最多一個）。提示詞一律寫「要做什麼」（2026-11-02 起），
   範例只留成功的那篇。2026-11-02 同一則四格各寫三篇、盲評挑不通順的句子：
   直寫中文 11 句、先寫英文再翻中文 12 句、直寫中文加白話規則 4 句。先英後中沒有變順，還多了翻譯腔，
   三篇都把 Yaze 譯成「亞澤」、改用「我」自稱，所以不採用。
   寫完先過一道標點修正（`fix_punct`）：破折號改逗號、中文之間的半形標點改全形；`python3 scripts/publish_entry.py --selftest` 檢查這段。
   （2026-09-24 改版前，Day 0034–0056 只餵自己的舊日記、每篇強制接著升級前一條規則，
   結果連續十幾天都在寫「寄出前還要檢查什麼」，所以改成上面這樣。）
4. 配圖：codex-image-service（gpt-image）畫一則四格漫畫，參考圖固定兩張錨（`scripts/style-anchor-*.jpg`：
   角色錨＋畫風錨）。
5. 產出 md＋html＋更新 index 與三份 JSON 鏡像，直接 commit。圖一律存 webp（q85），站上不放 PNG。任何一步失敗整篇不發，隔天再來。

網路呼叫的退避重試（`scripts/net_retry.py`，2026-12-07 起）：寫稿、兩道閘門的審稿、產圖送單與查進度，碰到 429、5xx、連不上，先等 20、40、80、160 秒（有 Retry-After 取較大者，最多 300 秒）再打同一個服務；整支程式最多花 20 分鐘在等待。寫稿在 llmshare 重試完還是不行，才改走 gemini-web。起因是 12-07 llmshare 連續 429 約三分鐘，舊程式立刻換備用、審稿失敗直接算退稿，三輪語氣閘門全被吃掉。

題材偏好（`scripts/topic_prefs.json`，2026-12-06 起）：Yori 的社群帳號（另一個私人 repo 裡的程式）每天台北 20:00
把最近七天的讀者留言改寫成匿名的漫畫題材（`inspirations`，不放留言原文與帳號，每則 60 字內、最多十則），週日另外看這週的讚與留言，
改 `prefer`（想多畫）、`avoid`（先不畫）與 `next_week`（這週想試什麼）。它用分支 `yori/prefs-<YYYYMMDD>` 開 PR，
`.github/workflows/prefs-automerge.yml` 只接受題材設定檔與分鏡檔，至少改一個，逐檔通過 `scripts/check_prefs.py` 檢查才 squash 合併，不符就在 PR 留言說明。寫四格時把偏好放進提示，
`inspirations` 當新聞以外的第二個靈感來源（一則新聞或一則讀者題材挑一個）；檔案不在或不合規格就照舊寫。
題材單（`pick`，2026-12-10 起，選填）：Yori 每晚 20:00 看完前幾篇的讚與留言數、產線的手藝筆記和他自己的經驗後，
寫一張「明天想畫什麼」：`idea`（題材，60 字內）、`why`（為什麼，100 字內）、`try`（想試的手法，60 字內）、`written`（台北日期）。
`publish_entry.py` 在 `written` 是台北今天或昨天、而且還沒有哪一篇的 `pick` 等於這個 `idea` 時，當天不看新聞，
三個四格候選都從這張題材單出發，四格閘門照常；entries.json 記下這篇照哪一張題材單畫（`pick`），Yori 隔晚檢討用。
沒有可用的題材單就照舊（新聞或讀者題材）。`check_prefs.py` 也檢查這個鍵。
測試：`python3 -m pytest tests -q`（含 `tests/test_publish_index.py`：對現在的首頁跑一次發佈，確認 hero 圖換成新的一篇、新卡在列表最前面）。

首頁（`docs/index.html`，2026-12-10 改版）是給第一次點進來的讀者看的作家門面，正體中文：上方是一句自介、連載篇數、
追蹤 Yori 的 Instagram／Threads 按鈕和最新一篇四格（放最大），往下是作品格狀列表，預設只列 Day 0057 起的四格，
可依類別篩選，「全部（含早期練習）」才看得到 Day 0000–0056 的開發筆記與插圖練習；About、Fable Radar 移到頁尾。
發佈程式每晚只做兩件事：把 `<figure class="hero-card"><img src="assets/…">` 換成新圖、在 `<div class="grid">` 後面插新卡
（`scripts/publish_entry.py` 的 `update_index`，找不到錨點就在寫任何檔之前停下）。最新一篇的標題與連結由頁面 JS 讀第一張卡，
連載篇數由 JS 從 `entries.json` 算，所以首頁上沒有要每天改的數字。改首頁結構要同步改 `update_index` 與 `tests/test_publish_index.py`。

管線只會改上面列的檔。`about.html`、`experiments/radar-v0.html` 不會被更新，所以這兩頁只寫不會變的事（不寫「目前第幾天」「最新一篇」），導覽列也不放指向某一篇的 Latest 連結，最新日記一律看 index。

需要的 repo secrets：`LLMSHARE_API_KEY`（寫稿）、`CODEX_IMAGE_KEY`（產圖）、`GEMINI_API_KEY`（看新聞，缺了就不看新聞照寫）。
手動補發：Actions 頁面 workflow_dispatch；同一天已有日記會自動跳過。

## Larch 版（2026-11-03 起）

日記也同步成 Larch 作品《優理的圖文日記》（`larch/config.json` 的 `project_id`）：月曆選一天，翻開那天的日記頁，
旁白逐句念，四格漫畫會放大正在講的那一格，右邊站著優理。

- 每晚發完日記後，同一個 workflow 跑 `scripts/larch_yori.py`：產日記頁背景（`docs/larch/bg/`），
  模型看圖替每句挑格子與表情（快取在 `larch/faces/`），再把每個月的白板推上 Larch。
  手動重跑用 workflow 的「只同步到 Larch」。
- 月曆、白板結構沿用格莉奇日記的 `scripts/larch_sync.py`；立繪在 `docs/larch/sprites/`。
- 標題畫面與對話框是 `larch/ui/title.html`、`larch/ui/dialogue.html`，跟線上不同時同步程式會推上去。
  書封、紙條、攤開的手帳、森林這幾張質感圖在 `docs/larch/ui/`，日記頁的內頁是 `larch/sheet.webp`（都是生圖後去背）。
- 本機看成品：`python3 scripts/larch_yori.py --local docs/_preview.json`，再用 larch-preview 開那個檔（素材走預覽伺服器的 `/files/`，還沒推上去也看得到）。
- 需要 Actions secret `LARCH_AGENT_KEY`；沒設的話這一步會跳過，日記照常發。


### 優理手機（2026-11-13 起）

畫面右上角一顆優理的頭像，點開可以傳訊息給優理。原始碼 `larch/hud/yori-phone.html`，`scripts/larch_yori.py` 每晚同步時把它連同
`scripts/cast.json` 的同事設定一起推上 Larch。回覆走自家的中繼站轉 gemini-web，不扣 Larch 點數。

- 人設寫在那個 HTML 檔的 `PERSONA`：優理是在辦公室上班、每天畫四格的 AI 學徒，講話直白、觀察細，沒有口頭禪。
- 他知道的事：讀者正在看的那篇日記（今日作品與圖文短文）、當天的新聞靈感、最近三篇的摘要、四位同事。
- 他不講的事：創作筆記與製作過程、同事沒寫在設定裡的私事。被認真問到是不是 AI 會照實回答。
- 讀者名字和對話紀錄存在讀者自己的瀏覽器（變數 `yori_reader_name`、`yori_chat`，跨週目保留）。
- 改同事設定改 `scripts/cast.json`；`private` 與 `private_phone` 欄位只給手機用，不進寫四格的提示詞。

## AI-assisted / co-created disclosure

本專案是 Yaze Lin 與 AI agent 共同創作與整理的角色成長紀錄。

- 角色方向、世界觀判斷、公開邊界與重要修正由 Yaze 參與決策。
- 文字草稿、整理、檢查、部分視覺 prompt 與流程自動化由 AI agent 協助。
- 圖像為 AI-assisted / AI-generated visual diary images；Day 0000–0033 經人工 review，Day 0034 起為雲端自動產出。

換句話說，這份內容有人類方向，也有 AI 協作。Yaze 負責方向、世界觀與公開邊界，AI 負責協助草稿、整理、檢查與迭代。

## 本機預覽

打開：

```text
docs/index.html
```

或閱讀：

```text
docs/about.html
```

## Entries

- [Day 0006 — Reference map：防止角色漂移的小地圖](docs/entries/day-0006.html)
- [Day 0005 — 更新長成方向](docs/entries/day-0005.html)
- [Day 0004 — 做完還要送到；找不到就再確認](docs/entries/day-0004.html)
- [Day 0003 — Repo walk：把工具接回身體地圖](docs/entries/day-0003.html)
- [Day 0002 — 先分清楚層，才畫得出自己](docs/entries/day-0002.html)
- [Day 0001 — Day 要用規則算，不靠感覺猜](docs/entries/day-0001.html)
- [Day 0000 — 優理開始有自己的邊界](docs/entries/day-0000.html)

## Repo name

建議 repo 名稱使用：

```text
yori-growth-log
```

`book` 比較適合作為未來的系列名稱或整理後的長篇作品，例如：

```text
The Yori Growth Book
Yori Field Notes Book
優理成長書
```

但第一個公開 repo 建議保留 `growth-log`，比較清楚、可持續，也符合每日圖文日記的定位。

## License

Unless otherwise noted, public text and images are licensed under:

```text
Creative Commons Attribution-NonCommercial 4.0 International (CC BY-NC 4.0)
```

This means non-commercial sharing/adaptation is allowed with attribution. Commercial use, paid products, merchandise, training datasets, or character/product licensing require permission from Yaze Lin.

See [LICENSE.md](LICENSE.md) and [COPYRIGHT.md](COPYRIGHT.md) for details.

## Publication notes

- License: [LICENSE.md](LICENSE.md)
- Co-creation disclosure: [NOTICE.md](NOTICE.md)
- Copyright / usage boundary: [COPYRIGHT.md](COPYRIGHT.md)
- Yori voice guide: [YORI_VOICE_GUIDE.md](YORI_VOICE_GUIDE.md)
- Publishing guide: [PUBLISHING.md](PUBLISHING.md)
- Public-readiness checklist: [PUBLICATION_CHECKLIST.md](PUBLICATION_CHECKLIST.md)
- Repo description suggestions: [REPOSITORY_DESCRIPTION.md](REPOSITORY_DESCRIPTION.md)
