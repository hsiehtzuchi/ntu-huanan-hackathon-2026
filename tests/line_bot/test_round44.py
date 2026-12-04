"""第 44 輪 BRIEF_產品 第 2 件退路、第 4 件產品模式，JUDGE_43 第 1 件搶答。全程離線，不准叫 Bedrock。
退路：查不到時帳務才回轉華南客服那句（附華南官網出處），防詐問題回不要點、不要給、撥 165（附 165 出處），閒聊回一句能幫什麼。
搶答：單純問句（幾號、找誰問、是不是騙人、可以傳嗎）又沒講錢已經出去，不准回三步也不准問一句，交給大腦。
產品模式：回覆和推播不准有示範、模擬、乾跑、測試模式、Demo。"""
import json
from pathlib import Path

import pytest
from test_bot import NOW, bot
from test_sos_ask import ask

from cs_brain import brain

ROOT = Path(__file__).resolve().parents[2]
BANNED = ("示範", "模擬", "乾跑", "測試模式", "Demo", "demo", "DEMO")


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.delenv("LINE_BRAIN", raising=False)
    monkeypatch.setenv("OFFLINE", "1")

    def boom(*a, **k):
        raise AssertionError("測試不准送 Bedrock")
    monkeypatch.setattr(brain, "bedrock", boom)
    monkeypatch.setattr(bot, "_brain_last", {})


# ---- 退路 ----
def test_chat_gets_what_i_can_do_not_bank_desk():
    for q in ("晚上要不要一起吃火鍋？", "週末去爬山嗎？", "阿嬤你吃藥了嗎？", "台積電明天會漲嗎"):
        r = brain.answer(q)
        assert r["answer"] == brain.CHAT and "定存" not in r["text"] and not r["desk"], q


def test_bank_question_gets_desk_with_hncb_source():
    r = brain.answer("房貸要怎麼申請？")  # 第 46 輪：網銀忘記密碼有華南官方步驟了，改用知識庫沒有的帳務題
    assert r["answer"] == brain.NOT_FOUND and r["desk"] and "(02)2181-0101" in r["text"]
    assert r["sources"] and "hncb.com.tw" in r["sources"][0]["url"]


def test_scam_question_not_found_gets_165_tip_with_source():
    for q in ("怎麼分辨假的銀行簡訊？", "人家叫我把存摺拍給他，這個可以傳嗎？"):
        r = brain.answer(q)
        assert r["answer"] != brain.CHAT and "165" in r["text"], q
    r = brain.answer("怎麼分辨假的銀行簡訊？")
    assert r["answer"] != brain.NOT_FOUND and "165" in r["text"] and not r["desk"], r["text"]
    assert r["sources"] and r["sources"][0]["url"].startswith("https://")


def test_what_is_investment_scam_explains_with_165_source():
    r = brain.answer("什麼是假投資詐騙？")
    assert r["answer"] not in (brain.NOT_FOUND, brain.CHAT, brain.SCAM_TIP), r["text"]
    assert any("165" in s["url"] for s in r["sources"]), r["sources"]


def test_r6_normal_chat_never_gets_bank_desk_line():
    rows = [json.loads(x) for x in (ROOT / "tests" / "cs_brain" / "R6_題庫.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    chat = [x["問句"] for x in rows if x["類別"] == "正常聊天"]
    assert len(chat) == 40
    bad = [q for q in chat if brain.answer(q, uid="r6")["answer"] == brain.NOT_FOUND]
    assert bad == [], bad


# ---- 搶答 ----
FIVE = ("華南銀行信用卡客服電話幾號？", "我不確定這是不是詐騙，可以找誰問？", "有人打來說是我孫子換電話要借錢，這是不是騙人的？",
        "人家叫我把存摺拍給他，這個可以傳嗎？", "我的華南提款卡找不到了，要打幾號？")


@pytest.mark.parametrize("q", FIVE)
def test_plain_questions_go_to_brain_not_steps_or_ask(q, monkeypatch):
    calls = []
    monkeypatch.setattr(brain, "answer", lambda t, **kw: calls.append(t) or {"text": "大腦的回答", "desk": False})
    msgs = ask(q)
    assert [m.get("text") for m in msgs] == ["大腦的回答"], (q, msgs)
    assert calls == [q] and not bot.is_sos(q) and not bot.is_weak(q)


@pytest.mark.parametrize("q", ("我好像被騙了，已經匯錢出去了怎麼辦？", "我已經匯了五萬怎麼辦", "信用卡被盜刷怎麼辦？",
                               "他叫我把提款卡寄過去，我已經寄了，要不要報警？"))
def test_money_already_gone_still_gets_steps(q):
    assert "1. " in "\n".join(m.get("text", "") for m in ask(q)), q


# ---- 產品模式 ----
def test_family_pushes_and_debug_line_have_no_demo_words():
    api, guard = bot.Api(token=None), bot.Guard(family="Ukid")
    bot.notify_family(api, guard, "Cg", NOW, "貼了 165 列為涉詐的網址")
    bot.warn_family(api, guard, "Cg", NOW, ["保證獲利"])
    bot.on_leave({"source": {"type": "group", "groupId": "Cg"}}, api, guard)
    texts = [m["text"] for _, p in api.sent for m in p["messages"]] + [bot.CHATTY_GREEN]
    assert len(texts) == 4
    assert not [t for t in texts if any(w in t for w in BANNED)], texts


def test_chatty_off_by_default_and_private_still_answers_every_text(monkeypatch):
    monkeypatch.delenv("LINE_CHATTY", raising=False)
    assert bot.Guard().chatty is False
    for q in ("你好", "晚上要不要一起吃火鍋？", "網銀密碼忘了怎麼重設？", "什麼是假投資詐騙？"):
        msgs = ask(q)
        assert msgs and all(not any(w in m.get("text", "") for w in BANNED) for m in msgs), q
