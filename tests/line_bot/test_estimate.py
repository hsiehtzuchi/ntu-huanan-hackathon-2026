"""第 34 輪（評審第 33 輪第 1 件）：B1 估算。每個輸入一行附出處，怎麼用頁和 PRD 的那行就是程式印的，數字不准手寫。"""
import contextlib
import io
import sys

from test_bot import ROOT

sys.path.insert(0, str(ROOT / "tools"))
import line_estimate as est  # noqa: E402


def run():
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        est.main()
    return out.getvalue().splitlines()


def test_every_input_has_source():
    assert est.INPUTS
    for k, (v, src) in est.INPUTS.items():
        assert isinstance(v, (int, float)) and v > 0, k
        assert "https://" in src or "研究/" in src, k


def test_numbers_follow_inputs():
    r = est.estimate()
    assert r["per_case"] == 24_5029_8000 / 1273  # 假投資每件平均財損，115 年 10 月
    assert r["hn_scale"] == 28  # 第 35 輪：2,400 萬除以華南自己每件約 87 萬，進位
    assert round(r["hn_share"] * 100, 1) == 2.7  # 390 / 14,264


def test_page_and_prd_lines_come_from_program():
    lines = run()
    short = lines[-1]
    assert short == est.short(est.estimate())
    assert short in (ROOT / "demo/web/how.html").read_text(encoding="utf-8")
    prd = (ROOT / "docs/line/PRD.md").read_text(encoding="utf-8")
    for ln in lines:
        assert ln in prd, ln


# 第 35 輪（評審第 34 輪第 1 件）：客戶少損失不是銀行收入、預算不是小幫手的成本，不准寫成回本；小幫手的成本另寫一行
def test_no_payback_wording_and_own_cost_line():
    lines = run()
    pages = [(ROOT / f).read_text(encoding="utf-8") for f in ("demo/web/how.html", "docs/line/PRD.md")]
    for w in ("回本", "划不划算", "划算", "抵過"):
        assert all(w not in x for x in pages + ["\n".join(lines)]), w
    assert any("不是銀行的收入" in ln and "87 萬元" in ln for ln in lines)
    assert any("0 元" in ln and "200 則" in ln for ln in lines)
