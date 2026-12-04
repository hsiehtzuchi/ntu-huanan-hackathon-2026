"""第 52 輪 JUDGE_51 第 2 件：P2、P7。綁好了那句不說會擋匯款、推播不寫示範和王阿嬤、一對一求救推給綁好的家人一則。
全程不叫 Bedrock、不連 LINE：Api(token=None) 只記 sent。"""
import os
import re
from pathlib import Path

from test_bot import bot
rules = bot.rules


ELDER, KID = {"type": "user", "userId": "Uelder"}, {"type": "user", "userId": "Ukid"}
STRANGER = {"type": "user", "userId": "Ustranger"}
GROUP = {"type": "group", "groupId": "Cfam", "userId": "Uother"}
SOS = "我剛剛匯了五萬給投資老師，現在聯絡不到他"
BAD = ("王阿嬤", "示範", "匯款被擋下", "打給她", "等她")
PRODUCT = Path(__file__).resolve().parents[2] / "demo/cs_kb/src/product.md"


def run():
    os.environ["LINE_BRAIN"] = "0"
    t = [1_764_660_000.0]
    g, api = bot.Guard(group_mode=True), bot.Api(token=None)

    def ev(src, **e):
        n = len(api.sent)
        bot.handle({"events": [{"replyToken": "rt", "timestamp": int(t[0] * 1000), "source": src, **e}]}, api, lambda: t[0], g)
        t[0] += 1
        return api.sent[n:]
    say = lambda src, x: ev(src, type="message", message={"type": "text", "id": "m", "text": x})
    code = re.search(r"\d{6}", str(say(ELDER, "綁定家人"))).group()
    done = say(KID, code)
    return g, api, ev, say, done


def texts(sent):
    return [m.get("text") or m.get("altText") or "" for _, p in sent for m in p.get("messages", [])]


def to_kid(sent):
    return [m.get("text", "") for path, p in sent if p.get("to") == "Ukid" for m in p["messages"]]


def test_bound_reply_matches_product_no_demo_name():
    *_, done = run()
    reply = " ".join(texts(done))
    assert not any(w in reply for w in BAD), reply
    assert "不會擋匯款" in reply and ("求救" in reply or "給出去" in reply)


def test_pushes_have_no_demo_words_or_demo_name():
    g, api, ev, say, _ = run()
    say(ELDER, "這個網站可以投資嗎 https://web.hanlve-touzi.tw/vip")
    ev(ELDER, type="postback", postback={"data": "action=notify_family"})
    say(GROUP, "老師帶單保證獲利，每天穩賺百分之十，名額有限快加入")
    ev(GROUP, type="leave")
    pushed = to_kid(api.sent)
    assert len(pushed) == 3, pushed
    assert not any(w in p for p in pushed for w in BAD), pushed


def test_private_sos_pushes_family_once_without_text():
    g, api, ev, say, _ = run()
    n = len(api.sent)
    say(ELDER, SOS)
    pushed = to_kid(api.sent[n:])
    assert len(pushed) == 1, pushed
    assert "165" in pushed[0] and "五萬" not in pushed[0] and "老師" not in pushed[0]  # 不帶原文
    assert not any(w in pushed[0] for w in BAD)
    say(ELDER, SOS)  # 10 分鐘內再說一次不重推
    assert len(to_kid(api.sent[n:])) == 1


def test_sos_after_pressing_how_pushes_family():
    g, api, ev, say, _ = run()
    n = len(api.sent)
    ev(ELDER, type="postback", postback={"data": "action=sos&how=cash"})
    assert len(to_kid(api.sent[n:])) == 1


def test_stranger_sos_does_not_push_owners_family():
    g, api, ev, say, _ = run()
    n = len(api.sent)
    say(STRANGER, SOS)
    assert to_kid(api.sent[n:]) == []


def test_sos_reply_unchanged_by_push():
    g, api, ev, say, _ = run()
    n = len(api.sent)
    say(ELDER, SOS)
    replies = [p for path, p in api.sent[n:] if path.endswith("/reply")]
    assert len(replies) == 1 and replies[0]["messages"][0]["text"] == bot.sos_text(SOS)


def test_rules_notify_text_has_no_demo_prefix():
    hold = rules.check(rules.parse_rule(bot.DEMO_RULE) if isinstance(bot.DEMO_RULE, str) else bot.DEMO_RULE, {},
                       {"amount": 300_000, "payee": "0081234567890123"}, bot.when(1_764_660_000.0))
    assert hold["hold"] and not rules.notify_text(hold, "你家長輩").startswith("示範")


def test_product_binding_section_is_clear():
    md = PRODUCT.read_text(encoding="utf-8")
    seg = md.split("## 怎麼綁定家人", 1)[1].split("\n## ", 1)[0]
    assert "給出去" in seg and "不會擋匯款" in seg  # 一對一求救也通知家人
    faq = md.split("## 綁定家人和拉進群組有什麼不同", 1)[1].split("\n## ", 1)[0]
    for w in ("一位長輩", "蓋掉", "手機", "拉進群組", "兩件事"):
        assert w in faq, w
