import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
import read_statement as rs  # noqa: E402
import statement_check as sc  # noqa: E402

CASE = ROOT / "demo" / "cases" / "fake_statement_01.png"


def test_fake_statement_01_offline_is_red(monkeypatch):
    """用 demo/cache 的 Bedrock 回應和 demo/fixtures 的證交所行情，斷網也要紅燈。"""
    monkeypatch.setenv("FRAUD_OFFLINE", "1")
    case = rs.run(CASE)
    assert case["light"] == "red"
    bad = [t for t in case["trades"] if t["ok"] is False]
    assert any(t["code"] == "2330" and t["date"] == "2025-11-05" and t["price"] == 1440 for t in bad)
    assert case["cache"] and case["sources"]


def test_extract_parses_array_from_reply():
    fake = lambda prompt, files, **kw: {"text": '好的\n[{"code": "2330", "buy_date": "2025-11-05", "buy_price": 1440}]', "key": "k"}
    items, key = rs.extract(CASE, ask=fake)
    assert items[0]["code"] == "2330" and key == "k"


def test_check_marks_non_trading_day_without_crashing():
    def fetch(code, y, m):
        return {}
    trades, bottom = rs.check([{"code": "2330", "buy_date": "2025-11-08", "buy_price": 1}], fetch)
    assert trades[0]["ok"] is None and "交易日" in trades[0]["say"] and bottom is None


def test_offline_twse_reads_fixture_and_never_downloads(monkeypatch, tmp_path):
    monkeypatch.setenv("FRAUD_OFFLINE", "1")
    monkeypatch.setattr(sc, "CACHE", tmp_path)
    bars = sc.fetch_month("2330", 2025, 11)
    assert bars[sc.date(2025, 11, 5)][1:3] == (1485.0, 1455.0)
    import pytest
    with pytest.raises(ValueError, match="離線"):
        sc.fetch_month("9999", 2025, 11)
