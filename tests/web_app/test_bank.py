"""/bank 擋轉帳頁：POST /api/bank 照 src/guard/rules.py 判斷，擋下就給家人那則通知，家人按了、本人確定才轉出。
不連 LINE、不連 AWS；bot 用沒權杖的假 LINE API。"""
import json
import re
import sys
import threading
import urllib.error
import urllib.request
from datetime import datetime
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from line_bot import bot  # noqa: E402
from web_app import app, bank  # noqa: E402

NEW, MOM = "822-000123456", bank.KNOWN_PAYEE
BANNED = re.compile(r"示範|模擬|乾跑|假資料|demo|測試模式|127\.0\.0\.1|localhost", re.I)


@pytest.fixture
def url(monkeypatch):
    monkeypatch.setattr(bank, "holds", {})
    monkeypatch.setattr(app, "_last", {})
    monkeypatch.setattr(bank, "now", lambda: datetime(2026, 12, 4, 10, 0))
    api = bot.Api(token=None)
    s = ThreadingHTTPServer(("127.0.0.1", 0), bot.handler("s3cret", api))
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{s.server_address[1]}"
    s.shutdown()
    assert api.sent == []  # 網頁這條不推 LINE：陌生人不能從公開網站推播到綁定的家人


def post(url, body):
    data = body if isinstance(body, bytes) else json.dumps(body).encode()
    r = urllib.request.Request(url + "/api/bank", data, {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(r, timeout=5) as res:
            return res.status, json.loads(res.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def test_page_served_and_says_bank_part_is_simulated(url):
    with urllib.request.urlopen(url + "/bank", timeout=5) as r:
        page = r.read().decode()
    assert "/api/bank" in page and "華南核心" in page
    sim = re.search(r'<p class="sim"[^>]*>(.*?)</p>', page, re.S)
    assert sim and "模擬" in sim.group(1)
    # 唯一允許寫模擬的就是最上面那段說明，其他地方照 P2 不准有
    assert not BANNED.search(page.replace(sim.group(0), ""))


def test_known_payee_goes_through(url):
    code, out = post(url, {"do": "transfer", "amount": 300000, "payee": MOM})
    assert code == 200 and out["hold"] is False and "已轉出" in out["say"] and MOM[-4:] in out["say"]


def test_small_amount_to_new_payee_goes_through(url):
    assert post(url, {"do": "transfer", "amount": 3000, "payee": NEW})[1]["hold"] is False


def test_new_payee_big_amount_held_and_family_told(url):
    code, out = post(url, {"do": "transfer", "amount": 300000, "payee": NEW})
    assert code == 200 and out["hold"] is True and out["id"]
    assert out["until"] == "12/05 10:00"
    assert any("第一次" in r for r in out["reasons"])
    assert "30 萬元" in out["family"] and "3456" in out["family"] and "12/05 10:00" in out["family"]
    assert NEW not in out["family"]  # 帳號只露尾號
    assert not BANNED.search(out["family"] + out["say"] + "".join(out["reasons"]))


def test_family_release_then_owner_confirm_sends(url):
    hid = post(url, {"do": "transfer", "amount": 300000, "payee": NEW})[1]["id"]
    code, out = post(url, {"do": "release", "id": hid})
    assert code == 200 and out["status"] == "confirm" and "確定" in out["me"]
    assert post(url, {"do": "release", "id": hid})[1]["status"] == "confirm"  # 連按不會跳過本人確定
    code, out = post(url, {"do": "confirm", "id": hid})
    assert code == 200 and out["status"] == "done" and out["me"] == "已轉出 30 萬元到尾號 3456 的帳戶。"


def test_family_stop_means_counter(url):
    hid = post(url, {"do": "transfer", "amount": 300000, "payee": NEW})[1]["id"]
    out = post(url, {"do": "stop", "id": hid})[1]
    assert out["status"] == "counter" and "臨櫃" in out["me"] and "30 萬元沒有轉出" in out["me"]
    assert "(02)2181-0101" in out["me"]
    assert post(url, {"do": "confirm", "id": hid})[1]["status"] == "counter"  # 擋著就不能自己按確定轉出


def test_confirm_before_family_does_nothing(url):
    hid = post(url, {"do": "transfer", "amount": 300000, "payee": NEW})[1]["id"]
    out = post(url, {"do": "confirm", "id": hid})[1]
    assert out["status"] == "waiting" and "12/05 10:00" in out["me"] and "臨櫃" in out["me"]


def test_held_says_what_happens_if_no_reply(url):
    say = post(url, {"do": "transfer", "amount": 300000, "payee": NEW})[1]["say"]
    assert "12/05 10:00" in say and "沒回" in say and "臨櫃" in say


def test_unknown_id_is_404_with_plain_words(url):
    code, out = post(url, {"do": "release", "id": "nope"})
    assert code == 404 and "重新" in out["error"]


@pytest.mark.parametrize("body", [
    b"", b"not json", b"[1]", {"do": "fly"},
    {"do": "transfer", "amount": 0, "payee": NEW}, {"do": "transfer", "amount": "300000", "payee": NEW},
    {"do": "transfer", "amount": True, "payee": NEW}, {"do": "transfer", "amount": 100, "payee": "abc"},
    {"do": "transfer", "amount": 100, "payee": ""}, {"do": "transfer", "amount": 10**12, "payee": NEW},
])
def test_bad_body_400(url, body):
    code, out = post(url, body)
    assert code == 400 and out["error"]


def test_too_big_body_413(url):
    assert post(url, b'{"do": "transfer", "x": "' + b"1" * 5000 + b'"}')[0] == 413


def test_holds_capped_drop_only_oldest(url, monkeypatch):
    monkeypatch.setattr(bank, "MAX_HOLDS", 3)
    monkeypatch.setattr(app, "GAP", 0)
    ids = [post(url, {"do": "transfer", "amount": 300000, "payee": NEW})[1]["id"] for _ in range(4)]
    assert len(bank.holds) == 3
    assert post(url, {"do": "release", "id": ids[0]})[0] == 404  # 滿了只刪最舊那筆
    for hid in ids[1:]:  # 別人還在等女兒回覆的單子不能被清掉
        assert post(url, {"do": "release", "id": hid})[0] == 200


def test_held_transfers_rate_limited_429(url):
    assert post(url, {"do": "transfer", "amount": 300000, "payee": NEW})[0] == 200
    code, out = post(url, {"do": "transfer", "amount": 300000, "payee": NEW})
    assert code == 429 and "秒" in out["error"] and len(bank.holds) == 1


def test_typo_does_not_count_toward_rate_limit(url):
    assert post(url, {"do": "transfer", "amount": "abc", "payee": NEW})[0] == 400
    assert post(url, {"do": "transfer", "amount": 300000, "payee": NEW})[0] == 200  # 打錯重打不會被說太快
    assert post(url, {"do": "transfer", "amount": 3000, "payee": MOM})[0] == 200  # 沒擋下的不算


def test_registered_with_one_line():
    assert app.PAGES["/bank"].name == "bank.html" and app.APIS["/api/bank"] is bank.api


def test_page_uses_shared_kit_not_its_own_colours(url):
    with urllib.request.urlopen(url + "/bank", timeout=5) as r:
        page = r.read().decode()
    assert '<link rel="stylesheet" href="/kit/site.css">' in page and ":root" not in page
    assert 'aria-current="page"' in page and "女兒手機上看到的" in page
