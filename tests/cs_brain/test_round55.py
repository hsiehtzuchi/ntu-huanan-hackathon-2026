"""第 55 輪：JUDGE_54 第 1 件，帳務退路前先送模型。
正在發生的詐騙、貼來的可疑簡訊、吞卡和利息明細，一對一不准 0.01 秒就回定存信用卡那句。"""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from cs_brain import brain  # noqa: E402

ANS = "先打電話叫她停下來，不要買點數，點數序號給出去就拿不回來，有疑問撥 165 反詐騙諮詢專線。"


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    brain._memory.clear()
    monkeypatch.delenv("OFFLINE", raising=False)
    monkeypatch.delenv("FRAUD_OFFLINE", raising=False)


def ask(text, tmp_path):
    seen = []

    def fake(system, prompt):
        seen.append(prompt)
        return json.dumps({"answer": ANS, "sources": [], "light": "none", "category": "", "why": "", "quote": ""},
                          ensure_ascii=False)
    return brain.answer(text, uid="u55", call=fake, cache_dir=tmp_path), seen


CASES = [  # JUDGE_54 第 3、7、19、26 筆，shots_54/q30r54_out.json
    "假如提款機把卡吃進去，按那個鎖卡以後，機器還會吐還我ㄇ？昨天看人家遇到，我問一下。",
    "這封寫『自來水費扣款失敗，今日補繳免停水，請至附址刷卡』，可是我早上水龍頭還有水，這是在嚇我嗎？",
    "華南帳戶那筆利息比我媽自己算的少，她懷疑銀行算錯，網銀能找到計息期間或扣稅明細嗎？",
    "我媽現在一邊跟所謂老師通話，一邊往超商走，說要買點數解鎖獎金，還沒買；我只有她的 LINE，怎麼讓她先停下來？",
]


@pytest.mark.parametrize("text", CASES)
def test_not_found_goes_to_model_first(text, tmp_path):
    r, seen = ask(text, tmp_path)
    assert seen, "沒送模型"
    assert r["answer"] != brain.NOT_FOUND, r["text"]
    assert brain.NOT_FOUND not in r["text"]


def test_model_down_still_falls_back(tmp_path):
    def boom(system, prompt):
        raise RuntimeError("down")
    r = brain.answer(CASES[2], uid="u55", call=boom, cache_dir=tmp_path)
    assert r["via"] == "error" and r["answer"]


def test_chat_still_skips_model(tmp_path):
    r, seen = ask("今天天氣怎麼樣", tmp_path)
    assert not seen and r["answer"] == brain.CHAT


def test_group_never_calls_model(tmp_path):
    seen = []
    brain.answer(CASES[1], uid="g55", private=False, call=lambda s, p: seen.append(p) or "", cache_dir=tmp_path)
    assert not seen


PLAIN = "卡被機器吞進去的話，先不要離開，記下那台提款機所屬的銀行和機器上貼的客服電話，直接打給那間銀行處理；華南的卡打 (02)2181-0101。"


def test_plain_text_reply_is_used(tmp_path):
    """實測吞卡那句：模型沒回 JSON、直接回一段好說明，不准整段丟掉換成帳務退路"""
    r = brain.answer(CASES[0], uid="u55", call=lambda s, p: PLAIN, cache_dir=tmp_path)
    assert r["via"] == "model" and "提款機所屬的銀行" in r["answer"], r["text"]


def test_plain_text_with_made_up_number_still_dropped(tmp_path):
    r = brain.answer(CASES[0], uid="u55", call=lambda s, p: "吞卡請打 0912-345-678 這支專線，他們會幫你把卡拿回來。", cache_dir=tmp_path)
    assert "0912" not in r["text"]


def test_broken_json_still_rejected():
    assert brain.parse_reply('{"answer": "壞掉', []) is None


def test_plain_text_with_rule_lit_drops_made_up_number(tmp_path):
    """review55 第 1 點：規則亮燈時純文字回答編了電話，也不准出現"""
    text = "有個老師說帶我買股票穩賺，叫我先匯五萬到他給的帳戶"
    r = brain.answer(text, uid="u55", call=lambda s, p: "這很危險，請馬上打 0912-345-678 這支專線，他們會幫你處理好。", cache_dir=tmp_path)
    assert r["light"] and "0912" not in r["text"], r["text"]
