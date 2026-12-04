"""端對端：無頭 Chrome 開 fixtures/shield_demo.html，WebGL 有、沒有、減少動態三種都掛得上、派燈號不報錯；
context 遺失、宿主移除後不再排動畫幀，畫面外的宿主不開 WebGL context。"""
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
        m.setitem(app.PAGES, "/shield_demo.html", Path(__file__).parent / "fixtures" / "shield_demo.html")
        s = ThreadingHTTPServer(("127.0.0.1", 0), bot.handler("s3cret", bot.Api(token=None, base="http://127.0.0.1:9")))
        threading.Thread(target=s.serve_forever, daemon=True).start()
        yield f"http://127.0.0.1:{s.server_address[1]}"
        s.shutdown()


def check(site, *flags, mode="check", budget=15000):
    dom = chrome("--dump-dom", f"--virtual-time-budget={budget}", "--window-size=1280,900", *flags,
                 f"{site}/shield_demo.html?{mode}").stdout
    m = re.search(r'<pre id="e2e">(.*?)</pre>', dom, re.S)
    assert m, dom[-2000:]
    return json.loads(m.group(1).replace("&quot;", '"').replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">"))


def quiet(got):
    assert got["errs"] == [] and got["hidden"] == "true" and got["pointer"] == "none" and got["w"] > 100, got


def test_webgl_canvas_survives_lights_without_errors(site):
    got = check(site, *GL)
    assert got["first"] == got["after"] == "canvas", got
    quiet(got)


def test_reduced_motion_still_mounts_quietly(site):
    got = check(site, *GL, "--force-prefers-reduced-motion")
    assert got["after"] == "canvas", got
    quiet(got)


def test_no_webgl_falls_back_to_svg_and_still_lights(site):
    got = check(site, "--disable-webgl", "--disable-3d-apis")
    assert got["first"] == got["after"] == "svg" and got["color"] == "rgb(196, 40, 28)", got
    quiet(got)


def test_context_lost_cleans_up_and_scrolling_back_does_not_restart_hidden_animation(site):
    got = check(site, *GL, mode="lose", budget=60000)  # 虛擬時間下動畫幀和捲動很稀，給足
    assert got["ran"] > 0, got  # 遺失前確實在動
    assert got["after"] == "svg" and got["canvases"] == 0 and got["color"] == "rgb(196, 40, 28)", got
    assert got["rafs"] == 0 and got["errs"] == [], got


def test_removed_host_releases_context_and_stops(site):
    got = check(site, *GL, mode="remove")
    assert got["lost"] is True and got["rafs"] == 0 and got["errs"] == [], got


def test_offscreen_hosts_open_no_context_until_seen_then_one_each(site):
    got = check(site, *GL, mode="many", budget=60000)
    assert got["before"] == {"gls": 1, "shapes": ["", "", ""]}, got  # 只有畫面上那一個開了
    assert got["gls"] == 4 and got["shapes"] == ["canvas"] * 3 and got["canvases"] == [1, 1, 1], got
    assert got["errs"] == [], got


def test_stops_moving_after_it_settles_and_wakes_on_typing(site):
    got = check(site, *GL, mode="rest", budget=60000)
    assert got["ran"] > 0 and got["still"] == 0 and got["woke"] > 0 and got["errs"] == [], got  # 動超過 5 秒要暫停鈕，所以自己停


def test_shader_compile_failure_falls_back_to_svg(site):
    got = check(site, *GL, mode="badshader")
    assert got["gls"] > 0 and got["injected"] > 0, got  # 真的開過 WebGL、著色器真的被換壞，不是一開始就走沒有 WebGL 那條
    assert got["after"] == "svg" and got["canvases"] == 0, got  # 不留一塊空白畫布
