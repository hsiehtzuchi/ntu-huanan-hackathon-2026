"""第 42 輪 DIRECTION 12/03 10:34：一對一沒中規則、也不用問一句的，改叫 cs_brain.brain.answer 回文字和出處。
求救、問一句、群組照舊不叫；叫壞了退回 PRIVATE_MISS。第 43 輪起 allow_model=True，log 只記 brain=model、local、off、error。
全程不准真的叫 Bedrock：brain.bedrock 換成會炸的假的，OFFLINE=1；要試模型那條的換成假模型。"""
import logging
import time

import pytest
from test_bot import GROUP, NOW, bot, text
from test_sos_ask import ME, ask, buttons

from cs_brain import brain

ASKS = ("什麼是假投資詐騙", "華南客服電話幾號", "網銀密碼忘了怎麼重設")  # 總管 10:3x 實測只回 PRIVATE_MISS 的三句


@pytest.fixture(autouse=True)
def brain_on(monkeypatch):
    monkeypatch.delenv("LINE_BRAIN", raising=False)
    monkeypatch.setenv("OFFLINE", "1")

    def boom(*a, **k):
        raise AssertionError("一對一自動回覆不准送 Bedrock")
    monkeypatch.setattr(brain, "bedrock", boom)
    monkeypatch.setattr(bot, "_brain_last", {})  # 同一人 3 秒一次的紀錄每條測試重來


def spy(monkeypatch, fn=None):
    calls = []

    def fake(t, **kw):
        calls.append((t, kw))
        return fn(t, **kw) if fn else {"text": "假的回答\n來源：https://example.org", "desk": False}
    monkeypatch.setattr(brain, "answer", fake)
    return calls


def test_three_questions_no_longer_get_private_miss():
    for t in ASKS:
        msgs = ask(t)
        assert len(msgs) == 1 and msgs[0]["text"] != bot.PRIVATE_MISS, t
        assert "action=sos_gave" in buttons(msgs), t  # 救命那顆照留
    got = ask("華南客服電話幾號")[0]["text"]
    assert "(02)2181-0101" in got and "來源：https://" in got


def test_brain_called_private_with_model(monkeypatch):
    calls = spy(monkeypatch)
    assert ask("華南客服電話幾號")[0]["text"] == "假的回答\n來源：https://example.org"
    (t, kw), = calls
    assert t == "華南客服電話幾號" and kw["private"] is True and kw["allow_model"] is True and kw["uid"] == ME["userId"]


def test_nothing_found_keeps_send_me_hint(monkeypatch):
    spy(monkeypatch, lambda t, **kw: {"text": brain.NOT_FOUND, "desk": True})
    assert ask("今天天氣很好")[0]["text"] == brain.NOT_FOUND + "\n" + bot.SEND_MORE


def test_sos_ask_never_call_brain(monkeypatch):
    calls = spy(monkeypatch)
    assert "1. 馬上撥 165" in "\n".join(m.get("text", "") for m in ask("我已經匯了五萬怎麼辦"))
    assert [m["text"] for m in ask("有人打電話說我的信用卡有問題")] == [bot.SOS_ASK]
    assert calls == []


RED = {"text": "紅燈　很可能是詐騙，像假投資\n為什麼：保證獲利\n下一步：先打 165", "light": "red", "answer": "", "via": "model"}


@pytest.mark.parametrize("light,chatty,speaks", [("red", False, True), ("yellow", False, True), (None, False, False),
                                                 ("yellow", True, True)])
def test_group_reads_on_its_own(monkeypatch, light, chatty, speaks):
    """12/04 使用者：他要自己自發讀群組訊息。沒 @ 的群組文字規則沒中就交大腦；紅燈黃燈都出聲（12/04 使用者選黃燈也出聲）。"""
    from test_group_call import run, said
    calls = spy(monkeypatch, lambda t, **kw: {**RED, "light": light})
    got = said(run([text("大家下一波要上車的先把資金準備好，入金到平台帳戶")], bot.Guard(group_mode=True, chatty=chatty)))
    (t, kw), = calls
    assert t == "大家下一波要上車的先把資金準備好，入金到平台帳戶" and kw["allow_model"] is True and kw["uid"] == GROUP["groupId"]
    assert got == ([RED["text"]] if speaks else [bot.CHATTY_GREEN] if chatty else [])


def test_group_at_bot_question_goes_to_brain(monkeypatch):
    """12/04 使用者：群組也要接啊。@機器人 問的那句拿掉 @ 後交大腦；只 @ 或打在嗎照舊回怎麼用。"""
    from test_group_call import at_bot, run, said
    calls = spy(monkeypatch)
    assert said(run([at_bot("@老師你哪位 華南客服電話幾號")])) == ["假的回答\n來源：https://example.org"]
    (t, kw), = calls
    assert t == "華南客服電話幾號" and kw["allow_model"] is True and kw["uid"] == GROUP["groupId"]
    assert said(run([at_bot("@老師你哪位 在嗎")])) == [bot.HELP] and said(run([at_bot("@老師你哪位")])) == [bot.HELP]
    e = at_bot("😀@老師你哪位 華南客服電話幾號")
    e["message"]["mention"]["mentionees"][0]["index"] = 2  # LINE 照 UTF-16 算，表情符號佔兩格
    run([e])
    assert calls[1][0] == "😀 華南客服電話幾號"  # 舊的照 Python 字元切會剩 😀@華南…


def test_brain_error_falls_back_and_log_has_no_text(monkeypatch, caplog):
    caplog.set_level(logging.INFO, "line_bot")

    def broken(t, **kw):
        raise RuntimeError("壞了")
    spy(monkeypatch, broken)
    assert [m["text"] for m in ask("華南客服電話幾號")] == [bot.PRIVATE_MISS]
    assert "brain=error" in caplog.text and "華南客服" not in caplog.text


def test_brain_slow_falls_back(monkeypatch, caplog):
    caplog.set_level(logging.INFO, "line_bot")
    monkeypatch.setattr(bot, "BRAIN_WAIT", 0.05)
    monkeypatch.setattr(bot, "LOCAL_WAIT", 0.05)
    spy(monkeypatch, lambda t, **kw: time.sleep(0.3) or {"text": "太慢", "desk": False})
    assert [m["text"] for m in ask("華南客服電話幾號")] == [bot.PRIVATE_MISS]
    assert "brain=error" in caplog.text


def test_brain_off_and_ok_logs(monkeypatch, caplog):
    caplog.set_level(logging.INFO, "line_bot")
    monkeypatch.setenv("LINE_BRAIN", "0")
    assert [m["text"] for m in ask("華南客服電話幾號")] == [bot.PRIVATE_MISS]
    assert "brain=off" in caplog.text
    monkeypatch.delenv("LINE_BRAIN")
    caplog.clear()
    ask("華南客服電話幾號")
    assert "brain=local" in caplog.text and "華南客服" not in caplog.text and "2181" not in caplog.text


# JUDGE_41 第 1 件：不會要是我說的才算 calm；所以、結果、他叫也是轉折
def test_calm_only_when_i_say_it_and_so_he_told_me_is_a_turn():
    assert not bot._calm("老師說穩賺不會虧，叫我匯保證金")
    assert bot.is_weak("老師說穩賺不會虧，叫我匯保證金")
    assert not bot._calm("我就不會轉帳啊，所以他叫我去ATM照他說的按")
    msgs = ask("我就不會轉帳啊，所以他叫我去ATM照他說的按")
    assert "1. 馬上撥 165" in "\n".join(m.get("text", "") for m in msgs)
    assert bot._calm("我才不會匯錢給陌生人")  # 本人說的照舊 calm；第 41 輪那幾句在 test_sos_ask 鎖著


# 第 43 輪 BRIEF_產品 第 1 件：規則沒中的全交 answer(allow_model=True)；同一人 3 秒一次；先送讀取中；8 秒沒回退回本機答案
def at(t, when, src=ME):
    api = bot.Api(token=None)
    bot.handle({"events": [{**text(t), "timestamp": int(when * 1000), "source": src}]}, api, lambda: when)
    return [m for _, p in api.sent for m in p.get("messages", [])]


def test_same_user_within_3s_skips_model(monkeypatch):
    calls = spy(monkeypatch)
    at("華南客服電話幾號", NOW)
    at("什麼是假投資詐騙", NOW + 1)
    at("什麼是假投資詐騙", NOW + 1, {"type": "user", "userId": "Uother"})
    at("什麼是假投資詐騙", NOW + 4)
    assert [kw["allow_model"] for _, kw in calls] == [True, False, True, True]


def test_loading_animation_sent_before_reply(monkeypatch):
    spy(monkeypatch)
    api = bot.Api(token="t")
    reqs = []
    monkeypatch.setattr(api, "_open", lambda req: reqs.append((req.full_url, req.data)) or b"{}")
    bot.handle({"events": [{**text("華南客服電話幾號"), "source": ME}]}, api, lambda: NOW)
    assert [u.rsplit("/", 1)[-1] for u, _ in reqs] == ["start", "reply"]
    assert b'"chatId": "Ugrandma"' in reqs[0][1]


def test_loading_failure_still_replies(monkeypatch):
    spy(monkeypatch)
    api = bot.Api(token="t")
    reqs = []

    def flaky(req):
        if req.full_url.endswith("/start"):
            raise OSError("loading 壞了")
        reqs.append(req.full_url)
    monkeypatch.setattr(api, "_open", flaky)
    bot.handle({"events": [{**text("華南客服電話幾號"), "source": ME}]}, api, lambda: NOW)
    assert reqs == ["https://api.line.me/v2/bot/message/reply"]


def test_model_slow_falls_back_to_local_answer(monkeypatch, caplog):
    caplog.set_level(logging.INFO, "line_bot")
    monkeypatch.setattr(bot, "BRAIN_WAIT", 0.05)

    def slow_model(t, **kw):
        if kw["allow_model"]:
            time.sleep(0.3)
        return {"text": "本機答案\n來源：https://example.org", "desk": False, "via": "kb"}
    spy(monkeypatch, slow_model)
    assert [m["text"] for m in ask("華南客服電話幾號")] == ["本機答案\n來源：https://example.org"]
    assert "brain=local" in caplog.text


def test_log_says_model_or_local(monkeypatch, caplog):
    caplog.set_level(logging.INFO, "line_bot")
    spy(monkeypatch, lambda t, **kw: {"text": "x", "desk": False, "via": "model"})
    ask("華南客服電話幾號")
    assert "brain=model" in caplog.text
    caplog.clear()
    monkeypatch.setattr(bot, "_brain_last", {})
    spy(monkeypatch, lambda t, **kw: {"text": "x", "desk": False, "via": "kb"})
    ask("華南客服電話幾號")
    assert "brain=local" in caplog.text and "brain=ok" not in caplog.text


def test_fake_bedrock_end_to_end_masks_phone(monkeypatch, tmp_path):
    monkeypatch.delenv("OFFLINE", raising=False)
    monkeypatch.delenv("FRAUD_OFFLINE", raising=False)
    monkeypatch.setattr(brain, "CACHE", tmp_path)  # 假模型的回答不准寫進 demo 快取
    monkeypatch.setattr(brain, "slot_wait", lambda *a, **k: 0)
    seen = []

    def fake(system, prompt, max_tokens=400):
        seen.append(prompt)
        return '{"answer": "華南客服 24 小時電話 (02)2181-0101。", "sources": [1], "light": "none"}'
    monkeypatch.setattr(brain, "bedrock", fake)
    got = ask("我電話0912345678，華南客服電話幾號")[0]["text"]
    assert len(seen) == 1 and "0912345678" not in seen[0] and "〔電話〕" in seen[0]
    assert got.startswith("華南客服 24 小時電話") and "來源：https://" in got


# 第 43 輪小修，JUDGE_42 第 1 件：大腦回的紅黃燈、報案三步卡、165 話術條列要先過這條線的保護
CALM_DAILY = ("颱風天如果停電要找誰問", "我女兒說不要被騙，我會小心", "親戚說他差點被騙，還好沒匯",
              "幸好我沒把驗證碼給他，直接把電話掛了", "我的提款卡被ATM吃掉了，要找誰",
              "我們家的長輩都說，不認識的人叫你匯款一律不理", "有人說我中獎要我先匯稅金，我才不會傻傻地匯")
BRAIN_CATCH = {"我先生在投資APP裡儲值了四十萬，現在要出金客服說要再繳解凍金": "紅燈",
               "對方自稱是我姪子換了新號碼，我借他八萬，打舊號碼他說沒有這回事": "黃燈"}


def test_brain_alarm_must_pass_line_guards():
    for t in CALM_DAILY:
        got = "\n".join(m.get("text", "") for m in ask(t))
        assert not got.startswith(("紅燈", "黃燈", "被騙了或想找真人", "先停下來")) and "1. 馬上撥 165" not in got, t
    for t, light in BRAIN_CATCH.items():
        assert ask(t)[0]["text"].startswith(light), t


def test_165_script_list_only_when_asking_about_tricks():
    got = ask("鄰居說最近很多詐騙電話，叫我小心一點")[0]["text"]
    assert not got.startswith("1、"), got


def test_group_at_bot_red_not_stripped_by_others_guard(monkeypatch):
    """12/04 審查第 4 條：群組 @ 它問、講到大家的，大腦紅燈不准被一對一的轉述別人保護拿掉。"""
    from test_group_call import at_bot, run, said
    spy(monkeypatch, lambda t, **kw: RED)
    assert said(run([at_bot("@老師你哪位 大家都說這個平台穩賺，要先入金")])) == [RED["text"]]
