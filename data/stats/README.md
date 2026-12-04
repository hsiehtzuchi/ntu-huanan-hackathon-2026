# 人設和遊戲機制用的官方統計

2026-12-04 抓的。每個數字在 `stats.json` 都有來源機關、網址和備註；`official: false` 是新聞轉述，不是機關自己的頁面或檔案。

| 檔案 | 內容 |
|---|---|
| `stats.json` | 主計總處的薪資（年齡、學歷、行業、縣市）和家庭收支（縣市、戶長年齡），內政部的租金和房價負擔，CPI，勞保勞退規則，詐騙統計 |
| `twse_tr.json` | 證交所發行量加權股價報酬指數（含息）每年年底的值、2004 到 2025 年每年報酬 |

## 用之前要知道

- 薪資是「全年總薪資」，含年終和獎金，換成月薪要除以 12 以上，不能直接當實領月薪。
- 每人每月消費、各縣市儲蓄率是用官方數字自己算的，`note` 寫了 derived。
- 租金樣本是租金補貼的有效租約，不是整個租屋市場；平台沒印期別，不分類的數字和 115 年上半年新聞稿一致。
- 房價只有房價所得比、房貸負擔率和全國中位數 1,000 萬，沒有各縣市每坪單價。
- 投資詐騙 2025 年的財損 451 億、29,088 件只找到 TVBS 轉述 165 儀表板，標成非官方；警政署官方的投資詐欺發生數 58,675 件分類不同，兩個不能混用。
- CPI 用 110 年為基期的官方檔，2008 年是 3.54%，不是常見的 3.52%。

## 台股含息報酬指數（twse_tr.json）

2004 到 2025 年：年化 11.49%、算術平均 14.15%、標準差 24.47%；最差 2008 年 -43.07%，最好 2009 年 +83.34%。
這段期間台股特別強，拿來當未來報酬要說清楚是歷史，不代表未來績效。

---

以下是抓資料時整理的明細（英文說明加中文表格）。

# Taiwan stats for persona calibration

All values below are in `stats.json` with source, URL and notes. Every number came from an official agency file or page unless marked *(news)*. "derived" means simple arithmetic on official numbers, flagged in the record note.

## A. Wages, 113年 全年總薪資 (萬元/年) — 主計總處 113年受僱員工薪資中位數統計 (表3/表4/表7, 新聞稿)

Overall: median 54.6 / mean 73.2 (全體受僱員工); median 58.5 / mean 77.6 (本國籍全時). D1 33.0, Q1 40.6, Q3 84.2, D9 133.6 (全體).

**By age (median)**

| 年齡 | 全體受僱員工 | 本國籍全時 |
|---|---|---|
| 未滿25歲 | 38.1 | 44.6 |
| 25-29歲 | 52.1 | 53.7 |
| 未滿30歲 | 46.8 | 50.4 |
| 30-39歲 | 58.1 | 60.8 |
| 40-49歲 | 62 | 64.6 |
| 50-64歲 | 57.9 | 59.9 |
| 65歲以上 | 43.9 | 45.1 |

**By education (median)**

| 教育程度 | 全體 | 本國籍全時 |
|---|---|---|
| 國中及以下 | 43.9 | 45.4 |
| 高級中等（高中、高職） | 48.1 | 49.6 |
| 專科及大學 | 58.2 | 61 |
| 研究所 | 109.9 | 113.8 |

**By industry (median, selected; all 47 rows in JSON)**

| 行業 | 全體 | 本國籍全時 |
|---|---|---|
| 出版影音及資通訊業 | 80.7 | 83.4 |
| 金融及保險業 | 110.6 | 112.4 |
| 製造業 | 57 | 65 |
| 電子零組件製造業 | 87.6 | 101.1 |
| 批發及零售業 | 50.6 | 52.5 |
| 住宿及餐飲業 | 41.5 | 47.3 |
| 醫療保健及社會工作服務業 | 63.3 | 66.6 |
| 教育業(不含小學以上各級公私立學校等) | 38.2 | 40.5 |
| 專業科學及技術服務業 | 65.4 | 66.9 |
| 運輸及倉儲業 | 68.2 | 69.5 |
| 營建工程業 | 49.7 | 51 |
| 不動產業 | 53.7 | 54.3 |
| 支援服務業 | 45.5 | 46.5 |
| 其他服務業 | 38.1 | 38.5 |

**By workplace city, 本國籍全時 (表7)**

| 縣市 | 平均數 | 中位數 |
|---|---|---|
| 臺北市 | 94.7 | 73.5 |
| 新北市 | 71.1 | 55.7 |
| 桃園市 | 78.6 | 61.6 |
| 臺中市 | 67.3 | 51.7 |
| 臺南市 | 73.3 | 53.8 |
| 高雄市 | 68.7 | 54.2 |
| 新竹市 | 129.8 | 90.2 |
| 新竹縣 | 100.3 | 73.6 |

Notes: 資訊及通訊傳播業 is named 出版影音及資通訊業 in this release (行業分類第11次修正). 教育業 excludes school teachers. Means are published only overall and by city, not by age/industry/education.

## B. Household consumption, 113年 — 主計總處 113年家庭收支調查 統計表第2表 (按區域別)

| 地區 | 每戶人數 | 消費支出 元/戶/年 | 每人每月消費 (derived) | 可支配所得 平均 | 可支配所得 中位數 | 儲蓄 | 儲蓄率 (derived) |
|---|---|---|---|---|---|---|---|
| 總平均 | 2.78 | 888,699 | 26,640 | 1,165,206 | 984,749 | 276,507 | 23.73% |
| 臺北市 | 2.71 | 1,136,637 | 34,952 | 1,485,461 | 1,325,421 | 348,824 | 23.48% |
| 新北市 | 2.75 | 909,382 | 27,557 | 1,219,151 | 1,084,557 | 309,769 | 25.41% |
| 桃園市 | 2.99 | 922,775 | 25,718 | 1,240,719 | 1,097,852 | 317,943 | 25.63% |
| 臺中市 | 2.82 | 973,022 | 28,754 | 1,171,877 | 1,004,386 | 198,854 | 16.97% |
| 臺南市 | 2.81 | 776,782 | 23,036 | 1,009,768 | 865,241 | 232,986 | 23.07% |
| 高雄市 | 2.74 | 878,620 | 26,722 | 1,143,840 | 932,068 | 265,220 | 23.19% |
| 新竹市 | 3.07 | 1,094,975 | 29,722 | 1,503,646 | 1,244,369 | 408,671 | 27.18% |
| 新竹縣 | 3.14 | 1,130,910 | 30,014 | 1,481,536 | 1,241,977 | 350,627 | 23.67% |

National 儲蓄率 23.73% (published). Derived city savings rates agree with the 臺北市主計處 published APCs (100 − APC). 新竹市/新竹縣 samples are 300/350 households; DGBAS warns county rankings are not rigorous.

**By age of household head (第7表, 總平均)**

| 戶長年齡 | 每戶人數 | 可支配所得 | 消費支出 | 每人每月消費 (derived) |
|---|---|---|---|---|
| 全體家庭 | 2.78 | 1,165,206 | 888,699 | 26,640 |
| 戶長未滿30歲 | 3.0 | 1,162,985 | 900,992 | 25,028 |
| 戶長30～34歲 | 3.14 | 1,313,053 | 975,790 | 25,897 |
| 戶長35～39歲 | 3.28 | 1,373,687 | 1,028,512 | 26,131 |
| 戶長40～44歲 | 3.43 | 1,334,360 | 1,039,174 | 25,247 |
| 戶長45～54歲 | 3.27 | 1,348,199 | 1,030,639 | 26,265 |
| 戶長55～64歲 | 2.73 | 1,309,179 | 923,443 | 28,188 |
| 戶長65歲及以上 | 1.92 | 743,984 | 625,701 | 27,157 |

## C. Rent, 115年上半年 (115年3月底 租金補貼有效租約) — 內政部 租金查詢平台 + 新聞稿

National 不分類: P25 6,000 / median 8,600 / P75 14,000 元/月. Medians below (P25/P75 in JSON).

| 縣市 | 不分類 | 整戶(層) | 獨立套房 | 分租套(雅)房 |
|---|---|---|---|---|
| 臺北市 | 12,500 | 21,000 | 15,000 | 9,800 |
| 新北市 | 13,000 | 18,000 | 14,000 | 8,000 |
| 桃園市 | 10,000 | 15,000 | 9,000 | 6,200 |
| 臺中市 | 7,800 | 15,000 | 8,000 | 6,100 |
| 臺南市 | 7,000 | 13,000 | 7,500 | 5,600 |
| 高雄市 | 7,800 | 13,000 | 8,000 | 6,000 |
| 新竹市 | 8,000 | 15,000 | 10,000 | 7,000 |
| 新竹縣 | 9,000 | 15,000 | 10,000 | 7,000 |

Caveat: sample is rent-subsidy leases, not the whole market. City-by-type values come from the platform query endpoint; the platform does not print its period, but its 不分類 values match the 115年上半年 release.

## D. CPI 年增率 (annual average, %) — 主計總處 cpispl.xls (110年=100)

| Year | % | Year | % |
|---|---|---|---|
| 2004 (93年) | 1.61 | 2015 (104年) | -0.31 |
| 2005 (94年) | 2.31 | 2016 (105年) | 1.4 |
| 2006 (95年) | 0.6 | 2017 (106年) | 0.62 |
| 2007 (96年) | 1.79 | 2018 (107年) | 1.36 |
| 2008 (97年) | 3.54 | 2019 (108年) | 0.55 |
| 2009 (98年) | -0.88 | 2020 (109年) | -0.23 |
| 2010 (99年) | 0.97 | 2021 (110年) | 1.97 |
| 2011 (100年) | 1.42 | 2022 (111年) | 2.95 |
| 2012 (101年) | 1.93 | 2023 (112年) | 2.49 |
| 2013 (102年) | 0.8 | 2024 (113年) | 2.18 |
| 2014 (103年) | 1.2 | 2025 (114年) | 1.66 |

## E. Housing affordability, 115年第2季 — 內政部 不動產資訊平台 房價負擔能力統計

| 地區 | 房價所得比 (倍) | 房貸負擔率 (%) |
|---|---|---|
| 全國 | 9.69 | 42.37 |
| 臺北市 | 15.2 | 66.5 |
| 新北市 | 12.76 | 55.81 |
| 桃園市 | 8.68 | 37.96 |
| 臺中市 | 11.69 | 51.14 |
| 臺南市 | 8.78 | 38.38 |
| 高雄市 | 9.52 | 41.66 |
| 新竹市 | 8.99 | 39.32 |
| 新竹縣 | 9.75 | 42.63 |

National median house price 1,000萬, median household disposable income 103.22萬/年, mortgage rate 2.309% (115Q2).

## F. Quick facts

| Item | Value | Official |
|---|---|---|
| 勞工保險 最高月投保薪資 (第11級, current table) (effective 2026-01-01 (115年1月1日起施行)) | 45,800 NT$/month | yes |
| 勞工保險 最高月投保薪資 (第10級, next table) (effective 2027-01-01 (116年1月1日起施行)) | 45,800 NT$/month | yes |
| 勞保老年年金 法定請領年齡 (claiming in 2026 / 115年) (115年 (2026) onward) | 65 歲 | yes |
| 勞退新制 雇主提繳率 下限 (勞工退休金條例 (最新修正 108年5月15日)) | 6 % of monthly wage (minimum) | yes |
| 勞退新制 勞工自願提繳 上限 (勞工退休金條例 (最新修正 108年5月15日)) | 6 % of monthly wage (maximum) | yes |
| 假投資詐騙 財損金額 (165打詐儀錶板) (2025 (114年1–12月)) | 451 億元 (NT$100 million) | no (news) |
| 假投資詐騙 案件數 (165打詐儀錶板) (2025 (114年1–12月)) | 29,088 件 | no (news) |
| 全部詐騙 財損金額 (165打詐儀錶板) (2025 (114年1–12月)) | 900 億元 (NT$100 million), approximate | no (news) |
| 假投資詐騙 平均每件財損 (2025 (114年)) | 1,550,468 NT$/件 | no (news) |
| 詐欺案件 發生數 (全部) (2025 (114年)) | 197,595 件 | yes |
| 投資詐欺 發生數 (2025 (114年)) | 58,675 件 | yes |

## Could not find (recorded as missing)

- Mean annual pay by age, industry or education for 113年: the DGBAS release publishes medians only for these breakdowns (means only overall and by city).
- Published per-person monthly consumption by city: FIES publishes per-household figures; per-person values in this file are derived.
- Published savings rate by city: only national (23.73%) is published by DGBAS; city values are derived (and cross-checked against 臺北市主計處 APCs, which cover the six municipalities + 新竹市 but not 新竹縣).
- Rent: per-坪 rent unit prices by city (new in 115年上半年) were not collected; the national 8,600 is 不分類 only (no official national figure split by type found).
- House prices: average transaction price per 坪 by city and city-level median house prices were not collected; only 房價所得比/房貸負擔率 by city and the national median price.
- 165 投資詐騙 2025 total loss and case count from an agency-hosted page: only a TVBS article quoting the 165 dashboard (451億, 29,088件; official=false). The NPA official count of 投資詐欺 cases (58,675) uses a different classification and has no loss figure. The derived average loss per case (≈155萬) relies on the news figures.
