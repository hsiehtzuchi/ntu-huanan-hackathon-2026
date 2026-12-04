"""防詐小幫手網站：和 LINE 機器人同一個程式、同一個埠。bot.py 每個 GET、POST 先問 take()，這裡認得的路徑就接走。

首頁 /、問小幫手 /ask、POST /api/ask 包成 LINE 一對一文字事件交 bot.handle，和 LINE 一對一同一套規則、大腦和字句。
不存使用者送來的內容；log 只記種類和燈號。
"""
import json
import logging
import threading
import time
import urllib.parse
from pathlib import Path

STATIC = Path(__file__).resolve().parent / "static"
PAGES = {"/": STATIC / "home.html", "/ask": STATIC / "ask.html"}
KINDS = {".html": "text/html; charset=utf-8", ".svg": "image/svg+xml", ".css": "text/css; charset=utf-8",
         ".js": "text/javascript; charset=utf-8", ".webp": "image/webp"}
KIT = STATIC / "kit"  # 共用設計系統（docs/web/設計系統.md），每頁從 /kit/ 拿
MAX_TEXT_BODY = 8000  # 對話框限 2000 字，中文一字 3 位元組再留點餘裕
GAP = 3.0  # 同一個來源幾秒一次
BUSY = "小幫手忙不過來，請稍後再試；急的話先撥 165 反詐騙專線。"
log = logging.getLogger("web")
clock = time.monotonic
_last, _lock = {}, threading.Lock()


def source(h):
    """Funnel 轉進來的連線都從 127.0.0.1 來，真的來源是 X-Forwarded-For 最後一個（Funnel 加的）；前面的值使用者可以自己填。"""
    return (h.headers.get("X-Forwarded-For") or h.client_address[0]).split(",")[-1].strip()


IMG = "img:"  # 所有圖片入口（/api/image、?as=photo、/api/statement、/api/photo）共用一格限速，換路徑或參數都不能多送


def too_fast(src):
    now = clock()
    with _lock:
        if now - _last.get(src, -GAP) < GAP:
            return True
        if len(_last) > 10000:  # ponytail: 只放記憶體，滿了整個清掉；重開也歸零
            _last.clear()
        _last[src] = now
        return False


def send(h, code, data, kind="application/json; charset=utf-8"):
    data = data if isinstance(data, bytes) else json.dumps(data, ensure_ascii=False).encode()
    h.send_response(code)
    h.send_header("Content-Type", kind)
    h.send_header("Content-Length", str(len(data)))
    h.send_header("Cache-Control", "no-store")
    h.send_header("X-Content-Type-Options", "nosniff")
    h.send_header("X-Frame-Options", "SAMEORIGIN")
    h.end_headers()
    h.wfile.write(data)


def read_text(h):
    """回 (文字, uid) 或 (錯誤碼, 原因)。"""
    return read_ask(h)[:2]


def read_ask(h):
    """回 (文字, uid, 按鈕 postback 或 None) 或 (錯誤碼, 原因, None)。"""
    try:
        n = int(h.headers.get("Content-Length") or 0)
    except ValueError:
        n = 0
    if n > MAX_TEXT_BODY:
        return 413, "訊息太長了，請分段貼", None
    try:
        d = json.loads(h.rfile.read(n)) if n > 0 else None
    except ValueError:
        d = None
    text = d.get("text") if isinstance(d, dict) else None
    if not isinstance(text, str) or not text.strip():
        return 400, "請先打字或貼上訊息", None
    pb = d.get("postback")
    if pb is not None and (not isinstance(pb, str) or dict(urllib.parse.parse_qsl(pb)).get("action") not in WEB_POSTBACK):
        return 400, "這個按鈕網站按不了", None
    return text, "web:" + str(d.get("uid") or "")[:40], pb


WEB_BASE = "https://web.invalid"  # 給 bot 的假對外網址：有它線圖才會附上；回網站前換回相對路徑，網址本身不對外
WEB_POSTBACK = ("again", "sos_gave", "sos_no", "sos")  # 網站按得到的按鈕；綁定、通知家人要 LINE 帳號，網站不送
WEB_BIND = "網站這邊沒有綁定家人的功能。要轉帳前想先問家人，直接打電話給他們；拿不定主意就撥 165。"
# 12/04 LINE 取消、只剩網站：bot 的說明和歡迎詞講加好友、拉進群組，網站換成這句
WEB_HELP = "我是防詐小幫手。把可疑的網址、訊息、對帳單截圖或網友傳來的照片貼給我，我幫你查，答案附上資料來源。"
WEB_THANKS = "謝謝。網站這邊什麼都不記；覺得判錯了，請撥 165 再確認一次。"


class _Heard(logging.Handler):
    """只聽這條執行緒的 line_bot log，拿 brain=… 和 error=…；別的請求同時在跑也不混進來。"""

    def __init__(self):
        super().__init__(logging.INFO)
        self.me, self.got = threading.get_ident(), []

    def emit(self, record):
        if record.thread == self.me:
            self.got.append(record.getMessage())


def _strip(u):
    return u[len(WEB_BASE):] or "/" if isinstance(u, str) and u.startswith(WEB_BASE) else u


def _action(a):
    """LINE 按鈕換成網站看得懂的：撥號和連結 uri、能在網站按的 postback、傳截圖 pick；通知家人這類不給。"""
    if a.get("type") == "uri":
        return {"label": a.get("label"), "uri": _strip(a.get("uri"))}
    if a.get("type") == "postback":
        act = dict(urllib.parse.parse_qsl(a.get("data", ""))).get("action")
        return {"label": a.get("label"), "postback": a["data"]} if act in WEB_POSTBACK else None
    if a.get("type") == "message":
        return {"label": a.get("label"), "text": a.get("text")}
    if a.get("type") in ("cameraRoll", "camera"):
        return {"label": a.get("label"), "pick": True}
    return None


def _message(m):
    if m.get("type") == "text":
        lines = m.get("text", "").split("\n")
        src = [x.removeprefix("來源：").strip() for x in lines if x.startswith("來源：")]
        return {"type": "text", "text": m["text"], "body": "\n".join(x for x in lines if not x.startswith("來源：")),
                "sources": [{"title": urllib.parse.urlsplit(u).hostname or u, "url": u} if u.startswith("http")
                            else {"title": "本服務說明", "url": u} for u in src]}
    if m.get("type") == "image":
        return {"type": "image", "url": _strip(m.get("originalContentUrl"))}
    if m.get("type") == "template":
        t = m.get("template") or {}
        return {"type": "buttons", "text": t.get("text", ""),
                "actions": [x for x in map(_action, t.get("actions") or []) if x]}
    return {"type": "text", "text": m.get("altText", ""), "body": m.get("altText", ""), "sources": []}


def _line_help():
    from line_bot import bot  # 和 ask() 一樣用到才載入
    return bot.HELP


def _reply(messages, via):
    """LINE 一對一要回的那幾則，轉成網站的回應；light、sources、quick、via 照舊給頁面用。"""
    out = [_message(m) for m in messages]
    for x in out:  # LINE 取消後網站不講加好友、拉進群組
        if x["type"] == "text" and x["text"].startswith(_line_help()):
            x["text"] = x["body"] = WEB_HELP
    texts = [x["text"] for x in out if x["type"] == "text"]
    light = next((c for t in texts[:1] for w, c in (("紅燈", "red"), ("黃燈", "yellow"), ("綠燈", "green"))
                  if t.startswith(w)), None)
    seen = set()  # 同一網址只列一次出處
    sources = [s for x in out for s in x.get("sources", []) if not (s["url"] in seen or seen.add(s["url"]))]
    quick = [x for x in map(_action, [i.get("action") or {} for i in
                                      ((messages[-1].get("quickReply") or {}).get("items") or [])]) if x]
    return {"messages": out, "text": "\n".join(texts), "light": light, "sources": sources, "quick": quick, "via": via}


def _event(text, uid, postback, t):
    e = {"replyToken": "web", "timestamp": int(t * 1000), "source": {"type": "user", "userId": uid}}
    if postback:
        return e | {"type": "postback", "postback": {"data": postback}}
    return e | {"type": "message", "message": {"type": "text", "id": "web", "text": text}}


def ask(h):
    """和 LINE 一對一同一條路：包成一對一文字事件交 bot.handle，乾跑的 Api 只收不送，回覆權杖以外的推播一律丟掉。"""
    text, uid, postback = read_ask(h)
    if isinstance(text, int):
        return send(h, text, {"error": uid})
    if too_fast(source(h)):
        return send(h, 429, {"error": "送太快了，等 3 秒再送一次"})
    try:
        from line_bot import bot  # 用到才載入，和 bot.demo() 同一招；隊上 repo 拿掉了 bind.py（PR #14），綁定家人網站本來就不做
        from cs_brain import brain
        if not postback and text.strip() in ("綁定家人", "綁定"):
            return send(h, 200, _reply([{"type": "text", "text": WEB_BIND, "quickReply": bot.QUICK}], "rule"))
        if not postback and text.strip() in brain.FEEDBACK_CHOICES:  # LINE 會寫回饋檔，網站不寫
            return send(h, 200, _reply([{"type": "text", "text": WEB_THANKS, "quickReply": bot.QUICK}], "rule"))
        api, g, t = bot.Api(token=None), bot.Guard(), time.time()  # token None：只記進 api.sent，一則都不打 LINE
        g.base = WEB_BASE
        heard, lb = _Heard(), logging.getLogger("line_bot")
        if not lb.isEnabledFor(logging.INFO):  # 只往下調、不還原：每個請求存了再還原，並行時會互相蓋（Bedrock Codex 12/04 審查 1 中）
            lb.setLevel(logging.INFO)
        lb.addHandler(heard)
        try:
            bot.handle({"events": [_event(text, uid, postback, t)]}, api, lambda: t, g)
        finally:
            lb.removeHandler(heard)
    except Exception:  # noqa: BLE001 大腦壞了照樣回一句看得懂的
        log.info("web kind=ask light=error")
        return send(h, 503, {"error": BUSY})
    said = [p["messages"] for path, p in api.sent if path == "/v2/bot/message/reply"]
    if len(said) < len(api.sent):
        log.info("web kind=ask push=dropped")  # 網站問的不准推播給任何人
    vias = [x.split("=", 1)[1] for x in heard.got if x.startswith("brain=")]
    if not said or any("error=" in x for x in heard.got) or "error" in vias:
        log.info("web kind=ask light=error")
        return send(h, 503, {"error": BUSY})
    r = _reply([m for ms in said for m in ms], vias[-1] if vias else "rule")
    log.info("web kind=ask light=%s via=%s", r["light"] or "none", r["via"])
    send(h, 200, r)


# 各頁的線各加一行：頁面加進 PAGES，API 加進 APIS（值是收 handler 的函式）
APIS = {"/api/ask": ask}
from web_app import statement  # noqa: E402,F401  /statement 線：自己把頁面和 API 加進上面兩張表


def kit(path):
    """/kit/ 底下的 css、js；resolve 後還在 kit 裡才給，../ 跳不出去。"""
    if not path.startswith("/kit/"):
        return None
    f = (KIT / urllib.parse.unquote(path[5:])).resolve()
    return f if f.is_relative_to(KIT) and f.suffix in KINDS and f.is_file() else None


def assets(*names):
    """/vendor/、/fx/、/img/ 底下的 js、css、webp 開機時逐檔登記進 PAGES；只認完整路徑，../ 和別的副檔名對不上就是 404。"""
    # ponytail: 開機掃一次，新加的檔要重開才送
    return {"/" + p.relative_to(STATIC).as_posix(): p for n in names for p in (STATIC / n).rglob("*")
            if p.suffix in (".js", ".css", ".webp") and p.is_file()
            and p.resolve().is_relative_to((STATIC / n).resolve())}  # 符號連結指到資料夾外的不送


ASSETS = assets("vendor", "fx", "img")  # 3D 介面（web-3d 線）和首頁照片
WEEK = "public, max-age=604800"  # 換版本靠網址：vendor 資料夾帶版號，shield.js 用 ?v=N


def cached(h, path):
    """ASSETS 的檔照 send() 送，只把 Cache-Control 換成快取一週；其他路徑不經過這裡，照舊 no-store。"""
    f = ASSETS.get(path)
    if not f:
        return False
    sh = h.send_header  # send() 不用動，它加的其他頭照樣有；只蓋這一次回應
    h.send_header = lambda k, v: sh(k, WEEK if k == "Cache-Control" else v)
    try:
        send(h, 200, f.read_bytes(), KINDS[f.suffix])
    finally:
        del h.send_header  # 同一條連線的下一個請求（keep-alive）要回到 no-store
    return True


def take(h, method):
    """認得的路徑就回應並回 True；其他交回 bot.py 自己處理。"""
    path = urllib.parse.urlsplit(h.path).path
    if method == "GET" and cached(h, path):
        return True
    f = PAGES.get(path) or kit(path)
    if method == "GET" and f:
        send(h, 200, f.read_bytes(), KINDS[f.suffix])
        return True
    if method == "POST" and path in APIS:
        APIS[path](h)
        return True
    return False


from web_app import photo  # noqa: E402,F401 人物照片頁，自己註冊 /photo 和 /api/photo
from web_app import bank  # noqa: E402,F401 擋轉帳頁 /bank 和 /api/bank 自己註冊進 PAGES、APIS（web-bank 線）
from web_app import check  # noqa: E402,F401 檢查一則訊息或網址頁 /check 和 /api/check 自己註冊（web-check 線）
from web_app import image  # noqa: E402,F401 問小幫手的加號 /api/image：對帳單或人物照片自己分流
