import json
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from life import story  # noqa: E402

NARR = {"persona": "24 歲台北租屋軟體工程師", "age": 24, "cash": 120000, "invest": 30000,
        "monthlyFlow": -1500, "debuffs": ["月光", "沒保險"], "evil": "x"}
DIAG = {"persona": "p", "grade": "D", "title": "53 歲現金流斷裂", "endAge": 53, "bankrupt": True,
        "reason": "現金見底", "liquid": -850000, "target": 10600000, "gap": 11450000, "fiAge": 0,
        "choices": [{"age": 30, "title": "買房", "label": "買", "x": 1}], "junk": 1}


def test_sanitize_drops_unknown_and_caps():
    d = dict(NARR, persona="  " + "字" * 200, debuffs=[f"d{i}" for i in range(30)])
    s = story.sanitize("narration", d)
    assert "evil" not in s and len(s["persona"]) == 60 and len(s["debuffs"]) == 10
    s = story.sanitize("diagnosis", DIAG)
    assert "junk" not in s and s["choices"] == [{"age": 30, "title": "買房", "label": "買"}]


def test_sanitize_numbers():
    d = dict(NARR, cash=float("inf"), invest=float("nan"), age="24", monthlyFlow=True)
    s = story.sanitize("narration", d)
    assert s["cash"] == s["invest"] == s["age"] == s["monthlyFlow"] == 0
    assert story.sanitize("narration", {"debuffs": "x", "persona": 5})["debuffs"] == []
    with pytest.raises(story.StoryError):
        story.sanitize("narration", [])


def test_prompts_contain_numbers():
    p = story.build_prompt("diagnosis", story.sanitize("diagnosis", DIAG))
    for x in ("−85 萬", "1,060 萬", "53 歲現金流斷裂", "D", "財務自由年齡：未達成"):
        assert x in p
    p = story.build_prompt("narration", story.sanitize("narration", NARR))
    assert "12 萬" in p and "−1,500 元" in p and "月光" in p


def test_money_is_preformatted_like_the_screen():
    assert [story._money(n) for n in (-620764, 3433308, 5048, -1500, 10000, 0.4)] == [
        "−62.1 萬", "343.3 萬", "5,048 元", "−1,500 元", "1 萬", "0 元"]


def test_clean():
    assert story.clean("**嗨**「你好」\n# 世界") == "嗨你好 世界"
    assert len(story.clean("好。" * 300)) <= 220


def test_cache_roundtrip_and_offline(tmp_path):
    calls = []

    def fake(system, prompt, max_tokens=0):
        calls.append(prompt)
        return "**旁白**。"

    with pytest.raises(story.StoryError):
        story.generate("narration", NARR, model=fake, offline=True, cache_dir=str(tmp_path))
    assert story.generate("narration", NARR, model=fake, cache_dir=str(tmp_path)) == ("旁白。", "bedrock")
    assert story.generate("narration", NARR, model=fake, offline=True, cache_dir=str(tmp_path)) == ("旁白。", "cache")
    assert len(calls) == 1
    files = os.listdir(tmp_path)
    assert len(files) == 1 and json.load(open(tmp_path / files[0]))["text"] == "旁白。"


def test_model_failure(tmp_path):
    def boom(*a, **k):
        raise RuntimeError("x")

    with pytest.raises(story.StoryError):
        story.generate("diagnosis", DIAG, model=boom, cache_dir=str(tmp_path))
    assert os.listdir(tmp_path) == []


EVENTS = {"persona": "24 歲台北租屋軟體工程師", "city": "臺北市", "evil": 1,
          "years": [{"age": 25, "base": "颱風假在家追劇", "effect": "快樂 +6", "x": 1},
                    {"age": 26, "base": "手機摔碎", "effect": "現金 −2.8 萬"}, {"age": "27"}, "junk"]}


def test_events_sanitize_and_prompt():
    c = story.sanitize_events(EVENTS)
    assert "evil" not in c and [y["age"] for y in c["years"]] == [25, 26]
    assert "x" not in c["years"][0]
    p = story.build_events_prompt(c)
    assert "25 歲｜颱風假在家追劇｜快樂 +6" in p and "−2.8 萬" in p
    with pytest.raises(story.StoryError):
        story.sanitize_events({"years": []})


def test_events_parse_drops_numbers_unknown_ages_and_long_lines():
    out = '好的：\n```json\n[{"age": 25, "text": "颱風假睡到中午，主管的LINE已讀不回。"},' \
          '{"age": 26, "text": "手機摔碎花了 28000"}, {"age": 99, "text": "不該出現的年紀"},' \
          '{"age": 26, "text": "' + "長" * 40 + '"}]\n```'
    assert story.parse_events(out, {25, 26}) == [{"age": 25, "text": "颱風假睡到中午，主管的LINE已讀不回"}]
    assert story.parse_events("not json", {25}) == []


def test_events_parse_drops_institutions_not_in_the_original():
    out = '[{"age": 25, "text": "盲腸開刀住院，才知道健保是騙人的"}, {"age": 26, "text": "勞保新聞又上熱搜，你默默查了年資"}]'
    bases = {25: "急性盲腸炎開刀，住院五天", 26: "勞保財務的新聞又上熱搜"}
    assert story.parse_events(out, bases) == [{"age": 26, "text": "勞保新聞又上熱搜，你默默查了年資"}]


def test_events_cache_and_offline(tmp_path):
    calls = []

    def fake(system, prompt, max_tokens):
        calls.append(prompt)
        return '[{"age": 25, "text": "颱風假睡到中午"}, {"age": 26, "text": "手機摔得比心還碎"}]'

    items, src = story.generate_events(EVENTS, model=fake, cache_dir=str(tmp_path), model_name="m")
    assert src == "bedrock" and len(items) == 2
    items2, src2 = story.generate_events(EVENTS, model=fake, offline=True, cache_dir=str(tmp_path), model_name="m")
    assert src2 == "cache" and items2 == items and len(calls) == 1
    with pytest.raises(story.StoryError):
        story.generate_events(dict(EVENTS, persona="別人"), offline=True, cache_dir=str(tmp_path), model_name="m")
    with pytest.raises(story.StoryError):
        story.generate_events(EVENTS, model=lambda *a, **k: "[]", cache_dir=str(tmp_path / "x"), model_name="m")
