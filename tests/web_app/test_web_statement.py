"""對帳單截圖頁 /statement 和 POST /api/statement：讀圖用假的 judge_image，不連 AWS、不連證交所。"""
import http.client
import json
import logging
import sys
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import re

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from line_bot import bot  # noqa: E402
from web_app import app, statement  # noqa: E402

BANNED = re.compile(r"示範|模擬|乾跑|假資料|demo|測試模式|127\.0\.0\.1|localhost", re.I)
RED = {"light": "red", "reasons": ["2330 在 11/5 最低 1,455、最高 1,485，1,440 買不到", "先停下來，不要急著匯款"],
       "money_line": "這筆錢匯過去，很可能拿不回來",
       "trades": [{"code": "2330", "date": "2025-11-05", "side": "buy", "price": 1440.0, "low": 1455.0, "high": 1485.0,
                   "ok": False, "say": "那天最便宜 1,455、最貴 1,485，1,440 根本成交不了"},
                  {"code": "9999", "date": "2025-11-06", "side": "sell", "price": 10.0, "ok": None, "say": "查不到證交所行情"}],
       "sources": {"trades": "這張示範圖的欄位是事先讀好的"}}


@pytest.fixture
def site(monkeypatch):
    seen = []

    def fake_judge(data):
        seen.append(data)
        return fake_judge.out
    fake_judge.out = RED
    monkeypatch.setattr(bot, "judge_image", fake_judge)
    monkeypatch.setattr(app, "_last", {})
    s = ThreadingHTTPServer(("127.0.0.1", 0), bot.handler("s3cret", bot.Api(token="fake-token", base="http://127.0.0.1:9")))
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{s.server_address[1]}", fake_judge, seen
    s.shutdown()


def post(url, data, kind="image/png"):
    r = urllib.request.Request(url + "/api/statement", data, {"Content-Type": kind})
    try:
        with urllib.request.urlopen(r, timeout=5) as res:
            return res.status, json.loads(res.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def test_page_served_and_clean(site):
    with urllib.request.urlopen(site[0] + "/statement", timeout=5) as r:
        page = r.read().decode()
    assert r.status == 200 and "/api/statement" in page and 'type="file"' in page
    assert not BANNED.search(page)


def test_red_statement_gives_light_reasons_and_trades(site):
    url, judge, seen = site
    code, out = post(url, b"\x89PNG fake")
    assert code == 200 and seen == [b"\x89PNG fake"]
    assert out["light"] == "red" and out["title"].startswith("紅燈")
    assert out["reasons"][0] == "下面紅字那 1 筆，那天根本買不到" and out["money"] == RED["money_line"]
    t = out["trades"][0]
    assert (t["name"], t["day"], t["side"], t["price"], t["range"], t["ok"]) == ("台積電", "11/5", "買進", "1,440", "1,455 到 1,485", False)
    assert out["trades"][1]["range"] == "" and out["trades"][1]["ok"] is None
    assert not BANNED.search(json.dumps(out, ensure_ascii=False))  # 快取圖的來源字不外露


@pytest.mark.parametrize("got,word", [(None, "看不清楚"), ({"light": "unclear"}, "看不清楚"),
                                      ({"light": "no_price"}, "查不到證交所"), ({"light": "no_engine"}, "讀不了")])
def test_unreadable_says_why_without_light(site, got, word):
    url, judge, _ = site
    judge.out = got
    code, out = post(url, b"img")
    assert code == 200 and out["light"] is None and word in out["message"] and "165" in out["message"]


def test_too_big_rejected_before_reading(site):
    url, _, seen = site
    c = http.client.HTTPConnection(url.split("//")[1], timeout=5)  # 只送標頭：伺服器不讀本文就回絕
    c.putrequest("POST", "/api/statement")
    c.putheader("Content-Type", "image/png")
    c.putheader("Content-Length", str(statement.MAX_IMAGE + 1))
    c.endheaders()
    r = c.getresponse()
    assert r.status == 413 and "5 MB" in json.loads(r.read())["error"] and seen == []


@pytest.mark.parametrize("data,kind", [(b"", "image/png"), (b"abc", "text/plain")])
def test_empty_or_not_image_rejected(site, data, kind):
    url, _, seen = site
    assert post(url, data, kind)[0] == 400 and seen == []


def test_rate_limit_separate_from_ask(site, monkeypatch):
    url, _, seen = site
    t = [100.0]
    monkeypatch.setattr(app, "clock", lambda: t[0])
    app.too_fast("127.0.0.1")  # 剛問過小幫手，傳圖不受影響
    assert post(url, b"a")[0] == 200
    assert post(url, b"b")[0] == 429
    t[0] += app.GAP + 0.1
    assert post(url, b"c")[0] == 200 and len(seen) == 2


def test_engine_error_friendly(site, monkeypatch):
    def boom(data):
        raise RuntimeError("壞了")
    monkeypatch.setattr(bot, "judge_image", boom)
    code, out = post(site[0], b"img")
    assert code == 503 and "165" in out["error"]


def test_log_only_kind_and_light(site, caplog):
    caplog.set_level(logging.INFO)
    post(site[0], b"img")
    logs = "\n".join(r.getMessage() for r in caplog.records)
    assert "kind=statement light=red" in logs and "2330" not in logs and "1,440" not in logs


def cached(name):
    return statement.reply(bot.judge_image((ROOT / "demo" / "cases" / f"{name}.png").read_bytes()))


def test_red_reasons_point_at_rows_instead_of_repeating_them():
    out = cached("fake_statement_01")
    assert out["reasons"][:2] == ["下面紅字那 1 筆，那天根本買不到", "另外 2 筆買進，剛好都買在當天最低價附近，太巧了"]
    assert not any("1,440" in r or "最高 1,485" in r for r in out["reasons"])  # 數字只在下面每一筆
    assert [t["got"] for t in out["trades"] if t["side"] == "買進"] == ["買不到", "買在最低", "買在最低"]


def test_green_title_does_not_read_as_safe():
    out = cached("fake_statement_ok_01")
    assert out["title"] == "綠燈　價格對得上，不代表可以匯款"
    assert all(t["got"] == "對得上" for t in out["trades"])
    assert out["reasons"][0] == "只確認價格在當天成交範圍內，不能證明這些交易真的發生過"  # 評審第 2 輪第 3 件 c


def test_page_has_huanan_desk_and_transfer_guard():
    page = (ROOT / "src" / "web_app" / "static" / "statement.html").read_text(encoding="utf-8")
    assert 'href="tel:0221810101"' in page and "華南客服" in page and 'href="/bank"' in page
    site = (ROOT / "src" / "web_app" / "static" / "kit" / "site.css").read_text(encoding="utf-8")
    assert ".src { margin-top: var(--s-2); font-size: 17px" in site and "13px" not in page  # 出處那行給長輩看，風格規格全站最小 17 px


def test_two_phone_buttons_say_which_to_call():
    page = (ROOT / "src" / "web_app" / "static" / "statement.html").read_text(encoding="utf-8")
    assert re.search(r'href="tel:165"[^>]*>[^<]*反詐騙專線', page)
    assert re.search(r'href="tel:0221810101"[^>]*>[^<]*問帳戶[^<]*止付', page)
