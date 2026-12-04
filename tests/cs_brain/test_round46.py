"""第 46 輪：DIRECTION 12/03 14:3x 公開網址實測失敗的 6 句、14:2x 兩個小修、JUDGE_45 第 2 件綁定方向。
全用假模型：照資料段第 1 段回答並引它，看走對路、回覆有關鍵字、不是退路句。"""
import inspect
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from cs_brain import brain, kb  # noqa: E402
from line_bot import bot  # noqa: E402

FALLBACKS = (brain.CHAT, brain.SCAM_TIP, brain.NOT_FOUND)


def fake(system, prompt):
    m = re.search(r"\[1\] [^：\n]+：(.+)", prompt)
    return json.dumps({"answer": m[1][:120] if m else "查不到", "sources": [1] if m else [], "light": "none",
                       "category": "", "why": "", "quote": ""}, ensure_ascii=False)


def ask(text, tmp_path, call=fake):
    return brain.answer(text, uid="u46", call=call, cache_dir=tmp_path)


def test_paid_scammer_gets_card_with_110_and_stop_payment(tmp_path):
    r = ask("我已經匯錢給詐騙了，現在怎麼辦", tmp_path)
    assert r["answer"] == brain.CARD
    assert all(k in r["answer"] for k in ("165", "110", "(02)2181-0101", "止付", "受理案件證明單"))


@pytest.mark.parametrize("t", ["LINE 上有老師說帶我買股票穩賺，可以信嗎", "群組老師說跟著他買股票穩賺不賠，是真的嗎"])
def test_stock_teacher_lights(t, tmp_path):
    r = ask(t, tmp_path)
    assert r["light"] in ("red", "yellow") and r["category"] == "假投資", r["text"]


def test_doubt_question_never_falls_to_chat(tmp_path, monkeypatch):
    monkeypatch.setenv("OFFLINE", "1")
    r = brain.answer("有個網友說這個平台每天都有分紅，可以信嗎", uid="u46", call=None, cache_dir=tmp_path)
    assert r["answer"] != brain.CHAT, r["text"]


def test_forgot_netbank_password_official_steps(tmp_path):
    r = ask("網銀密碼忘記了怎麼辦", tmp_path)
    assert r["answer"] not in FALLBACKS and "簽入密碼" in r["answer"], r["text"]
    assert any("online_banking" in s["url"] for s in r["sources"])


def test_forgot_netbank_password_offline(tmp_path, monkeypatch):
    monkeypatch.setenv("OFFLINE", "1")
    r = brain.answer("網銀密碼忘記了怎麼辦", uid="u46", call=None, cache_dir=tmp_path)
    assert "簽入密碼" in r["answer"], r["text"]


def test_atm_daily_limit(tmp_path):
    r = ask("華南銀行的 ATM 一天可以轉多少錢", tmp_path)
    assert r["answer"] not in FALLBACKS and "3 萬" in r["answer"], r["text"]
    assert any("web_atm" in s["url"] for s in r["sources"])


def test_family_helper_entry(tmp_path):
    r = ask("我媽媽一直被詐騙，我要怎麼幫她", tmp_path)
    assert r["answer"] not in FALLBACKS and "綁定家人" in r["answer"], r["text"]


def test_definition_question_has_no_light(tmp_path):
    r = ask("什麼是解除分期付款詐騙", tmp_path)
    assert r["light"] is None and r["answer"] and r["sources"], r["text"]
    assert any("165dashboard" in s["url"] for s in r["sources"])


def test_scam_message_still_lights(tmp_path):
    r = ask("客服說我被設成分期付款，要我去ATM解除分期", tmp_path)
    assert r["light"] in ("red", "yellow")


def test_sources_deduped():
    seg = {"doc": "d", "title": "t", "url": "https://165dashboard.tw/fraud-method/1", "fetched": ""}
    r = brain.compose(None, {"answer": "好", "segs": [seg, {**seg, "title": "t2"}]}, "model", 0)
    assert r["text"].count("https://165dashboard.tw/fraud-method/1") == 1 and len(r["sources"]) == 1


def test_boot_line_has_no_key_or_url():
    src = inspect.getsource(bot.main) if hasattr(bot, "main") else Path(bot.__file__).read_text(encoding="utf-8")
    prints = [ln for ln in src.splitlines() if "print(" in ln and "網銀頁" in ln]
    assert prints and all("key=" not in ln and "127.0.0.1" not in ln for ln in prints)


def test_binding_direction_for_elder_and_family():
    seg = next(x for x in kb.load()[0] if x["id"] == "product#4.1")["text"]
    assert seg.index("長輩") < seg.index("綁定家人") and "你是家人" in seg and "爸媽" in seg


@pytest.mark.parametrize("t", ["網銀密碼忘記了怎麼辦", "我媽媽一直被詐騙，我要怎麼幫她", "什麼是解除分期付款詐騙",
                               "LINE 上有老師說帶我買股票穩賺，可以信嗎"])
def test_line_one_on_one_questions_go_to_brain(t):
    assert not bot.is_sos(t) and not bot.is_weak(t)


@pytest.mark.parametrize("t", ["我已經匯錢給詐騙了，現在怎麼辦", "我的網銀密碼給了對方，錢被轉走了怎麼辦"])
def test_line_real_sos_kept(t):
    assert bot.is_sos(t)
