"""防詐小幫手網站：和 LINE 機器人同一個程式、同一個埠。bot.py 每個 GET、POST 先問 take()，這裡認得的路徑就接走。

首頁 /、問小幫手 /ask、POST /api/ask 叫 cs_brain.brain.answer，和 LINE 一對一同一個大腦。
不存使用者送來的內容；log 只記種類和燈號。
"""
import json
import logging
import threading
import time
import urllib.parse
from pathlib import Path

STATIC = Path(__file__).resolve().parent / "static"
PAGES = {"/": STATIC / "home.html", "/ask": STATIC / "ask.html", "/line_qr.svg": STATIC / "line_qr.svg"}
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
    try:
        n = int(h.headers.get("Content-Length") or 0)
    except ValueError:
        n = 0
    if n > MAX_TEXT_BODY:
        return 413, "訊息太長了，請分段貼"
    try:
        d = json.loads(h.rfile.read(n)) if n > 0 else None
    except ValueError:
        d = None
    text = d.get("text") if isinstance(d, dict) else None
    if not isinstance(text, str) or not text.strip():
        return 400, "請先打字或貼上訊息"
    return text, "web:" + str(d.get("uid") or "")[:40]


def ask(h):
    text, uid = read_text(h)
    if isinstance(text, int):
        return send(h, text, {"error": uid})
    if too_fast(source(h)):
        return send(h, 429, {"error": "送太快了，等 3 秒再送一次"})
    try:
        from cs_brain import brain  # 用到才載入，bot.py 本身不碰模型
        r = brain.answer(text, uid=uid, private=True, allow_model=True)
    except Exception:  # noqa: BLE001 大腦壞了照樣回一句看得懂的
        log.info("web kind=ask light=error")
        return send(h, 503, {"error": BUSY})
    log.info("web kind=ask light=%s via=%s", r.get("light") or "none", r.get("via"))
    seen = set()  # 同一網址只列一次出處（大腦那邊 line-bot 也去重，網頁端再保一次）
    r = {**r, "sources": [x for x in r.get("sources") or [] if not (x.get("url") in seen or seen.add(x.get("url")))]}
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
