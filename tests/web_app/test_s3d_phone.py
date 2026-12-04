"""端對端：無頭 Chrome 開 fx/s3d/preview/phone.html?check，手機掛得上、local 0 到 1 掃一輪不報錯、
同一個 local 畫面完全一樣、screenAt 不改姿勢、指標彈簧會停、dispose 後顯示卡記憶體清空。"""
import functools
import json
import re
import sys
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests" / "e2e"))
from test_elder_page import chrome, pytestmark  # noqa: E402,F401

GL = ("--use-angle=swiftshader", "--enable-unsafe-swiftshader")  # 無頭 Chrome 用軟體 WebGL
STATIC = ROOT / "src" / "web_app" / "static"


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


@pytest.fixture(scope="module")
def got():
    # 預覽頁不經 app.py，自己開一個只給 static 的伺服器；埠 0 讓系統挑空的，用完關掉
    s = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(STATIC)))
    threading.Thread(target=s.serve_forever, daemon=True).start()
    try:
        dom = chrome("--dump-dom", "--virtual-time-budget=15000", "--window-size=1280,900", *GL,
                     f"http://127.0.0.1:{s.server_address[1]}/fx/s3d/preview/phone.html?check").stdout
    finally:
        s.shutdown()
        s.server_close()
    m = re.findall(r'<pre id="e2e">(\{.*?\})</pre>', dom, re.S)  # 頁面原始碼裡也有空的 pre 字樣，只取裝 JSON 的
    assert m, dom[-2000:]
    return json.loads(m[-1].replace("&quot;", '"').replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&"))


def test_mounts_and_sweeps_without_errors(got):
    assert got["ok"] is True and got["errors"] == [], got


def test_same_local_gives_same_pose(got):
    assert got["same"] is True and got["differs"] is True, got


def test_screen_at_faces_camera_and_keeps_pose(got):
    s = got["screen"]
    assert abs(s["nz"] - 1) < 1e-6 and s["w"] > 0.5 and s["h"] > 1 and s["keep"] is True and s["moved"] is True, s


def test_pointer_spring_settles(got):
    assert 0 < got["settleFrames"] < 300 and got["restAfter"] is False, got


def test_dispose_frees_gpu_memory(got):
    assert got["memory"] == got["base"], got
