"""人物照片頁 /photo 和 POST /api/photo：bot.py 同一個埠，讀圖引擎是本機的 photo_check，照片庫用測試自己的，不連 AWS。"""
import io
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
from PIL import Image, PngImagePlugin

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from line_bot import bot  # noqa: E402
from photo_check import check as C  # noqa: E402
from web_app import app  # noqa: E402

BANNED = re.compile(r"示範|模擬|乾跑|假資料|demo|測試模式|127\.0\.0\.1|localhost|偵測模型", re.I)


def png(software=None, seed=1):
    """有紋路的小圖，太單調的圖照片庫不比；software 寫進 PNG 文字欄位。"""
    im = Image.effect_noise((64, 64), 40 + seed).convert("RGB")
    info = PngImagePlugin.PngInfo()
    if software:
        info.add_text("Software", software)
    buf = io.BytesIO()
    im.save(buf, "PNG", pnginfo=info)
    return buf.getvalue()


@pytest.fixture
def site(monkeypatch):
    monkeypatch.setattr(app, "_last", {})
    monkeypatch.setattr(C, "load_library", lambda: [])
    s = ThreadingHTTPServer(("127.0.0.1", 0), bot.handler("s3cret", bot.Api(token="fake-token", base="http://127.0.0.1:9")))
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{s.server_address[1]}"
    s.shutdown()


def post(url, data, headers=None):
    r = urllib.request.Request(url + "/api/photo", data, {"Content-Type": "image/png", **(headers or {})})
    try:
        with urllib.request.urlopen(r, timeout=10) as res:
            return res.status, json.loads(res.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def test_photo_page_served_and_clean(site):
    with urllib.request.urlopen(site + "/photo", timeout=5) as res:
        page = res.read().decode()
    assert res.status == 200 and "/api/photo" in page and 'type="file"' in page
    assert not BANNED.search(page)


def test_page_built_as_nav_sections_footer_with_hua_nan_line():
    """設計檢查要的骨架：header.nav、main 裡每段一個 .wrap；第一段只有 h1 和選照片；結果段有華南客服。"""
    page = (app.STATIC / "photo.html").read_text(encoding="utf-8")
    main = page.split("<main>")[1].split("</main>")[0]
    assert '<header class="nav">' in page and 'class="hero-text"' in page and '<button class="btn btn--primary pick"' in page
    assert main.count("<section") == main.count('<div class="wrap">') >= 2
    assert 'href="tel:0221810101"' in page and '/kit/system.css' in page  # [hidden] 由 kit 給


def test_ai_tool_in_file_gives_evidence_with_three_checks(site):
    code, r = post(site, png("Midjourney 6"))
    assert code == 200 and r["light"] == "evidence" and r["label"] == "找到線索"
    assert "Midjourney" in r["finding"] and r["reminder"] and "scope" not in r and "reasons" not in r
    assert [c["name"] for c in r["checks"]] == ["來源標記", "圖檔資訊", "詐騙照片庫"]
    assert r["checks"][1]["hit"] is True and r["checks"][1]["detail"] == ""  # 發現只在結果卡講一次
    assert not BANNED.search(json.dumps(r, ensure_ascii=False))


def test_plain_photo_unclear_and_never_mentions_model(site):
    code, r = post(site, png())
    assert code == 200 and r["light"] == "unclear" and r["label"] == "看不出來"
    assert len(r["checks"]) == 3 and r["finding"] and r["reminder"]
    assert not BANNED.search(json.dumps(r, ensure_ascii=False))


def test_known_photo_library_hit_names_accounts(site, monkeypatch):
    data = png(seed=7)
    entry = {"hash": C.dhash(data), "vhash": C.vhash(data), "accounts": ["林老師", "陳分析師"]}
    monkeypatch.setattr(C, "load_library", lambda: [entry])
    code, r = post(site, data)
    assert code == 200 and r["light"] == "evidence" and r["checks"][2]["hit"] is True
    assert "林老師" in r["finding"] and r["checks"][2]["detail"] == "" and not BANNED.search(json.dumps(r, ensure_ascii=False))


def test_not_an_image_says_not_checked(site):
    code, r = post(site, b"hello")
    assert code == 200 and r["label"] == "沒檢查" and r["checks"] == [] and "讀不出" in r["finding"]


def test_empty_and_too_big_rejected_without_reading(site, monkeypatch):
    code, r = post(site, b"")
    assert code == 400 and r["error"]
    monkeypatch.setattr(C, "MAX_BYTES", 10)
    code, r = post(site, png())
    assert code == 413 and r["label"] == "沒檢查" and "太大" in r["finding"]


def shared(a, b, n=8):
    """a 和 b 有沒有 n 個字以上相同的片段。"""
    return any(a[i:i + n] in b for i in range(len(a) - n + 1))


@pytest.mark.parametrize("case", ["ai", "stolen", "like"])
def test_evidence_reminder_only_says_what_to_do(site, monkeypatch, case):
    """有證據時發現句講事實，提醒句只講接下來怎麼做，不再把發現重講一次。"""
    data = png("Midjourney 6") if case == "ai" else png(seed=7)
    names = {"stolen": ["林老師", "陳分析師"], "like": ["林老師"]}.get(case)
    if names:
        monkeypatch.setattr(C, "load_library", lambda: [{"hash": C.dhash(data), "vhash": C.vhash(data), "accounts": names}])
    code, r = post(site, data)
    assert code == 200 and r["light"] == "evidence"
    assert not shared(r["reminder"], r["finding"]), (r["finding"], r["reminder"])
    assert "先別照他說的做" in r["reminder"] and "不能證明" in r["reminder"]


def test_too_big_without_browser_gets_413_not_reset(site):
    """繞過前端直接送 21 MB：伺服器要回得出 413 那句話，不能讓對方只看到連線被切斷。"""
    code, r = post(site, b"\0" * (21 * 1024 * 1024))
    assert code == 413 and "太大" in r["finding"]


def test_second_photo_within_gap_is_slowed(site):
    assert post(site, png())[0] == 200
    code, r = post(site, png())
    assert code == 429 and "秒" in r["error"]


def test_engine_crash_gives_plain_message(site, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("壞了")
    monkeypatch.setattr(C, "check", boom)
    code, r = post(site, png())
    assert code == 503 and "165" in r["error"]


def test_log_has_light_only_not_photo(site, caplog):
    with caplog.at_level(logging.INFO, logger="web"):
        post(site, png("Midjourney 6"))
    assert "kind=photo light=evidence" in caplog.text and "Midjourney" not in caplog.text


def test_labels_and_not_checked_sentences_plain(site, monkeypatch):
    """評審第 3 輪第 2 件：燈號不寫有證據；沒檢查先講換原圖，提到截圖就同一句講明會少查；前端太大那句也一樣。"""
    _, ai = post(site, png("Midjourney 6"))
    assert "證據" not in ai["label"]
    _, bad = post(site, b"hello", {"X-Forwarded-For": "1"})
    monkeypatch.setattr(C, "MAX_BYTES", 10)
    _, big = post(site, png(), {"X-Forwarded-For": "2"})
    page = (app.STATIC / "photo.html").read_text(encoding="utf-8")
    front = [x for x in re.findall(r"say\('([^']*)'\)", page) if "20 MB" in x]
    assert front, "前端太大那句不見了"
    for text in [bad["reminder"], big["reminder"], *front]:
        assert "原圖" in text and "再傳" not in text, text
        for part in re.split(r"[。；]", text):
            assert "截圖" not in part or "少查" in part, part
