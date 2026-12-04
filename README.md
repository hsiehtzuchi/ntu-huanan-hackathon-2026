# 財務平行宇宙 Money Multiverse

2026 臺大×華南金融科技黑客松，賽道三 Open Finance × AI。財務人生模擬器：匯入（示範是模擬的）跨行帳戶建角，40 年人生快轉，5 張關鍵卡二選一，結算後用同一套命運、套用華南防禦配置重開一次，紅線綠線疊在一起比。企劃見 `docs/企劃書.md`，工程合約見 `docs/SPEC.md`。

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

彩排建議（`node tools/sweep.mjs`，卡片都選第一個）：
- `?persona=B&seed=1`：原本 44 歲現金流斷裂，華南配置 60 歲達成退休目標，65 歲多 1,197 萬。
- `?persona=A&seed=1`：原本 65 歲只有 106 萬（C 級），華南配置 64 歲達標、多 1,152 萬。
- 不要用 C 的 seed 5，兩邊差距小。

## 計算與敘事分離

- 錢全部由 `web/engine.js` 算：純函式、同 seed 同結果，在瀏覽器裡跑，不連網。金額都換算成今天的錢（實質）。
- LLM 只用兩次：開局旁白、結算診斷書。送去的數字都是引擎算好的，提示詞要求不能自己算、不推薦個股、不保證報酬。回應存在 `cache/llm/`，彩排過的劇情現場秒回。Bedrock 要想十幾秒，畫面先放本地文案，寫好再換。
- Bedrock 憑證照 AWS 預設順序找（環境變數 → `~/.aws` → EC2 的 IAM role），金鑰不在 repo；環境裡沒設任何憑證、本機又有 `~/.aws` 的 `hackathon` profile 時自動用它。每次叫之前排 `/tmp/hackathon_bedrock_slot.lock` 的全機節流，這台機器每 2 秒最多一次（全隊額度每秒 1 次）。
- Open Finance 匯入畫面是模擬資料，畫面上有標「模擬整合多行資產」。

## 檔案

| 檔案 | 做什麼 |
| --- | --- |
| `web/engine.js` | 確定性財務引擎：timeline、simulateYear、runLife、評級、debuff |
| `web/app.js`、`web/plot.js`、`web/index.html`、`web/style.css` | 單頁 App 和 SVG 折線圖 |
| `web/data/assumptions.json` | 利率、通膨、房價、保險、退休目標的假設；標「假設」的上台前要確認 |
| `web/data/personas.json`、`cards.json`、`events.json`、`fallback.json` | 人設、5 張關鍵卡、日常事件、斷網文案 |
| `server.py`、`life/story.py`、`life/bedrock.py` | 靜態檔、`/api/narration`、`/api/diagnosis`、快取、叫 Bedrock |
| `Dockerfile`、`deploy/deploy.sh` | 部署到 us-west-2 的 EC2，見下面「部署」 |
| `deck/index.html`、`docs/講稿.md`、`docs/QA.md` | 簡報、3 分鐘講稿、評審 QA（【待填】的數字彩排後補） |

## 要確認的假設

- SnY 高利活存年利率 1.5%、醫療險每月 1,500 元理賠八成、勞保勞退每月 2 萬，都是示範假設，在 `web/data/assumptions.json`。
- 房價 600 萬、房貸 2.2% 30 年、頭期不夠跟爸媽無息借，月付當成實質固定金額（偏保守）。

## 部署

```
./deploy/deploy.sh
```

對外動作，跑之前先跟大家說。需要 docker、`aws` 指令和有效的 AWS 憑證。第一次跑會建 ECR、IAM role、security group，開一台 t3.small（Amazon Linux 2023）；之後再跑只會推新的映像檔，用 SSM 重開容器。最後印出網址，對外只開 80 埠。

- 機器用 IAM role `life-sim-ec2` 叫 Bedrock，上面不放金鑰，所以不會因為 Workshop Studio 的憑證過期而斷掉。
- 映像檔裡有 `cache/llm`，彩排過的劇情在 EC2 上也秒回。
- 要進機器看 log：`aws ssm start-session --target <instance id>`，再 `sudo docker logs life-sim`。
