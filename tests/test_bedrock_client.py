import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
import bedrock_client as bc  # noqa: E402

CASE = ROOT / "demo" / "cases" / "fake_statement_01.png"


class FakeCall:
    def __init__(self, reply="回答"):
        self.reply, self.reqs = reply, []

    def __call__(self, req):
        self.reqs.append(req)
        return self.reply


def no_network(req):
    raise AssertionError("離線模式不該連網")


def test_key_changes_with_model_system_prompt_and_file_content(tmp_path):
    base = bc.cache_key("m", "s", "p", [CASE])
    assert base == bc.cache_key("m", "s", "p", [CASE])
    assert len({base, bc.cache_key("m2", "s", "p", [CASE]), bc.cache_key("m", "s2", "p", [CASE]),
                bc.cache_key("m", "s", "p2", [CASE]), bc.cache_key("m", "s", "p", [])}) == 5


def test_default_mode_calls_once_then_hits_cache(tmp_path, monkeypatch):
    monkeypatch.delenv("FRAUD_OFFLINE", raising=False)
    call = FakeCall("第一次")
    r1 = bc.ask("讀圖", [CASE], cache_dir=tmp_path, call=call)
    r2 = bc.ask("讀圖", [CASE], cache_dir=tmp_path, call=call)
    assert len(call.reqs) == 1
    assert r1["text"] == r2["text"] == "第一次"
    assert (r1["cached"], r2["cached"]) == (False, True)
    saved = json.loads((tmp_path / f"{r1['key']}.json").read_text())
    assert saved["text"] == "第一次" and saved["model"] == bc.MODEL
    assert saved["files"] == ["fake_statement_01.png"] and saved["time"]


def test_offline_miss_raises_without_network(tmp_path, monkeypatch):
    monkeypatch.setenv("FRAUD_OFFLINE", "1")
    with pytest.raises(bc.OfflineMiss, match="離線模式沒有這筆快取"):
        bc.ask("讀圖", [CASE], cache_dir=tmp_path, call=no_network)


def test_offline_hit_reads_cache(tmp_path, monkeypatch):
    monkeypatch.delenv("FRAUD_OFFLINE", raising=False)
    bc.ask("讀圖", [CASE], cache_dir=tmp_path, call=FakeCall("存好的"))
    monkeypatch.setenv("FRAUD_OFFLINE", "1")
    assert bc.ask("讀圖", [CASE], cache_dir=tmp_path, call=no_network)["text"] == "存好的"


def test_refresh_ignores_cache_and_overwrites(tmp_path, monkeypatch):
    monkeypatch.delenv("FRAUD_OFFLINE", raising=False)
    bc.ask("讀圖", [CASE], cache_dir=tmp_path, call=FakeCall("舊"))
    monkeypatch.setenv("FRAUD_OFFLINE", "refresh")
    call = FakeCall("新")
    r = bc.ask("讀圖", [CASE], cache_dir=tmp_path, call=call)
    assert len(call.reqs) == 1 and r["text"] == "新"
    monkeypatch.setenv("FRAUD_OFFLINE", "1")
    assert bc.ask("讀圖", [CASE], cache_dir=tmp_path, call=no_network)["text"] == "新"


def test_unknown_mode_rejected(tmp_path, monkeypatch):
    monkeypatch.setenv("FRAUD_OFFLINE", "yes")
    with pytest.raises(ValueError):
        bc.ask("讀圖", [CASE], cache_dir=tmp_path, call=no_network)


def test_refuses_files_outside_demo_cases(tmp_path, monkeypatch):
    monkeypatch.delenv("FRAUD_OFFLINE", raising=False)
    real = tmp_path / "real.png"
    real.write_bytes(b"\x89PNG")
    with pytest.raises(ValueError, match="demo/cases"):
        bc.ask("讀圖", [real], cache_dir=tmp_path, call=no_network)
    sneaky = ROOT / "demo" / "cases" / ".." / ".." / "AGENTS.md"
    with pytest.raises(ValueError, match="demo/cases"):
        bc.ask("讀", [sneaky], cache_dir=tmp_path, call=no_network)


def test_request_sends_image_and_inlines_text_without_paths(tmp_path, monkeypatch):
    monkeypatch.delenv("FRAUD_OFFLINE", raising=False)
    txt = ROOT / "demo" / "cases" / "_test_chat.txt"
    txt.write_text("老師：今天帶你賺", encoding="utf-8")
    try:
        call = FakeCall()
        bc.ask("讀", [CASE, txt], system="你是助手", cache_dir=tmp_path, call=call)
    finally:
        txt.unlink()
    req = call.reqs[0]
    assert req["modelId"] == bc.MODEL and req["system"] == [{"text": "你是助手"}]
    dumped = json.dumps(req, ensure_ascii=False)
    assert "老師：今天帶你賺" in dumped and '"format": "png"' in dumped
    assert str(ROOT) not in dumped
