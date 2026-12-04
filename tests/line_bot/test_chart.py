"""線圖：報酬誇大對 0050、提到台股回收盤加線圖、紅燈對帳單區間圖。不連網，抓價換假資料。"""
import io
import struct
from datetime import date, timedelta

import pytest

from test_bot import GROUP, NOW, ROOT, bot, ev, image, text

from line_bot import chart

BASE = "https://bot.example"


def rows(n=30):
    d0 = date(2026, 11, 1)
    return [(d0 + timedelta(i), 1010.0 + i, 990.0 + i, 1000.0 + i) for i in range(n)]


@pytest.fixture
def on(monkeypatch):
    monkeypatch.delenv("LINE_CHART", raising=False)
    monkeypatch.setattr(chart, "year_0050", lambda: [(date(2025, 12, 1) + timedelta(i), 100 + i * .1) for i in range(250)])
    monkeypatch.setattr(chart, "daily", lambda code, today=None: rows())
    monkeypatch.setattr(chart.urllib.request, "urlopen", lambda *a, **k: pytest.fail("測試不准連網"))
    chart._said.clear()


def run(events, base=BASE, contents=None):
    api, g = bot.Api(token=None), bot.Guard()
    g.base = base
    api.contents.update(contents or {})
    bot.handle({"events": events}, api, lambda: NOW, g)
    return [m for _, p in api.sent for m in p["messages"]]


def png_size(url):
    data = chart.get(url.removeprefix(BASE))
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    w, h = struct.unpack(">II", data[16:24])
    assert 600 <= w <= 2000 and 400 <= h <= 2000
    return w, h


def images(ms):
    return [m for m in ms if m["type"] == "image"]


@pytest.mark.parametrize("src", [GROUP, {"type": "user", "userId": "Ugrandma"}])
def test_claim_sends_chart(on, src):
    ms = run([text("我上個月獲利200%") | {"source": src}])
    assert any("一年會變" in (m.get("text") or "") for m in ms)
    (img,), = [images(ms)]
    assert img["originalContentUrl"].startswith(BASE + "/chart/") and img["previewImageUrl"] == img["originalContentUrl"]
    png_size(img["originalContentUrl"])


def test_claim_no_base_text_only(on):
    ms = run([text("我上個月獲利200%")], base="")
    assert ms and not images(ms)


def test_stock_quote_group_once_per_10min(on):
    ms = run([text("台積電最近好猛喔")])
    assert "收盤" in ms[0]["text"] and "1,029" in ms[0]["text"] and "最高 1,039" in ms[0]["text"]
    png_size(images(ms)[0]["originalContentUrl"])
    assert run([text("2330 又漲了")]) == []  # 同一群組同一檔 10 分鐘內不再回
    assert run([text("今天天氣真好，吃飽沒")]) == []


def test_stock_quote_private_and_fetch_fail(on, monkeypatch):
    me = {"source": {"type": "user", "userId": "Ugrandma"}}
    assert any("收盤" in (m.get("text") or "") for m in run([text("鴻海可以買嗎") | me]))

    def boom(code, today=None):
        raise OSError("timeout")
    monkeypatch.setattr(chart, "daily", boom)
    chart._said.clear()
    assert run([text("聯發科怎麼樣")]) == []  # 抓不到就不回、不出錯


def test_year_like_number_not_stock():
    assert not chart.STOCK_RE.search("2002 年我在台北") and chart.STOCK_RE.search("中鋼")
    assert not chart.STOCK_RE.search("成交價 2,330 元")


def test_red_statement_has_range_chart_max_5(on):
    ms = run([image()], contents={"img1": (ROOT / "demo/cases/fake_statement_01.png").read_bytes()})
    assert len(ms) <= 5 and any("紅燈" in (m.get("text") or "") for m in ms)
    (img,) = images(ms)
    png_size(img["originalContentUrl"])


def test_range_png_marks_outside():
    t = [{"code": "2330", "date": "2025-11-05", "side": "buy", "price": 1300.0, "low": 1450.0, "high": 1480.0, "ok": False}]
    from PIL import Image
    assert Image.open(io.BytesIO(chart.range_png(t))).size[0] > 600
    assert chart.range_png([{"ok": None}]) is None


def test_chart_route_serves_png(on):
    img = chart.keep(chart.range_png([{"code": "2330", "date": "2025-11-05", "side": "sell", "price": 1500.0,
                                       "low": 1450.0, "high": 1480.0, "ok": False}]), BASE, NOW)
    assert chart.get(img["originalContentUrl"].removeprefix(BASE))[:4] == b"\x89PNG"
    assert chart.get("/chart/nope.png") is None


def test_plot_import_failure_keeps_text(monkeypatch):
    """12/04 審查第 3 條：畫圖套件壞了只是不附圖，不讓 webhook 出錯。"""
    def boom():
        raise ImportError("matplotlib")
    monkeypatch.setattr(chart, "_plt", boom)
    monkeypatch.delenv("LINE_CHART", raising=False)
    monkeypatch.setattr(chart, "daily", lambda code, today=None: [])  # 不准連網
    assert chart.extras("台積電", None, {"light": "red", "trades": [{"ok": False, "price": 1, "low": 2, "high": 3,
                                                                  "date": "2026-11-05", "code": "2330", "side": "buy"}]},
                        "C1", True, "https://b.example", 0.0) == []
