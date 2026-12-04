import sys
from datetime import date
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import statement_check as sc

BARS = {
    date(2025, 11, 3): (100.0, 105.0, 98.0, 104.0),
    date(2025, 11, 4): (104.0, 110.0, 103.0, 109.0),
}


def fake_fetch(code, y, m):
    return BARS


def test_price_outside_day_range_is_flagged():
    r = sc.check_trade("2330", date(2025, 11, 3), 95, fetch=fake_fetch)
    assert r["ok"] is False
    assert "成交不了" in r["say"]


def test_price_inside_range_passes_with_position():
    r = sc.check_trade("2330", date(2025, 11, 3), 98, fetch=fake_fetch)
    assert r["ok"] is True
    assert r["position"] == 0.0


def test_non_trading_day_raises():
    with pytest.raises(ValueError):
        sc.check_trade("2330", date(2025, 11, 1), 100, fetch=fake_fetch)


def test_claimed_return_vs_real():
    r = sc.check_return("2330", date(2025, 11, 3), date(2025, 11, 4), 30, fetch=fake_fetch)
    assert r["real_pct"] == pytest.approx(4.81, abs=0.01)


def test_bottom_luck_binomial_tail():
    # n 筆裡至少 k 筆在最低 5% 內的二項尾機率；只中 1 筆不算
    assert sc.bottom_luck([0.0, 0.02, 0.01]) == (3, pytest.approx(0.05 ** 3))
    assert sc.bottom_luck([0.0, 0.167, 0.0]) == (2, pytest.approx(3 * 0.05 ** 2 * 0.95 + 0.05 ** 3))
    assert sc.bottom_luck([0.0, 0.167, 0.0])[1] == pytest.approx(0.0072, abs=1e-4)
    assert sc.bottom_luck([0.0, 0.5]) == (1, None)


def test_say_only_claims_in_range_with_thousands():
    """第 20 輪評審第 1 件：價格在當天高低之間只能說落在範圍內，不能說成交得到；價格加千分位。"""
    bars = {date(2025, 11, 5): (1480.0, 1485.0, 1455.0, 1460.0)}
    ok = sc.check_trade("2330", date(2025, 11, 5), 1460, fetch=lambda *a: bars)
    bad = sc.check_trade("2330", date(2025, 11, 5), 1440, fetch=lambda *a: bars)
    assert ok["say"] == "那天價格在 1,455 到 1,485 之間，1,460 落在範圍內"
    assert bad["say"] == "那天最便宜 1,455、最貴 1,485，1,440 根本成交不了"


def test_no_claim_of_real_fill_left_in_product():
    import subprocess
    root = Path(__file__).resolve().parent.parent
    p = subprocess.run(["git", "grep", "-n", "成交得到", "--", "src", "demo/web", "demo/out"],
                       cwd=root, capture_output=True, text=True)
    assert p.stdout == ""
