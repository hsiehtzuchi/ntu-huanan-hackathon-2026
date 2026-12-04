"""網站入口：bot.py 同一個埠出首頁、問小幫手和 /api/ask。大腦用假的，不連 AWS。"""
import json
import logging
import re
import sys
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from cs_brain import brain  # noqa: E402
from line_bot import bot  # noqa: E402
from web_app import app  # noqa: E402

BANNED = re.compile(r"示範|模擬|乾跑|假資料|demo|測試模式|127\.0\.0\.1|localhost", re.I)
SECRET_TEXT = "我的電話 0912345678，華南有哪些防詐服務"
ASKED = "華南有哪些防詐服務"  # 規則沒中、交大腦的一句


def fake_answer(text, uid="web", private=True, allow_model=True, **kw):
    fake_answer.calls.append((text, uid, private, allow_model))
    return {"text": "黃燈　有地方怪怪的，先查證\n為什麼：x\n下一步：y\n回答\n來源：https://165.npa.gov.tw/", "light": "yellow", "category": "投資詐騙", "why": "", "next": "", "answer": "回答",
            "sources": [{"title": "165", "url": "https://165.npa.gov.tw/", "fetched": ""}],
            "quick": [], "desk": False, "via": "model", "ms": 1}


@pytest.fixture
def site(monkeypatch):
    fake_answer.calls = []
    monkeypatch.setattr(brain, "answer", fake_answer)
    monkeypatch.setattr(app, "_last", {})
    monkeypatch.setattr(bot, "_brain_last", {})
    monkeypatch.delenv("LINE_BRAIN", raising=False)  # conftest 關掉大腦；網站問的要走到大腦（假的）
    servers = []

    def start(token=None):
        s = ThreadingHTTPServer(("127.0.0.1", 0), bot.handler("s3cret", bot.Api(token=token, base="http://127.0.0.1:9")))
        threading.Thread(target=s.serve_forever, daemon=True).start()
        servers.append(s)
        return f"http://127.0.0.1:{s.server_address[1]}"
    yield start
    for s in servers:
        s.shutdown()


def req(url, data=None, headers=None):
    body = data if data is None or isinstance(data, bytes) else json.dumps(data).encode()
    r = urllib.request.Request(url, body, {"Content-Type": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(r, timeout=5) as res:
            return res.status, res.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


@pytest.mark.parametrize("token", [None, "fake-token"])
def test_home_and_ask_pages_served_live_and_dry(site, token):
    url = site(token)
    for path, must in (("/", "在網站上問"), ("/ask", "/api/ask")):
        code, page = req(url + path)
        assert code == 200 and must in page.decode()
    assert req(url + "/line_qr.svg")[0] == 404  # 12/04 LINE 取消（PR #14），加好友條碼拿掉了


def test_home_links_line_and_ask():
    page = (app.STATIC / "home.html").read_text(encoding="utf-8")
    assert "line.me" not in page and 'href="/ask"' in page  # 12/04 使用者取消 LINE 機器人
    for name in ("檢查一則訊息", "對帳單截圖", "人物照片"):
        assert name in page


def test_product_pages_have_no_banned_words():
    for f in ("home.html", "ask.html"):
        assert not BANNED.search((app.STATIC / f).read_text(encoding="utf-8")), f


def test_ask_calls_same_brain_private_with_model(site):
    url = site("fake-token")
    code, out = req(url + "/api/ask", {"text": ASKED, "uid": "abc"})
    assert code == 200 and json.loads(out)["light"] == "yellow" and json.loads(out)["via"] == "model"
    assert fake_answer.calls == [(ASKED, "web:abc", True, True)]


def test_ask_rate_limited_per_source_three_seconds(site, monkeypatch):
    url, t = site(), [100.0]
    monkeypatch.setattr(app, "clock", lambda: t[0])
    assert req(url + "/api/ask", {"text": ASKED, "uid": "a"})[0] == 200
    t[0] += 1
    assert req(url + "/api/ask", {"text": ASKED, "uid": "b"})[0] == 429
    assert req(url + "/api/ask", {"text": ASKED, "uid": "c"}, {"X-Forwarded-For": "1.2.3.4"})[0] == 200  # 別的來源不受影響
    t[0] += 2.1
    assert req(url + "/api/ask", {"text": ASKED, "uid": "d"})[0] == 200
    assert len(fake_answer.calls) == 3


@pytest.mark.parametrize("body", [b"", b"not json", b'["x"]', b'{"text": ""}', b'{"text": 3}'])
def test_ask_rejects_bad_body(site, body):
    assert req(site() + "/api/ask", body)[0] == 400
    assert fake_answer.calls == []


def test_ask_rejects_too_long(site):
    assert req(site() + "/api/ask", {"text": "字" * 5000})[0] == 413


def test_ask_lists_each_source_url_once(site, monkeypatch):
    s = "回答\n來源：https://165.npa.gov.tw/\n來源：https://165.npa.gov.tw/\n來源：https://www.hncb.com.tw/"
    monkeypatch.setattr(brain, "answer", lambda *a, **k: {**fake_answer(*a, **k), "text": s, "light": None})
    code, out = req(site() + "/api/ask", {"text": ASKED})
    assert [x["url"] for x in json.loads(out)["sources"]] == ["https://165.npa.gov.tw/", "https://www.hncb.com.tw/"]


def test_ask_brain_error_gives_friendly_503(site, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("壞了")
    monkeypatch.setattr(brain, "answer", boom)
    code, out = req(site() + "/api/ask", {"text": ASKED})
    assert code == 503 and "165" in json.loads(out)["error"]


def test_log_has_kind_and_light_but_never_text(site, caplog):
    caplog.set_level(logging.INFO)
    req(site() + "/api/ask", {"text": SECRET_TEXT})
    logs = "\n".join(r.getMessage() for r in caplog.records)
    assert "kind=ask" in logs and "light=yellow" in logs
    assert "0912345678" not in logs and "老師" not in logs


def test_line_paths_still_work(site):
    url = site("fake-token")
    assert req(url + "/webhook", b"{}", {"X-Line-Signature": "bad"})[0] == 401
    assert req(url + "/guard.html")[0] == 200
    assert req(url + "/nope")[0] == 404


def test_kit_assets_served_and_cannot_escape(site):
    """共用設計系統放 static/kit/，五頁都從 /kit/ 拿；路徑跳不出 kit 資料夾。"""
    url = site()
    for path, kind in (("/kit/system.css", "text/css"), ("/kit/motion/motion.js", "text/javascript"), ("/kit/site.css", "text/css")):
        r = urllib.request.urlopen(url + path, timeout=5)
        assert r.status == 200 and r.headers["Content-Type"].startswith(kind) and r.read()
    for bad in ("/kit/../app.py", "/kit/%2e%2e/app.py", "/kit/nope.css", "/kit/"):
        assert req(url + bad)[0] == 404, bad


def test_img_webp_served_cached_a_week_and_cannot_escape(site):
    """首頁照片放 static/img/，兩種寬都回 image/webp、快取一週；路徑跳不出去，沒登記的副檔名不送。"""
    url = site()
    for path in ("/img/hero_hands_1344.webp", "/img/hero_hands_720.webp"):
        r = urllib.request.urlopen(url + path, timeout=5)
        assert r.status == 200 and r.headers["Content-Type"] == "image/webp" and r.read()[:4] == b"RIFF", path
        assert r.headers["Cache-Control"] == "public, max-age=604800", path
    for bad in ("/img/../app.py", "/img/%2e%2e/app.py", "/img/nope.webp", "/img/", "/img/hero_hands_1344.png",
                "/img/hero_hands_1344.webp.bak"):
        assert req(url + bad)[0] == 404, bad


def test_assets_skip_symlink_pointing_outside(tmp_path, monkeypatch):
    """static/img 裡的符號連結指到資料夾外，就算副檔名是 .webp 也不登記（Bedrock Codex 12/04 審查）。"""
    (tmp_path / "img").mkdir()
    (tmp_path / "img" / "ok.webp").write_bytes(b"RIFF")
    secret = tmp_path / "secret.txt"
    secret.write_text("x")
    (tmp_path / "img" / "leak.webp").symlink_to(secret)
    monkeypatch.setattr(app, "STATIC", tmp_path)
    assert list(app.assets("img")) == ["/img/ok.webp"]


def test_source_takes_last_forwarded_for_so_it_cannot_be_faked():
    """Funnel 把真的來源加在最後；前面的值是使用者自己可以亂填的。"""
    class H:
        client_address = ("127.0.0.1", 1)
        headers = {"X-Forwarded-For": "9.9.9.9, 5.6.7.8"}
    assert app.source(H) == "5.6.7.8"
    H.headers = {}
    assert app.source(H) == "127.0.0.1"


def test_headings_have_no_punctuation():
    """大標和小節標題不放標點（12/04 使用者：大標題不要有標點符號）；換行用 <br>。"""
    import html as _html
    bad = []
    for f in sorted((ROOT / "src" / "web_app" / "static").glob("*.html")):
        for m in re.finditer(r"<h([12])\b[^>]*>(.*?)</h\1>", f.read_text(encoding="utf-8"), re.S):
            text = _html.unescape(re.sub(r"<[^>]+>", "", m.group(2))).strip()
            if re.search(r"[，。、！？：；,.!?:;]", text):
                bad.append(f"{f.name}: {text}")
    assert not bad, bad
