"""問小幫手的加號 POST /api/image：先當對帳單讀，不像就改查人物照片。judge_image 和照片檢查都換成假的，不連 AWS。"""
import http.client
import json
import logging
import sys
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from line_bot import bot  # noqa: E402
from web_app import app, image, photo, statement  # noqa: E402
from test_web_statement import BANNED, RED  # noqa: E402

CHECKED = {"light": "evidence", "label": "找到線索", "finding": "圖檔資訊寫著用 Midjourney 做的。",
           "reminder": "這欄可能是後來才寫上的，不能證明詐騙，先別照他說的做。",
           "checks": [{"name": "來源標記", "hit": False, "detail": "沒有來源標記。"}]}


@pytest.fixture
def site(monkeypatch):
    calls = []

    def fake_judge(data):
        calls.append("judge")
        return fake_judge.out

    def fake_photo(data):
        calls.append("photo")
        return fake_photo.out
    fake_judge.out, fake_photo.out = RED, CHECKED
    monkeypatch.setattr(bot, "judge_image", fake_judge)
    monkeypatch.setattr(photo, "result", fake_photo)
    monkeypatch.setattr(app, "_last", {})
    s = ThreadingHTTPServer(("127.0.0.1", 0), bot.handler("s3cret", bot.Api(token="fake-token", base="http://127.0.0.1:9")))
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{s.server_address[1]}", fake_judge, fake_photo, calls
    s.shutdown()


def post(url, data, query="", kind="image/jpeg"):
    r = urllib.request.Request(url + "/api/image" + query, data, {"Content-Type": kind})
    try:
        with urllib.request.urlopen(r, timeout=5) as res:
            return res.status, json.loads(res.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def test_statement_case_uses_statement_reply(site):
    url, _, _, calls = site
    code, out = post(url, b"img")
    assert code == 200 and calls == ["judge"]
    assert out == {"kind": "statement", **statement.reply(RED)} and out["title"].startswith("紅燈")
    assert not BANNED.search(json.dumps(out, ensure_ascii=False))


def test_not_a_statement_goes_to_photo_check(site):
    url, judge, _, calls = site
    judge.out = None
    code, out = post(url, b"img")
    assert code == 200 and calls == ["judge", "photo"]
    assert out["kind"] == "photo" and out["light"] == "yellow" and out["title"].startswith("黃燈")
    assert out["finding"] == CHECKED["finding"] and out["checks"] == CHECKED["checks"]


def test_photo_nothing_found_is_green_but_not_called_real(site):
    url, judge, ph, _ = site
    judge.out, ph.out = None, {**CHECKED, "light": "unclear"}
    out = post(url, b"img")[1]
    assert out["light"] == "green" and out["title"].startswith("綠燈") and "不代表" in out["title"]


def test_photo_unreadable_asks_again_without_light(site):
    url, judge, ph, _ = site
    judge.out, ph.out = None, {**CHECKED, "light": "unclear", "finding": "讀不出這張圖。", "checks": []}
    out = post(url, b"img")[1]
    assert out["kind"] == "photo" and out["light"] is None and "讀不出" in out["message"]


@pytest.mark.parametrize("light", ["unclear", "no_price", "no_engine"])
def test_unreadable_statement_asks_retake_with_photo_key(site, light):
    url, judge, _, calls = site
    judge.out = {"light": light}
    code, out = post(url, b"img")
    assert code == 200 and out["kind"] == "statement" and out["light"] is None and calls == ["judge"]
    assert "165" in out["message"] and "這是人物照片" in out["message"]
    assert out["quick"] == [{"label": "這是人物照片", "as": "photo"}]


def test_photo_key_skips_statement(site):
    url, _, _, calls = site
    code, out = post(url, b"img", "?as=photo")
    assert code == 200 and out["kind"] == "photo" and calls == ["photo"]


@pytest.mark.parametrize("path", ["/api/image?as=photo", "/api/statement", "/api/photo"])
def test_every_image_door_shares_one_rate_limit(site, monkeypatch, path):
    """評審 r_webA 第 2 件：換查詢參數或換路徑都不能另開一格，3 秒內同來源只算一張"""
    url, _, _, calls = site
    t = [100.0]
    monkeypatch.setattr(app, "clock", lambda: t[0])
    assert post(url, b"a")[0] == 200
    r = urllib.request.Request(url + path, b"b", {"Content-Type": "image/jpeg"})
    with pytest.raises(urllib.error.HTTPError) as e:
        urllib.request.urlopen(r, timeout=5)
    assert e.value.code == 429 and calls == ["judge"]
    t[0] += app.GAP + 0.1
    assert post(url, b"c", "?as=photo")[0] == 200


def test_too_big_413_before_reading(site):
    url, _, _, calls = site
    c = http.client.HTTPConnection(url.split("//")[1], timeout=5)
    c.putrequest("POST", "/api/image")
    c.putheader("Content-Type", "image/jpeg")
    c.putheader("Content-Length", str(statement.MAX_IMAGE + 1))
    c.endheaders()
    r = c.getresponse()
    assert r.status == 413 and "5 MB" in json.loads(r.read())["error"] and calls == []


def test_not_image_400(site):
    url, _, _, calls = site
    assert post(url, b"abc", kind="text/plain")[0] == 400 and calls == []


def test_too_fast_429(site, monkeypatch):
    url, _, _, calls = site
    t = [100.0]
    monkeypatch.setattr(app, "clock", lambda: t[0])
    assert post(url, b"a")[0] == 200
    code, out = post(url, b"b")
    assert code == 429 and "3 秒" in out["error"] and calls == ["judge"]
    t[0] += app.GAP + 0.1
    assert post(url, b"c")[0] == 200


def test_engine_error_friendly_503(site, monkeypatch):
    def boom(data):
        raise RuntimeError("壞了")
    monkeypatch.setattr(bot, "judge_image", boom)
    code, out = post(site[0], b"img")
    assert code == 503 and "165" in out["error"]


def test_log_only_kind_and_light(site, caplog):
    url, judge, _, _ = site
    caplog.set_level(logging.INFO)
    post(url, b"img")
    judge.out = None
    app._last.clear()
    post(url, b"img")
    logs = "\n".join(r.getMessage() for r in caplog.records)
    assert "kind=statement light=red" in logs and "kind=photo light=yellow" in logs
    assert "2330" not in logs and "Midjourney" not in logs


def test_photo_reply_never_red():
    assert "red" not in image.PHOTO_LIGHT.values()
