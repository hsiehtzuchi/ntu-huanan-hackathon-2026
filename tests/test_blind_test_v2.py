"""整份模式和配對模式（盲測第二版）。假 caller 用圖片內容認出是哪一張，模擬評審。"""
import base64
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
import blind_test as bt  # noqa: E402


def png(tag):
    return b"\x89PNG\r\n\x1a\n" + tag.encode()


def deck(root, name, n, types=None):
    d = root / name
    d.mkdir(parents=True)
    for k in range(1, n + 1):
        (d / f"p{k}.png").write_bytes(png(f"{name}/p{k}"))
    if types:
        (d / "types.json").write_text(json.dumps({f"p{k}.png": t for k, t in enumerate(types, 1)}))
    return str(d)


def setup(tmp_path, n_ref=4, ours_n=5, types=True):
    t = ["cover", "chart", "chart", "text", "text"][:ours_n] if types else None
    ours = deck(tmp_path, "ours", ours_n, t)
    for k in range(n_ref):
        deck(tmp_path / "ref", f"r{k}", 4, ["cover", "chart", "text", "chart"] if types else None)
    return ours, str(tmp_path / "ref")


def tags(req):
    """回請求裡每張圖的原始標記（ours/p1 這種）。"""
    out = []
    for c in req["messages"][0]["content"]:
        if "image" in c:
            out.append(base64.b64decode(c["image"]["source"]["bytes"])[8:].decode())
    return out


def deck_caller(judge, log=None):
    def caller(req):
        t = tags(req)
        if log is not None:
            log.append(t)
        v, c = judge(t)
        return f'好的 {{"verdict": "{v}", "confidence": {c}, "reason": "r"}}'
    return caller


def run_deck(ours, ref, caller, seed=1, tmp=None):
    return bt.run_deck(ours, ref, seed=seed, workdir=str(tmp), caller=caller, models=["m"], resize=False)


# ---- 整份模式 ----
def test_deck_one_call_per_deck_with_consecutive_pages(tmp_path):
    ours, ref = setup(tmp_path)
    log = []
    out = run_deck(ours, ref, deck_caller(lambda t: ("human", 3), log), tmp=tmp_path / "w")
    assert out["mode"] == "deck"
    assert len(log) == 5  # 我們 1 份 + 對照 4 份，各一次
    for t in log:
        assert 3 <= len(t) <= 4
        name = t[0].split("/")[0]
        nums = [int(x.split("/p")[1]) for x in t]
        assert all(x.startswith(name + "/") for x in t)
        assert nums == list(range(nums[0], nums[0] + len(nums)))  # 連續頁、照順序
    assert out["pass"] is True


def test_deck_anonymous_file_names(tmp_path):
    ours, ref = setup(tmp_path)
    seen = []

    def caller(req):
        seen.extend(c["text"] for c in req["messages"][0]["content"] if c.get("text", "").startswith("[圖片"))
        return '{"verdict": "human", "confidence": 2, "reason": "r"}'

    run_deck(ours, ref, caller, tmp=tmp_path / "w")
    assert seen and not any("ours" in s or "r0" in s or "p1" in s for s in seen)


def test_deck_fails_when_ours_judged_ai(tmp_path):
    ours, ref = setup(tmp_path)
    out = run_deck(ours, ref, deck_caller(lambda t: ("AI", 4) if t[0].startswith("ours") else ("human", 4)),
                   tmp=tmp_path / "w")
    assert out["ours_ai_rate"] == 1.0 and out["ref_ai_rate"] == 0.0
    assert out["ours_ai_conf"] == 4.0 and out["ref_ai_conf"] == 0.0
    assert out["pass"] is False


def test_deck_rule_boundaries():
    F = bt.Fraction
    assert bt.deck_verdict(F(1), F(3), F(3, 4), F(1, 2)) is True  # 剛好 +0.25、信心沒超
    assert bt.deck_verdict(F(1), F(3), F(4, 5), F(1, 2)) is False  # 比例超過 +0.25
    assert bt.deck_verdict(F(7, 2), F(3), F(1, 2), F(1, 2)) is True  # 信心剛好 +0.5
    assert bt.deck_verdict(F(36, 10), F(3), F(1, 2), F(1, 2)) is False


def test_deck_needs_four_ref_decks(tmp_path):
    ours, ref = setup(tmp_path, n_ref=3)
    with pytest.raises(ValueError, match="無法評估"):
        run_deck(ours, ref, lambda req: (_ for _ in ()).throw(AssertionError("不該呼叫")), tmp=tmp_path / "w")


def test_deck_too_few_pages(tmp_path):
    ours, ref = setup(tmp_path, ours_n=2, types=False)
    with pytest.raises(ValueError, match="無法評估"):
        run_deck(ours, ref, lambda req: "", tmp=tmp_path / "w")


def test_deck_malformed_reply_marks_incomplete(tmp_path):
    ours, ref = setup(tmp_path)
    out = run_deck(ours, ref, lambda req: '{"verdict": "human", "confidence": 9}', tmp=tmp_path / "w")
    assert out["complete"] is False and out["pass"] is False
    assert len(out["missing"]) == 5


def test_natural_page_order(tmp_path):
    d = deck(tmp_path, "big", 11)
    assert [os.path.basename(p) for p in bt.pages(d)][:3] == ["p1.png", "p2.png", "p3.png"]
    assert os.path.basename(bt.pages(d)[-1]) == "p11.png"


# ---- 配對模式 ----
def pair_caller(pick, log=None):
    """pick(左標記, 右標記) 回 'left' 或 'right'。"""
    def caller(req):
        t = tags(req)
        if log is not None:
            log.append(t)
        return json.dumps({"ai": pick(*t), "reason": "r"})
    return caller


def run_pair(ours, ref, caller, seed=1, tmp=None, n=8):
    return bt.run_pair(ours, ref, n=n, seed=seed, workdir=str(tmp), caller=caller, models=["m"], resize=False)


def type_of(tag, root):
    name, page = tag.split("/")
    return json.load(open(os.path.join(root, name, "types.json")))[page + ".png"]


def test_pair_same_type_one_each_side_random(tmp_path):
    ours, ref = setup(tmp_path)
    log = []
    out = run_pair(ours, ref, pair_caller(lambda a, b: "left", log), tmp=tmp_path / "w")
    assert out["mode"] == "pair" and len(log) == 8
    sides = []
    for a, b in log:
        assert len([x for x in (a, b) if x.startswith("ours/")]) == 1
        oa = a.startswith("ours/")
        sides.append(oa)
        o, r = (a, b) if oa else (b, a)
        assert type_of(o, str(tmp_path)) == type_of(r, str(tmp_path / "ref"))
    assert any(sides) and not all(sides)  # 左右有隨機
    assert len({tuple(p) for p in log}) == 8


def test_pair_pass_rule(tmp_path):
    ours, ref = setup(tmp_path)
    always_ours = pair_caller(lambda a, b: "left" if a.startswith("ours/") else "right")
    out = run_pair(ours, ref, always_ours, tmp=tmp_path / "w")
    assert out["ours_picked_rate"] == 1.0 and out["pass"] is False
    always_left = run_pair(ours, ref, pair_caller(lambda a, b: "left"), tmp=tmp_path / "w2")
    assert always_left["complete"] is True
    assert always_left["pass"] is (bt.Fraction(always_left["ours_picked"], 8) <= bt.Fraction(5, 8))
    assert bt.pair_verdict(bt.Fraction(5, 8)) is True and bt.pair_verdict(bt.Fraction(6, 8)) is False


def test_pair_needs_eight_and_types(tmp_path):
    ours, ref = setup(tmp_path)
    with pytest.raises(ValueError, match="無法評估"):
        run_pair(ours, ref, lambda req: "", tmp=tmp_path / "w", n=7)
    ours2, ref2 = setup(tmp_path / "x", types=False)
    with pytest.raises(ValueError, match="無法評估"):
        run_pair(ours2, ref2, lambda req: "", tmp=tmp_path / "w2")


def test_pair_bad_reply_incomplete(tmp_path):
    ours, ref = setup(tmp_path)
    out = run_pair(ours, ref, lambda req: '{"ai": "both"}', tmp=tmp_path / "w")
    assert out["complete"] is False and out["pass"] is False


def test_both_mode_needs_both(tmp_path, monkeypatch):
    ours, ref = setup(tmp_path)
    monkeypatch.setattr(bt, "run_deck", lambda *a, **k: {"mode": "deck", "pass": True})
    monkeypatch.setattr(bt, "run_pair", lambda *a, **k: {"mode": "pair", "pass": False})
    out = bt.run_both(ours, ref, seed=1, workdir=str(tmp_path / "w"))
    assert out["mode"] == "both" and out["pass"] is False


def test_batch_mode_output_has_mode(tmp_path):
    a = tmp_path / "a"
    b = tmp_path / "b"
    a.mkdir()
    b.mkdir()
    (a / "x.png").write_bytes(png("a"))
    (b / "y.png").write_bytes(png("b"))
    out = bt.run(str(a), str(b), limit=5, seed=1, workdir=str(tmp_path / "w"),
                 caller=lambda req: '{"items": [{"id": "img_01", "verdict": "human"}, {"id": "img_02", "verdict": "human"}]}',
                 models=["m"], resize=False)
    assert out["mode"] == "batch"
