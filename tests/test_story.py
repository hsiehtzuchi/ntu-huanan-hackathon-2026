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


CARDS = {"persona": "24 歲軟體工程師", "city": "臺北市", "evil": 1, "cards": [
    {"id": "fraud", "title": "飆股群組", "text": "老師說每月穩賺 10%，請你先匯 30 萬。", "x": 1,
     "options": [{"label": "先匯 30 萬", "result": "三個月後帳號消失了。"}, {"label": "打 165 查證", "result": "順手檢舉。"}]},
    {"id": "crash", "title": "崩盤", "text": "股市跌掉四成。", "options": [{"label": "賣掉", "result": "睡得著了。"}]},
]}


def test_cards_mask_numbers_and_prompt():
    c = story.sanitize_cards(CARDS)
    assert "evil" not in c and "x" not in c["cards"][0]
    masked, marks = story.mask_card(c["cards"][0])
    assert masked["text"] == "老師說每月穩賺 {A}，請你先匯 {B}。"
    assert masked["options"][0] == {"label": "先匯 {C}", "result": "{D}後帳號消失了。"}
    assert marks == {"A": "10%", "B": "30 萬", "C": "30 萬", "D": "三個月", "E": "165"}
    p = story.build_cards_prompt(c, [masked])
    assert "{A}" in p and "30 萬" not in p
    with pytest.raises(story.StoryError):
        story.sanitize_cards({"cards": [{"id": "x"}]})


def test_cards_parse_keeps_marks_and_rejects_numbers():
    c = story.sanitize_cards(CARDS)
    masked = [story.mask_card(x) for x in c["cards"]]
    out = json.dumps([
        {"id": "fraud", "title": "群組老師", "text": "群組裡的老師保證月賺 {A}，要你先轉 {B} 進帳戶。",
         "options": [{"label": "轉 {C} 過去", "result": "老師連同 30 萬一起消失。"},  # 自己寫數字：這格用原文
                     {"label": "打 {E} 問清楚", "result": "封鎖加檢舉一條龍。"}]},
        {"id": "crash", "title": "崩盤", "text": "股市跌掉一半。", "options": []},  # 記號 {A} 不見：整張丟掉
        {"id": "nope", "title": "不該出現", "text": "x", "options": []},
    ], ensure_ascii=False)
    items = story.parse_cards(out, masked)
    assert items == [{"id": "fraud", "title": "群組老師", "text": "群組裡的老師保證月賺 10%，要你先轉 30 萬 進帳戶。",
                      "options": [{"label": "轉 30 萬 過去", "result": "三個月後帳號消失了。"},
                                  {"label": "打 165 問清楚", "result": "封鎖加檢舉一條龍。"}]}]
    assert story.parse_cards("not json", masked) == []


def test_cards_cache_and_offline(tmp_path):
    calls = []

    def fake(system, prompt, max_tokens):
        calls.append(prompt)
        return '[{"id": "crash", "title": "股災", "text": "新聞說股市跌掉{A}。", "options": [{"label": "全賣", "result": "總算睡得著。"}]}]'

    items, src = story.generate_cards(CARDS, model=fake, cache_dir=str(tmp_path), model_name="m")
    assert src == "bedrock" and items[0]["text"] == "新聞說股市跌掉四成。"
    items2, src2 = story.generate_cards(CARDS, offline=True, cache_dir=str(tmp_path), model_name="m")
    assert src2 == "cache" and items2 == items and len(calls) == 1
    with pytest.raises(story.StoryError):
        story.generate_cards(dict(CARDS, persona="別人"), offline=True, cache_dir=str(tmp_path), model_name="m")


PERSONAS = {"personas": [
    {"id": "A", "age": 24, "salary": 65000, "cash": 200000, "invest": 0, "rent": 15000, "living": 33000,
     "spendRatio": 0.95, "holding": "diversified", "city": "臺北市", "label": "不該送"},
    {"id": "B", "age": 22, "salary": 28000, "graduateSalary": 36000, "cash": 20000, "invest": 150000,
     "rent": 8000, "living": 18000, "spendRatio": 0.9, "holding": "single", "city": "新北市"},
]}


def test_personas_prompt_and_parse():
    c = story.sanitize_personas(PERSONAS)
    assert "label" not in c["personas"][0] and c["personas"][0]["graduateSalary"] == 0
    p = story.build_personas_prompt(c)
    assert "6.5 萬" in p and "明年畢業後月薪 3.6 萬" in p and "全押單一標的" in p and "95%" in p and "不該送" not in p
    out = '[{"id": "A", "title": "台北租屋的工程師", "blurb": "薪水進帳就像過路財神。"},' \
          '{"id": "B", "title": "大學生", "blurb": "存款 15 萬全押一檔"}, {"id": "Z", "title": "x", "blurb": "y"}]'
    assert story.parse_personas(out, ["A", "B"]) == [{"id": "A", "title": "台北租屋的工程師", "blurb": "薪水進帳就像過路財神"}]
    with pytest.raises(story.StoryError):
        story.sanitize_personas({"personas": [{}]})
