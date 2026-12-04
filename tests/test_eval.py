import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
import eval as ev  # noqa: E402

CASES = ROOT / "demo" / "cases"


def test_real_demo_out_scores_against_answer_keys():
    r = ev.run()
    assert (r["flags_found"], r["flags_total"]) == (12, 12)
    assert (r["stage_ok"], r["stage_total"]) == (3, 3)
    assert (r["light_ok"], r["light_total"]) == (5, 5)
    assert r["flags_not_in_chat"] == 0
    assert r["line"] == ev.line(r)


def test_missing_flag_wrong_stage_and_wrong_light_are_counted(tmp_path):
    for n in ("scam_chat_01", "scam_chat_02", "normal_chat_01", "claim_monthly_01", "fake_statement_01"):
        (tmp_path / f"{n}.json").write_text((ROOT / "demo/out" / f"{n}.json").read_text(encoding="utf-8"), encoding="utf-8")
    bad = json.loads((tmp_path / "scam_chat_01.json").read_text(encoding="utf-8"))
    bad["flags"] = bad["flags"][1:] + [{"text": "對話裡沒有這句", "category": "x", "high": True}]
    bad["stage"]["step"] = 4
    bad["light"] = "yellow"
    (tmp_path / "scam_chat_01.json").write_text(json.dumps(bad, ensure_ascii=False), encoding="utf-8")
    r = ev.score(out=tmp_path)
    assert (r["flags_found"], r["stage_ok"], r["light_ok"], r["flags_not_in_chat"]) == (11, 2, 4, 1)


def test_eval_runs_offline_without_bedrock(tmp_path):
    env = {**os.environ, "FRAUD_OFFLINE": "1", "AWS_PROFILE": "none", "HOME": str(tmp_path)}
    p = subprocess.run([sys.executable, "-I", str(ROOT / "src" / "eval.py")], env=env, capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    assert ev.line(ev.run()) in p.stdout


def test_holdout_cases_scored_separately_and_written_to_eval_json():
    """第 11 輪評審第 1 件 b：沒給模型看過的新案例分開報，舊 3 段的數字不混進去。"""
    r = ev.run()
    h = r["holdout"]
    assert (r["flags_total"], r["stage_total"], r["light_total"]) == (12, 3, 5)
    assert (h["flags_total"], h["stage_total"], h["light_total"]) == (8, 3, 3)
    assert f"沒看過的 3 段 8 句" in r["line"] and f"{h['flags_extra']} 句" in r["line"]
    assert json.loads((ROOT / "demo/eval.json").read_text(encoding="utf-8")) == r


def _recount(cases: Path, out: Path) -> tuple:
    """逐句重算：多抓的句子裡模型標低風險的幾句；人工答案是綠燈的正常對話幾段、模型標了幾句。"""
    low = normal = normal_flags = 0
    for a in sorted(cases.glob("*.answer.json")):
        name = a.name.removesuffix(".answer.json")
        key, got = json.loads(a.read_text(encoding="utf-8")), json.loads((out / f"{name}.json").read_text(encoding="utf-8"))
        flags = got["flags"] or []
        low += sum(not f.get("high") and not any(ev._same(k["text"], f["text"]) for k in key["flags"]) for f in flags)
        if key["expect_light"] == "green":
            normal, normal_flags = normal + 1, normal_flags + len(flags)
    return low, normal, normal_flags


def test_extra_low_risk_and_normal_false_alarms_counted():
    """第 12 輪評審第 2 件 a：多抓的句子幾句模型自己標低風險、正常對話幾句誤報，畫面上要看得到。"""
    r = ev.run()
    for res, cases, out in ((r, CASES, ROOT / "demo/out"), (r["holdout"], CASES / "holdout", ROOT / "demo/out/holdout")):
        assert (res["flags_extra_low"], res["normal_total"], res["normal_flags"]) == _recount(cases, out)
    h = r["holdout"]
    assert (h["flags_extra_low"], h["flags_extra"]) == (7, 7)
    assert r["normal_total"] + h["normal_total"] == 2 and r["normal_flags"] + h["normal_flags"] == 0
    assert r["line"] == "答案人工先標，沒看過的 3 段 8 句全抓到，多抓 7 句都低風險；正常對話示範加留出 2 段共 15 句，0 句誤報，95% 上限 20%"
    assert "示範 3 段 12 句抓到 12 句" in r["demo_line"]


def test_line_says_how_many_extra_are_high_when_not_all_low():
    r = ev.run()
    h = r["holdout"] | {"flags_found": 7, "flags_extra_low": 5}
    out = ev.line(r | {"holdout": h})
    assert "8 句抓到 7 句" in out and "多抓 7 句，其中 5 句標低風險" in out


def _kw_recount() -> dict:
    """逐案重算只看關鍵字的對照組：每個案例原文拿掉第一行虛構聲明，碰到表裡任一個字就算抓到。"""
    got = {}
    for cases, out in ((CASES, ROOT / "demo/out"), (CASES / "holdout", ROOT / "demo/out/holdout")):
        for a in sorted(cases.glob("*.answer.json")):
            name = a.name.removesuffix(".answer.json")
            text = "\n".join(l for l in (cases / f"{name}.txt").read_text(encoding="utf-8").splitlines() if not l.startswith("（Demo"))
            got[name] = any(k in text for k in ev.KEYWORDS)
    got["claim_monthly_01"] = any(k in (CASES / "claim_monthly_01.txt").read_text(encoding="utf-8").splitlines()[1] for k in ev.KEYWORDS)
    got["fake_statement_01"] = any(k in ev.STATEMENT_TEXT for k in ev.KEYWORDS)
    return got


def test_keyword_baseline_matches_case_by_case_recount():
    """第 15 輪評審第 1 件：只看關鍵字、不看股價、不叫 Bedrock 的對照組，跑同樣 5 個示範和 3 段留出。"""
    b = ev.run()["baseline"]
    got = _kw_recount()
    assert b["cases"] == 8 and set(b["caught"]) == {n for n, hit in got.items() if hit}
    assert (b["scam_total"], b["normal_total"]) == (6, 2)
    assert b["kw_caught"] == sum(got[n] for n in b["scam"]) and b["kw_false"] == sum(got[n] for n in b["normal"])
    assert b["ours_caught"] == 6 and b["ours_false"] == 0
    assert "holdout_chat_01" in b["missed"]  # 交友帶玩虛擬幣：沒有表裡的字，我們紅燈


def test_statement_table_only_has_no_keyword_but_price_check_still_red():
    """對帳單只留成交表格：關鍵字一個都沒有；我們的紅燈來自 1440 那天買不到，和廣告字無關。"""
    b = ev.run()["baseline"]
    assert b["table_hits"] == 0 and b["table_ours"] == "red"
    case = json.loads((ROOT / "demo/out/fake_statement_01.json").read_text(encoding="utf-8"))
    assert any(t["ok"] is False for t in case["trades"])
    src = (ROOT / "demo/make_fake_statement.py").read_text(encoding="utf-8")
    for line in ev.STATEMENT_TEXT.splitlines() + ev.STATEMENT_TABLE.split():
        assert all(w in src for w in line.split()), line  # 照圖上的字逐字抄，圖改了這裡會紅
    assert b["line"] == ev.baseline_line(b) and "；" in b["line"]


def test_table_ours_follows_its_own_output_file(monkeypatch, tmp_path):
    """把表格那份改成綠燈，table_ours 就跟著變；證明不是借完整對帳單的燈號。"""
    shutil.copytree(ROOT / "demo/out", tmp_path / "out")
    f = tmp_path / "out/fake_statement_table_01.json"
    f.write_text(json.dumps(json.loads(f.read_text(encoding="utf-8")) | {"light": "green"}), encoding="utf-8")
    monkeypatch.setattr(ev, "OUT", tmp_path / "out")
    assert ev.baseline()["table_ours"] == "green"


def test_table_only_statement_is_read_by_model_not_borrowed():
    """只留成交表格那張圖真的送過 read_statement：燈號讀自己的輸出，不是套完整對帳單的燈號。"""
    b = ev.run()["baseline"]
    assert (ROOT / "demo/cases/fake_statement_table_01.png").exists()
    case = json.loads((ROOT / "demo/out/fake_statement_table_01.json").read_text(encoding="utf-8"))
    assert b["table_ours"] == case["light"] == "red"
    buy = [t for t in case["trades"] if t["date"] == "2025-11-05" and t["side"] == "buy"]
    assert [(t["price"], t["ok"]) for t in buy] == [(1440.0, False)]
    assert b["table_hits"] == len(ev._hits(ev.STATEMENT_TABLE)) == 0


def test_normal_sentences_and_rule_of_three_upper_bound():
    """第 20 輪評審第 2 件：正常對話用句數當 n，0 句誤報時附 95% 上限 3/n，同一行看得到 n。"""
    r = ev.run()
    n = sum(1 for f in [CASES / "normal_chat_01.txt", CASES / "holdout/holdout_normal_01.txt"]
            for l in f.read_text(encoding="utf-8").splitlines() if l.strip() and not l.startswith("（Demo"))
    assert r["normal_sentences"] + r["holdout"]["normal_sentences"] == n == 15
    assert f"共 {n} 句，0 句誤報，95% 上限 {round(3 / n * 100)}%" in r["line"]
    bad = r | {"normal_flags": 1}
    assert "上限" not in ev.line(bad) and "1 句誤報" in ev.line(bad)


def test_ok_statement_is_read_by_model_and_not_flagged():
    """第 20 輪評審第 1 件：每筆都在當天高低之間的對帳單真的送過 read_statement，不能被亂抓成紅燈。"""
    assert (ROOT / "demo/cases/fake_statement_ok_01.png").exists()
    case = json.loads((ROOT / "demo/out/fake_statement_ok_01.json").read_text(encoding="utf-8"))
    assert case["trades"] and all(t["ok"] is True for t in case["trades"])
    assert case["light"] == "green" and case["cache"] and case["bottom_luck"] is None

def test_second_ok_statement_has_one_buy_at_day_low_and_stays_green():
    """第 22 輪評審第 1 件：第 2 張該綠的對帳單 1 筆買在當天最低 5% 內、1 筆賣在最高附近，其餘在中間，照樣綠燈。"""
    assert (ROOT / "demo/cases/fake_statement_ok_02.png").exists()
    case = json.loads((ROOT / "demo/out/fake_statement_ok_02.json").read_text(encoding="utf-8"))
    t = case["trades"]
    assert len(t) == 6 and all(x["ok"] is True for x in t)
    buys = [x["position"] for x in t if x["side"] == "buy"]
    sells = [x["position"] for x in t if x["side"] == "sell"]
    assert sum(p <= 0.05 for p in buys) == 1 and sum(p >= 0.9 for p in sells) == 1
    assert all(0.2 <= p <= 0.8 for p in buys + sells if 0.05 < p < 0.9)
    assert case["light"] == "green" and case["cache"] and case["bottom_luck"] is None
    b = ev.run()["baseline"]
    assert (b["statements"], b["ok_total"], b["ok_false"], b["ok_low_cards"], b["ok_low"]) == (4, 2, 0, 1, 1)
    assert b["line"].endswith("股價核對 4 張對帳單，該綠的 2 張 0 張誤判；其中 1 張有 1 筆買在當天最低 5% 內，照樣綠燈")


def test_ok_false_follows_its_own_output_file(monkeypatch, tmp_path):
    shutil.copytree(ROOT / "demo/out", tmp_path / "out")
    for n in ("ok_01", "ok_02"):
        f = tmp_path / f"out/fake_statement_{n}.json"
        f.write_text(json.dumps(json.loads(f.read_text(encoding="utf-8")) | {"light": "red"}), encoding="utf-8")
        monkeypatch.setattr(ev, "OUT", tmp_path / "out")
        b = ev.baseline()
        assert b["ok_false"] == (1 if n == "ok_01" else 2)
    assert "照樣綠燈" not in b["line"]
