"""第 31 輪：固定評測集 sos_eval.jsonl 跑 tools/line_sos_eval.py。印出的那一行要和程式算的一樣，數字不准手寫。"""
import contextlib
import io
import json
import sys

from test_bot import ROOT

sys.path.insert(0, str(ROOT / "tools"))
import line_sos_eval as ev  # noqa: E402


def test_eval_line_comes_from_program_and_meets_bar():
    rows = [json.loads(x) for x in ev.SET.read_text(encoding="utf-8").splitlines() if x.strip()]
    assert len(rows) == 272 and {r["kind"] for r in rows} == {"sos", "daily"}
    assert all(r["how"] in (*ev.VERSIONS, "other", "none") for r in rows if r["kind"] == "sos")
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        s = ev.main(["x"])
    assert out.getvalue().splitlines()[0] == ev.line(s) == ev.line(ev.evaluate(rows))
    # 照 DIRECTION 04:1x 通過條件換成比例：兩下內拿到 11/12 以上、日常第一則就三步 1/12 以下、被問一句 4/12 以下、第 2 步 9/11 以上
    assert s["hit"] * 12 >= s["sos"] * 11, s["miss"]
    assert s["daily_steps"] * 12 <= s["daily"], s["daily_hit"]
    assert s["daily_ask"] * 3 <= s["daily"]
    assert s["step2_ok"] * 11 >= s["step2_n"] * 9, s["step2_wrong"]


def test_how_page_shows_eval_line_from_program():
    """第 33 輪（評審第 32 輪第 1 件）：怎麼用頁那行量過什麼，就是程式印的第二行，數字不准手寫。"""
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        s = ev.main(["x"])
    short = out.getvalue().splitlines()[1]
    assert short == ev.short(s) and f"{s['sos'] + s['daily']} 句" in short
    assert short in (ROOT / "demo" / "web" / "how.html").read_text(encoding="utf-8")
