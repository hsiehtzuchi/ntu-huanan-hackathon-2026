# 詐騙健檢

2026 臺大×華南金融科技黑客松作品。客戶按下轉帳前，把對帳單截圖、聊天對話或每月穩賺的宣稱丟進來，用那一天真實的股價和真實基金的紀錄，給一個燈號和三句白話。產品頁是靜態網頁，斷網也能開：在這個資料夾打 `open demo/web/index.html`。
LINE 群組防詐小幫手：打 `LINE_GROUP_MODE=1 python3 -I src/line_bot/bot.py`，沒有金鑰就乾跑，沒設 LINE_GROUP_MODE=1 就不看群組訊息，瀏覽器開 http://127.0.0.1:8774/line_group.html 是仿 LINE 群組的模擬畫面，斷網照跑，每個動作都走機器人同一支程式。
防詐客服對話框：打 `OFFLINE=1 python3 -I src/cs_brain/web.py`，瀏覽器開 http://127.0.0.1:8781/ ，斷網照答，只是不經模型；拿掉 OFFLINE=1 有金鑰才送 Bedrock。可以和 LINE 模擬頁同時開。

## 怎麼跑
```
uv run --no-project --python 3.12 --with-requirements requirements.txt python -m pytest -q tests luck
python3 -I demo/build_cases.py                   # 跑 demo/cases 全部案例，輸出 demo/out/<案例名>.json
FRAUD_OFFLINE=1 python3 -I demo/build_cases.py   # 斷網演練：只讀 demo/cache 和 demo/fixtures
open demo/web/index.html                          # 長輩模式網頁，讀 demo/out/cases.js，不連網
```
網頁網址後面加 #案例名 直接打開那個案例，例如 index.html#scam_chat_01。端對端測試在 tests/e2e，用本機 Chrome 無頭模式開 390 寬，截圖存 work/e2e/。
離線開關叫 FRAUD_OFFLINE，不是 OFFLINE：沒設是先查快取、沒有才叫 Bedrock；設 1 只讀快取，缺了就報錯不連網；設 refresh 是換提示詞後重叫並覆寫快取。

## 資料從哪來、在哪裡跑
| 資料 | 類別 | 來源 | 在哪裡算 | 送 AWS |
|---|---|---|---|---|
| 對帳單截圖、對話、宣稱 | 模擬 | demo/cases 自己做的假資料，每份第一行標明虛構 | 讀圖、讀對話送 Bedrock Sonnet 5.5，其他本機 | 只送這些假資料，src/bedrock_client.py 拒絕 demo/cases 以外的檔 |
| 當天最高最低價 | 公開 | 證交所公開 STOCK_DAY；Demo 用到的月份放 demo/fixtures/twse | 本機 | 否 |
| 基金曲線、天花板 | 授權 | 台大 TEJ 授權資料，只用程式讀，不進 git | 本機 | 否 |
| 涉詐網站名單 | 公開 | 165 反詐騙諮詢專線遭停止解析涉詐網站，政府資料開放平臺 data.gov.tw/dataset/176455 公開資料；114 年 12 月到 115 年 11 月 113,991 筆，2026-12-02 下載，只留網域一欄 105,869 個，放 demo/fixtures/165；不在名單只代表沒查到 | 本機，斷網照跑 | 否 |
| Bedrock 回應 | 模擬 | 上面假資料的讀取結果，存在 demo/cache/bedrock | 本機讀快取 | 回應本身來自 AWS |
| LINE 群組訊息和圖片 | 模擬 | 仿 LINE 群組頁的老師、助理、王阿嬤全虛構；上線後是群組裡的真訊息，只在記憶體看，不寫檔、不進 log | src/line_bot/bot.py，本機 | 訊息和圖不送，這支不 import bedrock_client；示範圖用指紋對 demo/cases，讀 demo/out 算好的結果。紅燈時 src/line_bot/sass.py 只把本機算好的日期、股名、宣稱價、當天高低價或 165 網域送 Bedrock，寫一句陰陽怪氣的打臉，快取在 demo/cache/sass，LINE_SASS=0 關掉 |
| LINE 機器人比的涉詐網站 | 公開 | 同上一列的 165 名單，src/site_check.py 比對 | 本機，斷網照跑 | 否 |
| 女兒的 LINE 編號 | 模擬 | 乾跑時是假編號 U-family-demo；上線時由使用者放進 ~/.config/line/hackathon.env 的 LINE_FAMILY_USER_ID，怎麼拿見 docs/line/PRD.md | 本機 | 否，不進 git |
| 指定聯絡人的示範句子、帳戶、金額 | 模擬 | src/guard/translate.py 和 demo/web/guard.js 自己寫的，王阿嬤、女兒和帳號全虛構 | 擋不擋在本機 | 只送示範句子給 Bedrock 翻成規則 |

燈號、比對行情、算機率全部在本機。沒有建任何公開的 AWS 服務。每次叫 Bedrock 先排 tools/bedrock_ask.py 的全機節流，兩次至少隔 1.2 秒。

## 臨櫃攔下一件平均多少錢
金管會 2026-03-26 新聞稿：114 年全國金融機構臨櫃關懷攔阻 14,264 件、112 億元。
算式：112 億元 ÷ 14,264 件，每件約 78.5 萬元，由 deck/build.py 的 intercept 從這兩個原數字算出再填進簡報第 12 頁和一頁 PDF。
華南占全國幾成，這輪查不到有公開出處的比例，所以沒有乘，上面是全國平均，不是華南的數字。
情境估算：華南國內分支機構占全國臨櫃據點 3.26%，是華南 189 個國內分支機構 ÷ 全國 5,793 個能臨櫃匯款的據點，華南分行數出自銀行局金融機構基本資料查詢，扣掉國際金融業務分行，全國據點出自銀行局 115 年第 3 季基本金融資料表二 https://www.banking.gov.tw/webdowndoc?file=/stat/bas/31020.xlsx ，算法是本國銀行、外銀、陸銀、信用合作社、農漁會信用部和郵局的國內分支機構加總。照比例一年約 465 件；導入後多攔下 1%、3%、5%，一年多保住 365 萬、1,096 萬、1,827 萬元。兩個假設：攔阻件數和分行數成正比、多攔下的比例。算式 14,264 件 × 3.26% × 78.5 萬元 × 多攔下比例，由 deck/build.py 的 scenario 算，分行數改在 HN_BRANCH 和 NAT_BRANCH，多攔下比例改在 LIFT。
出處：https://www.fsc.gov.tw/ch/home.jsp?id=2&parentpath=0&mcustomize=news_view.jsp&dataserno=202603260002&dtable=News

## 對到金融業運用 AI 指引
金管會 2024-06-20 發布，屬行政指導。下面三列的章節和要求取自金管會新聞稿原文，每列都能在畫面或程式裡找到。
| 功能 | 指引章節 | 指引要求 | 在哪裡看得到 |
|---|---|---|---|
| 人審核改價：讀錯的成交價可以改，改完在本機重新判斷，不再送 AI；臨櫃時由行員改價並按重新判斷，長輩自己用時是使用者校正，正式版要由行員覆核才對得到第二章 | 第二章 | 用第三方業者的生成式 AI、又掌握不了訓練過程時，產出要由金融機構人員客觀且專業地管控 | 長輩模式看證據的成交價框和重新判斷按鈕，demo/web/index.html 的 rejudge，簡報第 9 頁 |
| 先遮再送：電話、帳號、身分證、信箱、標了姓名的名字先換成代號才送 Bedrock | 第三章 | 蒐集個人資料要適當、相關，且在處理目的必要範圍內 | src/mask.py，由 src/bedrock_client.py 在送出前呼叫；圖片還沒遮，正式版接 OCR 後再遮 |
| 看證據和三句：每個燈號附三句白話和逐筆當天高低價 | 第五章 | 說得清楚自行研發的 AI 系統怎麼運作、判斷背後的邏輯，也可以在網站或報告揭露怎麼用 AI | src/verdict.py 產三句，src/statement_check.py 產逐筆證據，長輩模式看證據區 |

出處：https://www.fsc.gov.tw/ch/home.jsp?id=96&parentpath=0,2&mcustomize=news_view.jsp&dataserno=202406200001&dtable=News ，指引全文是新聞稿附件。

## 指定聯絡人：帳戶防護規則
同一組的後半段。長輩先和家人用講的設一條規則，匯款碰到規則就先擋下、通知家人，家人在自己手機上按我問過了放行或先擋著。斷網開產品頁：在這個資料夾打 `open demo/web/guard.html`，左邊阿嬤的手機、右邊女兒的手機，主流程三步都點得到；詐騙健檢紅燈頁按我還是要匯，或選單點我的防護規則，也會接到這頁，畫面上的人和帳號全是虛構的。
```
FRAUD_OFFLINE=1 python3 src/guard/translate.py page   # 只讀 demo/cache/guard，重產 demo/out/guard_demo.js
python3 src/guard/month_eval.py                       # 模擬一個月正常轉帳，數被擋幾筆，重產 demo/out/guard_eval.js
uv run --no-project --with-requirements requirements.txt python -m pytest -q tests/guard tests/e2e/test_guard_page.py
```
- 資料：送 Bedrock 的只有 src/guard/translate.py 裡的虛構示範句子，回應存 demo/cache/guard，一句一檔；擋不擋由 src/guard/rules.py 和照抄的 demo/web/guard_rules.js 在本機判斷，不叫 AI，兩邊跑同一份 tests/guard/vectors.json。
- 離線開關一樣是 FRAUD_OFFLINE=1，只設 OFFLINE=1 沒有用。
- 家人到期沒回要臨櫃辦、家人放行後本人再按一次確定，是 src/guard/rules.py 的 SETTINGS，可以切回時間到就放行，見 docs/guard/PRD.md 第 4 段。
- 端對端測試用隨機空埠開本機伺服器，Chrome 擋掉所有外部網址，不佔 8017 那幾個展示用的埠。


## 財務平行宇宙

隊友 mtmatt、Hyper、lemonilemon 在 claude/life-sim 做的財務人生模擬器，和上面的詐騙健檢並存，互不影響。

2026 臺大×華南金融科技黑客松，賽道三 Open Finance × AI。財務人生模擬器：匯入（示範是模擬的）跨行帳戶建角，40 年人生快轉，5 張關鍵卡二選一，結算後用同一套命運、套用華南防禦配置重開一次，紅線綠線疊在一起比。企劃見 `docs/企劃書.md`，工程合約見 `docs/SPEC.md`。

### 怎麼跑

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
- `?persona=A&seed=2289`：5 張卡（投資啟蒙 26、結婚 30、飆股群組 38、黑天鵝 43、股災 45 歲）。原本 C 級，華南配置 65 歲達標（A 級），65 歲可動用資產多 745 萬；1,000 條命運裡華南配置 100% 比較好，中位數多 726 萬。
- `?persona=B&seed=2415`：第一輪 36 歲現金流斷裂（投資啟蒙 25、飆股群組 30、居住 32、黑天鵝 34 歲），華南配置 58 歲達標（S 級），多 476 萬；1,000 條命運 99% 比較好，中位數多 488 萬。
- 卡片和觸發年紀都跟著 seed 走；改了 `web/data/` 之後要重跑確認。

### 計算與敘事分離

- 錢全部由 `web/engine.js` 算：純函式、同 seed 同結果，在瀏覽器裡跑，不連網。金額都換算成今天的錢（實質）。
- LLM 只用兩次：開局旁白、結算診斷書。送去的數字都是引擎算好的，提示詞要求不能自己算、不推薦個股、不保證報酬。回應存在 `cache/llm/`，彩排過的劇情現場秒回。Bedrock 要想十幾秒，畫面先放本地文案，寫好再換。
- Bedrock 憑證照 AWS 預設順序找（環境變數 → `~/.aws` → EC2 的 IAM role），金鑰不在 repo；環境裡沒設任何憑證、本機又有 `~/.aws` 的 `hackathon` profile 時自動用它。每次叫之前排 `/tmp/hackathon_bedrock_slot.lock` 的全機節流，這台機器每 2 秒最多一次（全隊額度每秒 1 次）。
- Open Finance 匯入畫面是模擬資料，畫面上有標「模擬整合多行資產」。對照開放銀行三個階段：第一階段公開利率（SnY）、第二階段跨行帳戶（模擬匯入）、第三階段交易（結算按鈕，模擬串接）。

### 檔案

| 檔案 | 做什麼 |
| --- | --- |
| `web/engine.js` | 確定性財務引擎：timeline、simulateYear、runLife、評級、debuff |
| `web/app.js`、`web/plot.js`、`web/index.html`、`web/style.css` | 單頁 App 和 SVG 折線圖 |
| `web/data/assumptions.json` | 利率、通膨、房價、保險、退休目標的假設；標「假設」的上台前要確認 |
| `web/data/personas.json`、`cards.json`、`events.json`、`fallback.json` | 人設、8 張關鍵卡（每局抽最多 7 張）、日常事件、斷網文案 |
| `server.py`、`life/story.py`、`life/bedrock.py` | 靜態檔、`/api/narration`、`/api/diagnosis`、快取、叫 Bedrock |
| `Dockerfile`、`deploy/deploy.sh` | 部署到 us-west-2 的 EC2，見下面「部署」 |
| `deck/index.html`、`docs/講稿.md`、`docs/QA.md` | 簡報、3 分鐘講稿、評審 QA（【待填】的數字彩排後補） |

### 要確認的假設

- SnY 2.3% 照華南現行活動（只算 10 萬以內、每月要完成任務、活動到 115/12/31），上台前到官網確認；醫療險每月 1,500 元理賠八成、勞保勞退每月 2 萬（對照勞保公式約 2.1 萬）是示範假設。
- 房價 600 萬、房貸 2.309%（內政部 115Q2）30 年、頭期不夠跟爸媽無息借，月付當成實質固定金額（偏保守）。
- 每個數字的出處列在 `web/data/assumptions.json` 的 `sources`，原始統計在 `data/stats/`（主計總處、內政部、證交所）。

### 部署

```
./deploy/deploy.sh
```

對外動作，跑之前先跟大家說。需要 docker、`aws` 指令和有效的 AWS 憑證。第一次跑會建 ECR、IAM role、security group，開一台 t3.small（Amazon Linux 2023）；之後再跑只會推新的映像檔，用 SSM 重開容器。最後印出網址，對外只開 80 埠。

- 機器用 IAM role `life-sim-ec2` 叫 Bedrock，上面不放金鑰，所以不會因為 Workshop Studio 的憑證過期而斷掉。
- 映像檔裡有 `cache/llm`，彩排過的劇情在 EC2 上也秒回。
- 要進機器看 log：`aws ssm start-session --target <instance id>`，再 `sudo docker logs life-sim`。
