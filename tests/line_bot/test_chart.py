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


# 12/04 審查：webhook 只讀快取不連網，背景抓；同一網址同時只抓一次；過期抓壞用舊的；當天的圖只畫一次
TWSE = {"stat": "OK", "data": [["115/12/01", "", "", "", "1,010", "990", "1,000"], ["115/12/02", "", "", "", "1,020", "995", "1,015"]]}


@pytest.fixture
def net(monkeypatch):
    """假 urlopen：記下每次呼叫，gate 沒開就一直等，模擬證交所很慢。"""
    import json
    import threading
    monkeypatch.delenv("LINE_CHART", raising=False)
    for d in (chart._cache, chart._said, chart._tok, chart._busy):
        d.clear()
    calls, gate = [], threading.Event()
    box = {"fail": False}

    def fake(req, timeout=None):
        calls.append(req.full_url)
        assert gate.wait(5)
        if box["fail"]:
            raise OSError("timeout")
        return io.BytesIO(json.dumps(TWSE).encode())
    monkeypatch.setattr(chart.urllib.request, "urlopen", fake)
    return calls, gate, box


def settle(calls, n):
    import time
    end = time.time() + 5
    while (len(calls) < n or chart._busy) and time.time() < end:
        time.sleep(.01)
    assert len(calls) >= n and not chart._busy


def test_cold_cache_returns_now_then_background_fills(net):
    import time
    calls, gate, _ = net
    t0 = time.time()
    assert chart.quote("台積電", "U1", False, "", NOW) == []  # 快取空：立刻回，不等網路
    assert time.time() - t0 < .5 and all(u not in chart._cache for u in calls)
    gate.set()
    settle(calls, 2)
    (msg,) = chart.quote("台積電", "U1", False, "", NOW)
    assert "1,015" in msg["text"] and "最高 1,020" in msg["text"]


def test_same_url_fetched_once_concurrently(net):
    import threading
    calls, gate, _ = net
    url = chart._urls("2330", date(2026, 12, 4))[1]
    ts = [threading.Thread(target=chart._fetch, args=(url,)) for _ in range(5)]
    for t in ts:
        t.start()
    import time
    end = time.time() + 5
    while not calls and time.time() < end:
        time.sleep(.01)
    for t in ts[1:]:
        t.join(.2)  # 第一條還卡在 gate，其他四條看到在抓就走
    gate.set()
    for t in ts:
        t.join(5)
    assert calls == [url] and url in chart._cache


def test_stale_and_fetch_fails_keeps_old(net, monkeypatch):
    calls, gate, box = net
    box["fail"] = True
    gate.set()
    for u in chart._urls("2330", date.today()):
        chart._cache[u] = (0.0, TWSE)  # 很久以前抓的
    assert chart.daily("2330")[-1][3] == 1015.0  # 過期照回舊的，同時背景去抓
    settle(calls, 2)
    assert chart.daily("2330")[-1][3] == 1015.0 and all(chart._cache[u][0] == 0.0 for u in calls)


def test_same_day_chart_drawn_once(on, monkeypatch):
    n = []
    real = chart.quote_png
    monkeypatch.setattr(chart, "quote_png", lambda code, rows: n.append(code) or real(code, rows))
    chart._tok.clear()
    a = chart.quote("鴻海", "U1", False, BASE, NOW)[1]
    b = chart.quote("鴻海", "U1", False, BASE, NOW + 3600)[1]
    assert n == ["2317"] and a == b
    png_size(a["originalContentUrl"])
    c = chart.quote("鴻海", "U1", False, BASE, NOW + 86400 * 2)[1]  # 隔天失效，重畫
    assert n == ["2317", "2317"] and c != a


def test_warm_round_fetches_all_and_draws(net, monkeypatch):
    calls, gate, _ = net
    gate.set()
    gaps, drawn = [], []
    monkeypatch.setattr(chart.time, "sleep", gaps.append)
    monkeypatch.setattr(chart, "quote_png", lambda code, rows: drawn.append(code) or b"png")
    chart._round(.3)
    assert len(calls) == 2 * len(chart.STOCKS) + 1 and gaps == [.3] * len(calls)  # 每檔兩個月加 0050 一年，每次隔 0.3 秒
    assert sorted(drawn) == sorted(chart.STOCKS) and len(chart._tok) == len(chart.STOCKS)
    monkeypatch.setenv("LINE_CHART", "0")
    assert chart.warm() is None  # 測試和 LINE_CHART=0 不開預抓
