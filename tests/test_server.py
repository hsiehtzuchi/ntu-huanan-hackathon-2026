import json
import os
import sys
import threading
import urllib.error
import urllib.request

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import server  # noqa: E402
from http.server import ThreadingHTTPServer  # noqa: E402


@pytest.fixture
def srv(tmp_path):
    web = tmp_path / "web"
    web.mkdir()
    (web / "index.html").write_text("<h1>hi</h1>", encoding="utf-8")
    state = {"offline": False}

    def fake(system, prompt, max_tokens=0):
        return "假文字。"

    class H(server.make_handler(str(web), model=fake, cache_dir=str(tmp_path / "c"))):
        pass

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), H)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    yield base, web, tmp_path
    httpd.shutdown()
    httpd.server_close()


def req(url, body=None, raw=None):
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    r = urllib.request.Request(url, data=data, method="POST" if data is not None else "GET")
    try:
        with urllib.request.urlopen(r) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def test_static_and_errors(srv):
    base, _, _ = srv
    assert req(base + "/") == (200, b"<h1>hi</h1>")
    assert req(base + "/nope.js")[0] == 404
    assert req(base + "/../server.py")[0] == 404
    assert req(base + "/api/zzz", {})[0] == 404
    assert req(base + "/api/narration", raw=b"{bad")[0] == 400
    assert req(base + "/api/narration", raw=b"[1]")[0] == 400


def test_endpoints(srv):
    base, _, _ = srv
    for path in ("narration", "diagnosis"):
        code, body = req(f"{base}/api/{path}", {"persona": "x", "cash": 5})
        assert code == 200 and json.loads(body) == {"text": "假文字。", "source": "bedrock"}
        assert json.loads(req(f"{base}/api/{path}", {"persona": "x", "cash": 5})[1])["source"] == "cache"


def test_offline_miss_503(tmp_path):
    h = server.make_handler(str(tmp_path), offline=True, cache_dir=str(tmp_path / "c"))
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), h)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        code, body = req(f"http://127.0.0.1:{httpd.server_address[1]}/api/diagnosis", {"persona": "x"})
        assert code == 503 and "error" in json.loads(body)
    finally:
        httpd.shutdown()
        httpd.server_close()
