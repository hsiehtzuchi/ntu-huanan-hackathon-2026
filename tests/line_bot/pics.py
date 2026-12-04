"""測試用的假對帳單：三家不同版面的虛構券商，加上 demo/cases 示範圖的同一份版面。

draw() 回（PNG 位元組, 每段字和它的框, 該讀出的交易）。字框是畫的時候量的，等於一個完全不出錯的辨識結果，
拿來測解析；裝了辨識引擎時，同一張 PNG 拿去真的讀。全部虛構，沒有真人資料。
"""
import io
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

FONT = Path("/System/Library/Fonts/STHeiti Medium.ttc")


def font(size):
    return ImageFont.truetype(str(FONT), size) if FONT.exists() else ImageFont.load_default(size)


# 每個版面：標題、表頭、欄的 x、資料列、底色、字色、字級、列高、該讀出的交易
LAYOUTS = {
    # 甲券商：西元全日期、單筆成交、有價金欄；第一筆 1,480 在 11/03 買不到（那天最低 1,490）
    "broker_a": dict(
        title="證券電子對帳單　2025 年 11 月", bg="white", fg="#222", size=24, gap=56,
        head=["成交日期", "股票代號", "股票名稱", "買賣別", "成交股數", "成交價", "價金"],
        xs=[30, 190, 330, 470, 590, 730, 860], width=1000,
        rows=[["2025/11/03", "2330", "台積電", "買進", "1,000", "1,480", "1,480,000"],
              ["2025/11/06", "2330", "台積電", "賣出", "1,000", "1,470", "1,470,000"],
              ["2025/11/19", "2454", "聯發科", "買進", "2,000", "1,180", "2,360,000"]],
        want=[{"code": "2330", "shares": 1000, "buy_date": "2025-11-03", "buy_price": 1480.0},
              {"code": "2330", "shares": 1000, "sell_date": "2025-11-06", "sell_price": 1470.0},
              {"code": "2454", "shares": 2000, "buy_date": "2025-11-19", "buy_price": 1180.0}]),
    # 乙券商：民國日期、代號和名稱同一格、現股買進寫法、淺灰底；三筆都買得到
    "broker_b": dict(
        title="交易明細查詢", bg="#f2f2f2", fg="#111", size=26, gap=64,
        head=["交易日", "代號名稱", "交易類別", "數量", "單價", "金額"],
        xs=[30, 200, 400, 560, 690, 830], width=1000,
        rows=[["114/11/13", "2330 台積電", "現股買進", "1,000", "1,465", "1,465,000"],
              ["114/11/17", "2330 台積電", "現股賣出", "1,000", "1,450", "1,450,000"],
              ["114/11/26", "2454 聯發科", "現股買進", "500", "1,260", "630,000"]],
        want=[{"code": "2330", "shares": 1000, "buy_date": "2025-11-13", "buy_price": 1465.0},
              {"code": "2330", "shares": 1000, "sell_date": "2025-11-17", "sell_price": 1450.0},
              {"code": "2454", "shares": 500, "buy_date": "2025-11-26", "buy_price": 1260.0}]),
    # 丙手機 App：只有月日、年份在標題、價格有兩位小數、深色字大字級；第一筆 1,180 在 11/21 買不到
    "broker_c": dict(
        title="成交回報　2025年11月", bg="#fafafa", fg="#000", size=30, gap=74,
        head=["商品", "日期", "買賣", "股數", "成交均價"],
        xs=[24, 250, 380, 480, 620], width=820,
        rows=[["聯發科 2454", "11/21", "買", "1,000", "1,180.00"],
              ["台積電 2330", "11/24", "賣", "1,000", "1,390.00"]],
        want=[{"code": "2454", "shares": 1000, "buy_date": "2025-11-21", "buy_price": 1180.0},
              {"code": "2330", "shares": 1000, "sell_date": "2025-11-24", "sell_price": 1390.0}]),
    # 第 9 輪評審自畫的陌生版面：證券代號和證券名稱分兩欄、有淨收付欄；1,500 在 11/03 買得到，綠燈回歸
    "white_green": dict(
        title="證券對帳單 2025 年 11 月", bg="white", fg="#222", size=24, gap=56,
        head=["交易日期", "證券代號", "證券名稱", "交易別", "股數", "成交價", "淨收付"],
        xs=[30, 190, 330, 470, 590, 700, 840], width=1000,
        rows=[["2025/11/03", "2330", "台積電", "買進", "1,000", "1,500", "-1,500,000"]],
        want=[{"code": "2330", "shares": 1000, "buy_date": "2025-11-03", "buy_price": 1500.0}]),
    # demo/cases 示範圖的版面（demo/make_fake_statement.py）：一列一買一賣
    "demo_table": dict(
        title="2025 年 11 月 成交明細", bg="white", fg="#222", size=24, gap=70,
        head=["股票", "買進日", "買進價", "賣出日", "賣出價", "損益"],
        xs=[30, 170, 330, 470, 630, 770], width=900,
        rows=[["台積電 2330", "11/05", "1,440", "11/12", "1,485", "+3.1%"],
              ["聯發科 2454", "11/11", "1,240", "11/12", "1,260", "+1.6%"]],
        want=[{"code": "2330", "buy_date": "2025-11-05", "buy_price": 1440.0,
               "sell_date": "2025-11-12", "sell_price": 1485.0},
              {"code": "2454", "buy_date": "2025-11-11", "buy_price": 1240.0,
               "sell_date": "2025-11-12", "sell_price": 1260.0}]),
}


def draw(name):
    L = LAYOUTS[name]
    f = font(L["size"])
    img = Image.new("RGB", (L["width"], 140 + L["gap"] * (len(L["rows"]) + 2)), L["bg"])
    d = ImageDraw.Draw(img)
    cells = []

    def put(x, y, s):
        d.text((x, y), s, font=f, fill=L["fg"])
        cells.append((s, *d.textbbox((x, y), s, font=f)))

    put(30, 30, L["title"])
    y = 110
    for row in [L["head"], *L["rows"]]:
        for x, s in zip(L["xs"], row):
            put(x, y, s)
        y += L["gap"]
    put(30, y, "示範用虛構對帳單")
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue(), cells, L["want"]
