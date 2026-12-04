"""機器人自己讀對帳單截圖：本機文字辨識 → 抓代號、日期、成交價、股數 → 對證交所當天高低價。

圖和讀到的字只在這台電腦的記憶體裡，不送 AWS：這支不 import bedrock_client。
換辨識引擎只改 ocr() 一支。
read() 回三種：交易清單（讀到了）、[]（像對帳單但讀不清楚，請對方重傳）、None（不像對帳單，安靜）。
"""
import importlib.util
import logging
import re
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import statement_check as sc  # noqa: E402

# 表頭關鍵字 → 欄位；由上往下比，先比到的算。金額、損益這類欄位要先排除，免得價金被當成價格
HEAD = [
    ("skip", ("價金", "金額", "益", "手續費", "交易稅", "報酬", "淨收付")),  # 益：損益常被讀成损益、捐益
    ("buy_date", ("買進日", "買入日", "進日")),  # 進日、出日、出價：辨識常掉表頭第一個字
    ("sell_date", ("賣出日", "出日")),
    ("buy_price", ("買進價", "買入價", "進價")),
    ("sell_price", ("賣出價", "出價")),
    ("shares", ("股數", "數量")),
    ("date", ("成交日", "交易日", "日期")),
    ("price", ("成交價", "單價", "價格", "均價")),
    ("side", ("買賣", "交易別", "類別")),
    ("code", ("代號", "股票", "商品", "名稱", "證券")),
]
WORDS = ("對帳", "成交", "買進", "賣出", "股數", "損益", "庫存", "委託")  # 有這些字才算像對帳單
CODE = re.compile(r"(?<![\d,./])(\d{4,6}[A-Z]?)(?![\d,./])")
FULL = re.compile(r"(\d{3,4})\s*[/.\-年]\s*(\d{1,2})\s*[/.\-月]\s*(\d{1,2})")
MD = re.compile(r"(?<!\d)(\d{1,2})\s*[/.\-月]\s*(\d{1,2})(?!\d)")
YEAR = re.compile(r"(?<!\d)(20\d\d|1[01]\d)\s*年")
NUM = re.compile(r"\d[\d,]*(?:\.\d+)?")
DOT_K = re.compile(r"\.(?=\d{3}(?!\d))")  # 1.480、2.000：股價最多兩位小數，句點後剛好三位是千分位讀錯
GLUED = re.compile(r"(?<!\d)(\d{4,6}?)((?:0?[1-9]|1[0-2])[/.\-]\d{1,2})$")  # 台電233011/05：代號和月日黏成一格
# 辨識引擎會吐簡體字形，比對前換回繁體；ponytail: 只列對帳單表頭和關鍵字會用到的，不夠再加或換 opencc
SIMPLE = str.maketrans("别帐额细积虚领价卖买进数号单类码余盈亏凈", "別帳額細積虛領價賣買進數號單類碼餘盈虧淨")


def engine_ok():
    return importlib.util.find_spec("rapidocr_onnxruntime") is not None


def ocr(data):
    """圖片位元組 → [(文字, x0, y0, x1, y1)]。引擎 RapidOCR，CPU 就能跑，Mac、Windows、Linux 都一樣。
    沒裝或讀壞了回 None。"""
    try:
        from rapidocr_onnxruntime import RapidOCR
    except ImportError:  # 還沒裝引擎：陌生圖片照舊安靜，log 只記這件事
        logging.getLogger("line_bot").warning("event=ocr error=engine_missing")
        return None
    engine = getattr(ocr, "engine", None) or RapidOCR()
    ocr.engine = engine  # 模型載入一次就好
    try:
        result, _ = engine(data)
    except Exception as err:  # 不是圖、圖壞掉；只記錯誤種類
        logging.getLogger("line_bot").warning("event=ocr error=%s", type(err).__name__)
        return None
    out = []
    for box, text, _score in result or []:
        xs, ys = [p[0] for p in box], [p[1] for p in box]
        out.append((text, min(xs), min(ys), max(xs), max(ys)))
    return out


def tidy(cells):
    """換回繁體字形；代號和月日黏成一格的，照字數比例切成兩格，各自去對表頭的欄。"""
    out = []
    for text, x0, y0, x1, y1 in cells:
        text = text.translate(SIMPLE)
        m = GLUED.search(text)
        if m:
            cut = x0 + (x1 - x0) * m.start(2) / len(text)
            out += [(text[:m.start(2)], x0, y0, cut, y1), (m[2], cut, y0, x1, y1)]
        else:
            out.append((text, x0, y0, x1, y1))
    return out


def rows(cells):
    """同一列的字排在一起：中線高度差不到半個字高就算同一列，列內由左到右。"""
    out = []
    for c in sorted(cells, key=lambda c: (c[2] + c[4]) / 2):
        mid, h = (c[2] + c[4]) / 2, c[4] - c[2]
        if out and abs(out[-1]["mid"] - mid) < max(h, out[-1]["h"]) / 2:
            out[-1]["cells"].append(c)
        else:
            out.append({"mid": mid, "h": h, "cells": [c]})
    return [sorted(r["cells"], key=lambda c: c[1]) for r in out]


def field(text):
    t = text.replace(" ", "")
    return next((f for f, keys in HEAD if any(k in t for k in keys)), None)


def header(row):
    """表頭那一列 → [(欄位, x 中點)]；要有價格欄和日期欄才算。買進或賣出只讀到日期和價格其中一欄回 []。
    認不出的欄帶日價買賣進出這類字的，像讀壞的日期或價格欄，留成 ?，資料列在那欄底下有數字就整張看不清楚，見 item()；
    其他認不出的欄，例如序號、成交時間、帳號、委託書號，當 skip。"""
    cols = [(field(c[0]) or ("?" if any(ch in c[0] for ch in "日價買賣進出") else "skip"), (c[1] + c[3]) / 2)
            for c in row]
    names = {f for f, _ in cols}
    if not (names & {"price", "buy_price", "sell_price"} and names & {"date", "buy_date", "sell_date"}):
        return None
    if any((f"{s}_date" in names) != (f"{s}_price" in names) for s in ("buy", "sell")):
        return []  # 例如買進價讀成買造價：只算賣出那邊會出綠燈，整張當看不清楚
    return cols


def day(text, year):
    m = FULL.search(text)
    if m:
        y = int(m[1])
        y, mo, d = (y + 1911 if y < 1911 else y), int(m[2]), int(m[3])  # 民國年
    else:
        m = MD.search(text)
        if not m or year is None:  # 只有月日、圖上又沒寫年份：不猜
            return None
        y, mo, d = year, int(m[1]), int(m[2])
    try:
        return date(y, mo, d).isoformat()
    except ValueError:
        return None


def num(text):
    m = NUM.search(DOT_K.sub("", text.replace("@", "")))
    return float(m[0].replace(",", "")) if m else None


def item(row, cols, year):
    """一列 → 一筆交易；缺代號或缺日期價格回 None；某一邊只讀到日期或只讀到價格、
    或認不出的表頭欄底下有數字（例如買進價讀成貝造價，只剩賣出那邊會出綠燈）回 False。"""
    got = {}
    for c in row:
        x = (c[1] + c[3]) / 2
        f = min(cols, key=lambda col: abs(col[1] - x))[0]
        got[f] = (got.get(f, "") + " " + c[0]).strip()
    if num(got.get("?", "")) is not None:
        return False
    code = CODE.search(got.get("code", "")) or CODE.search(" ".join(v for k, v in got.items()
                                                                   if k not in ("price", "buy_price", "sell_price", "shares")))
    if not code:
        return None
    t = {"code": code[1]}
    if "shares" in got and num(got["shares"]) is not None:
        t["shares"] = int(num(got["shares"]) * (1000 if "張" in got["shares"] else 1))
    s = got.get("side", "")
    side = "buy" if "買" in s else "sell" if "賣" in s else None  # 單筆成交的版面沒寫買賣就不猜
    for name, key in (("buy", "buy"), ("sell", "sell"), (side, "")):
        d, p = day(got.get(f"{key}_date" if key else "date", ""), year), num(got.get(f"{key}_price" if key else "price", ""))
        if name and bool(d) != (p is not None):
            return False  # 漏讀一半：只拿另一邊算可能出綠燈，不准
        if name and d:
            t[f"{name}_date"], t[f"{name}_price"] = d, p
    return t if len(t) > 1 + ("shares" in t) else None


def parse(cells, lines=False):
    """辨識結果 → 交易清單；像對帳單卻讀不出一筆回 []，不像對帳單回 None。lines 帶每筆讀到的原始那一行，給校正頁看。"""
    cells = tidy(cells)
    text = " ".join(c[0] for c in cells)
    if not any(w in text for w in WORDS):
        return None
    y = YEAR.search(text)
    year = None if y is None else int(y[1]) + (1911 if int(y[1]) < 1911 else 0)
    table, cols = [], None
    for row in rows(cells):
        if cols is None:
            cols = header(row)
            if cols == []:
                return []
        elif (t := item(row, cols, year)) is False:
            return []
        elif t is not None:
            table.append({**t, "line": " ".join(c[0] for c in row)} if lines else t)
    return table


def read(data, lines=False):
    cells = ocr(data) if data else None
    return None if cells is None else parse(cells, lines)


def check(items, fetch=sc.fetch_month):
    """每筆買賣對當天高低價，回（trades, bottom_luck）。
    和 src/read_statement.py 的 check 同一套算法；那支 import bedrock_client，機器人不能載入，先照抄。"""
    trades, positions = [], []
    for t in items:
        for side in ("buy", "sell"):
            d, price = t.get(f"{side}_date"), t.get(f"{side}_price")
            if not d:
                continue
            row = {"code": t["code"], "date": d, "side": side, "price": float(price), **({"line": t["line"]} if "line" in t else {})}
            try:
                r = sc.check_trade(t["code"], date.fromisoformat(d), float(price), fetch)
            except (ValueError, OSError) as e:  # 不是交易日、查無代號、上櫃、連不上證交所
                trades.append({**row, "ok": None, "say": str(e) if isinstance(e, ValueError) else "查不到證交所行情"})
                continue
            trades.append({**row, "low": r["low"], "high": r["high"], "ok": r["ok"],
                           "position": r["position"], "say": r["say"]})
            if side == "buy" and r["ok"]:
                positions.append(r["position"])
    hits, p = sc.bottom_luck(positions) if positions else (0, None)
    return trades, ({"hits": hits, "n": len(positions), "p": p} if p is not None else None)


if __name__ == "__main__":  # 隊友電腦或 EC2 對照：python -I src/line_bot/statement.py 圖檔，印讀出的欄位
    import json
    print(json.dumps(read(Path(sys.argv[1]).read_bytes()), ensure_ascii=False))
