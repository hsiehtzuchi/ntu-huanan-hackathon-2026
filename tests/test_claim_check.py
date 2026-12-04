import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import claim_check as cl  # noqa: E402
import verdict as v  # noqa: E402


def test_monthly_10pct_no_loss_beats_ceiling_and_is_red():
    c = cl.check("跟著老師操作，每個月穩賺 10%，三年來沒有一個月虧損")
    assert c["monthly_pct"] == 10 and c["annual_pct"] == 213.8
    assert c["beats_ceiling"] and c["claim_losing_months"] == 0
    assert v.decide(claim=c)["light"] == "red"


def test_modest_claim_with_losses_is_not_red():
    c = cl.check("每月平均 1%，有時候會賠")
    assert not c["beats_ceiling"] and c["claim_losing_months"] is None
    assert v.decide(claim=c)["light"] == "green"


def test_no_number_returns_none():
    assert cl.check("老師很厲害") is None


def test_claim_evidence_comes_from_curve_json():
    """第 15 輪評審第 2 件：最強基金 39 個月賠錢、宣稱紅線 2016-02-15 起超過最強基金，讀 curve.json 不手打。"""
    import json
    if not cl.CURVE.exists():
        pytest.skip("沒有 curve.json，從 GitHub 抓下來的人沒有 TEJ 授權資料")
    d = json.loads(cl.CURVE.read_text(encoding="utf-8"))
    c = cl.check("跟著老師操作，每個月穩賺 10%，三年來沒有一個月虧損")
    best = d["stats"][d["best_fund"]["label"]]
    assert c["best_fund_losing_months"] == best["losing_months"] == 39
    assert c["best_fund_months"] == best["full_months"] and c["beats_best_since"] == "2016-02-15"
    assert c["ceiling_pct"] == round(d["ceiling_annual"] * 100) == 39
    ev = v.evidence(claim=c)
    assert any("39 個月賠錢" in s and str(best["full_months"]) in s for s in ev)
    assert any("2016-02-15" in s for s in ev)


def test_claim_without_curve_json_still_works(monkeypatch, tmp_path):
    monkeypatch.setattr(cl, "CURVE", tmp_path / "none.json")
    c = cl.check("每個月穩賺 10%")
    assert c["annual_pct"] == 213.8 and c["best_fund_losing_months"] is None
