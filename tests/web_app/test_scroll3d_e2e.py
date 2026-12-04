"""端對端：無頭 Chrome 開 fixtures/scroll3d_check.html。純函式（捲動進度換成第幾幕、阻尼、每幕進度）；
真的首頁在有 WebGL 時開成舞台、點右側點捲到那一幕、停下後不再排動畫幀、Tab 到鍵會捲過去；
沒有 WebGL 和要減少動態時拿掉 canvas，排成一般頁面、沒有大片空白。"""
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

GL = ("--use-angle=swiftshader", "--enable-unsafe-swiftshader")  # 無頭 Chrome 用軟體 WebGL


@pytest.fixture(scope="module")
def site():
    with pytest.MonkeyPatch.context() as m:
        m.setitem(app.PAGES, "/scroll3d_check.html", Path(__file__).parent / "fixtures" / "scroll3d_check.html")
        s = ThreadingHTTPServer(("127.0.0.1", 0), bot.handler("s3cret", bot.Api(token=None, base="http://127.0.0.1:9")))
        threading.Thread(target=s.serve_forever, daemon=True).start()
        yield f"http://127.0.0.1:{s.server_address[1]}"
        s.shutdown()


def check(site, *flags, mode="home", budget=60000):
    dom = chrome("--dump-dom", f"--virtual-time-budget={budget}", "--window-size=1300,900", *flags,
                 f"{site}/scroll3d_check.html?{mode}").stdout
    m = re.search(r'<pre id="e2e">(.*?)</pre>', dom, re.S)
    assert m, dom[-2000:]
    return json.loads(m.group(1).replace("&quot;", '"').replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">"))


def test_scroll_progress_maps_to_scenes_and_damping_settles(site):
    got = check(site, mode="pure", budget=10000)
    assert got["scenes"] == 7 and got["mount"] is False, got  # 只 import 不開舞台
    assert got["at"] == [0, 0.5, 1, 1.5, 3, 5.5, 6, 6], got
    assert got["nearest"] == [0, 0, 1, 6, 6], got
    assert got["local"] == [0, 1, 0.5, 0.5, 1, 0], got  # 手機跨 0、1 兩幕，穿玻璃那一幕中線是 1；其他每幕中間是 0.5
    assert got["progress"] == [0.5, 1, 0], got
    assert got["damp"] == [0.05, 0.2649] and got["settled"] is True, got  # 切回分頁的大 dt 最多算 0.1 秒


def test_webgl_home_is_a_stage_dots_jump_and_loop_stops(site):
    got = check(site, *GL)
    assert got["errs"] == [] and got["cls"] is True and got["canvas"] == 1 and got["dotsHidden"] is False, got
    assert got["state"] == "rest" and got["scene"] == "0" and got["cards"] == 5, got
    a = got["after"]
    assert a["y"] > 500 and a["scene"] == "3" and a["current"] == "3" and a["state"] == "rest", got
    assert got["rafsAtRest"] == 0, got  # 停了就不再排動畫幀
    assert got["focusScene"] == "6", got


@pytest.mark.parametrize("flags", [("--disable-webgl", "--disable-3d-apis"), (*GL, "--force-prefers-reduced-motion")],
                         ids=["no-webgl", "reduced-motion"])
def test_no_webgl_or_reduced_motion_is_a_plain_page(site, flags):
    got = check(site, *flags)
    assert got["errs"] == [] and got["state"] == "plain" and got["cls"] is False and got["canvas"] == 0, got
    assert got["dotsHidden"] is True and got["glassH"] == 0 and got["cards"] == 5, got
    assert max(got["gaps"]) < 300, got  # 一般頁面每段只留上下留白，沒有舞台用的大片空白
