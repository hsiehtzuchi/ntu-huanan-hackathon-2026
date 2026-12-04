"""/check 頁和 POST /api/check：叫 line_bot 的 judge_text，回燈號、原因、下一步和出處。
judge_text 全在本機比對，不連 LINE、不連 Bedrock、不讀圖；大腦換成會爆的假函式，證明這頁不碰模型。"""
import json
import logging
import re
import sys
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from cs_brain import brain  # noqa: E402
from line_bot import bot  # noqa: E402
from web_app import app, check  # noqa: E402

BANNED = re.compile(r"示範|模擬|乾跑|假資料|demo|測試模式|127\.0\.0\.1|localhost", re.I)
LISTED = "老師說這個平台穩賺 https://web.hanlve-touzi.tw/vip 快去開戶"
TALK = "老師保證獲利，每月穩賺 10%，名額有限今天截止，快匯款到這個帳戶"


@pytest.fixture
def url(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("/api/check 不准叫大腦")
    monkeypatch.setattr(brain, "answer", boom)
    s = ThreadingHTTPServer(("127.0.0.1", 0), bot.handler("s3cret", bot.Api(token="fake-token", base="http://127.0.0.1:9")))
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{s.server_address[1]}"
    s.shutdown()


def post(url, data):
    body = data if isinstance(data, bytes) else json.dumps(data).encode()
    r = urllib.request.Request(url + "/api/check", body, {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(r, timeout=5) as res:
            return res.status, json.loads(res.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def calls(r):
    return [n["uri"] for n in r["next"]]


def test_check_page_served_and_posts_to_api(url):
    with urllib.request.urlopen(url + "/check", timeout=5) as res:
        page = res.read().decode()
    assert res.status == 200 and "/api/check" in page and "<textarea" in page
    assert not BANNED.search(page)


def test_listed_url_is_red_with_165_list_source(url):
    code, r = post(url, {"text": LISTED})
    assert code == 200 and r["light"] == "red"
    assert "hanlve-touzi.tw" in r["reasons"][0] and "165" in r["reasons"][0]
    assert any("data.gov.tw" in s["url"] for s in r["sources"])
    assert "tel:165" in calls(r) and "tel:0221810101" in calls(r)
    assert r["evidence"]


def test_scam_talk_is_yellow_with_reasons(url):
    code, r = post(url, {"text": TALK})
    assert code == 200 and r["light"] == "yellow"
    assert any("話術" in s for s in r["reasons"]) and r["sources"]
    assert "tel:165" in calls(r)


def test_unlisted_url_says_not_found_not_safe(url):
    code, r = post(url, {"text": "https://www.hncb.com.tw/"})
    assert code == 200 and r["light"] == "none"
    assert "沒中不代表安全" in r["title"] + "".join(r["reasons"])
    assert any("hncb.com.tw" in e and "不在 165" in e for e in r["evidence"])
    assert not any("安全" in s for s in r["reasons"] if "不代表" not in s)


def test_money_already_gone_gives_three_steps(url):
    code, r = post(url, {"text": "我已經匯了 30 萬給投資老師，現在出不了金"})
    assert code == 200 and r["light"] == "sos"
    assert any("165" in s for s in r["steps"]) and "tel:110" in calls(r)


def test_plain_chat_is_none_and_never_green(url):
    code, r = post(url, {"text": "明天中午一起吃飯嗎"})
    assert code == 200 and r["light"] == "none" and r["evidence"] == []


@pytest.mark.parametrize("body", [b"", b"not json", b'{"text": ""}', b'{"text": 3}'])
def test_bad_body_400(url, body):
    code, r = post(url, body)
    assert code == 400 and r["error"]


def test_too_long_413(url):
    assert post(url, {"text": "字" * 5000})[0] == 413


def test_log_has_light_never_text(url, caplog):
    caplog.set_level(logging.INFO)
    post(url, {"text": LISTED})
    logs = "\n".join(r.getMessage() for r in caplog.records)
    assert "kind=check" in logs and "light=red" in logs
    assert "hanlve" not in logs and "老師" not in logs


def test_registered_once_each():
    assert app.PAGES["/check"].name == "check.html" and app.APIS["/api/check"] is check.api


def test_rule_error_gives_friendly_503(url, monkeypatch):
    def boom(text):
        raise RuntimeError("壞了")
    monkeypatch.setattr(check, "judge", boom)
    code, r = post(url, {"text": "你好"})
    assert code == 503 and "165" in r["error"]


FAKE_COP = "我是台北地檢署檢察官，你的帳戶涉及洗錢，請把存款轉到監管帳戶配合調查"


def test_sos_has_exactly_three_steps_and_step_two_is_stop_payment(url):
    code, r = post(url, {"text": "我已經匯了 30 萬給投資老師，現在出不了金"})
    assert code == 200 and r["light"] == "sos"
    assert len(r["steps"]) == 3 and "止付" in r["steps"][1] and "165" in r["steps"][0]
    assert not any(re.match(r"\d\.", s) for s in r["steps"])  # 號碼交給畫面的清單編
    assert "第 2 步" not in "".join(r["lede"])  # 說明放清單外，不再引用步驟號


def test_fake_prosecutor_text_names_the_trick_first(url):
    code, r = post(url, {"text": FAKE_COP})
    assert code == 200 and r["light"] == "sos" and len(r["steps"]) == 3
    assert "假" in r["lede"][0] and "監管帳戶" in r["lede"][0]
    assert not any("你說的情況" in s for s in r["lede"] + r["steps"])


def test_cancel_installment_text_names_the_trick_first(url):
    code, r = post(url, {"text": "您好這裡是購物網客服，系統誤設成分期，要請您到 ATM 解除分期"})
    assert code == 200 and r["light"] == "sos"
    assert "假" in r["lede"][0] and "解除分期" in r["lede"][0]


def test_page_domain_count_matches_165_list():
    import site_check
    page = app.PAGES["/check"].read_text(encoding="utf-8")
    assert f"{site_check.check('https://a.tw')['domains']:,} 個涉詐網域" in page  # 名單更新了，首屏的數字要跟著改


def test_page_has_design_skeleton():
    page = app.PAGES["/check"].read_text(encoding="utf-8")
    for part in ('<header class="nav">', '<main id="top">', '<section class="hero"'):  # 第 3 輪拿掉頁尾，和兄弟頁一樣
        assert part in page


@pytest.mark.parametrize("text", ["政府發補助 每人 6000 元 點這裡登記 https://bit.ly/3abcde", "領補助 reurl.cc/AbCd 快"])
def test_short_url_warns_cannot_see_destination(url, text):
    code, r = post(url, {"text": text})
    assert code == 200 and any("短網址" in s and "先不要點" in s for s in r["reasons"])


def test_unlisted_strange_url_says_dont_click_but_bank_own_site_does_not(url):
    _, r = post(url, {"text": "你的包裹地址有誤 https://post-tw-help.top/a 請更新"})
    assert r["light"] == "none" and any("先不要點" in s for s in r["reasons"])
    _, r = post(url, {"text": "https://www.hncb.com.tw/"})
    assert not any("先不要點" in s for s in r["reasons"])
    _, r = post(url, {"text": "明天中午一起吃飯嗎"})
    assert not any("先不要點" in s for s in r["reasons"])


def test_page_header_and_h1_match_sibling_pages():
    page = app.PAGES["/check"].read_text(encoding="utf-8")
    assert 'href="/check" aria-current="page"' in page  # 第 3 輪起導覽列和字級吃 kit，全站一樣（test_site_kit）
    assert "h1 {" not in page and "font-size: 48px" not in page
    assert "maxlength" not in page  # 超過字數交給伺服器回訊息太長了，瀏覽器不准偷偷截掉


@pytest.mark.parametrize("text", ["你的包裹地址有誤 https://post-tw-help.top/a 請更新", "https://bit.ly/3abcXYZ 點這裡領補助"])
def test_link_hint_title_says_dont_click_not_no_problem(url, text):
    _, r = post(url, {"text": text})  # 第 3 輪標題寫沒查到問題、下面卻叫人先不要點，陌生評審說容易先讀成安全
    assert r["light"] == "none" and "沒查到問題" not in r["title"] and "先不要點" in r["title"]


@pytest.mark.parametrize("text", ["明天中午一起吃飯嗎", "https://www.hncb.com.tw/"])
def test_no_hint_keeps_not_found_title(url, text):
    _, r = post(url, {"text": text})
    assert r["title"] == check.TITLE["none"]
