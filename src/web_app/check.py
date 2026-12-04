"""檢查一則訊息或網址：POST /api/check 叫 line_bot 的 judge_text，和 LINE 一對一同一套本機規則。

全在本機比對 165 涉詐網站名單和常見話術，不送 Bedrock、不存原文；log 只記燈號。
回 light（red、yellow、sos、none）、title、reasons、money、evidence、next 撥號鍵、sources 出處。
沒中規則一律回 none，不給綠燈，任何地方不寫安全。
"""
import logging
import re

from web_app import app

log = logging.getLogger("web")
TITLE = {"red": "紅燈　這很可能是詐騙", "yellow": "黃燈　有地方怪怪的，先查證",
         "sos": "先停下來，照這三步做", "none": "沒查到問題，但沒中不代表安全", "link": "還不能確定安全，先不要點"}
MISS = ["165 涉詐網站名單和常見詐騙話術都沒中", "對方要你匯錢、下載 App 或加別的 LINE，先打 165 問"]
STOP = "先停下來，不要再匯錢，驗證碼和密碼也不要給任何人。錢已經出去了也照下面三步做。"
TRICKS = [(re.compile(r"解除分期|取消分期|誤設.{0,6}分期"), "這是假客服的手法，銀行和購物網站不會叫你去 ATM 或網銀解除分期。"),
          (re.compile(r"檢察官|地檢署|刑事局|警官|檢警|法院|監管帳戶|安全帳戶|洗錢|涉案"),
           "這是假檢警的手法，檢警不會打電話辦案，也不會叫你把錢轉到監管帳戶。")]
# ponytail: 常見的短網址服務手抄一份，看到新的再加；不展開短網址（要連網，也可能正好點到詐騙站）
SHORT = {"bit.ly", "reurl.cc", "tinyurl.com", "ppt.cc", "lihi.cc", "lihi1.com", "lihi.io", "t.co", "goo.gl", "is.gd",
         "cutt.ly", "shorturl.at", "pse.is", "rb.gy", "s.id", "t.ly"}
OURS = ("hncb.com.tw",)  # 華南自己的網站不叫人先不要點
LINK_SHORT = "這是短網址，看不到最後會連去哪裡，先不要點。"
LINK_NEW = "這個網址不在名單裡，也可能是剛開的假網站，先不要點，更不要輸入帳號密碼。"
CALL_165 = {"label": "撥 165 反詐騙專線", "uri": "tel:165"}
CALL_HN = {"label": "撥華南 24 小時客服", "uri": "tel:0221810101"}
CALL_110 = {"label": "撥 110", "uri": "tel:110"}
SRC_LIST = {"title": "政府資料開放平臺 165 涉詐網站名單", "url": "https://data.gov.tw/dataset/176455"}
SRC_165 = {"title": "165 全民防騙網", "url": "https://165.npa.gov.tw/"}
SRC_HN = {"title": "華南銀行防詐專區", "url": "https://www.hncb.com.tw/wps/portal/HNCB/card/other/announcements/Anti_fraud"}


def judge(text):
    """文字進、結果 dict 出；不碰網路。bot 用到才載入，bot.py 本身會載入這個套件。"""
    from line_bot import bot
    import site_check
    import verdict

    case = bot.judge_text(text, private=True)
    # ponytail: 這頁貼的多半是別人傳來的訊息，快匯款這類字不算錢已經出去，所以不學 LINE 一對一再看 SOS_PAID
    sos = bot.is_sos(text)
    red = bool(case and case["light"] == "red")
    light = "red" if red else "sos" if sos else case["light"] if case else "none"
    # ponytail: LINE 的三步前兩行講你說的情況、第 2 步是什麼；這頁貼的多半是對方傳的，說明改放清單外、手法先講，三步才編號
    steps = [re.sub(r"^\d\.\s*", "", s) for s in bot.sos_text(text).split("\n") if re.match(r"\d\.", s)] if sos else []
    lede = ([t for r, t in TRICKS if r.search(text)][:1] + [STOP]) if sos else []
    reasons = [] if light == "sos" else case["reasons"] if case else MISS
    sites = site_check.check(text)
    evidence = (case or {}).get("evidence") or (verdict.evidence(sites=sites) if sites else [])
    hint = link_hint(sites) if light in ("none", "yellow") else []
    reasons = hint + reasons if light == "none" else reasons + hint  # 沒查到時這句最要緊，排第一
    sources = ([SRC_LIST] if sites else []) + [SRC_165] + ([SRC_HN] if sos else [])
    calls = [CALL_165, CALL_110, CALL_HN] if sos else [CALL_165, CALL_HN]
    title = TITLE["link"] if light == "none" and hint else TITLE[light]  # 有先不要點的提醒，標題不准先說沒查到問題
    return {"light": light, "title": title, "reasons": reasons, "lede": lede, "steps": steps, "money": (case or {}).get("money_line"),
            "evidence": evidence, "next": calls, "sources": sources}


def link_hint(sites):
    """沒中名單的網址補一句先不要點；短網址另外講看不到最後去哪。"""
    odd = [d for d in (sites or {}).get("checked", []) if not any(d == o or d.endswith("." + o) for o in OURS)]
    return [LINK_SHORT] if any(d in SHORT for d in odd) else [LINK_NEW] if odd else []


def api(h):
    text, why = app.read_text(h)
    if isinstance(text, int):
        return app.send(h, text, {"error": why})
    # ponytail: 只跑本機規則、不送模型，所以不限速；連按在頁面上鎖，太長由 read_text 回 413
    try:
        r = judge(text)
    except Exception:  # noqa: BLE001 規則壞了照樣回一句看得懂的
        log.info("web kind=check light=error")
        return app.send(h, 503, {"error": "現在查不了，請稍後再試；急的話先撥 165 反詐騙專線。"})
    log.info("web kind=check light=%s", r["light"])
    app.send(h, 200, r)


app.PAGES["/check"] = app.STATIC / "check.html"
app.APIS["/api/check"] = api
