"""人物照片頁 /photo 和 POST /api/photo：收照片原始位元組，用本機 photo_check 查來源標記、圖檔資訊、比對詐騙照片庫。

照片在這台電腦查完就丟，不存檔、不送 AWS 或其他服務；log 只記燈號。偵測模型這頁不跑（桌機沒有 torch），畫面也不提。
結果只當提醒：有證據用黃點，沒有紅燈。
"""
import json

from web_app import app

UNCLEAR = "查得到的項目都沒找到可疑的地方。這不代表照片是真的：LINE 轉傳過的照片，來源資訊常常會被洗掉。"
EMPTY = "請先選一張照片"
FACTS = 3  # photo_check 的前三項是照片自己帶的事實，第四項是偵測模型
# 評審第 2 輪第 2 件：有證據時發現句已經講了事實，提醒句只講接下來怎麼做；照 photo_check 選的那句換成網站的短句
NEXT = {"STOLEN_REMINDER": "對方可能不是本人，但不能證明詐騙，先別照他說的做。",
        "LIKE_REMINDER": "不能確認對方身分，也不能證明詐騙，先別照他說的做。",
        "AI_TRACE_REMINDER": "這欄可能是後來才寫上的，不能證明詐騙，先別照他說的做。",
        "C2PA_REMINDER": "標記可能是後來才加的，不能證明詐騙，先別照他說的做。",
        # 評審第 3 輪第 2 件：先講換原圖，截圖只當最後的辦法，同一句講明會少查；390 寬兩行內
        "NOT_CHECKED_REMINDER": "請換原圖再選一次。只能截圖也行，但截圖會少查兩項。"}
# 評審第 3 輪第 2 件：有證據聽起來像判決，網站這層換字，photo_check 不動
LABEL = {"evidence": "找到線索"}


def plain(r):
    """ponytail: photo_check 的字寫給本機上傳頁，庫名帶示範兩字；網站上換掉，ai-photo 那條線改字後這行可刪。"""
    return json.loads(json.dumps(r, ensure_ascii=False).replace("示範詐騙照片庫", "詐騙照片庫"))


def result(data):
    """結果卡只講燈號、一句發現、一句接下來怎麼做；明細裡和發現同一句的那列不再重講。"""
    from photo_check import check as C  # 用到才載入，Pillow 壞了也不拖垮首頁和 LINE
    r = C.check(data, scorer=None)
    facts = r["sources"][:FACTS]
    finding = UNCLEAR if r["light"] == "unclear" and facts else r["reasons"][0]
    said = C.reminder(r)
    said = next((v for k, v in NEXT.items() if getattr(C, k) == said), said)
    label = LABEL.get(r["light"], C.label(r)) if r["sources"] else C.label(r)
    return plain({"light": r["light"], "label": label, "finding": finding, "reminder": said,
                  "checks": [{"name": C.NAMES[s["check"]], "hit": s["hit"], "detail": "" if s["detail"] == finding else s["detail"]}
                             for s in facts]})


def api(h):
    from photo_check import check as C
    try:
        n = int(h.headers.get("Content-Length") or 0)
    except ValueError:
        n = 0
    if n > C.MAX_BYTES:  # 不存進記憶體：讀完丟掉再回，沒讀完就關線對方只會看到連線被切斷
        left = n if n <= 2 * C.MAX_BYTES else 0  # ponytail: 40 MB 以上的不陪它讀，直接關線
        while left > 0 and (chunk := h.rfile.read(min(left, 1 << 20))):
            left -= len(chunk)
        h.close_connection = True
        return app.send(h, 413, {"light": "unclear", "label": C.NOT_CHECKED, "finding": C.TOO_BIG,
                                 "reminder": NEXT["NOT_CHECKED_REMINDER"], "checks": []})
    if n <= 0:
        h.close_connection = True
        return app.send(h, 400, {"error": EMPTY})
    data = h.rfile.read(n)
    if app.too_fast(app.IMG + app.source(h)):  # 和對帳單共用一格，和問小幫手分開算
        return app.send(h, 429, {"error": "送太快了，等 3 秒再選一次"})
    try:
        r = result(data)
    except Exception:  # noqa: BLE001 讀圖引擎壞了照樣回一句看得懂的
        app.log.info("web kind=photo light=error")
        return app.send(h, 503, {"error": app.BUSY})
    app.log.info("web kind=photo light=%s", r["light"])
    app.send(h, 200, r)


app.PAGES["/photo"] = app.STATIC / "photo.html"
app.APIS["/api/photo"] = api
