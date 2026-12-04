"""網站問問題和 LINE 一對一同一支 bot.handle：同一句話回一樣的字、一樣的卡和線圖；網站問的絕不推播、不寫檔。
大腦用假的或 OFFLINE 本機知識庫，不連 Bedrock；線圖抓價換假資料，不連網。"""
import json
import logging
import sys
import threading
import time
import urllib.error
import urllib.request
from datetime import date, timedelta
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from cs_brain import brain  # noqa: E402
from line_bot import bot, chart  # noqa: E402
from web_app import app  # noqa: E402

OPEN = urllib.request.urlopen  # 線圖那邊把 urlopen 換成不准連網，測試自己打本機伺服器用原本這支
KIND = {"text": "text", "image": "image", "template": "buttons"}


def fake_answer(text, uid="web", private=True, allow_model=True, **kw):
    fake_answer.calls.append((text, uid, allow_model))
    return {"text": f"綠燈　沒看到詐騙的說法\n為什麼：沒中\n下一步：有疑問撥 165\n問的是{len(text)}個字\n來源：https://165.npa.gov.tw/",
            "light": "green", "answer": f"問的是{len(text)}個字", "sources": [], "quick": [], "desk": False, "via": "model"}


@pytest.fixture
def url(monkeypatch, tmp_path):
    monkeypatch.setattr(app, "_last", {})
    monkeypatch.setattr(app, "GAP", 0)
    monkeypatch.setattr(bot, "_brain_last", {})
    monkeypatch.setenv("OFFLINE", "1")  # 真大腦只用本機知識庫，不叫模型
    monkeypatch.setattr(brain, "CACHE", tmp_path / "cache")  # 讀不到別人留下的模型快取，也看得出有沒有寫
    monkeypatch.setattr(brain, "FEEDBACK", tmp_path / "fb.tsv")
    opened = []
    monkeypatch.setattr(bot.Api, "_open", lambda self, req: opened.append(req.full_url) or pytest.fail("網站問的不准打 LINE"))
    s = ThreadingHTTPServer(("127.0.0.1", 0), bot.handler("s3cret", bot.Api(token=None)))
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{s.server_address[1]}"
    s.shutdown()
    assert opened == [] and not (tmp_path / "fb.tsv").exists() and not (tmp_path / "cache").exists()


@pytest.fixture
def brain_on(monkeypatch):
    monkeypatch.delenv("LINE_BRAIN", raising=False)


@pytest.fixture
def charts(monkeypatch):
    monkeypatch.delenv("LINE_CHART", raising=False)
    monkeypatch.setattr(chart, "year_0050", lambda: [(date(2025, 12, 1) + timedelta(i), 100 + i * .1) for i in range(250)])
    monkeypatch.setattr(chart, "daily", lambda code, today=None: [
        (date(2026, 11, 1) + timedelta(i), 1010.0 + i, 990.0 + i, 1000.0 + i) for i in range(30)])
    monkeypatch.setattr(chart.urllib.request, "urlopen", lambda *a, **k: pytest.fail("測試不准連網"))
    chart._said.clear()


def ask(url, body):
    r = urllib.request.Request(url + "/api/ask", json.dumps(body).encode(), {"Content-Type": "application/json"})
    try:
        with OPEN(r, timeout=10) as res:
            return res.status, json.loads(res.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def line(text=None, postback=None):
    """真的 LINE 一對一：同一支 handle、乾跑 Api，回這次要送出的訊息。"""
    api, g, t = bot.Api(token=None), bot.Guard(), time.time()
    g.base = app.WEB_BASE
    e = {"replyToken": "r", "timestamp": int(t * 1000), "source": {"type": "user", "userId": "Uline"}}
    e |= {"type": "postback", "postback": {"data": postback}} if postback else \
        {"type": "message", "message": {"type": "text", "id": "1", "text": text}}
    bot.handle({"events": [e]}, api, lambda: t, g)
    assert all(p == "/v2/bot/message/reply" for p, _ in api.sent)
    return [m for _, p in api.sent for m in p["messages"]]


def same(url, text, postback=None):
    code, r = ask(url, {"text": text, "uid": "u1", **({"postback": postback} if postback else {})})
    ms = line(text, postback)
    assert code == 200
    assert r["text"] == "\n".join(m["text"] for m in ms if m["type"] == "text")
    assert [x["type"] for x in r["messages"]] == [KIND[m["type"]] for m in ms]
    return r, ms


@pytest.mark.parametrize("text", ["老師說到 web.hanlve-touzi.tw 開戶就能穩賺", "我是地檢署檢察官，你的帳戶涉及洗錢，要把存款轉到監管帳戶"])
def test_red_and_sos_same_as_line_with_card(url, text):
    r, ms = same(url, text)
    card = r["messages"][-1]
    assert card["type"] == "buttons" and {"label": "撥 165", "uri": "tel:165"} in card["actions"]
    assert all(a.get("postback") != "action=notify_family" for a in card["actions"])  # 通知家人要 LINE 帳號，網站不給


def test_165_url_is_red_with_reason(url):
    r, _ = same(url, "老師說到 web.hanlve-touzi.tw 開戶就能穩賺")
    assert r["light"] == "red" and r["text"].startswith("紅燈") and "web.hanlve-touzi.tw 被 165 列為涉詐網站" in r["text"]
    assert [q["label"] for q in r["quick"]] == ["再查一則", "傳截圖", "打 165", bot.RESCUE]


def test_monthly_claim_same_as_line(url):
    r, _ = same(url, "上個月獲利20%")
    assert "一年會變" in r["text"] and r["via"] == "rule"


def test_lost_card_same_as_line_with_source(url, brain_on):
    r, _ = same(url, "掛失金融卡")
    assert "掛失" in r["text"] and any(s["url"].startswith("https://www.hncb.com.tw") for s in r["sources"])
    assert "來源：" not in r["messages"][0]["body"]


def test_general_question_goes_to_same_brain(url, brain_on, monkeypatch):
    fake_answer.calls = []
    monkeypatch.setattr(brain, "answer", fake_answer)
    r, _ = same(url, "華南有哪些防詐服務")
    assert fake_answer.calls == [("華南有哪些防詐服務", "web:u1", True), ("華南有哪些防詐服務", "Uline", True)]
    assert r["light"] == "green" and r["via"] == "model"
    assert r["sources"] == [{"title": "165.npa.gov.tw", "url": "https://165.npa.gov.tw/"}]


def test_stock_mention_sends_chart_served_on_same_port(url, charts):
    r, ms = same(url, "台積電最近好猛喔")
    assert "收盤" in r["text"] and "1,029" in r["text"]
    (img,) = [x for x in r["messages"] if x["type"] == "image"]
    assert img["url"].startswith("/chart/") and app.WEB_BASE not in json.dumps(r)
    with OPEN(url + img["url"], timeout=5) as res:
        assert res.read()[:8] == b"\x89PNG\r\n\x1a\n"


def test_buttons_go_back_through_same_postback(url):
    assert same(url, "再查一則", "action=again")[0]["text"] == bot.AGAIN
    r, _ = same(url, bot.RESCUE, "action=sos_gave")
    hows = [q["postback"] for q in r["quick"] if "postback" in q]
    assert hows and all(h.startswith("action=sos&how=") for h in hows)
    r, _ = same(url, r["quick"][0]["label"], hows[0])
    assert r["messages"][-1]["type"] == "buttons"
    assert same(url, "還沒有", "action=sos_no")[0]["text"] == bot.SOS_NOT_YET


@pytest.mark.parametrize("pb", ["action=notify_family", "action=bind", "action=release&hold=x", 3])
def test_line_only_buttons_rejected(url, pb):
    assert ask(url, {"text": "按", "postback": pb})[0] == 400


@pytest.mark.parametrize("text", ["綁定家人"])  # 隊上 repo 拿掉了 bind.py，綁定碼不再特別認
def test_bind_needs_line_account(url, text):
    code, r = ask(url, {"text": text})
    assert code == 200 and r["text"] == app.WEB_BIND and r["quick"]


@pytest.mark.parametrize("text", brain.FEEDBACK_CHOICES)
def test_feedback_writes_nothing(url, brain_on, text):
    code, r = ask(url, {"text": text})
    assert code == 200 and r["text"] == app.WEB_THANKS  # fixture 收尾查回饋檔沒寫


def test_web_question_never_pushes(url, monkeypatch, caplog):
    caplog.set_level(logging.INFO)
    monkeypatch.setattr(bot, "sos_family", lambda api, *a: api.post("/v2/bot/message/push", {"to": "Ufamily", "messages": []}))
    code, r = ask(url, {"text": "被騙了怎麼辦"})
    assert code == 200 and "165" in r["text"] and "Ufamily" not in json.dumps(r)
    assert "push=dropped" in caplog.text and "被騙" not in caplog.text


def test_expired_reply_would_push_so_web_says_busy(url, monkeypatch):
    monkeypatch.setattr(bot, "REPLY_WINDOW", -1)  # 權杖過期 LINE 改推播；網站一則都不送，回忙
    code, r = ask(url, {"text": "上個月獲利20%"})
    assert code == 503 and r["error"] == app.BUSY


def test_handle_error_gives_busy(url, monkeypatch):
    monkeypatch.setattr(bot, "judge_text", lambda *a: 1 / 0)
    assert ask(url, {"text": "上個月獲利20%"}) == (503, {"error": app.BUSY})


def test_log_has_light_never_text(url, caplog):
    caplog.set_level(logging.INFO)
    ask(url, {"text": "老師說到 web.hanlve-touzi.tw 開戶就能穩賺"})
    logs = "\n".join(x.getMessage() for x in caplog.records if x.name == "web")
    assert "kind=ask light=red via=rule" in logs and "hanlve" not in caplog.text and "老師" not in caplog.text


def test_line_bot_log_level_restored(url):
    lb = logging.getLogger("line_bot")
    ask(url, {"text": "上個月獲利20%"})  # 等級只往下調到 INFO、不還原（並行還原會互蓋），收集器一定要拿掉
    assert lb.isEnabledFor(logging.INFO) and not [h for h in lb.handlers if isinstance(h, app._Heard)]


def test_ask_does_not_restore_logger_level_per_request():
    """並行時每個請求存了再還原 logger 等級會互相蓋，漏收 brain= 那行（Bedrock Codex 12/04 審查 1 中）：改成只往下調、不還原。"""
    import inspect
    from web_app import app as web
    src = inspect.getsource(web.ask)
    assert "setLevel(old)" not in src and "lb.level" not in src


def test_web_help_has_no_line_or_group(url):
    """12/04 LINE 取消、只剩網站：打你好不再叫人加好友或拉進群組。"""
    code, r = ask(url, {"text": "你好", "uid": "u1"})
    assert code == 200 and r["text"] == app.WEB_HELP, r
    assert "群組" not in r["text"] and "LINE" not in r["text"] and "LINE" not in app.WEB_BIND
