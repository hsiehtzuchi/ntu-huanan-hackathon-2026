import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
import blind_test as bt  # noqa: E402

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 16


def make(tmp_path, ours=3, ref=3):
    a, b = tmp_path / "ours", tmp_path / "ref"
    a.mkdir()
    b.mkdir()
    for i in range(ours):
        (a / f"ours_{i}.png").write_bytes(PNG)
    for i in range(ref):
        (b / f"real_{i}.png").write_bytes(PNG)
    return str(a), str(b)


def fake_caller(verdict_of):
    """回一個假的 caller：從送出的請求讀匿名檔名，照 verdict_of(原檔名) 判。"""
    sent = {}

    def caller(req):
        content = req["messages"][0]["content"]
        names = [c["text"][4:-1] for c in content if c.get("text", "").startswith("[圖片 ")]
        sent["names"] = names
        sent["n_images"] = sum(1 for c in content if "image" in c)
        sent["prompt"] = content[0]["text"]
        items = [{"id": os.path.splitext(n)[0], "verdict": verdict_of(n), "reason": "r"} for n in names]
        return "```json\n" + json.dumps({"items": items}) + "\n```"

    return caller, sent


def test_anonymous_names_and_shuffle_reproducible(tmp_path):
    a, b = make(tmp_path)
    x = bt.prepare(a, b, limit=10, seed=7, workdir=str(tmp_path / "w1"), resize=False)
    y = bt.prepare(a, b, limit=10, seed=7, workdir=str(tmp_path / "w2"), resize=False)
    assert [i["source"] for i in x] == [i["source"] for i in y]
    for i in x:
        base = os.path.basename(i["path"])
        assert "ours" not in base and "real" not in base
        assert base.startswith("img_")
    assert {i["group"] for i in x} == {"ours", "ref"}


def test_limit_caps_each_group(tmp_path):
    a, b = make(tmp_path, ours=5, ref=5)
    items = bt.prepare(a, b, limit=2, seed=1, workdir=str(tmp_path / "w"), resize=False)
    assert sum(i["group"] == "ours" for i in items) == 2
    assert sum(i["group"] == "ref" for i in items) == 2


def test_run_pass_when_rates_close(tmp_path):
    a, b = make(tmp_path, ours=2, ref=2)
    # 每張都判真人
    caller, sent = fake_caller(lambda n: "human")
    out = bt.run(a, b, limit=10, seed=1, workdir=str(tmp_path / "w"), caller=caller,
                 models=["m"], resize=False)
    assert sent["n_images"] == 4
    assert "JSON" in sent["prompt"]
    assert out["ours_ai_rate"] == 0.0 and out["ref_ai_rate"] == 0.0
    assert out["pass"] is True
    assert len(out["items"]) == 4 and all("source" in i and "reason" in i for i in out["items"])


def test_run_fail_when_ours_all_ai(tmp_path):
    a, b = make(tmp_path, ours=2, ref=2)
    items = bt.prepare(a, b, limit=10, seed=3, workdir=str(tmp_path / "w0"), resize=False)
    ours_ids = {os.path.splitext(os.path.basename(i["path"]))[0] for i in items if i["group"] == "ours"}
    caller, _ = fake_caller(lambda n: "AI" if os.path.splitext(n)[0] in ours_ids else "human")
    out = bt.run(a, b, limit=10, seed=3, workdir=str(tmp_path / "w"), caller=caller,
                 models=["m"], resize=False)
    assert out["ours_ai_rate"] == 1.0 and out["ref_ai_rate"] == 0.0
    assert out["pass"] is False


def test_verdict_rule_boundaries():
    assert bt.verdict(0.5, 0.3) is True
    assert bt.verdict(0.6, 0.6) is False  # 不能高於 0.5
    assert bt.verdict(0.5, 0.2) is False  # 高於對照組加 0.2


def test_parse_reply_tolerates_text_around_json():
    got = bt.parse_reply('好的\n{"items": [{"id": "img_01", "verdict": "AI", "reason": "x"}]}\n以上')
    assert got == {"img_01": {"verdict": "AI", "reason": "x"}}


def test_missing_judgement_counts_as_ai(tmp_path):
    a, b = make(tmp_path, ours=1, ref=1)
    out = bt.run(a, b, limit=10, seed=1, workdir=str(tmp_path / "w"),
                 caller=lambda req: '{"items": []}', models=["m"], resize=False)
    assert out["ours_ai_rate"] == 1.0  # 沒判到的從嚴當成 AI
    assert out["pass"] is False


# ---- 陌生評審 gpt-6.1-sol 五條 ----
from fractions import Fraction  # noqa: E402

import pytest  # noqa: E402


def boom(req):
    raise AssertionError("不該呼叫模型")


@pytest.mark.parametrize("ours,ref,limit", [(0, 2, 8), (2, 0, 8), (2, 2, 0), (2, 2, -1)])
def test_unevaluable_raises_before_model(tmp_path, ours, ref, limit):
    a, b = make(tmp_path, ours=ours, ref=ref)
    with pytest.raises(ValueError, match="無法評估"):
        bt.run(a, b, limit=limit, seed=1, workdir=str(tmp_path / "w"), caller=boom,
               models=["m"], resize=False)


def test_main_empty_group_prints_one_line(tmp_path, capsys):
    a, b = make(tmp_path, ours=0, ref=2)
    assert bt.main(["--ours", a, "--ref", b]) == 1
    err = capsys.readouterr().err.strip()
    assert "無法評估" in err and "\n" not in err


def test_only_ref_missing_is_incomplete_not_pass(tmp_path):
    a, b = make(tmp_path, ours=2, ref=2)
    items = bt.prepare(a, b, limit=10, seed=5, workdir=str(tmp_path / "w0"), resize=False)
    ours_ids = [os.path.splitext(os.path.basename(i["path"]))[0] for i in items if i["group"] == "ours"]
    # 只判我們的兩張（真人），對照組全漏判：以前漏判算 AI 會把對照組拉高、反而 PASS
    reply = json.dumps({"items": [{"id": i, "verdict": "human", "reason": "r"} for i in ours_ids]})
    out = bt.run(a, b, limit=10, seed=5, workdir=str(tmp_path / "w"), caller=lambda req: reply,
                 models=["m"], resize=False)
    assert out["complete"] is False
    assert len(out["missing"]) == 2
    assert out["pass"] is False


def test_threshold_uses_exact_ratio():
    # 1001/2000 = 0.5005，四捨五入到三位會變 0.5 而誤判 PASS
    rows = [{"id": str(k), "group": "ours", "ai": k < 1001, "judged": True} for k in range(2000)]
    rows += [{"id": f"r{k}", "group": "ref", "ai": True, "judged": True} for k in range(2000)]
    s = bt.summarize(rows)
    assert s["pass"] is False
    assert bt.verdict(Fraction(1001, 2000), Fraction(1)) is False
    assert bt.verdict(Fraction(1, 2), Fraction(3, 10)) is True


@pytest.mark.parametrize("text", [
    "沒有 JSON",
    "[1, 2]",
    '{"items": {"id": "img_01"}}',
    '{"items": ["img_01"]}',
    '{"items": [{"verdict": "AI"}]}',
    '{"items": [{"id": "img_01"}]}',
    '{"items": [{"id": "img_01", "verdict": ""}]}',
    '{"other": []}',
])
def test_parse_reply_rejects_malformed(text):
    with pytest.raises(ValueError):
        bt.parse_reply(text)


def test_main_malformed_reply_prints_one_line(tmp_path, capsys, monkeypatch):
    a, b = make(tmp_path, ours=1, ref=1)
    monkeypatch.setattr(bt.subprocess, "run", lambda *x, **k: None)
    monkeypatch.setattr(bt.bedrock_ask, "ask", lambda *x, **k: ("m", '{"items": "壞掉"}'))
    assert bt.main(["--ours", a, "--ref", b]) == 1
    err = capsys.readouterr().err.strip()
    assert err.startswith("盲測失敗") and "\n" not in err
