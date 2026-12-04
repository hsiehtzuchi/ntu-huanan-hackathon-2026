"""第 28 輪：圖文選單三格（查一則訊息、綁定家人、怎麼用），建選單腳本只打假 API；教學和說明頁正式模式也出。"""
import importlib.util
import io
import json
import subprocess
import sys
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler

import pytest
from PIL import Image

from test_bot import NOW, ROOT, _serve, bot, ev
from test_family import press
from test_live import live  # noqa: F401  上線模式的伺服器

TOOL = ROOT / "tools/line_richmenu.py"
spec = importlib.util.spec_from_file_location("line_richmenu", TOOL)
rm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rm)
BASE = "https://desk.tail1234.ts.net"


def test_menu_json_has_three_areas_with_https_and_bind_postback():
    m = rm.menu(BASE)
    assert m["size"] == {"width": 2500, "height": 1686} and m["selected"] is True
    acts = [a["action"] for a in m["areas"]]
    assert [a["label"] for a in acts] == ["查一則訊息", "綁定家人", "怎麼用"]
    # 評審第 28 輪第 2 件：查一則訊息不把長輩帶出聊天室，改送 postback，機器人回 AGAIN 加快速回覆
    assert acts[0] == {"type": "postback", "label": "查一則訊息", "data": "action=again", "displayText": "查一則訊息"}
    assert acts[1]["type"] == "postback" and acts[1]["data"] == "action=bind"
    assert acts[2]["uri"] == BASE + "/how.html"
    xs = [(a["bounds"]["x"], a["bounds"]["width"]) for a in m["areas"]]
    assert sum(w for _, w in xs) == 2500 and xs[0][0] == 0 and all(a["bounds"]["height"] == 1686 for a in m["areas"])
    assert len(m["chatBarText"]) <= 14


def test_menu_refuses_non_https_base():
    for bad in ("http://desk.ts.net", "https://a b", "https://x.ts.net/\"}"):
        with pytest.raises(SystemExit):
            rm.menu(bad)


def test_menu_image_is_2500_by_1686_under_1mb():
    data = rm.PNG.read_bytes()
    assert len(data) < 1_000_000
    assert Image.open(io.BytesIO(data)).size == (2500, 1686)


class FakeLine(BaseHTTPRequestHandler):
    got = []

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        FakeLine.got.append((self.path, self.headers.get("Content-Type"), self.headers.get("Authorization"), body))
        out = b'{"richMenuId":"richmenu-abc123"}' if self.path == "/v2/bot/richmenu" else b"{}"
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(out)

    def log_message(self, *a):
        pass


def test_upload_creates_uploads_image_and_sets_default_on_fake_api():
    FakeLine.got = []
    s, url = _serve(FakeLine)
    try:
        rid = rm.upload(rm.menu(BASE), rm.PNG.read_bytes(), "fake-token", url, url)
    finally:
        s.shutdown()
    assert rid == "richmenu-abc123"
    (p1, t1, a1, b1), (p2, t2, _, b2), (p3, _, _, _) = FakeLine.got
    assert (p1, t1, a1) == ("/v2/bot/richmenu", "application/json", "Bearer fake-token")
    assert json.loads(b1) == rm.menu(BASE)
    assert (p2, t2) == ("/v2/bot/richmenu/richmenu-abc123/content", "image/png") and b2 == rm.PNG.read_bytes()
    assert p3 == "/v2/bot/user/all/richmenu/richmenu-abc123"


def test_script_dry_run_prints_json_without_token():
    r = subprocess.run([sys.executable, "-I", str(TOOL), BASE], capture_output=True, text=True, timeout=30,
                       env={"PATH": "/usr/bin:/bin"})
    assert r.returncode == 0, r.stderr
    assert [a["action"]["label"] for a in json.loads(r.stdout)["areas"]] == ["查一則訊息", "綁定家人", "怎麼用"]


def test_script_upload_without_token_refuses():
    r = subprocess.run([sys.executable, "-I", str(TOOL), BASE, "--upload"], capture_output=True, text=True,
                       timeout=30, env={"PATH": "/usr/bin:/bin"})
    assert r.returncode != 0 and "LINE_CHANNEL_ACCESS_TOKEN" in r.stdout + r.stderr


def test_bind_button_postback_gives_code_in_private_only():
    api, guard = bot.Api(token=None), bot.Guard()
    bot.handle({"events": [press("action=bind", who="Ugrandma")]}, api, lambda: NOW, guard)
    (say,) = [m["text"] for _, p in api.sent for m in p["messages"]]
    assert say.startswith("綁定碼 ") and len(guard.codes) == 1
    api.sent.clear()
    bot.handle({"events": [press("action=bind", who=None)]}, api, lambda: NOW, guard)  # 群組按不給碼
    assert api.sent == []


def test_menu_check_button_stays_in_chat_and_opens_camera_roll():
    api = bot.Api(token=None)
    bot.handle({"events": [press(rm.menu(BASE)["areas"][0]["action"]["data"], who="Ugrandma")]}, api, lambda: NOW, bot.Guard())
    (last,) = [m for _, p in api.sent for m in p["messages"]]
    assert last["text"] == bot.AGAIN
    assert "cameraRoll" in [i["action"]["type"] for i in last["quickReply"]["items"]]


def test_pages_have_touch_action_theme_color_and_tel_link():
    for name in ("guide.html", "how.html"):
        page = (ROOT / "demo" / "web" / name).read_text(encoding="utf-8")
        assert page.count("touch-action: manipulation") == 1 and '<meta name="theme-color"' in page, name
        assert "這台電腦" not in page, name  # 長輩用手機看，講機器人那台電腦
    assert 'href="tel:0221810101"' in (ROOT / "demo" / "web" / "guide.html").read_text(encoding="utf-8")
    assert 'href="/guide.html"' in (ROOT / "demo" / "web" / "how.html").read_text(encoding="utf-8")


def test_guide_and_how_pages_served_when_live(live):  # noqa: F811
    _, _, url = live
    for path in ("/guide.html", "/how.html"):
        with urllib.request.urlopen(url + path, timeout=5) as r:
            page = r.read().decode()
            assert r.status == 200 and "text/html" in r.headers["Content-Type"], path
    assert bot.PRIVACY in page  # 怎麼用那頁有隱私說明
    for path in ("/line_group.html", "/richmenu.png", "/../tools/line_richmenu.py"):
        with pytest.raises(urllib.error.HTTPError):
            urllib.request.urlopen(url + path, timeout=5)
