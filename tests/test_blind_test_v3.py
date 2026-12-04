"""盲測第三版：判定值要正規化、配對模式空的要先擋、兩組同樣遮日期。"""
import json
import os
import shutil
import signal
import subprocess
import sys

import pytest

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
import blind_test as bt  # noqa: E402
from test_blind_test_v2 import deck, deck_caller, run_deck, run_pair, setup, tags  # noqa: E402

FIXTURE = os.path.join(os.path.dirname(__file__), "fixtures", "date_2026.png")


# ---- 1. 整份判定只收 ai 或 human ----
@pytest.mark.parametrize("raw,want", [("AI", "ai"), (" Human ", "human"), ("ai", "ai"), ("HUMAN", "human")])
def test_deck_verdict_normalized(raw, want):
    got = bt.parse_deck_reply(json.dumps({"verdict": raw, "confidence": 3}))
    assert got["verdict"] == want


@pytest.mark.parametrize("raw", ["unsure", "不確定", "human-made", "AI 或 human", "maybe AI"])
def test_deck_verdict_other_values_rejected(raw):
    with pytest.raises(ValueError):
        bt.parse_deck_reply(json.dumps({"verdict": raw, "confidence": 3}))


def test_deck_unsure_everywhere_is_incomplete_not_pass(tmp_path):
    ours, ref = setup(tmp_path)
    out = run_deck(ours, ref, deck_caller(lambda t: ("不確定", 3)), tmp=tmp_path / "w")
    assert out["complete"] is False and out["pass"] is False
    assert len(out["missing"]) == 5


# ---- 2. 配對模式：我們沒有可用類型或沒圖，要拋無法評估，不能卡住 ----
def _no_hang(fn):
    signal.signal(signal.SIGALRM, lambda *a: (_ for _ in ()).throw(TimeoutError("卡住了")))
    signal.alarm(3)
    try:
        fn()
    finally:
        signal.alarm(0)


def test_pair_ours_no_typed_pages(tmp_path):
    ours, ref = setup(tmp_path)
    with open(os.path.join(ours, "types.json"), "w") as f:
        json.dump({"nothing.png": "cover"}, f)
    with pytest.raises(ValueError, match="無法評估"):
        _no_hang(lambda: run_pair(ours, ref, lambda req: "", tmp=tmp_path / "w"))


def test_pair_ours_no_images(tmp_path):
    ours, ref = setup(tmp_path)
    for n in os.listdir(ours):
        if n.endswith(".png"):
            os.remove(os.path.join(ours, n))
    with pytest.raises(ValueError, match="無法評估"):
        _no_hang(lambda: run_pair(ours, ref, lambda req: "", tmp=tmp_path / "w"))


# ---- 3. --mask-dates：兩組每張送出的圖都經過同一個遮蔽 ----
def test_year_pattern():
    hit = bt.YEAR.search
    assert hit("資料來源 2026 年 12 月 2 日下載") and hit("2019/05/03") and hit("Wikimania2019")
    assert not hit("1,455 元") and not hit("12345") and not hit("11/05") and not hit("1,288 人")


def test_mask_applied_to_both_groups_deck_and_pair(tmp_path, monkeypatch):
    ours, ref = setup(tmp_path)
    masked = []
    monkeypatch.setattr(bt, "mask_dates", lambda files: masked.extend(files))
    out = bt.run_both(ours, ref, seed=1, workdir=str(tmp_path / "w"), resize=False, mask=True,
                      caller=lambda req: ('{"ai": "left"}' if "left" in json.dumps(req)
                                          else '{"verdict": "human", "confidence": 2}'), models=["m"])
    assert len(masked) == 5 * 4 + 16  # 整份 5 份各 4 張，加配對 8 對各 2 張
    assert all(p.startswith(str(tmp_path / "w")) for p in masked)  # 只遮暫存複本，不動原檔
    assert out["mask_dates"] is True


def test_mask_off_by_default(tmp_path, monkeypatch):
    ours, ref = setup(tmp_path)
    monkeypatch.setattr(bt, "mask_dates", lambda files: (_ for _ in ()).throw(AssertionError("不該遮")))
    run_deck(ours, ref, deck_caller(lambda t: ("human", 2)), tmp=tmp_path / "w")


def test_mask_every_sent_image(tmp_path, monkeypatch):
    """送給評審的每一張都被遮過，兩組一視同仁。"""
    ours, ref = setup(tmp_path)
    masked = set()
    monkeypatch.setattr(bt, "mask_dates", lambda files: masked.update(files))
    sent = []

    def caller(req):
        sent.extend(tags(req))
        return '{"verdict": "human", "confidence": 2}'

    out = bt.run_deck(ours, ref, seed=1, workdir=str(tmp_path / "w"), caller=caller, models=["m"],
                      resize=False, mask=True)
    assert len(masked) == len(sent) and len(sent) >= 15
    assert {r["group"] for r in out["items"]} == {"ours", "ref"}


def test_cli_has_mask_flag(tmp_path, monkeypatch):
    seen = {}
    monkeypatch.setattr(bt, "run_both", lambda *a, **k: seen.update(k) or {"pass": True})
    bt.main(["--mode", "both", "--ours", "x", "--ref", "y", "--mask-dates"])
    assert seen.get("mask") is True


@pytest.mark.skipif(shutil.which("swift") is None or not os.path.exists(FIXTURE), reason="要 macOS swift")
def test_real_mask_removes_year(tmp_path):
    f = str(tmp_path / "x.png")
    shutil.copyfile(FIXTURE, f)
    before = bt.find_dates(f)
    assert before, "測試圖上應該讀得到 2026"
    bt.mask_dates([f])
    assert bt.find_dates(f) == []
    assert subprocess.run(["sips", "-g", "pixelWidth", f], capture_output=True).returncode == 0
