"""閒聊和一般問題一對一也送模型（12/04 使用者：網站一樣要接llm啊，現在問他問題他都不回）。BRAIN_CHAT=0 照舊回固定句。"""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from cs_brain import brain  # noqa: E402

ANS = "今天的天氣我查不到，可以看中央氣象署；如果有人傳天氣相關的連結叫你點，先傳給我看看。"


@pytest.fixture(autouse=True)
def clean(monkeypatch, tmp_path):
    monkeypatch.setattr(brain, "CACHE", tmp_path / "cache")
    monkeypatch.delenv("OFFLINE", raising=False)
    monkeypatch.delenv("FRAUD_OFFLINE", raising=False)
    brain._memory.clear()


def fake():
    calls = []

    def call(system, prompt):
        calls.append(prompt)
        return json.dumps({"answer": ANS, "sources": [], "light": "none", "category": "", "why": ""}, ensure_ascii=False)
    call.calls = calls
    return call


def test_private_chat_goes_to_the_model(monkeypatch):
    monkeypatch.delenv("BRAIN_CHAT", raising=False)
    call = fake()
    r = brain.answer("今天天氣怎麼樣", uid="web:t1", private=True, call=call)
    assert call.calls, "閒聊沒送模型"
    assert r["answer"].startswith(ANS[:10]) and r["answer"] != brain.CHAT


def test_switch_off_keeps_fixed_chat_reply(monkeypatch):
    monkeypatch.setenv("BRAIN_CHAT", "0")
    call = fake()
    r = brain.answer("今天天氣怎麼樣", uid="web:t2", private=True, call=call)
    assert not call.calls and brain.CHAT in r["answer"]


def test_group_chat_still_not_sent(monkeypatch):
    monkeypatch.delenv("BRAIN_CHAT", raising=False)
    call = fake()
    brain.answer("今天天氣怎麼樣", uid="g1", private=False, call=call)
    assert not call.calls
