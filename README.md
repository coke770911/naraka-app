# Naraka 星格監控工具

**版本 1.3.0** · 授權：[MIT License](LICENSE)

監控 Steam 社群市場（appid `1203220`）上「謫星 / Star」系列商品的新上架，
依**每個物品各自設定**的**價格上限**與**星格（Constellation）條件**篩選，
命中時同時送出

- **Telegram 訊息**（Bot API）
- **Windows 桌面通知**（plyer Toast）
- **工作列按鈕閃爍**（視窗切回前景自動停止）

桌面程式為 Python + CustomTkinter（強制深色模式），爬蟲跑在獨立執行緒，
不會卡住介面。

---

## 目錄

- [程式用途](#程式用途)
- [快速開始](#快速開始)
- [介面](#介面)
- [條件規則](#條件規則)
- [Telegram 設定](#telegram-設定)
- [Steam 驗證](#steam-驗證選填)
- [請求節流與容錯](#請求節流與容錯)
- [程式架構](#程式架構)
- [測試](#測試)
- [打包](#打包pyinstaller)
- [疑難排解](#疑難排解)

---

## 程式用途

### 解決什麼問題

《絕區零》以外的「謫星（Star）」系列商品在 Steam 社群市場上會被低價轉手，
但挂單數動輒數十筆、價格與星格品質參差，需要有人一直盯著。這個工具做三件事：

1. **自動巡檢** — 依設定的間隔反覆抓取市場頁，比對星格條件
2. **條件篩選** — 每個物品各有一組條件，只挑符合它自己門檻的挂單
3. **即時通知** — Telegram + Windows 桌面通知，立刻通知，不會被洗版洗掉

### 適用對象

- 在收購特定星格排列的謫星商品，需要在低價出現的第一時間出手
- 已經用腳本或瀏覽器擴充功能手動查，但想要一個不佔資源的常駐小工具

### 不做的事

- 不自動購買、不模擬任何 Steam 帳號操作（純讀取公開市場頁）
- 不代理、不轉售、不繞過任何 Steam 的存取控制

---

## 快速開始

### 直接下載執行檔（不需安裝 Python）

到 [Releases 頁面](https://github.com/coke770911/naraka-app/releases/latest) 下載
`NarakaStarMonitor.exe`（[最新版直接下載](https://github.com/coke770911/naraka-app/releases/latest/download/NarakaStarMonitor.exe)），
直接執行即可，不需要解壓縮或安裝。

適用 Windows 10／11（64 位元）。執行檔未經數位簽章，首次執行時 Windows SmartScreen
可能出現警告，按「其他資訊」→「仍要執行」即可。單一執行檔啟動時要先自我解壓，
開啟約需數秒。更新版本時直接以新的 exe 取代舊的，
設定與監控清單存在 `%LOCALAPPDATA%\NarakaStarMonitor`，不會受影響。

> 只有推送版本標籤的版本才會打包發行，Releases 的版本可能略舊於原始碼。

### 從原始碼執行

```powershell
# 1. 建立虛擬環境
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. 安裝依賴
pip install -r requirements.txt

# 3. 執行
python main.py
```

使用流程：**監控清單** 輸入商品名稱（或直接貼市場網址）→ 對該物品按 **⚙ 條件**
→ 在 **物品條件** 設定它的價格上限與星格門檻 → 左側 **▶ 啟動監控**
（或 **⟳ 單次掃描** 先試跑一次看有沒有命中）。

> 從 1.0.0 升級的話，原本的全域條件會自動分發給每個物品，但 **格數會設為
> 預設的 4 格** —— 舊的那份 3 格條件對 4 格商品本來就是錯的，保留只會延續錯誤。
> 價格上限與各格門檻會照原樣搬過去，但門檻值是照 3 格商品定的，
> 第一次掃描後記得依實際資料調整。

---

## 介面

| 區塊 | 內容 |
| --- | --- |
| 左側 Sidebar | 啟動 / 停止 / 單次掃描、上次掃描命中數、設定檔位置、版本號 |
| 監控清單 | 新增商品（含選填顯示名稱）、啟用/停用、移除、**每列的條件摘要**、⚙ 選取條件、點名稱開啟市場頁 |
| 物品條件 | **選取物品的條件**（價格上限、星格格數、逐格門檻、AND/OR） |
| 全域設定 | 抓取頻率、Telegram、桌面通知與工作列閃爍、Steam Cookie、維護 —— 設定一次即套用到所有物品 |
| 即時日誌 | 依等級高亮（★命中 / 已通知 / 警告 / 錯誤 / 一般），可清除 |
| 底部狀態列 | 執行狀態、目前掃描物件、下次掃描倒數 |

全域設定（Telegram、Steam Cookie、掃描頻率等）會**自動儲存**到
`%LOCALAPPDATA%\NarakaStarMonitor\config.json`；物品清單、逐物品條件與最後通知價格
儲存於同目錄的 `monitor.db`。舊版 `config.json` 的物品與通知資料首次開啟時會自動遷移。
完整日誌另存於同目錄的 `crawler.log`。

`config.json` 含 Telegram Token 與 Steam Cookie 等同憑證的欄位，已列入
`.gitignore` 不會進版控。欄位結構可參考專案內的 `config.example.json`
（空白模板，不需要手動複製，程式會自己建立）。

---

## 條件規則

> **每個物品各自一份條件。** 各商品的星格數與價格區間差異很大 ——
> 實測 `Shadow Scent` 是 3 格、約 NT$4,000，`Novaburst` 是 4 格、
> 約 NT$47,000。用同一份條件套所有商品會誤判，所以條件是綁在物品上的。
>
> 在 **監控清單** 按物品右側的 **⚙ 條件** 選取該物品，
> 再到 **物品條件** 編輯它的條件。清單上每列都會顯示條件摘要。

### 價格

單一上限：`price ≤ 價格上限`。**填 `0` 代表不限價**。

### 星格格數

**每個物品必須手動指定 `3` 或 `4` 格**（新增物品預設 4 格）。

掃描時會回報實際偵測到的格數供對照，但**不會自動改寫你的設定**。
指定格數與實際不符時該物品會 **0 筆命中** 並在日誌警告 —— 寧可漏報，
也不拿 3 格門檻去套 4 格資料。

### 星格（Constellation）

| 格數 | 第 1 格 | 第 2 格 | 第 3 格 | 第 4 格 |
| --- | --- | --- | --- | --- |
| 3 格 | 0~9999 | 0~9999 | **0 或 1（精確）** | — |
| 4 格 | 0~9999 | 0~9999 | 0~9999 | **0 或 1（精確）** |

每格可填「下限」與「上限」：

- **留空 → 不關心這格**，不列入判定（舊版的 `-1` 會在讀入時自動轉為留空）
- 上限留空或填 `0` → **只要 ≥ 下限**就算符合
- 上限 > 0 → 必須落在 `[下限, 上限]` 區間內（最後一格除外）

#### 最後一格是絕對匹配

最後一格是 0/1 二元位，**一定要中，且不接受 AND/OR 稀釋**：

- 填 `0` → 只接受資料末格為 `0`；填 `1` → 只接受 `1`
- **留空 → 不關心**，此時末格不強制
- 末格的上限欄位不顯示也不生效（只做精確比對）

也就是說，`OR` + 「最少符合格數 2」**不能**救回末格不符的商品。
舊版會出現「前三格全中、末格 0 卻仍然通知」的情況，已修正。

#### 中間格的匹配邏輯

最後一格不列入計數，中間格（3 格 → 第1、2 格；4 格 → 第1、2、3 格）走：

- `AND`：中間格**全部**都要符合
- `OR`：中間格符合數 ≥ 「最少符合格數」（上限為格數減一；中間格有留空時
  會自動夾到實際檢查的格數）

範例（3 格、AND、末格填 `1`）：`9650 | 950 | 1`
→ 第1格 9650 ≥ 9500 ✓、第2格 950 ≥ 950 ✓、第3格 1 == 1（必中）✓

同一筆資料若末格是 `0` → **不命中**，不會因為前兩格都符合而被 OR 放行。

### 新增物品的預設

新加入的物品採 **寬鬆預設**：不限價、4 格、星格門檻全部留空，
掃描時會全部命中 —— 讓你先看到實際資料長什麼樣，再自己收緊門檻。

編輯好某個物品的條件後，按 **設為新增物品預設** 可把它設為之後新增物品的模板。

---

## Telegram 設定

1. 在 Telegram 找 [@BotFather](https://t.me/BotFather)，`/newbot` 建立 Bot，拿到 **Token**
2. **先對你的 Bot 傳一句訊息**（這是取得 Chat ID 的必要步驟）
3. 回到程式的「全域設定 → Telegram 通知」，填入 Token，按 **取得 Chat ID**
4. 按 **發送測試訊息** 驗證

Token 與 Steam Cookie 會以密碼形式（`●`）顯示並保存在本機 `config.json`；
Chat ID 不是憑證，為方便辨識直接顯示。

---

## Steam 驗證（選填）

未登入通常仍可讀取公開市場，Cookie 可以留空。若遇到 HTTP 429 或被導向
驗證頁，再從瀏覽器取得以下 Cookie 填入：

- `steamLoginSecure`
- `sessionid`

取得方式（Chrome / Edge 通用）：

1. 開啟 `https://steamcommunity.com/market/`，確認已登入
2. 按 F12 → **Console**，貼上這行按 Enter：
   ```javascript
   copy(document.cookie.match(/steamLoginSecure=[^;]+|sessionid=[^;]+/g).join('\n'))
   ```
3. 直接貼進程式的 Cookie 欄位

或走 F12 → **Application** → Storage → Cookies → `https://steamcommunity.com`，
複製 `steamLoginSecure` 與 `sessionid`。

> `steamLoginSecure` 是 JWT，約 24 小時到期，過期後重貼一次即可。
> 實測真正決定身分的是 `steamLoginSecure`，`sessionid` 只是搭著。
>
> Cookie 等同你的登入憑證，誰拿到就能登入你的帳號。程式只把它存在
> 本機 `config.json`（已列入 `.gitignore`），不會外傳。

> [!WARNING]
> **絕對不要把 Cookie 或 Token 貼到公開場所。** 包含 GitHub issue、截圖、
> 公開聊天頻道、連同錯誤訊息一起貼出的日誌。本專案是公開的 GitHub 倉庫，
> 這些內容一旦外流就等同帳號被交出去。
>
> 回報問題前請先：
>
> 1. 把 `config.json` 裡的 `telegram.token`、`telegram.chat_id` 與
>    `steam.cookies` 清空（僅供重現問題時用）
> 2. `crawler.log` **不含**任何憑證，可以放心貼；但仍含你的監控紀錄與價格，
>    介意請先自行刪掉
>
> `steamLoginSecure` 是 JWT 且會過期，外流後除了立刻改密碼，也務必確認有
> 啟用 Steam 的「受保護的 Steam 帳號（2FA）」並檢查已授權裝置清單。

---

## 請求節流與容錯

| 機制 | 行為 |
| --- | --- |
| 全域請求間隔 | 預設 1.5 秒以上才送出下一個請求 |
| 物品 / 分頁延遲 | 預設 2~5 秒隨機 |
| 429（限速） | 依 `Retry-After` 或 30/60/120 秒（+ jitter）退避重試，最多 5 次；耗盡後進入 10 分鐘冷卻 |
| 5xx（Steam 伺服器錯誤） | 同樣退避重試，但最多 2 次；耗盡後只暫停 2 分鐘，日誌與狀態列顯示「伺服器錯誤暫停」而非限速 |
| 冷卻／暫停期間 | 略過整輪掃描並於狀態列顯示倒數 |
| Telegram 發送失敗 | 該掛單不記為已通知，下一輪掃描自動重試；桌面通知與工作列閃爍只在第一次出現 |
| 分頁停止 | 達 `total_count`，或連續 2 頁沒有新的 listing 序號 |

價格上限直接與實際抓到的掛單價格比對，不另外預先查價。

> 請勿把請求間隔調得過小，過快容易觸發 Steam 限速。

---

## 程式架構

### 分層

```
┌─────────────────────────────────────────────────┐
│  UI 層（主執行緒）                                │
│  naraka/ui/app.py      主視窗、設定互動            │
│  naraka/ui/widgets.py  LogBox / ItemRow           │
│  naraka/ui/bridge.py   執行緒 → UI 的訊息橋接       │
└────────────────────┬────────────────────────────┘
                     │  bridge.post()  (queue.Queue)
┌────────────────────▼────────────────────────────┐
│  業務層（背景執行緒）                               │
│  naraka/crawler.py     掃描流程協調、分頁、去重       │
│  naraka/filters.py     條件判定                    │
│  naraka/notifiers.py   Telegram / 桌面通知          │
└────────────────────┬────────────────────────────┘
                     │
┌────────────────────▼────────────────────────────┐
│  資料層                                           │
│  naraka/ssr_parser.py  Steam 頁面 → Listing         │
│  naraka/steam_client.py  Session / 節流 / 退避       │
│  naraka/config_store.py  JSON＋SQLite 協調          │
│  naraka/market_store.py  物品條件／通知狀態 SQLite    │
│  naraka/models.py      資料類別 / URL 組裝           │
│  naraka/dedupe.py      序號＋最後通知價格去重          │
│  naraka/paths.py       資料目錄                     │
└─────────────────────────────────────────────────┘
```

### 檔案

| 檔案 | 行數 | 職責 |
| --- | ---: | --- |
| `main.py` | 28 | 進入點，包住例外處理 |
| `.github/workflows/build.yml` | 82 | GitHub Actions：測試、打包與建立 Release |
| `.github/scripts/release_notes.py` | 49 | 從 README 版本紀錄產生 Release 說明 |
| `build.spec` | 62 | PyInstaller 打包設定（onefile，單一執行檔） |
| `assets/make_icon.py` | 132 | 程式化產生 `icon.ico` / `icon.png` |
| `naraka/single_instance.py` | 95 | 單一執行個體保護（Windows 具名 Mutex；重複開啟時切到既有視窗） |
| `naraka/paths.py` | 30 | 資料目錄解析（`%LOCALAPPDATA%\NarakaStarMonitor`） |
| `naraka/models.py` | 545 | `Listing` / `Criteria`（含 `loose()`、`ANY(-1)` 不關心、v1→v2 遷移）/ 各設定資料類別、星格解析、URL 組裝 |
| `naraka/config_store.py` | 86 | `config.json` 讀寫（原子寫入 + RLock 執行緒安全） |
| `naraka/market_store.py` | 111 | SQLite：監控物品、逐物品條件與最後通知價格（交易＋外鍵） |
| `naraka/steam_client.py` | 162 | Session / Cookie / 請求間隔 / 429 退避與冷卻 |
| `naraka/ssr_parser.py` | 401 | Steam 舊／新版 SSR 解析（`window.SSR.renderContext` 與 `#valve-ssr-data`、中英欄位 + 舊版 JSON 備援） |
| `naraka/filters.py` | 123 | 價格 + 星格條件判定，回傳逐格 reasons；處理自動格數與 `-1` 略過 |
| `naraka/dedupe.py` | 81 | 以 listing 序號＋最後通知價格去重；改價再次通知、兼容舊序號紀錄 |
| `naraka/notifiers.py` | 138 | Telegram Bot API + plyer 桌面通知 |
| `naraka/crawler.py` | 340 | 背景爬蟲執行緒（單輪掃描流程、格數偵測） |
| `naraka/ui/bridge.py` | 71 | `queue.Queue` + `after()` 的執行緒 → UI 橋接 |
| `naraka/ui/taskbar.py` | 95 | `FlashWindowEx` 工作列閃爍（前景不閃、非 Windows 靜默略過） |
| `naraka/ui/widgets.py` | 195 | `LogBox`（tag 高亮）、`ItemRow`（含條件摘要與選取高亮） |
| `naraka/ui/app.py` | 1123 | 主視窗與所有設定互動（4 個分頁：`物品條件` 為逐物品條件、`全域設定` 為設定一次的共用選項） |

### 執行緒模型

背景執行緒 **完全不碰 tkinter**，只呼叫 `bridge.post()`（`queue.Queue.put` 是
thread-safe）；主執行緒以 `after(80ms)` 迴圈 drain 佇列後才更新元件。
桌面通知也經由 bridge 交回主執行緒執行。
爬蟲讀設定走 `ConfigStore.snapshot()`（回傳 deep copy），寫入走
`ConfigStore.mutate()`（同一把鎖），因此不會讀到改到一半的設定。

### 資料流

```
Steam 頁面 HTML
  → extract_render_context()   取出舊 JSON.parse 或新版 #valve-ssr-data 容器
  → parse_ssr_page()           遍歷 queryData → pages[] → listings[]
  → parse_listing_object()     bbcode（中文欄位）→ Listing
  → _detect_slot_count()       本物品實際的星格格數（3 或 4）
  → evaluate_listing()         該物品自己的價格 + 星格條件 → (matched, reasons)
  → NotifyDedupe.observe()     同序號同價略過；改價重新通知
  → Notifier                   Telegram + 桌面通知
```

### 為什麼不做「最低價預檢」

原本設計是先打 `market/search/render` 取最低價，價格超標就整件商品跳過詳細爬取，
省下請求。實測發現該端點的 `sell_price` 與列表頁價格單位不一致（同一件商品
`search` 回 12478、列表頁顯示 `NT$4,032`），且 `currency` 參數被 Steam 忽略。
若拿它跟價格上限比較，價格上限設低時會**整批靜默漏報**，所以改為直接比對
實際抓到的掛單價格。

### 為什麼條件要掛在物品上

最初設計是全域一份條件（單一價格上限 + 逐格門檻），套用到所有監控物品。
實測各商品差異很大：

| 商品 | 星格數 | 價格區間 |
| --- | ---: | --- |
| `Star - Shadow Scent(Non-CN)` | 3 格 | NT$3,989 ~ 4,744 |
| `Star - Aegis Reckoning(Non-CN)` | 4 格 | NT$12,203 ~ 25,733 |
| `Star - Fading Polaris(Non-CN)` | 4 格 | NT$35,452 ~ 35,662 |
| `Star - Novaburst(Non-CN)` | 4 格 | NT$43,479 ~ 50,902 |

四個裡三個是 4 格、價格差到 12 倍。共用一份條件會讓 4 格商品拿 3 格門檻去比，
結果是雜訊而不是命中。條件因此改為 `ItemEntry.criteria`，由使用者在
條件頁針對每個物品設定。

格數**每個物品手動指定**（3 或 4，新增物品預設 4）。曾經做過「自動偵測」，
但那會讓同一份門檻在兩種寬度間被套用到不同位置 —— 3 格資料的第3格是二元位，
不是 4 格資料的第4格，條件跟著寬度飄移等於比錯格子。

### 格數不符時為什麼不命中

指定 4 格但實際是 3 格時，該物品會 0 筆命中並在日誌警告。另一種做法是
「以實際格數為準繼續比」，但那等於拿 3 格門檻去套 4 格資料的第3格 ——
結果看似合理、其實比錯位置。寧可漏報也不給錯的命中。

掃描仍會把偵測到的實際格數回報到條件頁（相符時顯示「與設定相符」，
不符時顯示 ⚠），但**不會自動改寫你的設定**。

### 版本

版本號定義於 `naraka/__init__.py` 的 `__version__`，單一來源，同時顯示在
視窗標題與 Sidebar。

| 版本 | 日期 | 內容 |
| --- | --- | --- |
| 1.0.0 | 2026-10-02 | 第一版。SSR 頁面解析（中英欄位）、價格 + 星格條件篩選、序號去重、Telegram + 桌面通知、PyInstaller 打包 |
| 1.1.0 | 2026-10-02 | **條件改為每個物品獨立**（原為全域共用一份）。新增格數自動偵測、`-1` 不關心單格、價格填 0 為不限價、條件摘要列。設定檔升版至 v2，舊的全域條件自動分發給各物品且格數改為自動 |
| 1.2.0 | 2026-10-02 | **全域設定獨立成分頁**。原本混在「條件與設定」內的抓取頻率、Telegram、桌面通知、Steam Cookie、維護按鈕移至新的「全域設定」分頁；原分頁改名「物品條件」，只保留逐物品條件。星格值域修正為非末格一律 `0~9999` |
| 1.2.1 | 2026-10-02 | 新增專案開發規範：每次修改升版並 commit、每 20 次版本化 commit 升第二段版本、僅在明確指示時推送 GitHub；同時規範按需測試、打包與精簡操作 |
| 1.2.2 | 2026-10-03 | **最後一格改為絕對匹配**（不再被 OR 稀釋）、`-1` 改為留空、移除格數自動偵測改手動指定 3/4、「最少符合格數」只計中間格 |
| 1.2.3 | 2026-10-03 | 新增 `config.example.json` 空白模板並在 README 說明設定檔位置與 Cookie 取得方式 |
| 1.2.4 | 2026-10-05 | **修正掃描筆數少於網頁**：星格為 `0000-000-0`（全零）的掛單不再被當成解析失敗丟棄，改為保留並交由條件比對 |
| 1.2.5 | 2026-10-05 | 設定檔讀取失敗不再被誤判成損壞（避免設定憑空消失）；README 補上 Cookie／Token 不可外流的警告 |
| 1.2.6 | 2026-10-07 | Steam Cookie 欄位 `steamLoginSecure` 與 `sessionid` 改為可見文字，方便核對與編輯 |
| 1.2.7 | 2026-10-07 | Telegram Bot Token 改為可見文字；SSR 解析失敗時日誌會顯示 JSON 備援失敗原因，方便判斷 Steam 驗證、限流或改版 |
| 1.2.8 | 2026-10-07 | JSON 備援請求加入瀏覽器 AJAX 標頭；非 JSON 回應安全記錄 HTTP 狀態、Content-Type、大小與驗證／登入／限流頁特徵 |
| 1.2.9 | 2026-10-07 | 支援 Steam 新版 `#valve-ssr-data` JSON 容器，重新解析正常市場頁的 `renderContext` 與掛單 |
| 1.2.11 | 2026-10-08 | 同一掛單序號價格變動時重新通知；舊已通知紀錄靜默建立首次價格基準，避免更新後重發所有舊掛單 |
| 1.2.10 | 2026-10-07 | **命中時閃爍工作列按鈕**（`FlashWindowEx`，視窗切回前景自動停止），可獨立開關，不受桌面通知設定影響 |
| 1.2.12 | 2026-10-13 | 物品搜尋設定與最後通知價格改存 SQLite；全域設定仍留在 JSON，舊資料自動遷移 |
| 1.2.13 | 2026-11-02 | 新增 `CLAUDE.md`，匯入 `AGENTS.md` 讓 Claude Code 遵循同一份專案規範 |
| 1.2.14 | 2026-11-02 | 修正 Telegram 錯誤日誌外洩 Bot Token、`request_gap_sec` 未生效、SQLite 連線未關閉 |
| 1.2.15 | 2026-11-02 | 通知狀態只寫入差異；最低價遠超上限時提早停止翻頁；`crawler.log` 超過 5 MB 自動輪替 |

### 版本與 Git 規則

- 每次修改必須同步遞增 `naraka/__init__.py` 的版本號、更新本表，並在驗證後建立 Git commit。
- 一般修改遞增 patch，例如 `1.2.0` → `1.2.1`；累積到 `.19` 後，下一次改為升第二段版本，例如 `1.2.19` → `1.3.0`。
- 預設只 commit，**僅在使用者明確要求時才 push GitHub**。
- `.exe` 僅在使用者要求時重建；Python 程式修改執行相關測試，文件修改則執行必要內容檢查。

---

## 測試

```powershell
pip install -r requirements-dev.txt
pytest -q
```

測試涵蓋：星格 AND/OR/區間/精確值判定、SSR 三層跳脫還原與巢狀 JSON、
中文 bbcode 欄位（含全形冒號）與英文欄位解析、`unPrice` 價格後備、
舊版 JSON 端點備援、去重、設定持久化（含壞檔復原），以及用假 Steam
來源跑的爬蟲單輪整合（命中 → 通知 → 去重 → 第二輪不重複）。

`tests/make_fixture.py` 產生的 fixture 是照實測 Steam 回應的結構撰寫
（中文欄位、`eCurrency=30`、`market_item_search` queryKey），可拿來對照線上格式。

若要重新產生靜態 fixture：

```powershell
python tests/make_fixture.py
```

---

## 打包（PyInstaller）

```powershell
pip install pyinstaller
pyinstaller build.spec --noconfirm
```

輸出單一執行檔 `dist\NarakaStarMonitor.exe`（onefile，啟動時先解壓到暫存目錄），
並自動套用 `assets\icon.ico`（16~256 多尺寸）為程式圖示。

### 自動打包與發行（GitHub Actions）

`.github/workflows/build.yml` 會在 GitHub 的 Windows 主機上執行：

| 觸發時機 | 動作 |
| --- | --- |
| push 到 `main`、開 PR | 只跑測試 |
| 推送版本標籤（如 `v1.3.0`） | 測試通過後打包成單一 `NarakaStarMonitor.exe`，建立同版本的 Release 並附上 `LICENSE` |
| 在 Actions 頁面手動執行（Run workflow） | 同上，版本取自 `naraka/__init__.py`，標籤由 Release 自動建立 |

發行新版的方式（版本號已更新並 push 之後）：

```powershell
git tag v1.3.0
git push origin v1.3.0
```

標籤必須與 `naraka/__init__.py` 的 `__version__` 一致，且該版本的 Release 不可已存在，
否則流程會失敗而不會覆蓋舊的發行。Release 說明由 `.github/scripts/release_notes.py`
從本檔「版本紀錄」中該版本的段落產生。

### 重新產生圖示

圖示由程式繪製，不需另外準備素材。若想調色或改形狀：

```powershell
python assets/make_icon.py
```

`assets/make_icon.py` 會輸出 1024px 的 `icon.png`（可自行替換後重跑）
與多尺寸的 `icon.ico`。Pillow 只在重跑這支時才需要（列於
`requirements-dev.txt`），一般執行與打包都不需要它。

---

## 疑難排解

| 現象 | 處理方式 |
| --- | --- |
| 點兩下程式沒有出現新視窗 | 程式已在執行中（同時只能開一個），已開啟的視窗會被帶到前景 |
| 日誌出現「Steam 限速冷卻中」 | 正常保護行為，等冷卻結束；建議再把請求間隔調大 |
| 日誌出現「Steam 伺服器錯誤暫停中」 | Steam 端暫時故障（HTTP 5xx），與請求頻率無關；2 分鐘後自動恢復掃描 |
| 日誌出現「Telegram 通知失敗，下一輪掃描會重試」 | 檢查網路與 Token／Chat ID；修正後下一輪會補發，不需清除已通知紀錄 |
| 日誌出現「找不到 Steam SSR 資料」 | Steam 可能再次改版或要求登入；先確認 Cookie，再回報 issue 附上新版頁面結構 |
| 取得 0 筆掛單 | 商品名稱可能不精確，確認網址的 `market_hash_name` 有對上 |
| 桌面通知沒出現 | 確認「啟用 Windows 桌面通知」有開；Windows 設定 → 系統 → 通知 → 允許應用程式通知 |
| 同一掛單一直重複通知 | 按「清除已通知紀錄」可重置；正常情況下會記住序號與最後通知價格，只有價格變動才會再次通知 |
| 中文顯示為方框 | 系統缺少微軟正黑體（Microsoft JhengHei），字體會自動退回預設 |
| 某物品一直 0 筆命中，日誌出現「實際掛單是 N 格」 | 格數選錯了。到「物品條件」把格數改成實際的格數 |
| 掃描筆數仍比網頁少 | 只有「星格欄位整個缺失」的掛單會被略過（欄位格式被 Steam 改掉時才會發生），可在 verbose 日誌比對；若筆數差很多請回報 issue 附上頁面結構 |
| 程式開不起來並顯示讀取設定失敗 | `config.json` 被鎖住或權限不足（常見於 OneDrive／防毒軟體剛好掃描）。關閉占用該檔的程式後重開即可，**設定不會遺失** —— 這種情況下程式不會動你的檔案 |

---

## 版本紀錄

### 1.3.0

- **改為單一執行檔**：打包由資料夾式（onedir）改為單一 `NarakaStarMonitor.exe`（onefile），Release 直接提供 exe，下載後不需解壓縮。代價是啟動時要先自我解壓，開啟約慢數秒。
- **停用 UPX 壓縮**：降低單一執行檔被防毒軟體誤判的機率。
- 1.2.19 以前的 Release 仍是 zip（解壓後 exe 需與 `_internal` 資料夾放在一起）。

### 1.2.19

- **GitHub Actions**：push 與 PR 自動跑測試；推送版本標籤或手動執行時自動打包執行檔、壓成 zip 並建立 Release（含 `LICENSE`）。

### 1.2.18

- **文件**：README 快速開始新增「直接下載執行檔」說明，可從 GitHub Releases 下載免安裝的 zip。
- **MIT 授權宣告**：README 開頭標示授權、`naraka.__license__` 記載 `MIT`；之後打包的執行檔會把 `LICENSE` 一併放進 `_internal`。

### 1.2.17

- **單一執行個體保護**：重複開啟程式時不再出現第二個視窗，改為把已開啟的視窗還原並帶到前景。避免兩個視窗同時寫入 `config.json`／`monitor.db` 並重複通知。

### 1.2.16

- **Telegram 失敗不再漏報**：通知確定送達後才寫入已通知紀錄；Telegram 發送失敗的掛單下一輪掃描會重試（重啟程式後仍會補發），重試期間桌面通知與工作列閃爍不重複出現。
- **5xx 與限速分開處理**：Steam 伺服器錯誤最多重試 2 次，之後只暫停 2 分鐘並顯示「伺服器錯誤暫停」，不再誤報為限速並冷卻 10 分鐘。
- **Telegram 按鈕不再卡住視窗**：「取得 Chat ID」與「發送測試訊息」改在背景執行，進行中按鈕停用以防重複送出。

### 1.2.15

- **減少存檔寫入**：通知狀態改為只寫入有變動的列，且不再為此重寫 `config.json`；舊紀錄建立價格基準時每個物品只存一次。
- **提早停止翻頁**：Steam 列表依價格由低至高排序，整頁最低價超過價格上限 10% 以上時略過後續頁面，減少請求與限速風險（不限價物品不受影響）。
- **日誌輪替**：`crawler.log` 超過 5 MB 時改名為 `.1`～`.3`，最多保留 3 份舊檔。

### 1.2.14

- **Telegram Token 遮蔽**：連線失敗時的錯誤訊息會帶完整 URL，寫入日誌前將 Bot Token 替換為 `***`。
- **請求間隔生效**：每次請求都記錄時間，`request_gap_sec` 不再被略過（如 SSR 失敗後立即改打 JSON 備援）。
- **SQLite 連線關閉**：`monitor.db` 每次操作後提交並關閉連線，避免 Windows 上檔案被持續占用。

### 1.2.13

- **新增 `CLAUDE.md`**：以 `@AGENTS.md` 匯入代理工作規範，Claude Code 與其他代理共用同一份規則。

### 1.2.12

- **物品資料移至 SQLite**：`monitor.db` 保存監控物品、每個物品的搜尋條件與最後通知價格；
  `config.json` 僅保存全域設定與新增物品預設，避免通知紀錄讓 JSON 持續膨脹。
- **自動遷移**：首次開啟會將舊 `config.json` 的 `items` 與 `notified` 匯入 SQLite，成功後
  JSON 不再保留這兩個副本；刪除物品會連同其通知狀態刪除。

### 1.2.11

- **改價再次通知**：已通知過的掛單會記住最後通知價格；序號相同且價格相同時略過，
  價格上升或下降時均再次發送 Telegram、桌面通知與工作列提醒。通知與日誌會顯示舊／新價格。
- **舊紀錄平滑遷移**：舊版僅有序號的已通知紀錄會在首次遇到時靜默記錄價格，不會因升級而重發全部舊掛單。

### 1.2.10

- **命中時閃爍工作列**：命中一筆掛單後，工作列上的程式按鈕（含圖案）會持續閃爍，
  提示程式在背景有動靜；視窗一回到前景就自動停止，**視窗本來就在前景時完全不閃**。
- 實作是 `user32!FlashWindowEx`（`FLASHW_TRAY | FLASHW_TIMERNOFG`），非 Windows 平台
  或 API 不可用時靜默略過，不影響 Telegram 與桌面通知。
- 新增獨立開關「命中時閃爍工作列」（預設開啟），**與「桌面通知」開關互不影響**：
  關掉桌面通知仍會閃。舊設定檔沒有此欄位時自動視為開啟，`version` 不變。

### 1.2.9

- **支援 Steam 新版市場頁**：Steam 已將 `renderContext` 從
  `window.SSR.renderContext=JSON.parse(...)` 改放到
  `<script id="valve-ssr-data" type="application/json">`。解析器現同時支援兩種
  容器，後續 `queryData → market_item_search → listings` 流程不變。

### 1.2.8

- **JSON 備援相容性與診斷改善**：舊版 `/render/` 端點加入 `Referer`、
  `X-Requested-With: XMLHttpRequest` 與 JSON `Accept` 標頭。若仍非 JSON，日誌會
  輸出 HTTP 狀態、Content-Type、回應大小、HTML title 及驗證／登入／限流特徵，
  不會輸出 Cookie、Token 或完整回應內容。

### 1.2.7

- **Telegram Token 欄位可見**：可直接核對及編輯 Token；與 Steam Cookie 一樣，請勿在截圖、公開 issue 或聊天中外流。
- **SSR 失敗診斷改善**：`window.SSR.renderContext` 缺失時，日誌會接著列出舊版 JSON 備援端點的具體失敗原因（HTTP 錯誤、非 JSON、缺少掛單欄位或資料解析失敗），方便判斷是 Steam 驗證、限流或頁面改版。

### 1.2.6

- **Steam Cookie 欄位可見**：全域設定的 `steamLoginSecure` 與 `sessionid`
  不再以密碼字元遮蔽，可直接核對及編輯內容；請避免在截圖、公開 issue 或聊天中外流。

### 1.2.5

- **設定檔不會再被誤判成損壞**：原本 `_read()` 用 `except Exception` 一律
  當成檔案損毀，於是「被鎖住／權限不足／同步軟體剛好掃描」這種暫時性的讀取
  失敗，會讓 `config.json` 被改名成 `.json.broken`、設定憑空消失，而且下一次
  存檔還會把預設值蓋上去。現在讀取失敗會直接報錯（原始檔完全不動），只有
  JSON 真的損毀或形狀不對才會改名保留。
- **README 加上 Cookie／Token 警告**：公開倉庫不得在 issue、截圖或聊天中
  貼出 `steamLoginSecure` 與 Telegram Token，並列出回報問題前的處理步驟。

### 1.2.4

- **修正掃描筆數少於網頁**：解析器原本把星格為 `0000-000-0`（全零）的掛單
  當成解析失敗丟棄。實測謫星・夜影浮香頁面共 56 筆，其中 12 筆是全零星格
  （謫星數據甚至有值，只是星格尚未鑑定），丟掉後日誌只會顯示 44 筆。
- 全零星格現在會保留成 `[0, 0, 0]` 並交給條件比對。末格是絕對匹配，
  末格要求為 `1` 時這些掛單仍然不會命中；把末格設為「留空＝不關心」時也不再
  被漏報（原本會直接從解析階段消失）。
- 只有「星格欄位整個缺失」才會略過該筆 —— 這是少數情況，此時筆數仍可能略少於
  網頁顯示值。

### 1.2.2

- **修正最後一格被 OR 稀釋**：末格是 0/1 二元位，改為**絕對匹配** ——
  有填就一定要中，不會因為中間格符合數達標而被放行。這修正了
  「前三格全中、末格不符仍通知」的漏報。
- **最後一格留空 = 不關心**：不再用 `-1` 表示，留空即不關心且不強制。
  舊設定檔的 `-1` 讀入時自動轉為留空，行為一致。
- **「最少符合格數」只計中間格**：上限改為格數減一；中間格有留空時會自動
  夾到實際檢查的格數。
- **移除星格自動偵測**：格數改為每個物品手動指定 `3` 或 `4`（新增物品預設 4）。
  掃描仍會回報實際格數供對照並在不符時警告，但不會改寫你的設定。
  舊設定檔的 `slot_count: 0` 一律轉為 4。
- 條件欄位改為「留空 = 不關心」，並把末格獨立顯示，避免看起來可以被 OR 稀釋。

### 1.2.1

- 修正設定檔 `-1` 門檻在 UI 顯示為 `1` 的問題。
- 價格上限改以實際抓到的掛單價格比對，不再依賴 `market/search/render` 預檢。

---

## 授權

MIT License，詳見 [LICENSE](LICENSE)。

僅供個人學習與使用。所有資料版權歸 Valve Corporation 所有；
本工具不代理、不轉售遊戲內容。
