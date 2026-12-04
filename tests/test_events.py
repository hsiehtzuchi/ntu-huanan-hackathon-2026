import json
import random

import pytest

from life.engine import MAX_AGE, Life
from life.events import MONEY_LIMIT, STAT_LIMIT, build_prompt, offline_event, parse_event


def event_json(**over):
    d = {"event": "你撿到一隻狗。", "choices": [
        {"label": "養牠", "result": "多了一個家人。", "effects": {"happiness": 5, "money": -3000}},
        {"label": "送去收容所", "result": "你有點捨不得。", "effects": {"happiness": -2}}]}
    d.update(over)
    return json.dumps(d, ensure_ascii=False)


def test_parses_json_wrapped_in_code_fence():
    ev = parse_event("```json\n" + event_json() + "\n```")
    assert ev["event"] == "你撿到一隻狗。"
    assert ev["choices"][0]["effects"] == {"health": 0, "happiness": 5, "smarts": 0, "money": -3000}


def test_clamps_numbers_and_ignores_junk():
    ev = parse_event(event_json(choices=[
        {"label": "a", "result": "r", "effects": {"health": 999, "smarts": -999, "money": 10**12, "luck": 5}},
        {"label": "b", "effects": {"happiness": "很多", "health": True, "smarts": float("nan")}}]))
    a, b = ev["choices"]
    assert a["effects"] == {"health": STAT_LIMIT, "happiness": 0, "smarts": -STAT_LIMIT, "money": MONEY_LIMIT}
    assert b["effects"] == {"health": 0, "happiness": 0, "smarts": 0, "money": 0}
    assert b["result"] == ""


@pytest.mark.parametrize("bad", [
    "我不想回答",
    event_json(event=""),
    event_json(choices=[{"label": "只有一個", "effects": {}}]),
    event_json(choices=[{"label": "a"}, {"label": ""}]),
    "[1, 2]",
])
def test_rejects_malformed_events(bad):
    with pytest.raises(ValueError):
        parse_event(bad)


def test_prompt_includes_state_and_recent_history():
    life = Life("庚", age=12, money=500)
    life.log = [{"age": a, "event": f"事件{a}", "choice": "選", "result": "結果"} for a in range(12)]
    prompt = build_prompt(life)
    assert "庚，12 歲（學生時期）" in prompt and "NT$500" in prompt
    assert "事件11" in prompt and "事件0" in prompt
    life.log.append({"age": 12, "event": "事件12", "choice": "選", "result": "結果"})
    assert "事件0" not in build_prompt(life)  # 只附最近 12 年


def test_offline_events_cover_every_age_and_are_valid():
    rng = random.Random(3)
    for age in range(MAX_AGE + 1):
        ev = offline_event(Life("辛", age=age), rng)
        assert 2 <= len(ev["choices"]) <= 3
