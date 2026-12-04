"""LINE 群組機器人第 1 輪：簽章、join 自我介紹、165 網址、示範圖指紋、陌生圖不送 AWS、權杖過期改推播、log 不留內容。"""
import base64
import hashlib
import hmac
import json
import logging
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from line_bot import bot  # noqa: E402

NOW = 1_764_660_000.0
GROUP = {"type": "group", "groupId": "Cgroup1", "userId": "Uteacher"}
SCAM = "王阿嬤，老師的平台在 https://web.hanlve-touzi.tw/vip 開戶，今天先匯 30 萬"


def ev(kind, **kw):
    return {"type": kind, "replyToken": "rt1", "timestamp": int(NOW * 1000), "source": GROUP, **kw}


def text(t):
    return ev("message", message={"type": "text", "id": "m1", "text": t})


def image(mid="img1"):
    return ev("message", message={"type": "image", "id": mid})


def sign(body, secret=bot.DRY_SECRET):
    return base64.b64encode(hmac.new(secret.encode(), body, hashlib.sha256).digest()).decode()


@pytest.fixture
def api():
    return bot.Api(token=None)


def test_signature_ok_and_wrong():
    body = b'{"events":[]}'
    assert bot.verify("s3cret", body, sign(body, "s3cret"))
    assert not bot.verify("s3cret", body, sign(body, "other"))
    assert not bot.verify("s3cret", body + b" ", sign(body, "s3cret"))
    assert not bot.verify("s3cret", body, None)


def test_join_sends_nothing(api, caplog):  # DIRECTION 12/03 15:1x：加進群組不要講話
    caplog.set_level(logging.INFO)
    bot.handle({"events": [ev("join")]}, api, clock=lambda: NOW)
    assert api.sent == [] and "event=join" in caplog.text


def test_clean_message_silent(api):
    bot.handle({"events": [text("阿嬤晚餐吃什麼？明天回家看你"), text("看 hncb.com.tw 的定存利率")]}, api, clock=lambda: NOW)
    assert api.sent == []


def test_165_url_red(api):
    bot.handle({"events": [text(SCAM)]}, api, clock=lambda: NOW)
    (path, payload), = api.sent
    assert path == "/v2/bot/message/reply"
    *_, msg, card = payload["messages"]  # 群組：前面是打臉一句和梗圖
    assert msg["text"].startswith("紅燈")
    assert "web.hanlve-touzi.tw 被 165 列為涉詐網站" in msg["text"]
    assert msg["text"].count("\n") >= 3  # 燈號加三句
    acts = card["template"]["actions"]
    assert acts[0] == {"type": "uri", "label": "撥 165", "uri": "tel:165"}
    assert acts[1]["type"] == "postback" and acts[1]["label"] == "通知家人"
    assert len(card["template"]["text"]) <= 160 and len(card["altText"]) <= 400


def test_demo_image_red(api):
    api.contents["img1"] = (ROOT / "demo/cases/fake_statement_01.png").read_bytes()
    bot.handle({"events": [image()]}, api, clock=lambda: NOW)
    (path, payload), = api.sent
    assert "2330 在 11/5" in payload["messages"][-2]["text"]


def test_demo_green_image_silent(api):
    api.contents["img1"] = (ROOT / "demo/cases/fake_statement_ok_01.png").read_bytes()
    bot.handle({"events": [image()]}, api, clock=lambda: NOW)
    assert api.sent == []


def test_unknown_image_no_aws_no_reply(api, monkeypatch):
    sys.path.insert(0, str(ROOT / "tools"))
    import bedrock_ask
    import bedrock_client

    def boom(*a, **k):
        raise AssertionError("陌生圖片不准送 AWS")
    monkeypatch.setattr(bedrock_client, "ask", boom)
    monkeypatch.setattr(bedrock_ask, "call", boom)
    api.contents["img1"] = b"\x89PNG not a demo picture"
    bot.handle({"events": [image()]}, api, clock=lambda: NOW)
    assert api.sent == []


def test_expired_reply_token_pushes(api):
    bot.handle({"events": [text(SCAM)]}, api, clock=lambda: NOW + 61)
    (path, payload), = api.sent
    assert path == "/v2/bot/message/push" and payload["to"] == "Cgroup1" and "replyToken" not in payload


def test_log_has_no_message_content(api, caplog):
    caplog.set_level(logging.DEBUG)
    api.contents["img9"] = b"secret-bytes"
    bot.handle({"events": [text(SCAM), text("阿嬤晚餐吃什麼"), image("img9"), ev("join")]}, api, clock=lambda: NOW)
    log = caplog.text
    assert "event=message light=red" in log and "event=join" in log
    for w in ("hanlve", "30 萬", "晚餐", "secret", "Uteacher", "Cgroup1", "rt1"):
        assert w not in log


class FakeLine(BaseHTTPRequestHandler):
    """本機假 LINE API：記下收到的請求，下載內容回固定位元組。"""
    got = []

    def do_POST(self):
        n = int(self.headers["Content-Length"])
        FakeLine.got.append((self.path, self.headers["Authorization"], json.loads(self.rfile.read(n))))
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"{}")

    def do_GET(self):
        FakeLine.got.append((self.path, self.headers["Authorization"], None))
        body = (ROOT / "demo/cases/fake_statement_01.png").read_bytes()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


def _serve(handler):
    s = ThreadingHTTPServer(("127.0.0.1", 0), handler)  # 隨機空埠
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s, f"http://127.0.0.1:{s.server_address[1]}"


def test_webhook_server_with_fake_line_api(monkeypatch):
    FakeLine.got = []
    line, base = _serve(FakeLine)
    monkeypatch.setattr(bot, "now", lambda: NOW)
    api = bot.Api(token="fake-token", base=base, data_base=base)
    hook, url = _serve(bot.handler("s3cret", api))
    try:
        body = json.dumps({"events": [image()]}).encode()
        bad = urllib.request.Request(url + "/webhook", body, {"X-Line-Signature": sign(body, "nope")})
        with pytest.raises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(bad)
        assert e.value.code == 401 and FakeLine.got == []
        ok = urllib.request.Request(url + "/webhook", body, {"X-Line-Signature": sign(body, "s3cret")})
        assert urllib.request.urlopen(ok).status == 200
        for _ in range(100):  # 12/04 起先回 200 再處理，等它把回覆送完
            if len(FakeLine.got) >= 2:
                break
            time.sleep(0.05)
        (gpath, auth, _), (ppath, _, payload) = FakeLine.got
        assert gpath == "/v2/bot/message/img1/content" and auth == "Bearer fake-token"
        assert ppath == "/v2/bot/message/reply" and payload["messages"][-2]["text"].startswith("紅燈")
    finally:
        hook.shutdown()
        line.shutdown()


def test_dry_run_when_no_token(monkeypatch):
    monkeypatch.delenv("LINE_CHANNEL_ACCESS_TOKEN", raising=False)
    monkeypatch.delenv("LINE_CHANNEL_SECRET", raising=False)
    secret, api, guard = bot.from_env()
    assert secret == bot.DRY_SECRET and api.token is None and guard.family
    api.post("/v2/bot/message/push", {"to": "x", "messages": []})
    assert api.sent == [("/v2/bot/message/push", {"to": "x", "messages": []})]


def test_chatty_group_answers_normal_chat_and_default_stays_quiet(api):
    bot.handle({"events": [text("晚餐要吃什麼？")]}, api, clock=lambda: NOW)
    assert api.sent == []  # 預設群組沒事不出聲
    bot.handle({"events": [text("晚餐要吃什麼？")]}, api, clock=lambda: NOW, guard=bot.Guard(chatty=True))
    (path, payload), = api.sent
    assert payload["messages"][0]["text"] == bot.CHATTY_GREEN
