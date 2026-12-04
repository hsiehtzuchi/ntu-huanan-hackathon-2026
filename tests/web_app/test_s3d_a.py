"""端對端：無頭 Chrome 開 fx/s3d/preview/{message,statement}.html?check，桌機和手機寬度各一次。
頁面自己跑 local 0 到 1、同 local 比兩次姿勢、等視差彈簧停、dispose，結果寫進 #e2e。"""
import json
import re
import sys
import threading
from functools import partial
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
def site():
    # app.py 不送 .html 預覽頁，直接用靜態檔伺服器
    s = ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=str(STATIC)))
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{s.server_address[1]}"
    s.shutdown()


def check(site, name, size):
    dom = chrome("--dump-dom", "--virtual-time-budget=15000", f"--window-size={size}", *GL,
                 f"{site}/fx/s3d/preview/{name}.html?check").stdout
    m = re.search(r'<pre id="e2e">(.*?)</pre>', dom, re.S)
    assert m and m.group(1), dom[-2000:]
    return json.loads(m.group(1).replace("&quot;", '"').replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">"))


@pytest.mark.parametrize("size", ["1280,800", "390,844"])
@pytest.mark.parametrize("name", ["message", "statement"])
def test_preview_runs_clean_and_pose_only_follows_local(site, name, size):
    got = check(site, name, size)
    assert got["ok"] is True and got["errs"] == [], got  # 0 到 1 掃過、dispose 後都沒錯
    assert got["same"] is True, got  # 同一個 local 兩次姿勢一樣
    assert got["moved"] is True and got["frames"] < 1000 and got["still"] is False, got  # 視差會動、會停
    assert all(abs(v) <= 1.25 for v in got["box"]), got  # 紅光圈貼圖的透明邊也算進外框，略大於 2x2x2
    assert got["children"] == 0, got
    assert got["before"]["geometries"] > 0, got
    # 模組自己的幾何全清、貼圖全清；renderer 為 MeshStandardMaterial 自帶一張查表貼圖，不歸模組管
    assert got["after"]["geometries"] == 0, got
    assert got["after"]["textures"] == got["before"]["textures"] - got["maps"] and got["maps"] > 0, got
