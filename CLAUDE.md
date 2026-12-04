# 專案說明（給 AI 助手）

這是黑客松專案：文字人生模擬器。每一年由 Bedrock 寫一件事和 2–3 個選項，選了之後數值改變，直到這一世結束。細節看 `README.md`。

## 優先順序

黑客松，時間有限：**能 demo、不會壞** > 程式漂亮。

- 先做出能動的最小版本，再談重構
- 不加新抽象、新框架、新套件；真的需要先說理由
- 不為不會發生的情況加錯誤處理

## 技術限制

- 伺服器只用 Python 標準庫（`http.server`），不要換成 FastAPI / Flask
- `boto3` 只在沒有 `aws` 指令的環境用（Docker 裡）
- 網頁是純 HTML / CSS / JS，沒有 build step，不要加 React、npm
- 遊戲狀態存在記憶體，沒有資料庫

## 怎麼跑

```
python3 server.py                  # http://127.0.0.1:8790/ ，事件由 Bedrock 寫
LIFE_OFFLINE=1 python3 server.py   # 不叫 Bedrock，只用內建事件（開發 UI 時用這個）
uv run --no-project --with pytest python -m pytest -q
```

## 架構約定（改的時候不要打破）

- 規則和隨機都在伺服器算（`life/engine.py`）；網頁只負責顯示
- 選項的效果在選之前不送到網頁
- 模型回的東西一律經過 `parse_event` 檢查、數值壓回上限；格式不對就丟 `ValueError`，那一年改用內建事件
- 模型寫的字在網頁一律用 `textContent`，不用 `innerHTML`
- 新的 API 加在 `server.py` 的 `ROUTES`

## Bedrock

- 不要把金鑰、`export AWS_...` 寫進 repo 或任何檔案
- 區域 us-west-2；模型 ID 要 `us.` 或 `global.` 開頭
- 全隊共用節流：所有呼叫都要經過 `life/bedrock.py` 的 `converse`（會排 `/tmp/hackathon_bedrock_slot.lock`），不要另外直接叫 Bedrock
- 開發時盡量用 `LIFE_OFFLINE=1`，省額度也不會撞到別人的節流

## 測試

黑客松專案，**不需要寫很多測試**。

- 只有改到規則（`engine.py`）或模型回應的解析（`events.py` 的 `parse_event`）時，才補一兩個測試
- UI、文案、提示詞、部署腳本不用寫測試；開 `LIFE_OFFLINE=1` 手動點一遍就好
- commit 前跑一次現有的 pytest，壞了要修
- 測試裡不准真的叫 Bedrock（用 `OFFLINE` 或傳假的 `ask` / `send`）

## 風格

- 程式註解、README、UI 文字用台灣繁體中文；程式碼和技術名詞用英文
- 註解只寫「為什麼」，不寫「做什麼」
- Commit 用 Conventional Commits，前綴英文、內容中文，例如 `feat: 加上結婚事件`
- 一個功能一個 commit；在分支上做，透過 PR 合進 `main`

## 部署

`./deploy/deploy.sh` 會建 / 更新 AWS 上的 EC2，是對外動作，**要先問過人才能跑**。
