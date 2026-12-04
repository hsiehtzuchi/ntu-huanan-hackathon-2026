"""12/03 17:4x：群組裡 @機器人 或只打說明、怎麼用這類才回；你好、早安、謝謝不回；沒叫照舊安靜，加入照舊不講話。"""
import pytest

from test_bot import NOW, bot, ev, text


def run(events, guard=None):
    api = bot.Api(token=None)
    bot.handle({"events": events}, api, lambda: NOW, guard or bot.Guard(group_mode=True))
    return api


def said(api):
    return [m.get("text") or m.get("altText") or "" for _, p in api.sent for m in p["messages"]]


def at_bot(t):
    return text(t) | {"message": {**text(t)["message"], "mention": {"mentionees": [{"index": 0, "length": 6, "isSelf": True}]}}}


@pytest.mark.parametrize("e", [text("說明"), text("小幫手怎麼用"), text("你是誰？"), at_bot("@老師你哪位 在嗎")])
def test_called_in_group_replies_help(e):
    assert said(run([e])) == [bot.HELP]


def test_at_bot_with_question_gets_light():
    api = run([at_bot("@老師你哪位 這個老師說保證獲利穩賺不賠，要先繳保證金才能出金")])
    assert api.sent and bot.HELP not in said(api)


@pytest.mark.parametrize("e", [text("今天晚餐吃什麼"), text("你好"), text("早安"), text("謝謝"), ev("join"),
                               text("@All 早安") | {"message": {"type": "text", "id": "m", "text": "@All 早安",
                                                            "mention": {"mentionees": [{"type": "all", "index": 0, "length": 4}]}}},
                               at_bot("@某人 你好") | {"message": {"type": "text", "id": "m", "text": "@某人 吃飯",
                                                               "mention": {"mentionees": [{"isSelf": False}]}}}])
def test_not_called_stays_silent(e):
    assert run([e]).sent == []


# 12/03 18:1x 使用者原話：我不是有說我上個月獲利20%
@pytest.mark.parametrize("t,x", [("我上個月獲利20%", "8.9 倍"), ("我上個月獲利 20 %", "8.9 倍"),
                                 ("老師帶我上個月獲利20%，名額剩三個", "8.9 倍"), ("每天穩賺3%", "1,000 倍以上"),
                                 ("這週賺了快 5 趴", "12.6 倍"), ("今天獲利2000%", "1,000 倍以上"),
                                 ("上禮拜賺5%", "12.6 倍"), ("上個月賺3%，這個月賺20%", "8.9 倍"),
                                 ("上個月獲利1,200%", "1,000 倍以上")])
def test_short_term_claim_replies_in_group(t, x):
    (msg,) = said(run([text(t)]))
    assert x in msg and "對帳單" in msg


def test_claim_also_in_private():
    e = text("我上個月獲利20%") | {"source": {"type": "user", "userId": "Ugrandma"}}
    assert any("8.9 倍" in m for m in said(run([e])))


YELLOW = "老師帶單保證獲利，上個月獲利20%"


def test_claim_with_scam_talk_pushes_family_and_replies():
    api = run([text(YELLOW)], bot.Guard(group_mode=True, family="Udaughter"))
    (r, (lp, rp)), (p, (pp,)) = [(path, p["messages"]) for path, p in api.sent]
    assert r.endswith("/reply") and lp["text"].startswith("黃燈") and "8.9 倍" in rp["text"]  # 先回群組燈號和算報酬（12/04 黃燈也出聲）
    assert p.endswith("/push") and "已經在群組提醒" in pp["text"]


@pytest.mark.parametrize("g", [bot.Guard(group_mode=True, chatty=True), None])
def test_yellow_keeps_light_and_claim(g):
    e = at_bot("@老師你哪位 " + YELLOW) if g is None else text(YELLOW)
    light, claim = said(run([e], g))
    assert light.startswith("黃燈") and "8.9 倍" in claim


def test_private_yellow_keeps_light_and_claim():
    e = text(YELLOW) | {"source": {"type": "user", "userId": "Ugrandma"}}
    light, claim = said(run([e]))[:2]
    assert light.startswith("黃燈") and "8.9 倍" in claim


def test_family_push_failure_still_replies_group():
    class Api(bot.Api):
        def post(self, path, payload):
            if path.endswith("/push"):
                raise OSError("403")
            super().post(path, payload)
    api = Api(token=None)
    bot.handle({"events": [text(YELLOW)]}, api, lambda: NOW, bot.Guard(group_mode=True, family="Udaughter"))  # handle 會接住推播錯
    assert any("8.9 倍" in m for m in said(api))


def test_private_sos_hints_beat_claim():
    e = text("上個月獲利20%，對方跟我要驗證碼") | {"source": {"type": "user", "userId": "Ugrandma"}}
    assert "8.9 倍" not in "".join(said(run([e])))


def test_chatty_plain_chat_still_green():
    assert said(run([text("今天晚餐吃什麼")], bot.Guard(group_mode=True, chatty=True))) == [bot.CHATTY_GREEN]


def test_group_mode_off_claim_silent():
    assert run([text("上個月獲利20%")], bot.Guard(group_mode=False)).sent == []


@pytest.mark.parametrize("t", ["我上個月股票賺了 3%", "上個月電費漲了20%", "這個月營收成長20%", "今年獲利20%",
                               "上個月沒賺20%", "上個月獲利-20%", "上週聊到收益。20%的人到場", "上個月虧了20%"])
def test_normal_money_talk_stays_silent(t):
    assert run([text(t)]).sent == []


@pytest.mark.parametrize("t", ["我上個月獲利200%", YELLOW])
def test_group_warnings_come_with_scuba_cat(t):
    """12/04 使用者：我說獲利200%你也要回…還有我的scuba cat呢。群組出聲警告第二則是梗圖；沒有公開網址不配。"""
    g = bot.Guard(group_mode=True)
    g.base = "https://bot.example"
    msgs = [m for _, p in run([text(t)], g).sent if p.get("replyToken") for m in p["messages"]]
    assert msgs[1]["type"] == "flex" and msgs[1]["contents"]["hero"]["url"] == "https://bot.example/meme.png"
    assert all(m["type"] == "text" for _, p in run([text(t)]).sent for m in p["messages"])


def test_green_called_has_no_cat():
    g = bot.Guard(group_mode=True)
    g.base = "https://bot.example"
    assert all(m["type"] == "text" for _, p in run([text("說明")], g).sent for m in p["messages"])



def test_line_redelivery_same_event_replies_once():
    """12/04 使用者：同一則訊息發了兩次。LINE 重送同一個 webhookEventId 只回一次。"""
    e = text("我上個月獲利200%") | {"webhookEventId": "01HTESTDUP"}
    api = bot.Api(token=None)
    bot.handle({"events": [e]}, api, lambda: NOW, bot.Guard(group_mode=True))
    bot.handle({"events": [e | {"deliveryContext": {"isRedelivery": True}}]}, api, lambda: NOW + 62, bot.Guard(group_mode=True))
    assert len(api.sent) == 1
    fresh = text("我上個月獲利200%") | {"webhookEventId": "01HTESTNEW", "deliveryContext": {"isRedelivery": True}}
    bot.handle({"events": [fresh]}, api, lambda: NOW + 62, bot.Guard(group_mode=True))
    assert len(api.sent) == 1  # 重開後沒看過的重送也跳過，不然權杖過期會變推播再發一次
