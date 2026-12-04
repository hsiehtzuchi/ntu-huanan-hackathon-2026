"""第 18 輪評審第 1 件：三十秒要有計時紀錄。demo/time_statement.py 把讀圖、查行情、出燈號各幾秒寫進 timing.json。"""
import importlib.util
import json
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("time_statement", ROOT / "demo" / "time_statement.py")
ts = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ts)


def test_measure_splits_read_price_verdict_and_total_is_sum():
    clock = iter([0.0, 1.0, 5.0, 5.5, 5.75, 6.0]).__next__  # 開始、讀圖進出、查行情進出、結束
    items = '[{"code": "2330", "buy_date": "2025-11-05", "buy_price": 1440, "sell_date": null, "sell_price": null}]'
    ask = lambda prompt, files: {"text": items, "key": "k"}  # noqa: E731
    fetch = lambda code, y, m: {date(2025, 11, 5): (1460, 1485, 1455, 1470)}  # noqa: E731
    t = ts.measure(ROOT / "demo/cases/fake_statement_01.png", ask=ask, fetch=fetch, clock=clock)
    assert (t["read"], t["price"], t["total"]) == (4.0, 0.25, 6.0)
    assert t["verdict"] == 1.75 and t["light"] == "red" and t["file"] == "fake_statement_01.png"


def test_committed_timing_matches_real_statement_output():
    t = json.loads((ROOT / "demo/out/timing.json").read_text(encoding="utf-8"))
    case = json.loads((ROOT / "demo/out/fake_statement_01.json").read_text(encoding="utf-8"))
    assert t["light"] == case["light"] and t["cached"] is False
    assert abs(t["read"] + t["price"] + t["verdict"] - t["total"]) < 0.02 and t["read"] > 0
