"""誤報量 eval：模擬一個月正常轉帳，數字要和 demo/out/guard_eval.js、PRD 一字不差。"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from guard import month_eval as ev  # noqa: E402


def test_month_eval_counts_held_and_wait():
    e = ev.run()
    assert e == ev.run()                                          # 固定種子，每次一樣
    assert e["n"] == sum(m[2] for m in ev.MONTH) >= 30
    assert e["held"] == len(e["held_what"]) and 0 < e["held"] < e["n"] / 10
    assert set(e["held_what"]) <= {m[0] for m in ev.MONTH if not m[1] and m[4] >= 50000}  # 只擋新帳戶又到 5 萬的
    assert e["avg_wait_hours"] == round(e["held"] * 24 / e["n"], 2)


def test_page_and_prd_numbers_come_from_eval():
    e = ev.run()
    js = (ROOT / "demo" / "out" / "guard_eval.js").read_text(encoding="utf-8")
    assert json.loads(js.split("= ", 1)[1].rstrip().rstrip(";")) == {**e, "line": ev.line(e)}, "eval 改了要重跑 month_eval.py"
    assert ev.line(e) in (ROOT / "docs" / "guard" / "PRD.md").read_text(encoding="utf-8")
