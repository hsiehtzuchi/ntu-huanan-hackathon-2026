"""rules.py 和 demo/web/guard_rules.js 跑同一份向量 tests/guard/vectors.json，兩邊要一字不差。

向量的期望值由 rules.py 產生，rules.py 本身的對錯由 test_rules.py 的手寫期望值鎖住。
改了規則：GUARD_WRITE_VECTORS=1 跑一次這個檔重寫向量，JS 沒跟著改就會紅。
時間一律寫成 2026-12-04T10:00:00 這種本地時間字串。
"""
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from guard import rules as r  # noqa: E402

VEC = Path(__file__).with_name("vectors.json")
ISO = re.compile(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d$")
NOW = datetime(2026, 12, 4, 10, 0)
T = lambda d=0, h=0, s=0: (NOW + timedelta(days=d, hours=h, seconds=s)).isoformat()  # noqa: E731
RULE = {"new_payee_only": True, "min_amount": 50000, "hold_hours": 24, "contact": "女兒"}
ANY = {**RULE, "new_payee_only": False}
KNOWN = {"008-000111222": T(-200), "822-000555666": T(-1)}
NEW, OLD, RECENT = "822-000123456", "008-000111222", "822-000555666"
HELD = {"hold": True, "kind": "transfer", "payload": {"amount": 300000, "payee": NEW},
        "reasons": [r.NEW_REASON, "金額 30 萬元，到了你設的 5 萬元"], "until": T(1), "notify": "女兒", "family": None}
CFG, AUTO = dict(r.SETTINGS), {"no_reply": "auto", "owner_confirm": False}
OFF = {"hold": True, "kind": "change", "payload": None, "reasons": ["要關掉帳戶防護"], "until": T(1), "notify": "女兒", "family": None}

INPUTS = [
    *[("parse_rule", [x]) for x in [
        json.dumps(RULE), json.dumps({**RULE, "contact": " 女兒 "}), "不是 JSON", "[]", "null",
        json.dumps({**RULE, "extra": 1}), json.dumps({k: v for k, v in RULE.items() if k != "contact"}),
        json.dumps({**RULE, "min_amount": "5萬"}), json.dumps({**RULE, "min_amount": True}),
        json.dumps({**RULE, "min_amount": 0}), json.dumps({**RULE, "min_amount": 100_000_001}),
        json.dumps({**RULE, "min_amount": 50000.5}), json.dumps({**RULE, "hold_hours": 0}),
        json.dumps({**RULE, "hold_hours": 169}), json.dumps({**RULE, "hold_hours": 168}),
        json.dumps({**RULE, "new_payee_only": "true"}), json.dumps({**RULE, "contact": ""}),
        json.dumps({**RULE, "contact": "   "}), json.dumps({**RULE, "contact": "x" * 21}),
        json.dumps({**RULE, "contact": "孫" * 20}, ensure_ascii=False)]],
    *[("confirm_text", [x]) for x in [RULE, {**ANY, "min_amount": 12345, "hold_hours": 3}, {**RULE, "min_amount": 300000}]],
    *[("check", [rule, KNOWN, {"amount": a, "payee": p}, T()]) for rule, a, p in [
        (RULE, 49999, NEW), (RULE, 50000, NEW), (RULE, 300000, NEW), (RULE, 300000, OLD), (RULE, 300000, RECENT),
        (ANY, 60000, OLD), (ANY, 12345, OLD), (None, 10_000_000, NEW), (RULE, 0, NEW), (RULE, 5, "")]],
    ("check", [RULE, {NEW: T(-30)}, {"amount": 300000, "payee": NEW}, T()]),
    ("check", [RULE, {NEW: T(-30, s=1)}, {"amount": 300000, "payee": NEW}, T()]),
    ("check", [RULE, {}, {"amount": "300000", "payee": NEW}, T()]),
    *[("stricter_or_same", [n, o]) for n, o in [
        ({**RULE, "min_amount": 30000}, RULE), ({**RULE, "hold_hours": 48}, RULE), (ANY, RULE), (RULE, RULE),
        (RULE, None), (None, None), ({**RULE, "min_amount": 100000}, RULE), ({**RULE, "hold_hours": 1}, RULE),
        (RULE, ANY), ({**RULE, "contact": "陌生人"}, RULE), (None, RULE)]],
    *[("request_change", [o, n, T()]) for o, n in [
        (RULE, {**RULE, "min_amount": 30000}), (None, RULE), (RULE, None), (RULE, {**RULE, "min_amount": 100000, "contact": "陌生人"})]],
    *[("status", [h, t]) for h, t in [
        (HELD, T(1, s=-1)), (HELD, T(1)), ({**HELD, "family": "release"}, T()), ({**HELD, "family": "stop"}, T(3)),
        (OFF, T(h=23)), (OFF, T(1))]],
    # 可切換設定：預設到期沒回要臨櫃、放行後等本人確認；auto 照舊時間到放行、家人一按就過
    *[("status", [h, t, c]) for h, t, c in [
        (HELD, T(1), AUTO), ({**HELD, "family": "release"}, T(), AUTO), ({**HELD, "family": "release", "owner_ok": True}, T(), CFG),
        ({**HELD, "family": "stop"}, T(3), AUTO), (OFF, T(1), CFG), ({**OFF, "family": "release"}, T(), CFG)]],
    *[("owner_confirm", [h, t]) for h, t in [
        ({**HELD, "family": "release"}, T(h=1)), (HELD, T(h=1)), ({**HELD, "family": "stop"}, T(h=1)), ({**OFF, "family": "release"}, T())]],
    *[("family", [h, c, t]) for h, c, t in [
        (HELD, "release", T(h=1)), (HELD, "stop", T(h=1)), (HELD, "stop", T(h=25)), (HELD, "maybe", T())]],
    *[("notify_text", [h, "王阿嬤"]) for h in [HELD, OFF, {**OFF, "payload": {**RULE, "min_amount": 100000}, "reasons": ["要放寬帳戶防護規則"]}, {**HELD, "reasons": ["金額 6 萬元，到了你設的 5 萬元"],
                                                        "payload": {"amount": 60000, "payee": OLD}}]],
]


def revive(x):
    if isinstance(x, str) and ISO.match(x):
        return datetime.fromisoformat(x)
    if isinstance(x, dict):
        return {k: revive(v) for k, v in x.items()}
    if isinstance(x, list):
        return [revive(v) for v in x]
    return x


def dump(x):
    if isinstance(x, datetime):
        return x.isoformat()
    if isinstance(x, dict):
        return {k: dump(v) for k, v in x.items()}
    if isinstance(x, list):
        return [dump(v) for v in x]
    return x


def py(fn, args):
    try:
        return dump(getattr(r, fn)(*revive(args)))
    except r.RuleError:
        return {"error": "RuleError"}


def test_vectors_match_rules_py():
    got = [{"fn": fn, "args": args, "want": py(fn, args)} for fn, args in INPUTS]
    if os.environ.get("GUARD_WRITE_VECTORS"):
        VEC.write_text(json.dumps(got, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    assert json.loads(VEC.read_text(encoding="utf-8")) == got, "向量和 rules.py 對不上，改了規則要重寫向量"
    assert sum(v["want"] == {"error": "RuleError"} for v in got) >= 15  # 拒收的案例真的有測到


@pytest.mark.skipif(not shutil.which("node"), reason="沒有 node")
def test_guard_rules_js_matches_vectors():
    out = subprocess.run(["node", str(Path(__file__).with_name("vectors_run.js")), str(VEC)],
                         capture_output=True, text=True, timeout=30)
    assert out.returncode == 0, out.stderr
    res = json.loads(out.stdout)
    assert res["total"] == len(INPUTS) and res["bad"] == [], res
