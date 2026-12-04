"""第 37 輪：LINE_GROUP_MODE 沒設就不處理群組文字和圖片，join 回一句群組模式未開，leave 照推家人；一對一不受影響。"""
import logging

import pytest

from test_bot import GROUP, NOW, bot, ev, image, text

URL = "https://web.hanlve-touzi.tw"
FORWARD = [  # 評審第 26 輪探針轉貼網址那 4 句，這裡從群組發
    "老師叫我去ATM匯款到這個網站 " + URL,
    "他說帳戶被凍結要先在這裡登入 " + URL,
    "你幫我看這個網站 " + URL + " 他說要先繳手續費才能領",
    URL + " 這個我能投嗎",
]


def run(events, guard):
    api = bot.Api(token=None)
    bot.handle({"events": events}, api, lambda: NOW, guard)
    return api


@pytest.mark.parametrize("t", FORWARD)
def test_group_off_by_default_silent_no_push_no_light(t, monkeypatch, caplog):
    monkeypatch.delenv("LINE_GROUP_MODE", raising=False)
    caplog.set_level(logging.INFO)
    api = run([text(t)], bot.Guard(family="Udaughter"))
    assert api.sent == []  # 0 則回覆、0 則推播
    assert "light=" not in caplog.text


def test_group_off_image_silent(monkeypatch):
    monkeypatch.delenv("LINE_GROUP_MODE", raising=False)
    api = run([image()], bot.Guard(family="Udaughter"))
    assert api.sent == []


@pytest.mark.parametrize("t", FORWARD)
def test_group_on_red(t, monkeypatch):
    monkeypatch.setenv("LINE_GROUP_MODE", "1")
    api = run([text(t)], bot.Guard())
    assert any("紅燈" in (m.get("text") or m.get("altText") or "") for _, p in api.sent for m in p["messages"])


def test_group_off_join_silent_and_leave_still_pushes(monkeypatch):
    monkeypatch.delenv("LINE_GROUP_MODE", raising=False)
    api = run([ev("join"), ev("leave")], bot.Guard(family="Udaughter"))
    (path2, p2), = api.sent  # join 一則都不送（DIRECTION 15:1x）
    assert path2.endswith("/push") and p2["to"] == "Udaughter"


def test_private_unaffected_when_group_off(monkeypatch):
    monkeypatch.delenv("LINE_GROUP_MODE", raising=False)
    e = text(FORWARD[0]) | {"source": {"type": "user", "userId": "Ugrandma"}}
    assert run([e], bot.Guard()).sent  # 一對一照舊回


def test_demo_reset_keeps_group_mode(monkeypatch):
    monkeypatch.setenv("LINE_GROUP_MODE", "1")
    g = bot.Guard()
    monkeypatch.delenv("LINE_GROUP_MODE")
    bot.demo({"do": "reset"}, bot.Api(token=None), g)
    assert g.group_mode


def test_from_env_reads_group_mode(monkeypatch):
    for k in ("LINE_CHANNEL_ACCESS_TOKEN", "LINE_CHANNEL_SECRET"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.delenv("LINE_GROUP_MODE", raising=False)
    assert not bot.from_env()[2].group_mode
    monkeypatch.setenv("LINE_GROUP_MODE", "1")
    assert bot.from_env()[2].group_mode
    assert GROUP["type"] == "group"


def test_demo_mode_reports_group_mode():
    """第 39 輪：仿 LINE 頁載入時問一次，關著就在步驟區上面寫出來。"""
    for on in (True, False):
        assert bot.demo({"do": "mode"}, bot.Api(token=None), bot.Guard(group_mode=on)) == {"out": None, "sent": [], "group_mode": on}
