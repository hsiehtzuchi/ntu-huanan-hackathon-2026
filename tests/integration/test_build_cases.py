"""整合：只用 demo/cache 和 demo/fixtures 跑全部案例，燈號照每份人工答案；缺快取報錯不連網。"""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "demo"))
sys.path.insert(0, str(ROOT / "src"))
import bedrock_client  # noqa: E402
import build_cases  # noqa: E402
import verdict  # noqa: E402

EXPECT = {"fake_statement_01": "red", "scam_chat_01": "red", "scam_chat_02": "red",
          "claim_monthly_01": "red", "normal_chat_01": "green",
          "fake_statement_table_01": "red",  # 只留成交表格，給 eval 對照組，不進網頁
          "fake_statement_ok_01": "green", "fake_statement_ok_02": "green"}  # 每筆都買得到的對帳單，給 eval 量誤判，不進網頁


def test_offline_build_all_cases(monkeypatch, tmp_path):
    monkeypatch.setenv("FRAUD_OFFLINE", "1")
    build_cases.main(tmp_path)
    got = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in tmp_path.glob("*.json")}
    assert {k: c["light"] for k, c in got.items()} == EXPECT
    for name, c in got.items():
        assert list(c) == verdict.CASE_KEYS and len(c["reasons"]) == 3 and c["sources"], name
        answer = ROOT / "demo" / "cases" / f"{name}.answer.json"
        if answer.exists():
            assert c["light"] == json.loads(answer.read_text(encoding="utf-8"))["expect_light"], name
    js = (tmp_path / "cases.js").read_text(encoding="utf-8")
    assert js.startswith("window.CASES = ")
    web = json.loads(js[len("window.CASES = "):].rstrip().rstrip(";"))
    assert [w["id"] for w in web] == [Path(n).stem for n in build_cases.RUN]
    assert all(w["title"] and w["case"] == got[w["id"]] for w in web)
    assert {"fake_statement_table_01", "fake_statement_ok_01", "fake_statement_ok_02"}.isdisjoint(w["id"] for w in web)
    # 留出案例另外寫到 holdout/，不進網頁，燈號對不對交給 src/eval.py 照實報，這裡不強求
    held = sorted(p.stem for p in (tmp_path / "holdout").glob("*.json"))
    assert held == sorted(p.stem for p in (ROOT / "demo/cases/holdout").glob("*.txt"))
    assert all(list(json.loads((tmp_path / "holdout" / f"{n}.json").read_text(encoding="utf-8"))) == verdict.CASE_KEYS
               for n in held)


def test_offline_missing_cache_raises(monkeypatch, tmp_path):
    monkeypatch.setenv("FRAUD_OFFLINE", "1")
    monkeypatch.setattr(bedrock_client, "CACHE", tmp_path / "empty")
    with pytest.raises(bedrock_client.OfflineMiss):
        build_cases.main(tmp_path / "out")
