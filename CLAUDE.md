# 專案說明（給 AI 助手）

黑客松專案《財務平行宇宙》Money Multiverse：財務人生模擬器。人設建角 → 40 年人生快轉，5 張關鍵卡二選一 → 用同一套命運、套用華南防禦配置重開，紅綠線對比。產品企劃看 `docs/企劃書.md`，介面合約看 `docs/SPEC.md`，怎麼跑看 `README.md`。

## 優先順序

黑客松，時間有限：**能 demo、不會壞** > 程式漂亮。

- 先做出能動的最小版本，再談重構
- 不加新抽象、新框架、新套件；真的需要先說理由
- 不為不會發生的情況加錯誤處理

## 技術限制

- 伺服器只用 Python 標準庫（`http.server`），不要換成 FastAPI / Flask
- `boto3` 只在沒有 `aws` 指令的環境用（Docker 裡）
- 網頁是純 HTML / CSS / JS（ES module），沒有 build step、沒有 CDN，不要加 React、npm、Chart.js
- 沒有資料庫；遊戲狀態在瀏覽器

## 怎麼跑

```
python3 server.py                  # http://127.0.0.1:8790/
LIFE_OFFLINE=1 python3 server.py   # 不叫 Bedrock，只讀 cache/llm，沒有就用本地文案（開發 UI 時用這個）
node --test tests/                 # 引擎
uv run --no-project --with pytest python -m pytest -q tests   # 後端
node tools/sweep.mjs               # 改數字後看兩個宇宙的結果
```

網址參數 `?persona=A&seed=1&autoplay=1&speed=30` 可以自動跑完一輪。

## 架構約定（改的時候不要打破）

- **計算與敘事分離**：所有錢都由 `web/engine.js` 算（純函式、同 seed 同結果）。LLM 只寫字（開局旁白、日常事件和關鍵卡文案、首頁人設介紹、結算診斷書），不算任何數字，送給它的數字都是引擎算好、`life/story.py` 格式化好的
- 第二輪「平行宇宙」用同一個 timeline 和同樣的選擇，只換策略；`runLife` 和一年一年互動跑的結果必須一樣
- 利率、房價、保險等假設放 `web/data/assumptions.json`，人設、卡片、事件、本地文案也都在 `web/data/`，改數字不用改程式
- 模型寫的字在網頁一律用 `textContent`，不用 `innerHTML`
- 新的 API 加在 `server.py` 的 `ROUTES`；送進提示詞的欄位要先經過 `life/story.py` 的白名單

## Bedrock

- 不要把金鑰、`export AWS_...` 寫進 repo 或任何檔案
- 區域 us-west-2；模型 ID 要 `us.` 或 `global.` 開頭
- 全隊共用節流：所有呼叫都要經過 `life/bedrock.py` 的 `converse`（會排 `/tmp/hackathon_bedrock_slot.lock`），不要另外直接叫 Bedrock
- 開發時盡量用 `LIFE_OFFLINE=1`，省額度也不會撞到別人的節流
- 改了提示詞或送出的欄位，快取 key 會變：上台前要用實際要演的 seed 和選擇重跑一次，把 `cache/llm` 補滿

## 測試

黑客松專案，**不需要寫很多測試**。

- 只有改到引擎規則（`engine.js`）或送進提示詞的資料（`story.py`）時，才補一兩個測試
- UI、文案、提示詞、部署腳本不用寫測試；開 `LIFE_OFFLINE=1` 手動點一遍就好
- commit 前跑一次 `node --test tests/` 和 pytest，壞了要修
- 測試裡不准真的叫 Bedrock（用 `OFFLINE` 或傳假的 model）

## 風格

- 程式註解、README、UI 文字用台灣繁體中文；程式碼和技術名詞用英文
- 註解只寫「為什麼」，不寫「做什麼」
- Commit 用 Conventional Commits，前綴英文、內容中文，例如 `feat: 加上結婚事件`
- 一個功能一個 commit；在分支上做，透過 PR 合進 `main`

## 部署

`./deploy/deploy.sh` 會建 / 更新 AWS 上的 EC2，是對外動作，**要先問過人才能跑**。
