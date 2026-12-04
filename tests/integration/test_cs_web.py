"""整合：真的開 web.py（隨機空埠），POST /api/chat 走 brain.answer；同一來源 5 秒內第二則不送模型；壞請求回 400。"""
import json
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from cs_brain import brain, web  # noqa: E402


@pytest.fixture
def server(monkeypatch, tmp_path):
    monkeypatch.setattr(brain, "CACHE", tmp_path)
    monkeypatch.delenv("OFFLINE", raising=False)
    calls = []

    def call(system, prompt):
        calls.append(prompt)
        return json.dumps({"answer": "先撥 165。", "sources": [1], "light": "none"}, ensure_ascii=False)
    s = web.ThreadingHTTPServer(("127.0.0.1", 0), web.handler(call))
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{s.server_address[1]}", calls
    s.shutdown()


def post(url, body):
    req = urllib.request.Request(url + "/api/chat", data=json.dumps(body).encode() if body is not None else b"",
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def test_chat_endpoint_and_per_source_limit(server):
    url, calls = server
    code, r = post(url, {"text": "華南有哪些防詐服務", "uid": "x"})
    assert code == 200 and r["via"] == "model" and r["sources"] and r["quick"]
    code, r = post(url, {"text": "華南客服電話", "uid": "x"})
    assert code == 200 and r["via"] == "kb" and len(calls) == 1


def test_page_and_bad_requests(server):
    url, _ = server
    with urllib.request.urlopen(url + "/", timeout=5) as r:
        assert "防詐小幫手" in r.read().decode()
    assert post(url, {"nope": 1})[0] == 400
    assert post(url, {"text": "  "})[0] == 400
    with pytest.raises(urllib.error.HTTPError):
        urllib.request.urlopen(url + "/etc/passwd", timeout=5)
