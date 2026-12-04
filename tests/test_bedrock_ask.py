import json
import os
import sys
import types

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
import bedrock_ask as ba  # noqa: E402


def test_take_slot_waits_until_gap_since_last(tmp_path):
    lock = tmp_path / "slot.lock"
    lock.write_text(repr(100.0))
    slept = []
    ba.take_slot(str(lock), gap=1.2, now=lambda: 100.5, sleep=slept.append)
    assert slept and abs(slept[0] - 0.7) < 1e-9
    assert float(lock.read_text()) == 100.5


def test_take_slot_no_wait_when_old_or_corrupt(tmp_path):
    lock = tmp_path / "slot.lock"
    lock.write_text("garbage")
    slept = []
    ba.take_slot(str(lock), gap=1.2, now=lambda: 50.0, sleep=slept.append)
    assert slept == []


def test_build_request_text_and_image(tmp_path):
    t = tmp_path / "a.md"
    t.write_text("內容", encoding="utf-8")
    img = tmp_path / "s.png"
    img.write_bytes(b"\x89PNG")
    req = ba.build_request("m", "問題", [str(t), str(img)], system="你是評審", max_tokens=10)
    blocks = req["messages"][0]["content"]
    assert blocks[0] == {"text": "問題"}
    assert "內容" in blocks[1]["text"]
    assert blocks[3]["image"]["format"] == "png"
    assert req["system"] == [{"text": "你是評審"}]
    assert req["inferenceConfig"]["maxTokens"] == 10


def _proc(code, out="", err=""):
    return types.SimpleNamespace(returncode=code, stdout=out, stderr=err)


def test_call_retries_on_throttle_then_returns_text():
    ok = json.dumps({"output": {"message": {"content": [{"text": "好"}, {"text": "的"}]}}})
    seq = [_proc(254, err="ThrottlingException"), _proc(0, out=ok)]
    slots, sleeps = [], []
    text = ba.call({"modelId": "m"}, run=lambda *a, **k: seq.pop(0),
                   slot=lambda: slots.append(1), sleep=sleeps.append)
    assert text == "好的" and len(slots) == 2 and sleeps == [5]


def test_call_raises_on_other_error():
    try:
        ba.call({"modelId": "m"}, run=lambda *a, **k: _proc(1, err="AccessDenied"),
                slot=lambda: None, sleep=lambda s: None)
    except RuntimeError as e:
        assert "AccessDenied" in str(e)
    else:
        raise AssertionError("應該要報錯")


def test_call_switches_region_on_marketplace_error():
    ok = json.dumps({"output": {"message": {"content": [{"text": "通"}]}}})
    regions = []

    def run(cmd, **k):
        regions.append(cmd[cmd.index("--region") + 1])
        return _proc(254, err="private marketplace eligibility") if len(regions) == 1 else _proc(0, out=ok)

    assert ba.call({"modelId": "m"}, run=run, slot=lambda: None, sleep=lambda s: None) == "通"
    assert regions == ["us-east-1", "us-west-2"]


def test_ask_falls_back_to_next_model_on_marketplace(tmp_path):
    _skip = str(tmp_path / "skip.json")
    seen = []

    def caller(req):
        seen.append(req["modelId"])
        if req["modelId"] == "a":
            raise RuntimeError("試了幾次都不行：private marketplace")
        return "答"

    assert ba.ask(["a", "b"], "問", [], caller=caller, skip_file=_skip) == ("b", "答")
    assert seen == ["a", "b"]


def test_ask_does_not_hide_other_errors(tmp_path):
    _skip = str(tmp_path / "skip.json")
    def caller(req):
        raise RuntimeError("ValidationException")
    try:
        ba.ask(["a", "b"], "問", [], caller=caller, skip_file=_skip)
    except RuntimeError as e:
        assert "Validation" in str(e)
    else:
        raise AssertionError("應該要報錯")


def test_gap_env_never_below_minimum(monkeypatch):
    import importlib
    monkeypatch.setenv("BEDROCK_SLOT_GAP", "0.1")
    assert importlib.reload(ba).GAP == 1.2
    monkeypatch.setenv("BEDROCK_SLOT_GAP", "3")
    assert importlib.reload(ba).GAP == 3.0
    monkeypatch.delenv("BEDROCK_SLOT_GAP")
    assert importlib.reload(ba).GAP == 2.0


def test_ask_skips_blocked_model_for_a_while(tmp_path):
    f = str(tmp_path / "skip.json")
    seen = []

    def caller(req):
        seen.append(req["modelId"])
        if req["modelId"] == "a":
            raise RuntimeError("試了幾次都不行：private marketplace")
        return "答"

    ba.ask(["a", "b"], "問", [], caller=caller, skip_file=f)
    ba.ask(["a", "b"], "問", [], caller=caller, skip_file=f)
    assert seen == ["a", "b", "b"]
    assert ba.skipped(f, now=lambda: 1e12) == {}
