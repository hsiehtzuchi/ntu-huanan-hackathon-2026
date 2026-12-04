"""第 45 輪：bedrock() 改 boto3（DIRECTION 12:57、JUDGE_44 第 1 件）。全用假 boto3，不連網。
成功、逾時、沒金鑰三種；client 只建一次；沒 boto3 才走 aws CLI；模型壞了 log 記 brain=error；知識庫不寫測試模式。"""
import json
import logging
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from cs_brain import brain, kb  # noqa: E402
from line_bot import bot  # noqa: E402

OK = {"output": {"message": {"content": [{"text": "好"}]}}}


class ReadTimeoutError(Exception):
    pass


class NoCredentialsError(Exception):
    pass


def fake_boto3(converse=lambda **req: OK, client_error=None):
    seen = {"sessions": [], "clients": [], "reqs": []}

    class Client:
        def converse(self, **req):
            seen["reqs"].append(req)
            return converse(**req)

    class Session:
        def __init__(self, profile_name=None):
            seen["sessions"].append(profile_name)

        def client(self, name, region_name=None, config=None):
            if client_error:
                raise client_error
            seen["clients"].append((name, region_name, config))
            return Client()

    mod = type("boto3", (), {"Session": Session})
    return mod, seen


@pytest.fixture(autouse=True)
def clean(monkeypatch, tmp_path):
    brain._memory.clear()
    monkeypatch.setattr(brain, "CACHE", tmp_path / "cache")
    monkeypatch.setattr(brain, "_client", [None])
    monkeypatch.setattr(brain.bedrock_ask, "take_slot", lambda gap: None)
    monkeypatch.setattr(brain.subprocess, "run", lambda *a, **k: pytest.fail("有 boto3 就不准叫 aws CLI"))
    monkeypatch.delenv("OFFLINE", raising=False)
    monkeypatch.delenv("FRAUD_OFFLINE", raising=False)


def test_boto3_success_us_west_2_profile_timeouts_and_one_client(monkeypatch):
    mod, seen = fake_boto3()
    monkeypatch.setattr(brain, "boto3", mod)
    monkeypatch.setenv("AWS_PROFILE", "hackathon")
    assert brain.bedrock("系統", "問") == "好"
    assert brain.bedrock("系統", "再問") == "好"
    assert seen["sessions"] == ["hackathon"] and len(seen["clients"]) == 1  # 建一次，之後重用
    name, region, cfg = seen["clients"][0]
    assert name == "bedrock-runtime" and region == "us-west-2"
    assert cfg.connect_timeout == 3 and cfg.read_timeout == 8 and cfg.retries["max_attempts"] == 1
    req = seen["reqs"][0]
    assert req["modelId"] == brain.MODEL and req["system"] == [{"text": "系統"}] and req["additionalModelRequestFields"]


def test_profile_defaults_to_hackathon(monkeypatch):
    mod, seen = fake_boto3()
    monkeypatch.setattr(brain, "boto3", mod)
    monkeypatch.delenv("AWS_PROFILE", raising=False)
    brain.bedrock("系統", "問")
    assert seen["sessions"] == ["hackathon"]


def test_boto3_timeout_raises_runtime_error(monkeypatch):
    def slow(**req):
        raise ReadTimeoutError("read timeout")
    mod, _ = fake_boto3(converse=slow)
    monkeypatch.setattr(brain, "boto3", mod)
    with pytest.raises(RuntimeError):
        brain.bedrock("系統", "問")


def test_no_credentials_raises_and_client_not_kept(monkeypatch):
    mod, seen = fake_boto3(client_error=NoCredentialsError("no creds"))
    monkeypatch.setattr(brain, "boto3", mod)
    with pytest.raises(RuntimeError):
        brain.bedrock("系統", "問")
    assert brain._client[0] is None


def test_no_boto3_falls_back_to_aws_cli(monkeypatch):
    monkeypatch.setattr(brain, "boto3", None)
    seen = {}

    def run(cmd, **kw):
        seen["cmd"] = cmd

        class P:
            returncode, stderr, stdout = 0, "", json.dumps(OK)
        return P
    monkeypatch.setattr(brain.subprocess, "run", run)
    assert brain.bedrock("系統", "問") == "好" and seen["cmd"][0] == "aws"


@pytest.mark.parametrize("err", [ReadTimeoutError("t"), NoCredentialsError("c")])
def test_answer_falls_back_to_kb_and_says_error(monkeypatch, err):
    def broken(**req):
        raise err
    mod, _ = fake_boto3(converse=broken)
    monkeypatch.setattr(brain, "boto3", mod)
    monkeypatch.setattr(brain, "slot_wait", lambda: 0)
    r = brain.answer("華南客服電話幾號", uid="u45", private=True, allow_model=True)
    assert r["via"] == "error" and r["sources"] and "2181" in r["text"]


def test_bot_logs_brain_error_when_model_failed(monkeypatch, caplog):
    monkeypatch.delenv("LINE_BRAIN", raising=False)
    monkeypatch.setattr(bot, "_ask_brain", lambda t, uid, model, wait: {"text": "答", "via": "error", "light": None, "answer": "答"})
    with caplog.at_level(logging.INFO):
        bot.brain_text("華南客服電話幾號", "u45", now=100.0)
    assert "brain=error" in caplog.text


def test_kb_never_says_test_mode():
    assert not [s["id"] for s in kb.load()[0] if "測試模式" in s["text"]]
