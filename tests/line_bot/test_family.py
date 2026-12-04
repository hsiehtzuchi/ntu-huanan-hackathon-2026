"""LINE 機器人第 2 輪：通知家人、擋錢推播給女兒、放行和先擋著、關保護走冷靜期、from_env 和壞本文。"""
import json
import logging
import urllib.error
import urllib.request

import pytest

from test_bot import NOW, SCAM, FakeLine, _serve, bot, ev, sign, text

DAUGHTER = "Udaughter"
BIG = {"type": "transfer", "amount": 300_000, "payee": "0081234567890123"}


@pytest.fixture
def api():
    return bot.Api(token=None)


@pytest.fixture
def guard():
    return bot.Guard(family=DAUGHTER)


def at(t):
    return lambda: t


def press(data, who=DAUGHTER):
    e = ev("postback", postback={"data": data})
    e["source"] = {"type": "user", "userId": who} if who else ev("x")["source"]
    return e


def pushes_to(api, who):
    return [p for path, p in api.sent if path == "/v2/bot/message/push" and p["to"] == who]


def buttons(msgs):
    return [a["data"] for m in msgs if m["type"] == "template" for a in m["template"]["actions"]
            if a["type"] == "postback"]


def test_notify_family_pushes_daughter(api, guard):
    bot.handle({"events": [text(SCAM), press("action=notify_family", who=None)]}, api, at(NOW), guard)
    (fam,) = pushes_to(api, DAUGHTER)
    assert bot.OWNER in fam["messages"][0]["text"] and "165" in fam["messages"][0]["text"]
    group = api.sent[2][1]
    assert api.sent[2][0] == "/v2/bot/message/reply" and "通知家人" in group["messages"][0]["text"]
    assert buttons(group["messages"]) == []


def test_notify_family_without_family_set(api):
    bot.handle({"events": [press("action=notify_family", who=None)]}, api, at(NOW), bot.Guard(family=None))
    (path, p), = api.sent
    assert path == "/v2/bot/message/reply" and "165" in p["messages"][0]["text"]


def test_big_transfer_held_and_daughter_gets_buttons(api, guard):
    out = bot.bank(BIG, api, guard, at(NOW))
    assert out["hold"] is True
    (fam,) = pushes_to(api, DAUGHTER)
    assert "30 萬元" in fam["messages"][0]["text"] and "尾號 0123" in fam["messages"][0]["text"]
    assert buttons(fam["messages"]) == [f"action=release&hold={out['id']}", f"action=stop&hold={out['id']}"]


def test_small_transfer_passes_silently(api, guard):
    assert bot.bank({"type": "transfer", "amount": 3_000, "payee": "0081234567890123"}, api, guard, at(NOW)) == {"hold": False}
    assert api.sent == []


def test_daughter_release_and_stop(api, guard):
    a = bot.bank(BIG, api, guard, at(NOW))["id"]
    b = bot.bank({**BIG, "payee": "0089999999999999"}, api, guard, at(NOW))["id"]
    bot.handle({"events": [press(f"action=release&hold={a}"), press(f"action=stop&hold={b}")]}, api, at(NOW + 30), guard)
    assert bot.rules.status(guard.holds[a], bot.when(NOW + 30)) == "confirm"
    assert bot.rules.status(guard.holds[b], bot.when(NOW + 30)) == "counter"
    replies = [p["messages"][0]["text"] for path, p in api.sent if path.endswith("reply")]
    assert "放行" in replies[0] and "臨櫃" in replies[1]


def test_stranger_cannot_press_family_buttons(api, guard):
    hid = bot.bank(BIG, api, guard, at(NOW))["id"]
    api.sent.clear()
    bot.handle({"events": [press(f"action=release&hold={hid}", who="Uteacher")]}, api, at(NOW), guard)
    assert guard.holds[hid]["family"] is None and api.sent == []


def test_turn_off_protection_waits_cooldown(api, guard):
    out = bot.bank({"type": "change", "rule": None}, api, guard, at(NOW))
    assert out["hold"] is True and guard.rule is not None
    (fam,) = pushes_to(api, DAUGHTER)
    assert "冷靜期" in fam["messages"][0]["text"] and "同意關掉保護" in fam["messages"][0]["text"]
    assert bot.bank(BIG, api, guard, at(NOW + 3600))["hold"] is True  # 冷靜期內照擋
    bot.handle({"events": [press(f"action=release&hold={out['id']}")]}, api, at(NOW + 3700), guard)
    assert guard.rule is None


def test_cooldown_ends_without_reply_applies(api, guard):
    bot.bank({"type": "change", "rule": None}, api, guard, at(NOW))
    assert bot.bank(BIG, api, guard, at(NOW + 25 * 3600)) == {"hold": False}


def test_stricter_rule_applies_now(api, guard):
    new = {**bot.DEMO_RULE, "min_amount": 10_000}
    assert bot.bank({"type": "change", "rule": new}, api, guard, at(NOW)) == {"hold": False}
    assert guard.rule == new and api.sent == []


def test_bad_bank_event_rejected(api, guard):
    with pytest.raises(bot.rules.RuleError):
        bot.bank({"type": "transfer", "amount": "30萬", "payee": "1"}, api, guard, at(NOW))


def test_bank_log_has_no_amount_or_account(api, guard, caplog):
    caplog.set_level(logging.DEBUG)
    hid = bot.bank(BIG, api, guard, at(NOW))["id"]
    bot.handle({"events": [press(f"action=stop&hold={hid}")]}, api, at(NOW), guard)
    assert "event=bank kind=transfer hold=True" in caplog.text
    for w in ("300", "0123", "Udaughter", "王阿嬤"):
        assert w not in caplog.text


def test_from_env_token_without_secret_refuses(monkeypatch):
    monkeypatch.setenv("LINE_CHANNEL_ACCESS_TOKEN", "fake-token")
    monkeypatch.delenv("LINE_CHANNEL_SECRET", raising=False)
    with pytest.raises(SystemExit):
        bot.from_env()


def test_from_env_reads_family(monkeypatch):
    monkeypatch.setenv("LINE_CHANNEL_ACCESS_TOKEN", "fake-token")
    monkeypatch.setenv("LINE_CHANNEL_SECRET", "s3cret")
    monkeypatch.setenv("LINE_FAMILY_USER_ID", "Ureal-daughter")
    secret, api, guard = bot.from_env()
    assert secret == "s3cret" and api.token == "fake-token" and guard.family == "Ureal-daughter"


def _post(url, path, payload, secret="s3cret", head="X-Line-Signature"):
    body = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
    with urllib.request.urlopen(urllib.request.Request(url + path, body, {head: sign(body, secret)})) as r:
        return json.loads(r.read() or b"null")


def test_demo_line_end_to_end_with_fake_line_api(monkeypatch):
    """Demo 一條線：拉進群組、老師貼假網站、按通知家人、阿嬤匯 30 萬被擋、老師叫她關保護又擋、女兒按先擋著。"""
    FakeLine.got = []
    line, base = _serve(FakeLine)
    monkeypatch.setattr(bot, "now", lambda: NOW)
    api, guard = bot.Api(token="fake-token", base=base, data_base=base), bot.Guard(family=DAUGHTER)
    hook, url = _serve(bot.handler("s3cret", api, guard))
    try:
        for e in (ev("join"), text(SCAM), press("action=notify_family", who=None)):
            _post(url, "/webhook", {"events": [e]})
        held = _post(url, "/bank", BIG, head="X-Bank-Signature")
        off = _post(url, "/bank", {"type": "change", "rule": None}, head="X-Bank-Signature")
        _post(url, "/webhook", {"events": [press(f"action=stop&hold={off['id']}")]})
        assert held["hold"] and off["hold"] and guard.rule == bot.DEMO_RULE
        fam = [p for path, _, p in FakeLine.got if path.endswith("push") and p["to"] == DAUGHTER]
        assert len(fam) == 3  # 通知家人一則，擋錢和關保護各一則帶按鈕
        assert [len(buttons(p["messages"])) for p in fam] == [0, 2, 2]
        group = [p for path, _, p in FakeLine.got if path.endswith("reply") and p["replyToken"] == "rt1"]
        assert all(not any("hold=" in d for d in buttons(p["messages"])) for p in group)
    finally:
        hook.shutdown()
        line.shutdown()


def test_signed_bad_body_returns_400():
    hook, url = _serve(bot.handler("s3cret", bot.Api(token=None), bot.Guard(family=DAUGHTER)))
    try:
        for path, head, body in (("/webhook", "X-Line-Signature", b"not json"), ("/webhook", "X-Line-Signature", b"[]"),
                                 ("/bank", "X-Bank-Signature", b'{"type":"transfer","amount":-1,"payee":"x"}')):
            with pytest.raises(urllib.error.HTTPError) as e:
                _post(url, path, body, head=head)
            assert e.value.code == 400
        with pytest.raises(urllib.error.HTTPError) as e:
            _post(url, "/bank", BIG, secret="nope", head="X-Bank-Signature")
        assert e.value.code == 401
    finally:
        hook.shutdown()


def test_press_after_wait_does_not_count(api, guard):
    hid = bot.bank(BIG, api, guard, at(NOW))["id"]
    late = press(f"action=release&hold={hid}")
    late["timestamp"] = int((NOW + 25 * 3600) * 1000)
    bot.handle({"events": [late]}, api, at(NOW + 25 * 3600), guard)
    assert guard.holds[hid]["family"] is None and "按了不算" in api.sent[-1][1]["messages"][0]["text"]


# 第 9 輪：機器人被踢出群組就推播給家人；leave 事件沒有回覆權杖，只能推播
def leave():
    e = ev("leave")
    e.pop("replyToken")
    e["source"] = {"type": "group", "groupId": "Cgroup1"}
    return e


def test_kicked_out_pushes_family_once(api, guard, caplog):
    caplog.set_level(logging.INFO, logger="line_bot")
    bot.handle({"events": [text(SCAM), leave(), leave()]}, api, at(NOW), guard)
    (fam,) = pushes_to(api, DAUGHTER)
    say = fam["messages"][0]["text"]
    assert "踢" in say and "可疑" in say and "hanlve" not in say  # 不帶群組裡的訊息
    assert "event=leave light=red" in caplog.text


def test_kicked_again_after_rejoin_pushes_again(api, guard):
    bot.handle({"events": [leave(), ev("join"), leave()]}, api, at(NOW), guard)
    assert len(pushes_to(api, DAUGHTER)) == 2


def test_kicked_without_family_only_logs(api, caplog):
    bot.handle({"events": [leave()]}, api, at(NOW), bot.Guard(family=None))
    assert api.sent == [] and "family_missing" in caplog.text and "error=" + "KeyError" not in caplog.text
