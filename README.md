<div align="center">

# 財務平行宇宙

**Money Multiverse**

### 同一套命運，兩種人生。

三分鐘，預演你未來四十年的財務人生。

[**▶ 立即試玩 lifesim.hyper.tw**](https://lifesim.hyper.tw)

<img src="docs/images/compare.webp" alt="平行宇宙對比：紅線是原本的你，綠線是套用華南配置的你" width="900">

</div>

---

地球上有 80 億人，每個人都只能活一次。你做的每一個財務決定，都沒有存檔，也不能重來。

**《財務平行宇宙》給你第二條命。** 從二十出頭的自己出發，快轉四十年人生：加薪、結婚、買房、股災、被詐騙集團盯上……每一個抉擇都會讓人生分岔。走到 65 歲結算之後，再用**一模一樣的命運、一模一樣的選擇**，只換上華南銀行的理財配置重活一次。紅線是原本的你，綠線是平行宇宙的你。差多少，自己看。

> 2026 臺大 × 華南金融科技黑客松參賽作品｜賽道三 **Open Finance × AI**

## 為什麼做這個

華南 SnY 數位帳戶累積了大量年輕客群，但他們多半只有活存，還沒開始長期理財。他們對理專推銷有戒心，對防詐宣導也無感，因為四十年後的風險實在太遠。

講道理很難說服人，所以我們不講道理，而是讓玩家**親眼看見另一個自己**。

## 怎麼玩

### 1. 選一個人生起點

挑一個預設人設，或填入自己的年齡、月薪、存款、房租。按下「匯入跨行資產」，Open Finance 會把散落各行的帳戶整合成角色狀態，並自動貼上「月光邊緣」「沒有醫療防線」等財務 debuff。

<img src="docs/images/select.webp" alt="選擇人設" width="800">

### 2. 四十年人生快轉，五次關鍵抉擇

人生一年一年往前跑，時間軸逐行寫下台灣在地的日常：年終、漲租、看牙醫、孝親費。走到關鍵年紀，畫面會停下來，跳出一張抉擇卡：投資啟蒙、居住抉擇、結婚、飆股群組、市場大崩盤……

拿不定主意的時候，可以先把卡片收起來，看清楚目前的資產和現金流再決定。模擬速度也能隨時調整。

<img src="docs/images/card.webp" alt="關鍵抉擇卡" width="800">

### 3. 65 歲結算：你的人生財務診斷書

結算畫面會給出評級、退休缺口和成就，例如「賣在阿呆谷」「被割韭菜」「撐過黑天鵝」，再由 AI 依照你這一生的軌跡，寫一份專屬的財務診斷書。

<img src="docs/images/result.webp" alt="結算與人生財務診斷書" width="800">

### 4. 開啟平行宇宙

選好華南配置，包括每月定期定額、緊急預備金、SnY 數位帳戶和醫療保障，然後用同一條命運重跑一次。兩條資產曲線疊在一起，逐年對照兩個宇宙在哪幾年走向不同的結局。系統也會用蒙地卡羅模擬 1,000 條隨機命運，證明差距不是運氣。

最後一鍵，把這套配置放進你的華南帳戶。

### 手機也能玩

手機版另外設計了版面：資產便利貼固定在頂端，抉擇卡改成從下方滑出的抽屜，單手就能玩完一輪。

<img src="docs/images/mobile.webp" alt="手機版畫面" width="800">

## 設計原則：計算與敘事分離

- **所有金額都由確定性引擎計算**（`web/engine.js`）：純函式，同一個 seed 一定得到同樣結果，全程在瀏覽器執行。所有金額都換算成今天的幣值（實質）。
- **LLM 只負責寫字**：人設介紹、開局旁白、事件與卡片文案的在地化改寫、結算診斷書。送進提示詞的數字都已由引擎算好，並經過 `life/story.py` 的欄位白名單；提示詞也禁止模型自行計算、推薦個股或保證報酬。
- **離線可用**：LLM 回應會快取在 `cache/llm/`；沒有快取時改用 `web/data/fallback.json` 的本地文案，畫面不會等待模型。
- **假設透明**：利率、通膨、房價、保險、退休目標等參數集中在 `web/data/assumptions.json`，並在 `sources` 欄位註明出處；原始統計資料（主計總處、內政部、證交所）放在 `data/stats/`。

## 快速開始

需求：Python 3.10 以上。只用標準函式庫，不需要安裝套件。

```sh
LIFE_OFFLINE=1 python3 server.py   # 不呼叫 LLM，使用快取或本地文案
# 開啟 http://127.0.0.1:8790/
```

要讓 LLM 即時生成文案，需要可以存取 Amazon Bedrock 的 AWS 憑證（依 AWS 預設順序讀取：環境變數 → `~/.aws` → EC2 IAM role）：

```sh
python3 server.py
```

### 環境變數

| 變數 | 預設值 | 說明 |
| --- | --- | --- |
| `LIFE_HOST` / `LIFE_PORT` | `127.0.0.1` / `8790` | 伺服器監聽位址 |
| `LIFE_OFFLINE` | 未設定 | 設為 `1` 時不呼叫 Bedrock |
| `LIFE_MODEL` | `us.anthropic.claude-haiku-4-5-20251001-v1:0` | Bedrock 模型 ID |
| `LIFE_AWS_REGION` | `us-west-2` | Bedrock 區域 |

### 網址參數

| 參數 | 說明 |
| --- | --- |
| `?persona=A` | 直接選擇人設（`A`–`E`） |
| `?seed=1` | 固定命運，方便重現同一局 |
| `?speed=30` | 每年推進的毫秒數 |
| `?autoplay=1` | 關鍵卡自動選第一個選項，結算後自動進入平行宇宙 |

例如 `?persona=A&seed=2289&autoplay=1&speed=30` 會自動跑完一整輪。

## 專案結構

| 路徑 | 說明 |
| --- | --- |
| `web/engine.js` | 確定性財務引擎：timeline、逐年模擬、評級、debuff |
| `web/app.js`、`web/plot.js`、`web/index.html`、`web/style.css` | 單頁前端與 SVG 折線圖（純 HTML / CSS / ES module，無 build step） |
| `web/data/` | 假設參數、人設、關鍵卡、日常事件、離線文案 |
| `server.py` | 靜態檔伺服器與 API：`/api/narration`、`/api/diagnosis`、`/api/events`、`/api/cards`、`/api/personas` |
| `life/story.py`、`life/bedrock.py` | 提示詞組裝、欄位白名單、快取、Bedrock 呼叫與節流 |
| `data/stats/` | 原始公開統計資料 |
| `tests/` | 引擎與後端測試 |
| `tools/sweep.mjs` | 批次比較各人設、seed、選項組合下兩個宇宙的結果，用來校準數字 |
| `docs/` | 企劃書、實作規格、研究筆記、講稿與評審 QA |
| `deck/index.html` | 簡報（瀏覽器開啟，方向鍵換頁） |
| `Dockerfile`、`deploy/deploy.sh` | 容器化與 AWS EC2 部署 |

## 測試

```sh
node --test tests/                                            # 引擎
uv run --no-project --with pytest python -m pytest -q tests   # 後端
node tools/sweep.mjs                                          # 兩個宇宙的結果分布
```

測試不會呼叫 Bedrock。

## 部署

```sh
./deploy/deploy.sh
```

需要 Docker、AWS CLI 與有效的 AWS 憑證。第一次執行會建立 ECR、IAM role、security group，並啟動一台 t3.small（Amazon Linux 2023）；之後再執行只會推送新映像檔，並透過 SSM 重啟容器。EC2 以 IAM role 呼叫 Bedrock，機器上不存放金鑰；映像檔內含 `cache/llm`，排練過的劇情可以直接秒回。對外只開放 80 埠。

## 免責聲明

本專案為黑客松原型，不構成任何投資建議。Open Finance 匯入畫面使用模擬資料，並非真實串接華南銀行或其他金融機構。利率、房價、保險等數字均為示範假設，實際條件請以各金融機構公告為準。

## 團隊

mtmatt、Hyper Hu、lemonilemon、hsiehtzuchi
