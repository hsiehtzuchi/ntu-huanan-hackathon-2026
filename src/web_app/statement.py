"""檢查對帳單截圖 /statement：瀏覽器把圖片位元組直接 POST 到 /api/statement，叫 LINE 那支同一個 judge_image。

圖只放在這次請求的區域變數，回完就釋放，不存檔、不進 log；log 只記種類和燈號。
ponytail: judge_image 只替事先讀好的那幾張圖留快取（demo_lines），陌生圖不留副本。
"""
import logging

from line_bot.check_page import NAME, day, fmt
from web_app import app

MAX_IMAGE = 5 * 1024 * 1024
TITLE = {"red": "紅燈　很可能是假的對帳單", "yellow": "黃燈　有地方對不上，先查證", "green": "綠燈　價格對得上，不代表可以匯款"}
SAY = {"unclear": "這張截圖我看不清楚。請傳清楚一點的，要看得到股票代號、日期和成交價。先不要匯款，有疑問撥 165。",
       "no_price": "截圖讀到了，但查不到證交所那幾天的行情，沒辦法比對。先不要匯款，有疑問撥 165。",
       "no_engine": "現在讀不了截圖，請稍後再試，或在 LINE 傳給小幫手。先不要匯款，有疑問撥 165。"}
BUSY = "現在讀不了截圖，請稍後再試；急的話先撥 165 反詐騙專線。"
SIDE = {"buy": "買進", "sell": "賣出"}
log = logging.getLogger("web")


LOW_BAND = 0.05  # 和 statement_check.bottom_luck 同一個寬度：當天區間最低的 5% 以內
TAIL = {"red": ["截圖很可能是做出來的，先不要匯款"], "yellow": ["可能是事後挑出好看的幾筆，先查證"],
        "green": ["只確認價格在當天成交範圍內，不能證明這些交易真的發生過", "有人催你快點匯款，就先停下來"]}


def near_low(t):
    return t["side"] == "buy" and t.get("ok") and (t["price"] - t["low"]) <= LOW_BAND * (t["high"] - t["low"])


def trade(t):
    has = t.get("low") is not None and t.get("high") is not None
    low = has and near_low(t)
    got = ({"buy": "買不到", "sell": "賣不到"}[t["side"]] if t.get("ok") is False else
           "買在最低" if low else "對得上" if t.get("ok") else "查不到")
    return {"code": t["code"], "name": NAME.get(t["code"], ""), "day": day(t["date"]), "side": SIDE[t["side"]],
            "price": fmt(t["price"]), "range": f"{fmt(t['low'])} 到 {fmt(t['high'])}" if has else "",
            "ok": t.get("ok"), "low": bool(low), "got": got, "say": t.get("say", "")}


def reasons(case, light):
    """網頁版的理由：每筆的數字已經在下面那一列，這裡只指過去，不再抄一次（評審第 1 輪第 3 件）。
    ponytail: 這頁只有對帳單，不會有網址、話術、宣稱報酬；有了再接 case 自己的 reasons。"""
    bad = [t for t in case.get("trades") or [] if t.get("ok") is False]
    sides = {t["side"] for t in bad}
    verb = "買不到" if sides == {"buy"} else "賣不到" if sides == {"sell"} else "成交不了"
    out = [f"下面紅字那 {len(bad)} 筆，那天根本{verb}"] if bad else []
    b = case.get("bottom_luck") or {}
    if b.get("p") is not None and b["p"] < 0.01:
        out.append(f"{'另外 ' if bad else ''}{b['hits']} 筆買進，剛好都買在當天最低價附近，太巧了")
    return out + TAIL[light]


def reply(case):
    """judge_image 的結果 → 網頁要的欄位；來源字照固定的寫，快取圖的內部說明不外露。"""
    light = (case or {}).get("light")
    if light not in TITLE:
        return {"light": None, "message": SAY.get(light, SAY["unclear"])}
    return {"light": light, "title": TITLE[light], "reasons": reasons(case, light),
            "money": case.get("money_line") or "", "trades": [trade(t) for t in case.get("trades") or []]}


def body(h):
    """讀圖片本文；太大、不是圖、送太快就先回錯誤並回 None。/api/image 也用這支。"""
    try:
        n = int(h.headers.get("Content-Length") or 0)
    except ValueError:
        n = 0
    if n > MAX_IMAGE:
        h.close_connection = True  # 本文沒讀，這條連線不能再用
        return app.send(h, 413, {"error": "這張圖超過 5 MB，請截小一點再傳"})
    if n <= 0 or not (h.headers.get("Content-Type") or "").startswith("image/"):
        h.close_connection = True
        return app.send(h, 400, {"error": "請選一張截圖"})
    data = h.rfile.read(n)
    if app.too_fast(app.IMG + app.source(h)):  # 和問小幫手分開算
        return app.send(h, 429, {"error": "送太快了，等 3 秒再傳一次"})
    return data


def upload(h):
    data = body(h)
    if data is None:
        return
    try:
        from line_bot import bot  # 用到才載入：bot.py 開頭就載入網站，這裡先載入會繞圈
        out = reply(bot.judge_image(data))
    except Exception:  # noqa: BLE001 讀圖壞了照樣回一句看得懂的
        log.info("web kind=statement light=error")
        return app.send(h, 503, {"error": BUSY})
    log.info("web kind=statement light=%s", out["light"] or "none")
    app.send(h, 200, out)


app.PAGES["/statement"] = app.STATIC / "statement.html"
app.APIS["/api/statement"] = upload
