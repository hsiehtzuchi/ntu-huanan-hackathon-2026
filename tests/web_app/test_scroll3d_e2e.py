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
    assert got["probe"] == [True, 1], got  # Codex 審 f495177 第 5 件：探測用的 context 用完就放掉
    # 驗收 f495177 C：停在第 3 站時第 2、4 站收掉（以前差 1.15 以內都畫，相框、165 殘影漏進來）；第 2 站穿過玻璃就畫
    assert got["near"] == [False, False, True, True, False, True, False], got
    # 驗收 A：鏡頭貼滿螢幕以後第一幕照片收掉，1 到 2 中間不會再出現模糊照片（以前 u 過 1.6 才收）
    assert got["photo"] == [True, True, True, False, False, False], got
    assert got["phoneOn"] == [True, True, False], got
    assert got["dot"] == [0, 0, 2, 3, 6], got  # 穿玻璃那幕（1）沒有自己的點，亮開頭那個
    hero, station = got["fog"]
    assert hero[0] >= 40, got  # 手機和穿玻璃不起霧
    assert 5.7 + 1 <= station[0] and station[1] < 5.7 + 0.75 * 7, got  # 站上的東西在霧前面，鄰站出現那一刻整個在霧裡
    # 驗收 B、D：直式畫面模型整個在頂欄和字卡頂中間；字卡比一屏高時模型縮小貼在頂欄下面
    (t1, b1, f1), (t2, b2, f2), (t3, b3, f3) = got["above"]
    assert t1 >= 64 and b1 <= 500 and f1 == 1, got
    assert t2 >= 56 and b2 <= 300 and f2 > 1, got
    assert t3 >= 55 and f3 == 1.6, got


def test_webgl_home_is_a_stage_dots_jump_and_loop_stops(site):
    got = check(site, *GL)
    assert got["errs"] == [] and got["cls"] is True and got["canvas"] == 1 and got["dotsHidden"] is False, got
    assert got["state"] == "rest" and got["scene"] == "0" and got["cards"] == 5, got
    l, r, t, b, _ = got["cap"]  # r6 截圖：穿玻璃那幕的字貼在左上，沒有置中
    assert abs(l - r) <= 2 and abs(t - b) <= 2, got["cap"]
    a = got["after"]
    assert a["y"] > 500 and a["scene"] == "3" and a["current"] == "3" and a["state"] == "rest", got
    assert a["focus"] == "tool-2", got  # Codex 審 f495177 第 4 件：跳幕點把焦點移到那一幕，Tab 接著從那裡走
    assert got["rafsAtRest"] == 0, got  # 停了就不再排動畫幀
    assert got["focusScene"] == "6", got
    assert got["spill"] == [], got


def test_short_screen_scenes_grow_to_fit_their_card(site):
    """Codex 審 f495177 第 2 件：每幕固定 120svh 時，矮畫面的字卡溢到前一幕；改成最小高度，跳到那一幕時字卡頂看得到"""
    got = check(site, *GL, mode="home&short")
    assert got["errs"] == [] and got["cls"] is True and got["spill"] == [], got
    assert 0 <= got["cardTop"] <= 40, got


@pytest.mark.parametrize("flags", [("--disable-webgl", "--disable-3d-apis"), (*GL, "--force-prefers-reduced-motion")],
                         ids=["no-webgl", "reduced-motion"])
def test_no_webgl_or_reduced_motion_is_a_plain_page(site, flags):
    got = check(site, *flags)
    assert got["errs"] == [] and got["state"] == "plain" and got["cls"] is False and got["canvas"] == 0, got
    assert got["dotsHidden"] is True and got["glassH"] == 0 and got["cards"] == 5, got
    assert max(got["gaps"]) < 300, got  # 一般頁面每段只留上下留白，沒有舞台用的大片空白


def test_glass_scene_has_a_caption():
    """驗收 f495177 A：穿玻璃那一幕原本是空的 section，鏡頭貼滿螢幕時整個畫面只剩漸層，看起來像壞掉"""
    html = (ROOT / "src" / "web_app" / "static" / "home.html").read_text(encoding="utf-8")
    glass = re.search(r'<section class="s3d-glass".*?</section>', html, re.S).group(0)
    assert 'aria-hidden' not in glass and re.search(r'<p class="s3d-glass__cap">[^<]*進到螢幕裡', glass), glass
    css = (ROOT / "src" / "web_app" / "static" / "kit" / "site.css").read_text(encoding="utf-8")
    assert re.search(r"\.s3d-glass__cap \{[^}]*font-size: clamp\(2\dpx", css), "字幕至少 17px"


def test_engine_file_missing_falls_back_to_plain_page(site, monkeypatch):
    """Codex 審 f495177 第 3 件：頁首先加 s3d，引擎檔載不到時 start() 不會跑，要由載入的地方拿掉 s3d，不卡在舞台版面"""
    monkeypatch.delitem(app.ASSETS, "/fx/scroll3d.js")
    got = check(site, *GL)
    assert got["state"] == "plain" and got["cls"] is False and got["canvas"] == 0 and got["glassH"] == 0, got
    assert got["dotsHidden"] is True and max(got["gaps"]) < 300, got


def test_phone_shell_uses_path_z_not_pulled_back_camera():
    """r6 截圖 390x844 #tool-1：直式往後拉把鏡頭拉回玻璃前面，手機殼又跑出來蓋住第一站。要用拉之前路線上的 z 判斷"""
    js = (ROOT / "src" / "web_app" / "static" / "fx" / "scroll3d.js").read_text(encoding="utf-8")
    pull = js.index("multiplyScalar(f)")
    assert js.index("const pathZ = camera.position.z") < pull, "pathZ 要在往後拉之前取"
    assert "phoneOn(u, pathZ, glassZ)" in js
