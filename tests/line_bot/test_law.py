"""docs/line/法規對照.md：每列功能都要有章節或條號，也要有點得開的原文網址，評審才能逐列核對。"""
import re
from pathlib import Path

DOC = Path(__file__).resolve().parents[2] / "docs/line/法規對照.md"
CITE = re.compile(r"第 ?\d+ ?條|第[一二三四五六]章|第[一二三四五六七八九十]+條|總則")
OK_HOSTS = ("https://law.moj.gov.tw/", "https://www.fsc.gov.tw/", "https://www.ba.org.tw/")


def rows_and_refs():
    s = DOC.read_text(encoding="utf-8")
    refs = dict(re.findall(r"^\[(\w+)\]: (\S+)$", s, re.M))
    rows = [r for r in s.splitlines() if r.startswith("| ") and not r.startswith("| 功能")]
    return rows, refs


def test_every_row_has_cite_and_link():
    rows, refs = rows_and_refs()
    assert len(rows) >= 8  # 評審點的五項加 165 網址、自我介紹、綁定碼
    for r in rows:
        assert CITE.search(r), r
        labels = re.findall(r"\]\[(\w+)\]", r)
        assert labels, r
        for k in labels:
            assert refs.get(k, "").startswith(OK_HOSTS), (k, r)


def test_named_features_are_in_table():
    rows, _ = rows_and_refs()
    first = " ".join(r.split("|")[1] for r in rows)
    for f in ("對帳單", "話術", "放行", "踢出", "校正", "綁定"):
        assert f in first, f


def test_open_questions_written_down():
    s = DOC.read_text(encoding="utf-8")
    assert "第 19 條" in s and "第 51 條" in s and "沒問過" in s  # PRD 風險段兩條照實寫待查


# 第 35 輪（評審第 34 輪第 3 件）：銀行公會作業規範那段，三個功能各評一級，附規範條號、頁碼和網址
def test_bank_association_risk_rows():
    s = DOC.read_text(encoding="utf-8")
    assert "原文還沒抓到" not in s
    part = s.split("## 風險分級")[1].split("\n## ")[0]
    rows = [r for r in part.splitlines() if r.startswith("| ") and not r.startswith("| 功能")]
    assert len(rows) == 3
    for r, f in zip(rows, ("群組", "擋錢", "求救")):
        assert f in r.split("|")[1], r
        assert r.split("|")[2].strip() in ("低", "中", "高"), r
        assert re.search(r"規範第[一二三四五六七八九十]+條.{0,80}第 \d(、\d)? 頁", r), r
        assert "[ba]" in r, r
    assert dict(re.findall(r"^\[(\w+)\]: (\S+)$", s, re.M))["ba"].startswith("https://www.ba.org.tw/")


# 群組其他人沒個別同意：改寫成上線前要做的事，華南法遵審過才開群組模式，Demo 全虛構；PRD 上線段也寫
def test_group_consent_is_a_launch_gate():
    s = DOC.read_text(encoding="utf-8")
    gate = s.split("## 上線前要做的事")[1].split("\n## ")[0]
    assert "華南法遵" in gate and "群組模式" in gate and "虛構" in gate
    prd = (DOC.parent / "PRD.md").read_text(encoding="utf-8").split("## 上線")[1]
    assert "華南法遵審過" in prd and "群組模式" in prd


# 怎麼用頁一對一那列照 DIRECTION 01:4x：判不出來不給燈號，要照實說
def test_how_page_private_row_matches_bot():
    how = (DOC.parents[2] / "demo/web/how.html").read_text(encoding="utf-8")
    row = how.split("<b>一對一問我</b>")[1].split("</li>")[0]
    assert "判得出來" in row and "判不出來" in row and "不代表安全" in row
