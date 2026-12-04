"""問小幫手的加號 POST /api/image：一張圖，先當對帳單讀，不像對帳單就改查人物照片，回 kind 讓對話框畫對的結果卡。

全程在這台電腦：judge_image 本機讀字、photo_check 本機查，照片不送 AWS 或其他服務；圖不存檔，log 只記種類和燈號。
?as=photo 是對話框裡那顆這是人物照片：直接走照片檢查，不再讀一次對帳單。
"""
import urllib.parse

from web_app import app, photo, statement

PHOTO_KEY = {"label": "這是人物照片", "as": "photo"}
RETAKE = {"unclear": "這張我看不出是對帳單。如果是對帳單或轉帳截圖，請重拍清楚一點，要看得到股票代號、日期和金額；"
                     "如果是網友傳來的人物照片，請按下面的這是人物照片。先不要匯款，有疑問撥 165。",
          "no_price": statement.SAY["no_price"] + "如果這其實是網友傳來的人物照片，請按下面的這是人物照片。",
          "no_engine": statement.SAY["no_engine"] + "如果這是網友傳來的人物照片，請按下面的這是人物照片。"}
# 照片檢查沒有紅燈：有線索最多黃燈；沒找到用綠燈，但標題寫明不代表是真的（和對帳單綠燈同一種說法）
PHOTO_TITLE = {"evidence": "黃燈　找到線索，先別照對方說的做", "suspicious": "黃燈　有點可疑，先查證",
               "unclear": "綠燈　沒找到可疑的地方，不代表照片是真的"}
PHOTO_LIGHT = {"evidence": "yellow", "suspicious": "yellow", "unclear": "green"}


def as_photo(data):
    r = photo.result(data)
    if not r["checks"]:  # 讀不出這張圖，根本沒查
        return {"kind": "photo", "light": None, "message": f"{r['finding']}{r['reminder']}"}
    return {"kind": "photo", "light": PHOTO_LIGHT[r["light"]], "title": PHOTO_TITLE[r["light"]],
            "finding": r["finding"], "reminder": r["reminder"], "checks": r["checks"]}


def judge(data, want):
    if want == "photo":
        return as_photo(data)
    from line_bot import bot  # 用到才載入：bot.py 開頭就載入網站，這裡先載入會繞圈
    case = bot.judge_image(data)
    if case is None:  # 不像對帳單
        return as_photo(data)
    if case.get("light") in RETAKE:
        return {"kind": "statement", "light": None, "message": RETAKE[case["light"]], "quick": [PHOTO_KEY]}
    return {"kind": "statement", **statement.reply(case)}


def api(h):
    want = urllib.parse.parse_qs(urllib.parse.urlsplit(h.path).query).get("as", [""])[0]
    data = statement.body(h)
    if data is None:
        return
    try:
        out = judge(data, want)
    except Exception:  # noqa: BLE001 讀圖壞了照樣回一句看得懂的
        app.log.info("web kind=image light=error")
        return app.send(h, 503, {"error": statement.BUSY})
    app.log.info("web kind=%s light=%s", out["kind"], out["light"] or "none")
    app.send(h, 200, out)


app.APIS["/api/image"] = api
