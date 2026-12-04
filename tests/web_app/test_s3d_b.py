"""端對端：無頭 Chrome 開 fx/s3d/preview 的 photo、transfer、call165 預覽頁跑 ?check。
create 不丟錯、local 0 到 1 再倒回來同一個 local 同一個姿勢、0.8 和 0.3 不同、視差彈簧會轉也會收住停下、
指回中間姿勢回原樣、dispose 後 geometry 和 texture 全清掉且沒錯。"""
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
def site():
    s = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(STATIC)))
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{s.server_address[1]}"
    s.shutdown()


def run(site, name, mobile):
    size = "390,844" if mobile else "1280,800"
    dom = chrome("--dump-dom", "--virtual-time-budget=15000", f"--window-size={size}", *GL,
                 f"{site}/fx/s3d/preview/{name}.html?check&mobile={int(mobile)}").stdout
    m = re.search(r'<pre id="e2e"[^>]*>(\{.*?)</pre>', dom, re.S)
    assert m, dom[-2000:]
    return json.loads(m.group(1).replace("&quot;", '"').replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">"))


@pytest.mark.parametrize("mobile", [False, True], ids=["desktop", "mobile"])
@pytest.mark.parametrize("name", ["photo", "transfer", "call165"])
def test_preview_check(site, name, mobile):
    got = run(site, name, mobile)
    assert got["errors"] == [], got
    assert got["same"] and got["differs"], got
    assert got["tilted"] and got["stopped"] and 0 < got["settle"] < 600, got
    assert got["back"], got
    # 引擎自己可能先佔一張貼圖，比的是 dispose 後回到模組放進來之前
    assert got["mem"] == got["base"] and got["mem"]["geometries"] == 0, (got["mem"], got["base"])
