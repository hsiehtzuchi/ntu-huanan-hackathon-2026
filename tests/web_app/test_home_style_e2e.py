"""端對端：無頭 Chrome（2 倍螢幕、軟體 WebGL）開 fixtures/home_style_check.html，量真首頁在 320x568、390x844、1280x800 的樣式：
第 2 幕和第 6 幕字卡整張在導覽列和跳幕點下面、不出畫面底；跳幕點不壓字卡、手機上有底色；主要按鈕一種高度、
手機送出鍵和其他鍵一樣滿寬；大數字不大過 h2；手機首屏照片 2 倍螢幕拿 1344 寬那張。"""
import json
import re
import sys
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests" / "e2e"))
from test_elder_page import chrome, pytestmark  # noqa: E402,F401
from line_bot import bot  # noqa: E402
from web_app import app  # noqa: E402

PHONES = ("320x568", "390x844")


@pytest.fixture(scope="module")
def got():
    with pytest.MonkeyPatch.context() as m:
        m.setitem(app.PAGES, "/home_style_check.html", Path(__file__).parent / "fixtures" / "home_style_check.html")
        s = ThreadingHTTPServer(("127.0.0.1", 0), bot.handler("s3cret", bot.Api(token=None, base="http://127.0.0.1:9")))
        threading.Thread(target=s.serve_forever, daemon=True).start()
        try:
            dom = chrome("--dump-dom", "--virtual-time-budget=60000", "--window-size=1300,900", "--force-device-scale-factor=2",
                         "--use-angle=swiftshader", "--enable-unsafe-swiftshader",
                         f"http://127.0.0.1:{s.server_address[1]}/home_style_check.html").stdout
        finally:
            s.shutdown()
    m = re.search(r'<pre id="e2e">(.*?)</pre>', dom, re.S)
    assert m, dom[-2000:]
    return json.loads(m.group(1).replace("&quot;", '"').replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">"))


def overlap(a, b):
    return a["left"] < b["right"] and b["left"] < a["right"] and a["top"] < b["bottom"] and b["top"] < a["bottom"]


@pytest.mark.parametrize("size", PHONES)
def test_phone_cards_fit_between_nav_and_bottom(got, size):
    o = got[size]
    assert o["s3d"] is True, o
    for sel, s in o["scenes"].items():
        assert s["card"]["top"] >= s["nav"] and s["card"]["bottom"] <= s["vh"], (size, sel, s)  # 標題不躲到導覽列底下、不出畫面
        assert s["minFont"] >= 17 and s["minBtn"] >= 44, (size, sel, s)


@pytest.mark.parametrize("size", (*PHONES, "1280x800"))
def test_dots_never_cover_a_card(got, size):
    for sel, s in got[size]["scenes"].items():
        assert not overlap(s["dots"], s["card"]), (size, sel, s)


@pytest.mark.parametrize("size", PHONES)
def test_phone_dots_sit_on_a_backing(got, size):
    assert got[size]["dotsBg"] not in ("rgba(0, 0, 0, 0)", "transparent"), got[size]  # 捲過內文時點不糊在字上


@pytest.mark.parametrize("size", ("390x844", "1280x800"))
def test_buttons_share_one_height(got, size):
    o = got[size]
    assert len(set(o["primary"] + o["secondary"])) == 1, o


def test_phone_send_key_is_as_wide_as_other_keys(got):
    for size in PHONES:  # 其他鍵滿字卡寬，送出鍵滿輸入框寬（框本身滿字卡寬）
        assert got[size]["send"] == got[size]["row"] and got[size]["go"] - got[size]["send"] <= 20, got[size]


@pytest.mark.parametrize("size", (*PHONES, "1280x800"))
def test_big_numbers_not_bigger_than_h2(got, size):
    o = got[size]
    assert o["callNum"] <= o["h2"] and o["factNum"] <= o["h2"], o


def test_phone_hero_photo_is_sharp_on_2x(got):
    assert got["390x844"]["img"] == "hero_hands_1344.webp", got["390x844"]
