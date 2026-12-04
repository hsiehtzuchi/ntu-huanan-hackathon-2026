# 詐騙健檢架構

2026-12-02 第 0 輪。功能編號對 PRD.md。原則：能在本機算的都在本機算；只有讀圖和讀對話叫 Bedrock；每次叫 Bedrock 的結果都存起來，Demo 可以斷網跑。

## 1. 模組
| 模組 | 狀態 | 做什麼 | 在哪跑 | 叫 AWS |
|---|---|---|---|---|
| `src/statement_check.py` | 已有 | 證交所日行情抓取和快取、成交價在不在當天區間、買在最低點的運氣、區間實際漲跌 | 本機 | 否（連證交所） |
| `src/read_statement.py` | 已有，要改 | 截圖 → 交易 JSON；verdict 之後移到 `src/verdict.py` | 本機＋Bedrock | Sonnet 5.5 讀圖 |
| `src/curve_chart.py` | 已有 | TEJ → work/curve/curve.json 和 curve.png | 本機 | 否 |
| `luck/luck_check.py` | 已有 | 宣稱報酬的零漂移達標機率、倖存者偏差、扣除多次挑選的夏普 | 本機 | 否 |
| `src/bedrock_client.py` | 已有 | 唯一叫 Bedrock 的地方：先排 `tools/bedrock_ask.py` 的節流名額，再查快取，沒命中才叫，叫完寫快取 | 本機 | 是 |
| `src/chat_flags.py` | 第一版 | 假對話 → 紅旗句、類別、劇本第幾步、下一步提醒（F6） | 本機＋Bedrock | Sonnet 5.5 讀文字 |
| `src/claim_check.py` | 第一版 | 只有宣稱報酬時：和 curve.json 的天花板、最強基金比，再叫 luck_check（F4） | 本機 | 否 |
| `src/verdict.py` | 已有 | 合併 F1、F4、F6 → 燈號、三句白話、換成你的錢那句（F2）；燈號規則表放檔頭 | 本機 | 否 |
| `src/share_card.py` | 新 | 結果 → LINE 圖卡 PNG（F8），用 Pillow | 本機 | 否 |
| `demo/build_cases.py` | 已有 | 跑 demo/cases 全部案例，輸出 demo/out/<案例名>.json（網頁讀的唯一格式，D-003） | 本機 | 經 bedrock_client |
| `demo/web/` | 新 | 單一靜態網頁：長輩模式、詳細模式、曲線動畫、K 線、事後諸葛、三個入口示意；只讀 demo/out 和 curve.json，不叫任何 API | 瀏覽器 | 否 |
| `deck/` | 新 | 會動的簡報 HTML 和一頁 PDF，做法照 work/簡報做法/做法.md | 瀏覽器 | 生圖時才叫 |

## 2. 資料流
```
假對帳單 PNG ──> read_statement ──(bedrock_client)──> 交易 JSON ──> 人確認或手改 ──> statement_check ──┐
                                                                                 證交所 STOCK_DAY ─┘  │
假對話 txt ────> chat_flags ─────(bedrock_client)──> 紅旗＋劇本步數 ─────────────────────────────────────┤
宣稱報酬 ──────> claim_check <── curve.json（TEJ 本機算）＋ luck_check（0050 快取）─────────────────────┤
                                                                                                      v
                                                     verdict ──> demo/out/<案例名>.json ──> demo/web 長輩／詳細模式
                                                                                    └──> share_card PNG
```
- 案例 JSON 欄位（建造者第一輪定死，之後只加不改）：`light`（red/yellow/green）、`reasons`（三句）、`money_line`、`trades`（每筆：代號、日期、方向、價格、當天高低、在不在區間、位置）、`bottom_luck`、`claim`（宣稱、天花板、最強基金、達標機率、95% 上限）、`flags`（原句、類別）、`stage`（第幾步、下一步）、`sources`（每個數字的口徑）、`cache`（這次用的 Bedrock 快取鍵）。
- 網頁只吃 JSON，不知道後端存在；Demo 現場就算 Python 壞了，打開網頁照樣能播。

## 3. 本機和 Bedrock 的分界
- 叫 Bedrock 的只有兩件：讀假對帳單截圖、讀假對話。模型 `us.anthropic.claude-sonnet-5-5`，region us-west-2，profile hackathon。Fable 5.2 被擋不用。
- 送出去的只有 demo/cases 裡自己做的假資料。`bedrock_client` 檢查輸入檔一定在 demo/cases 底下，不在就拒絕，避免誤送真資料。
- 曲線、運氣檢查、行情比對、燈號、圖卡全在本機。TEJ 原始列和 curve.json 永遠不送 AWS。
- 節流：每次叫之前跑 `tools/bedrock_ask.py` 的 take_slot（全機共用鎖檔，兩次至少隔 1.2 秒），不自己寫迴圈。
- 生簡報照片時才叫 Stability 生圖（照做法.md），不在產品流程裡。

## 4. 離線 Demo
- 快取位置 demo/cache/bedrock/<雜湊>.json，雜湊 = sha256(模型 + 系統提示 + 使用者提示 + 附件內容的 sha256)。內容存原始回應文字、模型、時間、輸入檔名。
- 三種模式，用環境變數 `FRAUD_OFFLINE`：
  - 沒設：先查快取，沒命中才叫 Bedrock，叫完寫快取。
  - `1`：只查快取，沒命中直接報錯 離線模式沒有這筆快取，不連網。
  - `refresh`：不管快取，重叫並覆寫（換提示詞後用）。
- 證交所：`statement_check.fetch_month` 已經寫 work/twse_cache；Demo 三個案例要的月份另外複製到 demo/fixtures/twse/，離線時從這裡讀（公開資料，可以進 git）。
- 曲線：curve.json 在本機先算好；網頁同時準備一支預錄的曲線動畫影片，curve.json 不在時改播影片。
- 上台前演練：關 Wi-Fi，跑 `FRAUD_OFFLINE=1 python3 demo/build_cases.py`，再用瀏覽器開 demo/web/index.html 走完三個案例。

## 5. 三種測試
| 種類 | 放哪裡 | 測什麼 | 連網？ |
|---|---|---|---|
| 單元 | tests/test_*.py | statement_check 區間判斷和運氣機率（已有 5 個）；curve_chart（已有 21 個）；luck_check（已有）；verdict 每條燈號規則各一個例子、綠燈不出現安全、三句長度和禁字；chat_flags 的 JSON 格式檢查和重問；bedrock_client 的雜湊、三種快取模式、拒絕 demo/cases 以外的檔；share_card 尺寸 | 否，Bedrock 和證交所都用假的 |
| 整合 | tests/integration/ | build_cases 用 demo/cache 和 demo/fixtures 跑五個案例，對帳單、兩段詐騙對話、宣稱是紅，正常對話是綠；欄位齊全；離線模式缺快取時報錯 | 否 |
| 端對端 | tests/e2e/ | 用本機 Chrome headless 開 demo/web/index.html：三個案例都出現正確燈號和三個按鈕；長輩和詳細模式切換；曲線畫完期末標籤數字等於 curve.json；390px 寬沒有橫向捲軸；每頁截圖存 work/e2e/ 讓人看 | 否（斷網也要過） |

- 覆蓋率目標 80% 以上，新模組各自量。
- 每輪提交前 pytest 全過；端對端只在動到網頁時跑。
- 真的叫 Bedrock 的測試只有一支，標 `@pytest.mark.live`，預設不跑，換提示詞時手動跑一次並更新快取。
