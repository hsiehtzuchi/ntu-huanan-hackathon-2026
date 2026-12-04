# Money Multiverse 實作規格（各模組的介面合約）

產品企劃見 `docs/企劃書.md`。這份是工程合約：誰寫哪個檔、資料長什麼樣、引擎怎麼算、前後端怎麼接。改介面要先改這份。

## 檔案分工

| 檔案 | 負責 | 內容 |
| --- | --- | --- |
| `web/data/assumptions.json`、`personas.json`、`cards.json` | 已寫好（數字可微調） | 利率、人設、5 張關鍵卡 |
| `web/data/events.json`、`web/data/fallback.json` | 劇本 | 30 條日常事件、斷網用的旁白和診斷書 |
| `web/engine.js`、`tests/engine.test.mjs` | 引擎 | 純函式確定性引擎，不碰 DOM、不 fetch |
| `web/index.html`、`web/style.css`、`web/app.js`、`web/plot.js` | 前端 | 單頁 App、SVG 折線圖 |
| `server.py`、`life/story.py`、`life/bedrock.py`、`tests/test_*.py` | 後端 | 靜態檔、兩個 LLM API、快取 |
| `deck/`、`docs/講稿.md`、`docs/QA.md` | 簡報 | 5 頁簡報、3 分鐘講稿、評審 QA |

跑法：`python3 server.py` 開 http://127.0.0.1:8790/ ；`LIFE_OFFLINE=1` 只讀 LLM 快取。測試：`node --test tests/` 和 `uv run --no-project --with pytest python -m pytest -q tests`。

## 金額規則

- 全部是新台幣、換算成今天的錢（實質）。實質報酬 = 名目 − `inflation`。畫面標「以今天的錢計算」。
- 每年一步。年齡從人設的 `age` 跑到 `retireAge − 1`，每步結束後年齡 +1，所以最後的快照是 65 歲。
- LLM 不算任何數字。送給 LLM 的數字都是引擎算好的。

## 資料格式

`personas.json`：`{id, label, blurb, age, salary, graduate?: {age, salary}, cash, invest, holding: "diversified"|"single", rent, living, spendRatio, accounts: [{bank, type, balance}]}`。`salary` 月薪；`rent`、`living` 每月；`spendRatio` 是可支配所得花掉的比例（月光程度）；`accounts` 給 Open Finance 匯入畫面，加總等於 cash + invest。開局的前兩個預設人設另有 `labelTpl`、`blurbTpl`（可用 `{age}`、`{salary}`、`{cash}`、`{invest}`，前端代換），投資帳戶標 `invest: true`：每次開頁數字在原本附近隨機抽（網址有 `?seed=` 時照原數字，彩排結果才對得上），帳戶按比例縮放，再用模板寫 label、blurb，等 `/api/personas` 回來換掉。自訂人設的表單每次從別的人設切過來，先填一組隨機但相稱的值。

`events.json`（日常事件）：`[{id, ages: [min, max], requires?, text, effects}]`。`requires` 是前置條件 `{renting?, married?, kids?: 布林, minInvest?: 數字}`（看當年年初的狀態，投資部位至少 minInvest），不符合那年改發 timeline 的 `altEventId`；例如沒小孩不會繳補習費、買了房不會被房東漲租、投資不夠不會領到兩萬股利。`text` 是一句話、不含數字效果（效果由畫面自動加），例如「加班趕專案，年終領了 2 個月」。

`cards.json`（關鍵卡）：`[{id, age, flexible?, title, text, effects?, options: [{label, result, effects}], huananPick?}]`。卡片自己的 `effects` 先套用，再套用選項的。`flexible: true` 的卡如果 `age` 比人設起始年齡小，改在起始年齡 +1 出現；不 flexible 的就跳過。`huananPick` 是華南配置自動選的選項（定期定額自動續扣，不會恐慌賣出）。

### effects 詞彙（事件和卡片共用，沒寫的就是 0 或沒有）

| 鍵 | 型別 | 意思 |
| --- | --- | --- |
| `cash` | 數字 | 現金直接增減 |
| `bonusMonths` | 數字 | 現金 += 當年月薪 × n |
| `raise` | 小數 | 月薪 ×= 1 + raise（永久） |
| `health`、`happiness` | 數字 | 增減，夾在 0..100 |
| `toInvest` | 數字 | 從現金轉 min(n, max(0, 現金 − 預備金)) 到投資 |
| `autoInvest` | 數字 | 玩家自己的每月定期定額 += n（和策略的分開算，兩個都扣） |
| `buyHouse` | true | 照 `assumptions.house` 買房，見下面 |
| `married`、`kids` | true | 結婚、有小孩（結婚卡設），給事件的 `requires` 看 |
| `medical` | 數字 | 醫療自費帳單；策略 `insured` 時只付 n × (1 − coverage) |
| `lostMonths` | 數字 | 現金 −= 當年月薪 × n（請假沒薪水） |
| `sellAll` | true | **當年市場報酬算完之後**把投資全部賣成現金，`pauseYears` 年內不扣款 |
| `pauseYears` | 數字 | 搭配 sellAll |
| `recurring` | `{monthly, years, label}` | 從今年起連續 years 年，每月固定支出 monthly |
| `incomeCut` | `{factor, years}` | 從今年起連續 years 年，月薪 × factor |

## 策略

`assumptions.strategies.default` 和 `.huanan`。`cashRate` 是 `rates` 的鍵名；`holding: "persona"` 表示用人設的 holding。引擎提供 `resolveStrategy(key, persona, assumptions)` 回傳 `{key, name, cashRate: 數字, autoInvest, emergencyMonths, insured, holding, autoDiscipline, gear}`。

## 引擎 `web/engine.js`（ES module，瀏覽器和 node 都能 import）

`data = {assumptions, personas, events, cards}`，是四個 JSON 原樣讀進來的物件。

```js
export function makeRng(seed)                       // mulberry32，回傳 () => [0,1)
export function makeTimeline(seed, persona, data)   // → Year[]
//   Year = {age, z, eventId: string|null, altEventId: string|null, cardId: string|null}
//   每個年齡一筆，從 persona.age 到 retireAge-1。z 是標準常態（Box-Muller）；
//   assumptions.market.scripted 的年紀改用 z = (r − mean) / sd（用 diversified 的 mean/sd）。
//   有卡的年紀 eventId = null。日常事件從 ages 符合的裡面用 seed 抽，盡量不重複，抽完才重複。
//   抽到有 requires 的事件時，另一條亂數再從沒有 requires 的事件抽一個 altEventId；主線的市場和事件不受影響。
//   同 seed、同 persona、同 data → 一模一樣的 timeline。
export function resolveStrategy(key, persona, assumptions)
export function createState(persona, strategy, assumptions)   // → State
export function simulateYear(state, strategy, year, choiceIndex, data)  // → {state, log}
//   純函式，不改傳進來的 state。year.cardId 有值時 choiceIndex 是選項索引（必填）；
//   strategy.autoDiscipline 且卡片有 huananPick 時，忽略 choiceIndex 改用 huananPick。
export function runLife(persona, strategyKey, timeline, choices, data)  // → Result
//   choices = {cardId: optionIndex}。從頭跑到 65 或破產。互動一年一年跑和 runLife 結果必須完全相同。
export function snapshot(state)    // → Snapshot
export function debuffs(persona, strategy, assumptions)   // → [{id, label, detail}]
export function retireTarget(persona, assumptions)        // → 數字
export function describeEffects(effects)                  // → "健康 −5、現金 +13 萬" 這類字串，畫面用
export function formatMoney(n)                             // → "128 萬" / "3.2 萬" / "8,000"，負數帶 −
```

`State`（前端只讀）：`{age, salary, cash, invest, holding, debt, house, mortgage: {balance, payment, yearsLeft}|null, familyLoan: {balance, payment}|null, autoInvest, pausedUntil, recurring: [{monthly, untilAge, label}], incomeCuts: [{factor, untilAge}], renting, married, kids, rent, living, spendRatio, health, happiness, bankrupt, reason, choices: [{age, cardId, title, label}]}`。起始 health 80、happiness 70。

`Snapshot`：`{age, cash, invest, debt, house, mortgage, liquid, netWorth, monthlyFlow, health, happiness, salary}`。`liquid = cash + invest − debt − familyLoan`；`netWorth = liquid + house − mortgage`。圖上畫的是 `liquid`（可動用資產），退休目標也用 liquid 比。

`log`：`{age, kind: "daily"|"card"|"bankrupt", text, notes: string[]}`。`text` 是事件句加效果（「加班趕專案，年終領了 2 個月。健康 −5、現金 +13 萬」）或卡片的「標題：選了什麼。結果」。`notes` 放當年自動發生的事：投資報酬絕對值 ≥ 12%（「台股多頭，投資部位上漲 15%」／「股市重挫，投資部位下跌 30%」）、被迫賣投資補現金、開始欠債、看護費結束等。

`Result`：`{years: Snapshot[]（含起始那一筆）, logs: log[], bankrupt, endAge, reason, target, fiAge: number|null, gap, rating: {grade, title}, choices}`。

### simulateYear 的順序（照這個寫，測試會驗）

1. 套用卡片 `effects`、再套選項或日常事件的 `effects`（`sellAll` 留到第 4 步）。預備金 buffer = `emergencyMonths ×（needs + fixed − invest月）`，用套用效果前的 state 照第 2 步的公式算。
2. 每月數字：`salaryEff = salary × 有效的 incomeCut factor 連乘`；`invest月 = 沒暫停時 strategy.autoInvest + state.autoInvest`；`fixed = 房貸月付 + 爸媽借款月付 + (insured ? premium : 0) + invest月 + 有效 recurring 加總`；`needs = living + (renting ? rent : 0)`；`spending = max(needs, spendRatio × (salaryEff − fixed))`；`monthlyFlow = salaryEff − fixed − spending`。（先存再花：自動扣款會壓低可支配所得，月光族就少花。）
3. 一年：`cash += 12 × monthlyFlow`；cash > 0 時 `cash ×= 1 + (cashRate − inflation)`。`r = (mean − inflation) + sd × z`（holding 的 mean/sd，下限 −0.9）；`invest = invest × (1 + r) + 12 × invest月 × (1 + r/2)`。`debt ×= 1 + (rates.debt − inflation)`。房貸：利息 = balance × mortgageRate，`balance −= 12 × payment − 利息`，≤ 0 就結清；`house ×= 1 + (house.growth − inflation)`。爸媽借款：`balance −= 12 × payment`，≤ 0 就結清。
4. `sellAll`：投資全部轉現金，`pausedUntil = age + pauseYears`。
5. 結算：cash < 0 先賣投資補；還不夠就 `debt += 不夠的部分`、cash = 0（notes 寫出來）。debt > 0 且 cash > buffer 時用超過 buffer 的現金還債。
6. `debt > debtLimitMonths × salary` → `bankrupt = true`，`reason = "負債超過 12 個月薪水，現金流斷裂"`，log kind = "bankrupt"。
7. `age ≥ agingHealthFrom` 時 health −= agingHealth；monthlyFlow < 0 時 happiness −= 3。夾在 0..100。
8. age += 1；age < salaryGrowthUntilAge 時 `salary ×= 1 + salaryGrowth`；到 `graduate.age` 時 salary = graduate.salary；過期的 recurring、incomeCut 拿掉（untilAge = 開始年齡 + years）。

買房（`buyHouse`）：`down = price × downRatio`。先用超過 buffer 的現金、再賣投資，剩下的跟爸媽借（`familyLoan = {balance: 剩下, payment: familyPayment}`）。`mortgage = {balance: price − down, payment: 本息平均攤還(mortgageRate, mortgageYears), yearsLeft}`，`house = price`，`renting = false`。房貸月付當成實質固定金額（偏保守的簡化）。

### 退休目標、評級

- `retireTarget`：起薪（有 graduate 用 graduate.salary）照 salaryGrowth 長到 55 歲 → `(那個月薪 × replacement − pension) × 12 × years`，最少 0。兩個宇宙用同一個目標。
- `fiAge`：從這一歲起 `liquid` 一路 ≥ target 到 65 歲的最早快照年齡，中途掉回去不算；破產或沒有就 null。破產時 `endAge` 是出事那年（時間軸上 kind = bankrupt 那一筆）的年齡。`gap = max(0, target − 65 歲 liquid)`；破產時 gap = target。
- 評級：破產 → `D「{endAge} 歲現金流斷裂」`；65 歲 liquid < 一半目標 → `C「65 歲退休金缺口 {gap}」`；< 目標 → `B「65 歲還差 {gap}」`；fiAge ≥ 60 → `A「{fiAge} 歲達成退休目標」`；fiAge < 60 → `S「{fiAge} 歲就財務自由」`。金額用 formatMoney。

### debuffs

`idle_cash` 閒置現金貶值中（通膨 −2%/年）：cash > 6 × needs 且錢放在一般活存（cashRate ≤ rates.normal）。`no_emergency` 緊急預備金不足（低於 3 個月）：cash < 3 × needs。`glass_cannon` 單一標的玻璃大砲：holding 是 single 且 invest > 一半資產。`moonlight` 月光邊緣：monthlyFlow < 10% 月薪。`no_insurance` 沒有醫療防線：沒保險。

## 前端流程

1. 建角：三張人設卡＋「Open Finance 跨行匯入」按鈕（顯示人設的 accounts 一筆筆匯入的動畫，清楚標「模擬整合多行資產」）。選好後顯示狀態列（年齡、可動用資產、每月淨現金流、快樂、健康）、debuff 標籤、開局旁白（先放 fallback，`/api/narration` 最多等 60 秒，回來再換），「開始人生」。
2. 快轉：每 0.35 秒一年，時間軸一行一行往上長，折線圖同步畫。到卡片年齡暫停、跳出大卡片二選一，選完數值跳動、繼續。破產就停，跳 Game Over。
3. 結算：評級卡（大字等級＋標題＋數字）＋診斷書（先放 fallback 模板，`/api/diagnosis` 最多等 60 秒，回來再換）。主按鈕「保留同一套命運，套用華南理財配置重開這一生」：用同一個 timeline、同樣的 choices 跑 `runLife(persona, "huanan", ...)`，3 秒內把綠線畫在紅線上、虛線是退休目標。對比面板：資產多出多少、提早幾年達成退休目標（或「原本到 65 歲都達不到，華南配置 X 歲達成」）、兩邊評級、華南配置的 gear 清單，CTA「一鍵在華南開啟此配置」（示範用彈窗）。「換一個人生」回建角，網址沒指定 `?seed=` 時順便換一條命運。
4. 網址 `?seed=123` 固定命運（彩排用），沒給就隨機，畫面角落小字顯示 seed。
5. 投影用：桌機 1280 寬以上左右兩欄（左時間軸、右狀態列＋圖＋卡片），手機直式堆疊。

## 後端 API

都是 `POST`、JSON。旁白和診斷書成功 `200 {text, source: "bedrock"|"cache"}`；事件、卡片文案成功 `200 {items, source}`；失敗或 `LIFE_OFFLINE=1` 沒快取 `503 {error}`，前端改用 fallback。預設模型是 Haiku 4.5（快），`LIFE_MODEL` 可以換。

- `/api/narration`：`{persona: 字串, age, cash, invest, monthlyFlow, debuffs: [字串]}` → 3–5 句開局旁白。
- `/api/diagnosis`：`{persona, grade, title, endAge, bankrupt, reason, liquid, target, gap, fiAge, choices: [{age, title, label}]}` → 3–5 句毒舌但精準的人生財務診斷書。
- `/api/events`：`{persona, city, years: [{age, base, effect}]}`（一次最多 12 年）→ `items: [{age, text}]`。`base` 是引擎抽好的日常事件原句、`effect` 是 `describeEffects` 的字串；模型只改寫成貼近人設的一句話（不准有數字、最多 32 字，不合格的那年丟掉）。前端在 Open Finance 匯入時就分批送（6、9、9、9…年），回來的年份把時間軸上的原句換掉，數字效果照接在後面；沒回來的照用原句。事件和數字完全不變，`runLife` 結果一樣。
- `/api/personas`：`{personas: [{id, age, salary, graduateSalary, cash, invest, rent, living, spendRatio, holding, city}]}`（最多 3 個）→ `items: [{id, title, blurb}]`。數字前端抽好，模型只寫身分（最多 14 字、不含年齡）和一句介紹（最多 30 字），都不准有數字；畫面上 label = `{age} 歲{title}`。沒回來就用模板文字。
- `/api/cards`：`{persona, city, cards: [{id, title, text, options: [{label, result}]}]}`（一次最多 8 張）→ `items: [{id, title, text, options}]`。伺服器先把原文的數字（連單位，含國字數字如「六成」）換成 `{A}`、`{B}` 記號再送，模型只能搬記號、不准寫其他數字；回來檢查每格記號一組不差、長度合格才把原數字填回，標題或情境不合格整張丟掉，選項不合格那格用原文。前端在匯入時照時間軸分批送（2、3、3 張），卡片打開那一刻有回來就用、沒有就用 cards.json 原文，打開後不再換；時間軸、兩個宇宙比對、診斷書的關鍵選擇都跟著畫面上那一版。效果和觸發年紀不變。

LLM 規則：台灣繁中；只能引用送進去的數字，不自己算；不推薦個股、不保證報酬；可以講緊急預備金、保障、定期定額紀律、高利活存這類通則。輸入先白名單過濾、字串截長、數字要有限。回應快取在 `cache/llm/<sha256>.json`（key = 種類＋模型＋提示詞），彩排過的劇情現場秒回、斷網也能用。叫 Bedrock 用 `life/bedrock.py`（hackathon profile、全機節流）。

`fallback.json`：`{narration: {debuffId: [句子]}, narrationDefault: [句子], diagnosis: {S|A|B|C|D: [模板]}}`，模板可用 `{persona}`、`{title}`、`{endAge}`、`{gap}`、`{target}`、`{fiAge}`，前端代換。
