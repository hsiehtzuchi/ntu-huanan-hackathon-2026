import json
import random
import threading
import urllib.error
import urllib.request

import pytest

import server
from life.engine import Life


@pytest.fixture
def base_url(monkeypatch):
    monkeypatch.setattr(server, "OFFLINE", True)
    httpd = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()
    httpd.server_close()


def post(url, body):
    req = urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, json.load(r)
    except urllib.error.HTTPError as e:
        return e.code, json.load(e)


def test_serves_the_page(base_url):
    with urllib.request.urlopen(base_url + "/") as r:
        assert "人生模擬器" in r.read().decode()


def test_play_one_year_offline(base_url):
    status, game = post(base_url + "/api/new", {"name": "壬"})
    assert status == 200 and game["life"]["age"] == 0
    status, ev = post(base_url + "/api/event", {"id": game["id"]})
    assert status == 200 and ev["source"] == "offline" and len(ev["event"]["choices"]) >= 2
    assert "effects" not in json.dumps(ev)  # 選之前看不到結果
    _, again = post(base_url + "/api/event", {"id": game["id"]})
    assert again["event"] == ev["event"]  # 沒選之前重問是同一件事
    status, out = post(base_url + "/api/choose", {"id": game["id"], "choice": 0})
    assert status == 200 and out["life"]["age"] == 1 and len(out["life"]["log"]) == 1


def test_bad_requests(base_url):
    assert post(base_url + "/api/event", {"id": "nope"})[0] == 404
    _, game = post(base_url + "/api/new", {})
    assert game["life"]["name"] == "無名氏"
    assert post(base_url + "/api/choose", {"id": game["id"], "choice": 0})[0] == 409  # 還沒有事件
    post(base_url + "/api/event", {"id": game["id"]})
    assert post(base_url + "/api/choose", {"id": game["id"], "choice": 9})[0] == 400
    assert post(base_url + "/api/choose", {"id": game["id"], "choice": True})[0] == 400


def test_bedrock_failure_falls_back_to_offline(monkeypatch):
    monkeypatch.setattr(server, "OFFLINE", False)

    def boom(system, prompt):
        raise RuntimeError("沒網路")

    ev, source = server.next_event(Life("癸", age=40), random.Random(1), ask=boom)
    assert source == "offline" and ev["choices"]


def test_next_year_is_written_right_after_choosing(base_url, monkeypatch):
    calls = []

    def fake(life, rng):
        calls.append(life.age)
        return server.offline_event(life, rng), "offline"

    monkeypatch.setattr(server, "next_event", fake)
    _, game = post(base_url + "/api/new", {"name": "子"})
    post(base_url + "/api/event", {"id": game["id"]})
    post(base_url + "/api/choose", {"id": game["id"], "choice": 0})
    post(base_url + "/api/event", {"id": game["id"]})
    assert calls == [0, 1]  # 1 歲是選完就先寫的，按「過一年」時不會再寫一次
