import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import verdict as v  # noqa: E402

FAKE = {"code": "2330", "date": "2025-11-05", "side": "buy", "price": 1440.0,
        "low": 1455.0, "high": 1485.0, "ok": False, "position": -0.5, "say": "x"}
REAL = dict(FAKE, price=1460.0, ok=True, position=0.167)
CLAIM = {"monthly_pct": 10, "beats_ceiling": True, "claim_losing_months": 0,
         "best_fund_losing_months": 39, "p_zero_skill": 0.0, "p_upper95": 0.0003}
FLAGS = [{"text": "保證每月賺 10%", "category": "保證獲利", "high": True},
         {"text": "加老師 LINE", "category": "加入群組", "high": True}]

CASES = {
    "fake_trade": dict(trades=[FAKE]),
    "claim_ceiling": dict(claim=CLAIM),
    "two_high_flags": dict(flags=FLAGS),
    "stage_transfer": dict(stage={"step": 5, "name": "要求下載 APP 或加碼", "next": "叫你匯更多錢"}),
    "bottom_luck": dict(trades=[REAL, dict(REAL, date="2025-11-07")], bottom={"hits": 2, "n": 2, "p": 0.0025}),
    "claim_unlikely": dict(claim=dict(CLAIM, beats_ceiling=False, claim_losing_months=2, p_zero_skill=0.004)),
    "nothing": dict(trades=[REAL], flags=[FLAGS[0] | {"high": False}], stage={"step": 1, "name": "搭訕", "next": "聊投資"}),
    "one_high_flag_low_stage": dict(flags=FLAGS[:1], stage={"step": 2, "name": "建立信任", "next": "拉你進群組"}),
}
EXPECT = {"fake_trade": "red", "claim_ceiling": "red", "two_high_flags": "red", "stage_transfer": "red",
          "bottom_luck": "yellow", "claim_unlikely": "yellow", "nothing": "green", "one_high_flag_low_stage": "green"}


@pytest.mark.parametrize("name", CASES)
def test_light_rules(name):
    assert v.decide(**CASES[name])["light"] == EXPECT[name]


def test_bottom_luck_some_not_all():
    three = [REAL, dict(REAL, date="2025-11-07"), dict(REAL, date="2025-11-11")]
    r = v.decide(trades=three, bottom={"hits": 2, "n": 3, "p": 0.00725})
    assert r["light"] == "yellow" and r["reasons"][0].startswith("買進 3 筆裡 2 筆，落在當天低點")
    # 10 筆裡 2 筆在最低 5% 內，機率約 8.6%，不算可疑
    assert v.decide(trades=three, bottom={"hits": 2, "n": 10, "p": 0.086})["light"] == "green"


def test_claim_with_losing_months_is_not_red_by_ceiling_rule():
    assert v.decide(claim=dict(CLAIM, claim_losing_months=3, p_zero_skill=0.5))["light"] == "green"


def test_unreadable_trade_is_ignored_not_red():
    bad = {"code": "2330", "date": "2025-11-08", "side": "buy", "price": 1, "ok": None, "say": "不是交易日"}
    assert v.decide(trades=[bad])["light"] == "green"


@pytest.mark.parametrize("name", CASES)
def test_three_short_plain_reasons(name):
    r = v.decide(**CASES[name])
    assert len(r["reasons"]) == 3 and len(set(r["reasons"])) == 3
    for s in r["reasons"] + [r["money_line"]]:
        assert len(s) <= 40, s
        for w in v.FORBIDDEN:
            assert w not in s, (w, s)


def test_green_fixed_text_and_never_says_safe():
    r = v.decide()
    assert r["light"] == "green" and r["reasons"][0] == "沒發現明顯問題，仍要小心"
    for name in CASES:
        assert "安全" not in json.dumps(v.build_case(**CASES[name]), ensure_ascii=False)


def test_long_model_text_is_dropped_not_overflowing():
    r = v.decide(stage={"step": 5, "name": "要求下載 APP 或加碼", "next": "長" * 60})
    assert all(len(s) <= 40 for s in r["reasons"])


def test_money_line_uses_amount():
    assert v.decide(trades=[FAKE], amount=500_000)["money_line"] == "你匯 50 萬過去，很可能拿不回來"
    assert "120 萬" in v.decide(trades=[FAKE], amount=1_200_000)["money_line"]
    assert "123,456 元" in v.decide(amount=123_456)["money_line"]


def test_money_line_without_amount_never_invents_one():
    """A8：案例沒提金額就不寫數字（第 4 輪評審：50 萬是寫死的預設值）。"""
    for kw in CASES.values():
        line = v.decide(**kw)["money_line"].replace("165", "")
        assert "萬" not in line and "元" not in line and not any(ch.isdigit() for ch in line), line


def test_amount_in_reads_biggest_transfer_ask():
    chat = "匯 5 萬到我們合作帳戶\n至少要放 50 萬才排得進去\n50 萬有點多"
    assert v.amount_in(chat) == 500_000
    assert v.amount_in("第一週帳面賺了 1 萬 8") is None
    assert v.amount_in("本金 100 萬一年後變 300 多萬") is None


def test_next_step_is_said_as_a_guess():
    r = v.decide(stage={"step": 5, "name": "要求下載 APP 或加碼", "next": "催你匯款"})
    assert "下一步他可能會催你匯款" in r["reasons"]
    assert not any("下一步他會" in s for s in r["reasons"])


def test_evidence_lists_quotes_and_numbers():
    claim = dict(CLAIM, annual_pct=213.8, ceiling_pct=39)
    flags = FLAGS + [{"text": "老師以前在投信", "category": "包裝專業身分", "high": False}]
    ev = v.build_case(trades=[dict(FAKE, say="那天最便宜 1455、最貴 1485，1440 根本成交不了")],
                      claim=claim, flags=flags)["evidence"]
    assert "2330 在 11/5：那天最便宜 1455、最貴 1485，1440 根本成交不了" in ev
    assert any("213.8%" in s and "39%" in s for s in ev)
    assert "保證獲利：保證每月賺 10%" in ev and "加入群組：加老師 LINE" in ev
    assert not any("投信" in s for s in ev)
    assert v.build_case()["evidence"] == []


def test_build_case_has_all_fields():
    c = v.build_case(trades=[FAKE], sources={"price": "證交所 STOCK_DAY"}, cache=["abc"])
    assert list(c) == v.CASE_KEYS
    assert c["light"] == "red" and c["trades"] == [FAKE] and c["cache"] == ["abc"]
    assert c["claim"] is None and c["flags"] == [] and c["stage"] is None


def test_red_from_trades_only_does_not_invent_chat_facts():
    """只有對帳單時，補句不能出現對話才有的事（老師、要你匯錢）。"""
    for r in v.decide(trades=[FAKE])["reasons"]:
        for w in ("老師", "要你", "匯錢給"):
            assert w not in r, r


def test_trades_and_evidence_follow_date_order():
    """第 7 輪評審第 1 件：證據照日期排，原本是 11/5、11/12、11/11。"""
    days = ["2025-11-05", "2025-11-12", "2025-11-11", "2025-11-07"]
    trades = [dict(FAKE, date=d, say=f"說 {d}") for d in days]
    c = v.build_case(trades=trades)
    assert [t["date"] for t in c["trades"]] == sorted(days)
    assert c["evidence"] == [f"2330 在 {int(d[5:7])}/{int(d[8:10])}：說 {d}" for d in sorted(days)]


def test_claim_two_funds_are_not_read_as_one():
    # 第 16 輪評審第 2 件：第 1 句講大獎章，第 2 句要講得出是國內那群，不能兩句都是最強
    first, second = v.decide(claim=CLAIM)["reasons"][:2]
    assert "國內" in second or "台灣" in second
    assert not any(w in first and w in second for w in ("最強", "最會賺"))


def test_bottom_luck_sentence_asks_to_check_not_convict_and_prices_have_commas():
    """第 19 輪評審第 1 件：買在最低附近只說值得查證，機率只留在看證據和第 9 頁；價格加千分位。"""
    r = v.decide(**CASES["bottom_luck"])["reasons"][0]
    assert r == "2 筆都買在當天低點，值得查證"
    three = [REAL, dict(REAL, date="2025-11-07"), dict(REAL, date="2025-11-10")]
    r3 = v.decide(trades=three, bottom={"hits": 2, "n": 3, "p": 0.00725})["reasons"][0]
    assert r3 == "買進 3 筆裡 2 筆，落在當天低點，值得查證" and "機會" not in r3 and len(r3) <= 40  # 第 25 輪評審第 2 件：寫明是買進，對得上證據的 6 筆
    red = v.decide(**CASES["fake_trade"])["reasons"][0]
    assert red == "2330 在 11/5 最低 1,455、最高 1,485，1,440 買不到"
