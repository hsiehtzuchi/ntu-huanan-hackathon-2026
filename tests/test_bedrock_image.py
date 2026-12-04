import base64
import json
import os
import sys
import types

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
import bedrock_image as bi  # noqa: E402


def fake_run(calls, images=(b"PNGDATA",), returncode=0, stderr=""):
    def run(cmd, capture_output, text):
        calls.append(cmd)
        if returncode == 0:
            out = cmd[-1]
            with open(out, "w") as f:
                json.dump({"images": [base64.b64encode(i).decode() for i in images],
                           "finish_reasons": [None], "seeds": [7]}, f)
        return types.SimpleNamespace(returncode=returncode, stderr=stderr, stdout="")
    return run


def test_build_body_has_prompt_ratio_seed():
    body = bi.build_body("雨夜的公寓", "16:9", 42, negative="text")
    assert body == {"prompt": "雨夜的公寓", "aspect_ratio": "16:9", "seed": 42,
                    "output_format": "png", "negative_prompt": "text"}


def test_build_body_rejects_bad_ratio():
    try:
        bi.build_body("x", "17:9", 0)
    except ValueError:
        return
    raise AssertionError("17:9 should be rejected")


def test_generate_takes_slot_then_writes_png(tmp_path):
    calls, slots = [], []
    out = tmp_path / "a.png"
    bi.generate("p", str(out), ratio="21:9", seed=3, run=fake_run(calls),
                slot=lambda: slots.append(1))
    assert slots == [1]
    assert out.read_bytes() == b"PNGDATA"
    cmd = calls[0]
    assert cmd[:3] == ["aws", "bedrock-runtime", "invoke-model"]
    assert cmd[cmd.index("--profile") + 1] == "hackathon"
    assert cmd[cmd.index("--region") + 1] == "us-west-2"
    assert cmd[cmd.index("--model-id") + 1] == bi.DEFAULT_MODEL
    body = cmd[cmd.index("--body") + 1]
    assert body.startswith("fileb://")


def test_generate_raises_on_cli_error(tmp_path):
    try:
        bi.generate("p", str(tmp_path / "a.png"), run=fake_run([], returncode=255, stderr="AccessDenied"),
                    slot=lambda: None)
    except RuntimeError as e:
        assert "AccessDenied" in str(e)
        return
    raise AssertionError("should raise")


def test_generate_raises_when_filtered(tmp_path):
    def run(cmd, capture_output, text):
        with open(cmd[-1], "w") as f:
            json.dump({"images": [], "finish_reasons": ["Filter reason: prompt"]}, f)
        return types.SimpleNamespace(returncode=0, stderr="", stdout="")
    try:
        bi.generate("p", str(tmp_path / "a.png"), run=run, slot=lambda: None)
    except RuntimeError as e:
        assert "Filter" in str(e)
        return
    raise AssertionError("should raise")


def _run_with(payload):
    def run(cmd, capture_output, text):
        with open(cmd[-1], "w") as f:
            json.dump(payload, f)
        return types.SimpleNamespace(returncode=0, stderr="", stdout="")
    return run


def test_generate_null_image_keeps_old_file(tmp_path):
    out = tmp_path / "a.png"
    out.write_bytes(b"old")
    try:
        bi.generate("p", str(out), run=_run_with({"images": [None], "finish_reasons": ["Filter"]}),
                    slot=lambda: None)
    except RuntimeError as e:
        assert "Filter" in str(e)
    else:
        raise AssertionError("should raise")
    assert out.read_bytes() == b"old"


def test_generate_bad_base64_keeps_old_file(tmp_path):
    out = tmp_path / "a.png"
    out.write_bytes(b"old")
    try:
        bi.generate("p", str(out), run=_run_with({"images": ["@@not base64@@"]}), slot=lambda: None)
    except RuntimeError as e:
        assert "編碼" in str(e)
    else:
        raise AssertionError("should raise")
    assert out.read_bytes() == b"old"
