"""LINE 機器人第 3 輪：通知家人同群組限一次、Content-Length 壞值回 400、仿 LINE 畫面的 /demo 和靜態檔只在乾跑開。"""
import http.client
import json
import urllib.error
import urllib.request

import pytest

from test_bot import NOW, SCAM, _serve, bot, text
from test_family import BIG, DAUGHTER, press, pushes_to


def test_notify_family_once_per_group():
    api, guard = bot.Api(token=None), bot.Guard(family=DAUGHTER)
    bot.handle({"events": [text(SCAM)] + [press("action=notify_family", who=None)] * 5}, api, lambda: NOW, guard)
    assert len(pushes_to(api, DAUGHTER)) == 1
    said = [p["messages"][0]["text"] for path, p in api.sent if path.endswith("reply")][1:]
    assert len(said) == 5 and "通知過" not in said[0] and all("通知過" in s for s in said[1:])
    bot.handle({"events": [press("action=notify_family", who=None)]}, api, lambda: NOW + bot.NOTIFY_GAP + 1, guard)
    assert len(pushes_to(api, DAUGHTER)) == 2  # 過了間隔可以再通知


def _raw(url, method, path, headers=None, body=b""):
    host, port = url.removeprefix("http://").split(":")
    c = http.client.HTTPConnection(host, int(port), timeout=5)
    c.putrequest(method, path)
    for k, v in (headers or {}).items():
        c.putheader(k, v)
    c.endheaders(body)
    r = c.getresponse()
    return r.status, r.read()


@pytest.fixture
def dry():
    api = bot.Api(token=None)
    s, url = _serve(bot.handler(bot.DRY_SECRET, api))
    yield api, url
    s.shutdown()


def demo(url, **body):
    req = urllib.request.Request(url + "/demo", json.dumps(body).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(req) as r:
        return json.loads(r.read())


@pytest.mark.parametrize("n", ["abc", "-5"])
def test_bad_content_length_400(dry, n):
    assert _raw(dry[1], "POST", "/webhook", {"Content-Length": n})[0] == 400


def test_demo_runs_the_line_in_dry_run(dry):
    url = dry[1]
    assert demo(url, do="join")["sent"] == []  # 加進群組不講話
    assert demo(url, do="text", text="阿嬤吃飽沒")["sent"] == []
    (red,) = demo(url, do="image", case="fake_statement_01")["sent"]
    assert red["to"] == "group" and red["messages"][-2]["text"].startswith("紅燈") and "1,440 買不到" in red["messages"][-2]["text"]
    assert demo(url, do="image", case="fake_statement_ok_01")["sent"] == []  # 綠燈安靜
    (fam, say) = demo(url, do="press", who="grandma", data="action=notify_family")["sent"]
    assert fam["to"] == "family" and say["to"] == "group"
    got = demo(url, do="bank", bank=BIG)
    assert got["out"]["hold"] is True and got["sent"][0]["to"] == "family"
    assert demo(url, do="press", who="teacher", data=f"action=release&hold={got['out']['id']}")["sent"] == []
    (ok,) = demo(url, do="press", who="daughter", data=f"action=stop&hold={got['out']['id']}")["sent"]
    assert ok["to"] == "family" and "臨櫃" in ok["messages"][0]["text"]


@pytest.mark.parametrize("body", [{"do": "image", "case": "../../src/line_bot/bot"}, {"do": "fly"},
                                  {"do": "image", "case": ["x"]}, {"do": "join", "who": ["x"]}])
def test_demo_rejects_bad_input(dry, body):
    with pytest.raises(urllib.error.HTTPError) as e:
        demo(dry[1], **body)
    assert e.value.code == 400


def test_page_and_case_images_served_in_dry_run(dry):
    code, page = _raw(dry[1], "GET", "/line_group.html")  # / 是網站首頁，群組模擬頁搬到自己的檔名
    assert code == 200 and "模擬畫面" in page.decode()
    code, png = _raw(dry[1], "GET", "/cases/fake_statement_01.png")
    assert code == 200 and png.startswith(b"\x89PNG")
    assert _raw(dry[1], "GET", "/../src/line_bot/bot.py")[0] == 404


def test_demo_and_page_closed_with_real_token():
    s, url = _serve(bot.handler("s3cret", bot.Api(token="fake-token", base="http://127.0.0.1:9")))
    try:
        assert _raw(url, "GET", "/line_group.html")[0] == 404
        assert _raw(url, "POST", "/demo", {"Content-Length": "2"}, b"{}")[0] == 404
    finally:
        s.shutdown()


def _family_after_line(url):
    """台上 Demo 一條線，回這次女兒那欄收到的每則：(訊息種類們)。"""
    got = [demo(url, do="join"), demo(url, do="text", text=SCAM), demo(url, do="image", case="fake_statement_01"),
           demo(url, do="press", who="grandma", data="action=notify_family"),
           demo(url, do="bank", bank=BIG), demo(url, do="bank", bank={"type": "change", "rule": None})]
    return [[m["type"] for m in s["messages"]] for g in got for s in g["sent"] if s["to"] == "family"]


def test_reset_lets_rehearsal_run_twice(dry):
    api, url = dry
    first = _family_after_line(url)
    assert demo(url, do="reset") == {"out": None, "sent": []}
    assert api.sent == [] and api.contents == {}
    second = _family_after_line(url)
    assert first == second == [["text"], ["text", "template"], ["text", "template"]]  # 彩排完正式跑，女兒照樣收 3 則


def test_stale_press_after_reset_says_so(dry):
    api, url = dry
    old = demo(url, do="bank", bank=BIG)["out"]["id"]
    demo(url, do="reset")
    (say,) = demo(url, do="press", who="daughter", data=f"action=release&hold={old}")["sent"]
    assert say["to"] == "family" and "重來過" in say["messages"][0]["text"]  # 別的分頁按了重來，女兒按舊鈕不再沉默
    new = demo(url, do="bank", bank=BIG)["out"]["id"]
    assert new != old  # 重來後的新單不會和舊按鈕撞號
    (say,) = demo(url, do="press", who="daughter", data=f"action=release&hold={old}")["sent"]
    assert "重來過" in say["messages"][0]["text"]
    assert demo(url, do="press", who="teacher", data=f"action=release&hold={old}")["sent"] == []  # 外人照舊安靜
