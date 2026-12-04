"""帳戶防護規則核心：金額邊界、第一次匯的帳戶、冷靜期、關保護、放寬、收緊、拒收格式不對的規則。"""
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from guard import rules as r  # noqa: E402

NOW = datetime(2026, 12, 4, 10, 0)
RULE = {"new_payee_only": True, "min_amount": 50000, "hold_hours": 24, "contact": "女兒"}
OLD_PAYEE = {"acct": "008-111", "first_paid": NOW - timedelta(days=200)}
KNOWN = {"008-111": NOW - timedelta(days=200)}


def test_contact_spaces_trimmed_so_same_person_is_not_a_loosening():
    got = r.parse_rule(json.dumps({**RULE, "contact": " 女兒 "}))
    assert got["contact"] == "女兒"
    assert r.stricter_or_same(got, RULE)


def tx(amount, payee="822-999"):
    return {"amount": amount, "payee": payee}


# 拒收格式不對的規則
@pytest.mark.parametrize("bad", [
    "不是 JSON",
    "[]",
    json.dumps({**RULE, "extra": 1}),                       # 多出欄位
    json.dumps({k: v for k, v in RULE.items() if k != "contact"}),  # 少欄位
    json.dumps({**RULE, "min_amount": "5萬"}),               # 型別錯
    json.dumps({**RULE, "min_amount": True}),               # bool 不算數字
    json.dumps({**RULE, "min_amount": 0}),
    json.dumps({**RULE, "min_amount": 50000.5}),
    json.dumps({**RULE, "hold_hours": 0}),
    json.dumps({**RULE, "hold_hours": 169}),
    json.dumps({**RULE, "new_payee_only": "true"}),
    json.dumps({**RULE, "contact": ""}),
    json.dumps({**RULE, "contact": "x" * 21}),
])
def test_parse_rejects_bad_ai_output(bad):
    with pytest.raises(r.RuleError):
        r.parse_rule(bad)


def test_parse_accepts_good_rule_from_str_and_dict():
    assert r.parse_rule(json.dumps(RULE)) == RULE
    assert r.parse_rule(dict(RULE)) == RULE


def test_confirm_text_is_built_by_program():
    assert r.confirm_text(RULE) == "所以是匯給第一次匯的帳戶、金額 5 萬元以上，就先等 24 小時並通知女兒，對嗎"
    loose = {**RULE, "new_payee_only": False, "min_amount": 12345, "hold_hours": 3}
    assert r.confirm_text(loose) == "所以是匯給任何帳戶、金額 12,345 元以上，就先等 3 小時並通知女兒，對嗎"


# 金額邊界
def test_amount_boundary():
    assert r.check(RULE, {}, tx(49999), NOW)["hold"] is False
    d = r.check(RULE, {}, tx(50000), NOW)
    assert d["hold"] is True
    assert d["until"] == NOW + timedelta(hours=24)
    assert d["notify"] == "女兒"
    assert d["reasons"] == ["這個帳戶第一次匯", "金額 5 萬元，到了你設的 5 萬元"]


def test_same_transfer_same_result():
    a = r.check(RULE, {}, tx(300000), NOW)
    assert all(r.check(RULE, {}, tx(300000), NOW) == a for _ in range(5))


# 第一次匯的帳戶
def test_known_payee_passes_new_payee_held():
    assert r.check(RULE, KNOWN, tx(300000, "008-111"), NOW)["hold"] is False
    assert r.check(RULE, KNOWN, tx(300000, "822-999"), NOW)["hold"] is True


def test_recent_small_transfer_does_not_make_payee_known():
    # 詐團常叫人先匯一小筆，下一筆大的就不算第一次；30 天內才第一次匯的照樣算新帳戶
    known = {"822-999": NOW - timedelta(days=1)}
    assert r.check(RULE, known, tx(300000, "822-999"), NOW)["hold"] is True
    known = {"822-999": NOW - timedelta(days=30)}
    assert r.check(RULE, known, tx(300000, "822-999"), NOW)["hold"] is False


def test_rule_for_any_payee():
    rule = {**RULE, "new_payee_only": False}
    d = r.check(rule, KNOWN, tx(60000, "008-111"), NOW)
    assert d["hold"] is True and d["reasons"] == ["金額 6 萬元，到了你設的 5 萬元"]


def test_no_protection_passes():
    assert r.check(None, {}, tx(10_000_000), NOW)["hold"] is False


def test_bad_transfer_rejected():
    for bad in ({"amount": 0, "payee": "x"}, {"amount": "1", "payee": "x"}, {"amount": 5, "payee": ""}):
        with pytest.raises(r.RuleError):
            r.check(RULE, {}, bad, NOW)


# 收緊、放寬、關保護
def test_stricter_or_same():
    assert r.stricter_or_same({**RULE, "min_amount": 30000}, RULE)
    assert r.stricter_or_same({**RULE, "hold_hours": 48}, RULE)
    assert r.stricter_or_same({**RULE, "new_payee_only": False}, RULE)
    assert r.stricter_or_same(RULE, RULE)
    assert r.stricter_or_same(RULE, None)                    # 從沒保護到開保護
    assert not r.stricter_or_same({**RULE, "min_amount": 100000}, RULE)
    assert not r.stricter_or_same({**RULE, "hold_hours": 1}, RULE)
    assert not r.stricter_or_same({**RULE, "new_payee_only": True},
                                  {**RULE, "new_payee_only": False})
    assert not r.stricter_or_same({**RULE, "contact": "陌生人"}, RULE)  # 換聯絡人也算放寬
    assert not r.stricter_or_same(None, RULE)                # 關保護


def test_tighten_applies_now():
    c = r.request_change(RULE, {**RULE, "min_amount": 30000}, NOW)
    assert c["apply_now"] is True and c["hold"] is None


def test_turn_on_applies_now():
    assert r.request_change(None, RULE, NOW)["apply_now"] is True


def test_turn_off_needs_cooldown_and_notifies_old_contact():
    c = r.request_change(RULE, None, NOW)
    assert c["apply_now"] is False
    h = c["hold"]
    assert h["kind"] == "change" and h["until"] == NOW + r.COOLDOWN
    assert h["notify"] == "女兒" and h["payload"] is None
    assert h["reasons"] == ["要關掉帳戶防護"]


def test_loosen_needs_cooldown():
    c = r.request_change(RULE, {**RULE, "min_amount": 100000, "contact": "陌生人"}, NOW)
    assert c["apply_now"] is False
    assert c["hold"]["notify"] == "女兒"                     # 通知舊聯絡人，不是新的
    assert c["hold"]["reasons"] == ["要放寬帳戶防護規則"]


# 冷靜期和家人兩顆按鈕
def _held():
    return r.check(RULE, {}, tx(300000), NOW)


AUTO = {"no_reply": "auto", "owner_confirm": False}  # 舊做法：時間到自動放行、家人一按就過


def test_cooldown_not_yet_and_just_reached():
    h = _held()
    assert r.status(h, NOW + timedelta(hours=24) - timedelta(seconds=1)) == "waiting"
    assert r.status(h, NOW + timedelta(hours=24), AUTO) == "done"


def test_default_no_reply_goes_to_counter_not_auto_release():
    # DIRECTION 14:0x 第 2 條：家人到期沒回，不自動放行，改成要臨櫃辦
    assert r.SETTINGS == {"no_reply": "counter", "owner_confirm": True}
    assert r.status(_held(), NOW + timedelta(hours=24)) == "counter"
    assert r.status(_held(), NOW + timedelta(days=30)) == "counter"


def test_default_family_release_still_needs_owner_confirm():
    # 家人按放行之後，本人要再按一次確認才送出
    t = NOW + timedelta(minutes=5)
    h = r.family(_held(), "release", t)
    assert r.status(h, t) == "confirm"
    assert r.status(r.owner_confirm(h, t), t) == "done"
    assert r.status(h, t, AUTO) == "done"


def test_owner_confirm_only_counts_after_family_release():
    h = _held()
    assert r.owner_confirm(h, NOW) == h                          # 家人還沒回，本人自己按不算
    stopped = r.family(h, "stop", NOW)
    assert r.owner_confirm(stopped, NOW) == stopped              # 家人按先擋著，本人按也不算
    assert r.status(r.owner_confirm(stopped, NOW), NOW) == "counter"


def test_settings_only_touch_transfers_change_follows_cooldown():
    c = r.request_change(RULE, None, NOW)["hold"]
    assert r.status(c, NOW + timedelta(hours=24)) == "done"     # 關保護到冷靜期就生效
    assert r.status(r.family(c, "release", NOW), NOW) == "done"  # 本人自己要關的，家人放行就生效


def test_family_release_early():
    h = r.family(_held(), "release", NOW + timedelta(minutes=5))
    assert r.status(h, NOW + timedelta(minutes=5), AUTO) == "done"


def test_family_stop_sends_to_counter_even_after_time():
    h = r.family(_held(), "stop", NOW + timedelta(minutes=5))
    assert r.status(h, NOW + timedelta(days=3)) == "counter"
    assert r.status(h, NOW + timedelta(days=3), AUTO) == "counter"


def test_family_answer_after_done_is_ignored():
    late = NOW + timedelta(hours=25)
    h = r.family(_held(), "stop", late)
    assert h["family"] is None and r.status(h, late, AUTO) == "done"


def test_family_rejects_unknown_choice():
    with pytest.raises(r.RuleError):
        r.family(_held(), "maybe", NOW)


def test_change_hold_follows_same_cooldown():
    h = r.request_change(RULE, None, NOW)["hold"]
    assert r.status(h, NOW + timedelta(hours=23)) == "waiting"
    assert r.status(h, NOW + timedelta(hours=24)) == "done"
    assert r.status(h, NOW + timedelta(hours=24), AUTO) == "done"


def test_notify_text_transfer_and_change():
    h = r.check(RULE, {}, {"amount": 300000, "payee": "822-000123456"}, NOW)
    assert r.notify_text(h, "王阿嬤") == (
        "王阿嬤要匯 30 萬元到尾號 3456 的帳戶，這個帳戶第一次匯，先等到 12/05 10:00。"
        "請先打給王阿嬤問清楚，再按我問過了放行或先擋著")
    c = r.request_change(RULE, None, NOW)["hold"]
    assert r.notify_text(c, "王阿嬤") == (
        "王阿嬤要關掉帳戶防護，冷靜期到 12/05 10:00 才生效。"
        "請先打給王阿嬤問清楚，再按同意關掉保護或先擋著")
    loose = r.request_change(RULE, {**RULE, "min_amount": 100000}, NOW)["hold"]   # 放寬不是關掉，按鈕字跟著換
    assert r.notify_text(loose, "王阿嬤").endswith("再按同意放寬規則或先擋著")
