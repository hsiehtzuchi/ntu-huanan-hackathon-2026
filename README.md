# 財務平行宇宙

隊友 mtmatt、Hyper、lemonilemon 做的財務人生模擬器。

2026 臺大×華南金融科技黑客松，賽道三 Open Finance × AI。財務人生模擬器：匯入（示範是模擬的）跨行帳戶建角，40 年人生快轉，5 張關鍵卡二選一，結算後用同一套命運、套用華南理財配置重開一次，紅線綠線疊在一起比。企劃見 `docs/企劃書.md`，工程合約見 `docs/SPEC.md`。

## 怎麼跑

```
python3 server.py                  # 開 http://127.0.0.1:8790/ ，旁白和診斷書由 Bedrock 寫
LIFE_OFFLINE=1 python3 server.py   # 斷網：只讀 cache/llm 的快取，沒有就用 web/data/fallback.json
node --test tests/                 # 引擎測試
uv run --no-project --with pytest python -m pytest -q tests   # 後端測試
node tools/sweep.mjs               # 每個人設、seed、選項組合的兩個宇宙結果，調數字用
open deck/index.html               # 5 頁簡報，方向鍵換頁
```

網址參數：`?seed=1` 固定命運（彩排用），`?persona=A|B|C` 直接選人設，`?speed=30` 每年幾毫秒，`?autoplay=1` 卡片自動選第一個、自動按重開。

台上用的命運（卡片都選第一個；差距都挑接近 1,000 條命運的中位數，不是挑最好看的）：
- `?persona=A&seed=2289`：5 張卡（投資啟蒙 26、結婚 30、飆股群組 38、黑天鵝 43、股災 45 歲）。原本 C 級，華南配置 B 級（65 歲離退休目標還差 65 萬），65 歲可動用資產多 698 萬；1,000 條命運裡華南配置 100% 比較好，中位數多 740 萬。
- `?persona=B&seed=2415`：第一輪 35 歲現金流斷裂（投資啟蒙 25、飆股群組 30、居住 32、黑天鵝 34 歲），華南配置 53 歲達標（S 級），多 553 萬；1,000 條命運 99.5% 比較好，中位數多 528 萬。
- 卡片和觸發年紀都跟著 seed 走；改了 `web/data/` 之後要重跑確認。

## 計算與敘事分離

- 錢全部由 `web/engine.js` 算：純函式、同 seed 同結果，在瀏覽器裡跑，不連網。金額都換算成今天的錢（實質）。
- LLM 只寫字：首頁預設人設的身分和介紹、開局旁白、日常事件和關鍵卡的文案（依人設改寫，數字照原文）、結算診斷書。首頁 A、B 的數字每次開頁在原本附近隨機抽；網址有 `?seed=` 時照 `personas.json` 的原數字，上台的命運才對得上。送去的數字都是引擎算好的，提示詞要求不能自己算、不推薦個股、不保證報酬。回應存在 `cache/llm/`，彩排過的劇情現場秒回。Bedrock 要想十幾秒，畫面先放本地文案，寫好再換。
- Bedrock 憑證照 AWS 預設順序找（環境變數 → `~/.aws` → EC2 的 IAM role），金鑰不在 repo；環境裡沒設任何憑證、本機又有 `~/.aws` 的 `hackathon` profile 時自動用它。每次叫之前排 `/tmp/hackathon_bedrock_slot.lock` 的全機節流，這台機器每 2 秒最多一次（全隊額度每秒 1 次）。
- Open Finance 匯入畫面是模擬資料，畫面上有標「模擬整合多行資產」。對照開放銀行三個階段：第一階段公開利率（SnY）、第二階段跨行帳戶（模擬匯入）、第三階段交易（結算按鈕，模擬串接）。

## 檔案

| 檔案 | 做什麼 |
| --- | --- |
| `web/engine.js` | 確定性財務引擎：timeline、simulateYear、runLife、評級、debuff |
| `web/app.js`、`web/plot.js`、`web/index.html`、`web/style.css` | 單頁 App 和 SVG 折線圖 |
| `web/data/assumptions.json` | 利率、通膨、房價、保險、退休目標的假設；標「假設」的上台前要確認 |
| `web/data/personas.json`、`cards.json`、`events.json`、`fallback.json` | 人設、8 張關鍵卡（每局抽最多 7 張）、日常事件、斷網文案 |
| `server.py`、`life/story.py`、`life/bedrock.py` | 靜態檔、`/api/narration`、`/api/diagnosis`、`/api/events`、`/api/cards`、`/api/personas`、快取、叫 Bedrock |
| `Dockerfile`、`deploy/deploy.sh` | 部署到 us-west-2 的 EC2，見下面「部署」 |
| `deck/index.html`、`docs/講稿.md`、`docs/QA.md` | 簡報、3 分鐘講稿、評審 QA（【待填】的數字彩排後補） |

## 要確認的假設

- SnY 2.3% 照華南現行活動（只算 10 萬以內、每月要完成任務、活動到 115/12/31），上台前到官網確認；醫療險每月 1,500 元理賠八成、勞保勞退每月 2 萬（對照勞保公式約 2.1 萬）是示範假設。
- 房價 600 萬、房貸 2.309%（內政部 115Q2）30 年、頭期不夠跟爸媽無息借，月付當成實質固定金額（偏保守）。
- 每個數字的出處列在 `web/data/assumptions.json` 的 `sources`，原始統計在 `data/stats/`（主計總處、內政部、證交所）。

## 部署

```
./deploy/deploy.sh
```

對外動作，跑之前先跟大家說。需要 docker、`aws` 指令和有效的 AWS 憑證。第一次跑會建 ECR、IAM role、security group，開一台 t3.small（Amazon Linux 2023）；之後再跑只會推新的映像檔，用 SSM 重開容器。最後印出網址，對外只開 80 埠。

- 機器用 IAM role `life-sim-ec2` 叫 Bedrock，上面不放金鑰，所以不會因為 Workshop Studio 的憑證過期而斷掉。
- 映像檔裡有 `cache/llm`，彩排過的劇情在 EC2 上也秒回。
- 要進機器看 log：`aws ssm start-session --target <instance id>`，再 `sudo docker logs life-sim`。
