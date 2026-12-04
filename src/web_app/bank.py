"""華南網銀擋轉帳頁 /bank 和 POST /api/bank：照 src/guard/rules.py 判斷，和 LINE 機器人的 POST /bank 同一套規則。

這頁是整個產品唯一的模擬：轉帳畫面仿華南網銀，上線時由華南核心轉帳系統在按下確認前打機器人的 POST /bank。
網站這條不推 LINE：公開網頁沒有登入，推了陌生人就能一直推播到別人綁定的家人；家人那則通知直接畫在頁面上。
不存帳號和金額以外的東西；單子只放記憶體，重開就清空；log 只記動作和結果。
"""
import json
import logging
import re
import secrets
from datetime import datetime, timedelta

from guard import rules
from web_app import app

OWNER = "媽媽"  # 家人那則通知裡怎麼稱呼轉帳的人
RULE = {"new_payee_only": True, "min_amount": 50_000, "hold_hours": 24, "contact": "女兒"}
KNOWN_PAYEE = "008-000111222"  # 女兒的帳戶，常匯
MAX_AMOUNT = 100_000_000
MAX_BODY = 2000
MAX_HOLDS = 10000
PAYEE = re.compile(r"\d{3}-?\d{6,16}")
log = logging.getLogger("web")
now = datetime.now
holds = {}  # 單號 → 規則判出來的 hold；單號是亂數，別人猜不到

C = RULE["contact"]
HN = "有疑問打華南 24 小時客服 (02)2181-0101。"  # 和 line_bot/bot.py 的 _HN 同一支
ME = {"confirm": f"{C}問過你了。你自己再按一次我確定，才會轉出。",
      "counter": f"這筆 {{m}}沒有轉出。要轉的話請到華南分行臨櫃辦，行員會再問一次；{HN}",
      "done": "已轉出 {m}到尾號 {tail} 的帳戶。",
      "waiting": f"還在等{C}回覆。到 {{until}} 她還沒回，這筆就不轉，要到分行臨櫃辦。請先接她的電話，不要照陌生人說的做。"}
FAMILY = {"confirm": f"你按了我問過了放行，還要{OWNER}自己再按一次才會轉出。",
          "counter": f"你按了先擋著，{OWNER}要到分行臨櫃才轉得出去。",
          "done": f"{OWNER}也確定了，這筆已經轉出。",
          "waiting": ""}


def read(h):
    """回 dict，或 (錯誤碼, 原因)。"""
    try:
        n = int(h.headers.get("Content-Length") or 0)
    except ValueError:
        n = 0
    if n > MAX_BODY:
        return 413, "送來的東西太大了"
    try:
        d = json.loads(h.rfile.read(n)) if n > 0 else None
    except ValueError:
        d = None
    return d if isinstance(d, dict) else (400, "看不懂這個要求，請重新整理再試一次")


def transfer(d, src=""):
    amount, payee = d.get("amount"), str(d.get("payee") or "").strip()
    if type(amount) is not int or not 0 < amount <= MAX_AMOUNT:
        return 400, {"error": "金額要填 1 元到 1 億元的整數"}
    if not PAYEE.fullmatch(payee):
        return 400, {"error": "帳號要填銀行代碼 3 碼加帳號，只能有數字"}
    t = now()
    # ponytail: 匯過的帳戶寫死女兒那個，不記訪客轉過的，免得陌生人轉一次就讓那個帳戶對所有人變成匯過
    hold = rules.check(RULE, {KNOWN_PAYEE: t - timedelta(days=200)}, {"amount": amount, "payee": payee}, t)
    if not hold["hold"]:
        return 200, {"hold": False, "say": f"已轉出 {rules.money(amount)}到尾號 {payee[-4:]} 的帳戶。"}
    if app.too_fast("bank:" + src):  # 只算會建單子的，打錯重打不算；和問小幫手分開算
        return 429, {"error": "按太快了，等 3 秒再按一次轉出"}
    if len(holds) >= MAX_HOLDS:  # 只放記憶體；滿了只刪最舊那筆，別人還在等的單子留著
        holds.pop(next(iter(holds)))
    hid = secrets.token_urlsafe(12)
    holds[hid] = hold
    until = hold["until"].strftime("%m/%d %H:%M")
    return 200, {"hold": True, "id": hid, "reasons": hold["reasons"], "until": until,
                 "say": f"已通知{C}，等她回覆。到 {until} 她沒回，這筆就不轉，要到分行臨櫃辦。",
                 "family": rules.notify_text(hold, OWNER).removeprefix("示範｜")}


def answer(d, src=""):
    """家人按 release 放行、stop 先擋著；本人按 confirm 確定。時間到或順序不對按了不算，回現在的狀態。"""
    hid, do = d.get("id"), d.get("do")
    hold = holds.get(hid) if isinstance(hid, str) else None
    if hold is None:
        return 404, {"error": "這筆找不到了，請重新轉一次"}
    t = now()
    hold = rules.owner_confirm(hold, t) if do == "confirm" else rules.family(hold, do, t)
    holds[hid] = hold
    st = rules.status(hold, t)
    t = hold["payload"]
    me = ME[st].format(m=rules.money(t["amount"]), tail=t["payee"][-4:], until=hold["until"].strftime("%m/%d %H:%M"))
    return 200, {"status": st, "me": me, "family": FAMILY[st]}


DO = {"transfer": transfer, "release": answer, "stop": answer, "confirm": answer}


def api(h):
    d = read(h)
    if isinstance(d, tuple):
        return app.send(h, d[0], {"error": d[1]})
    fn = DO.get(d.get("do"))
    code, out = fn(d, app.source(h)) if fn else (400, {"error": "看不懂這個要求，請重新整理再試一次"})
    log.info("web kind=bank do=%s code=%s status=%s", d.get("do") if fn else "bad", code,
             out.get("status") or out.get("hold"))
    app.send(h, code, out)


app.PAGES["/bank"] = app.STATIC / "bank.html"
app.APIS["/api/bank"] = api
