"""第 51 輪 JUDGE_50 第 1 件：帳務發問不准被求救路線攔掉。
句子原文取自評審第 50 輪 shots_50/q50_target_out.json 第 2、3、10 筆和 q7_named_out.json 第 1 筆。
全程不叫 Bedrock：brain.bedrock 換成會炸的，OFFLINE=1 走本機知識庫。"""
import pytest
from test_sos_ask import ask

from cs_brain import brain
from test_bot import bot

LOCKED = "網銀密碼打錯幾次會被鎖？鎖了要怎麼辦"
STOP_EBANK = "我怕被騙，可以先把網銀轉帳停掉嗎？要打哪支電話"
PRIZE = "我叫王大明想問，有人打電話說我中獎要先付稅金"
HELLO = "你好喔，我女兒叫我加這個，請問這裡是專門幫我們看有沒有被騙的嗎？"


@pytest.fixture(autouse=True)
def brain_on(monkeypatch):
    monkeypatch.delenv("LINE_BRAIN", raising=False)
    monkeypatch.setenv("OFFLINE", "1")

    def boom(*a, **k):
        raise AssertionError("測試不准送 Bedrock")
    monkeypatch.setattr(brain, "bedrock", boom)
    monkeypatch.setattr(bot, "_brain_last", {})


def first(t):
    return ask(t)[0]["text"]


def test_locked_ebank_question_gets_branch_reset_not_sos():
    assert not bot.is_sos(LOCKED) and not bot.is_weak(LOCKED)
    s = first(LOCKED)
    assert not s.startswith("先停下來"), s
    assert "分行" in s and "Bank3.0" in s and "hncb.com.tw" in s, s


def test_stop_ebank_question_gets_voice_menu_not_ask_back():
    assert not bot.is_sos(STOP_EBANK) and not bot.is_weak(STOP_EBANK)
    s = first(STOP_EBANK)
    assert s != bot.SOS_ASK and not s.startswith("先停下來") and not s.startswith("紅燈"), s
    assert "按 5" in s and "(02)2181-0101" in s, s


def test_named_prize_question_is_not_wire_steps():
    s = first(PRIZE)
    assert "匯出去" not in s and not s.startswith("先停下來"), s


def test_hello_from_daughter_gets_what_i_do():
    assert first(HELLO) == bot.HELP


def test_brain_help_ignores_fear_of_being_scammed():
    for t in ("我怕被騙", "這是不是被騙", "我有沒有被騙"):
        assert not brain.HELP.search(t), t
    assert brain.HELP.search("我被騙了")


def test_real_sos_still_gets_steps():
    for t in ("我把網銀密碼給了對方怎麼辦？", "對方叫我把網銀密碼給他，現在帳戶的錢不見了", "我想問，我匯了五萬給他怎麼辦"):
        assert first(t).startswith("先停下來"), t
    assert first("對方叫我加這個LINE再匯錢") != bot.HELP


def test_review51_want_ask_or_family_add_with_live_pressure_still_sos():
    """陌生審查 review51.md 第 1、2 點：想問、女兒叫我加這個後面接外人正在叫我做的，不准變成說明或交給大腦。"""
    for t in ("想問，對方叫我現在去提款機照他的指示操作，電話不能掛，他一直催我快點。",
              "女兒叫我加這個，想問有人叫我把提款卡和密碼寄給他，現在一直打電話催我去寄。"):
        s = first(t)
        assert s.startswith("先停下來") or s == bot.SOS_ASK, (t, s)
