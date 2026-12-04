"""第 48 輪 JUDGE_47 第 1 件：模型答了不要換成固定句。全程假 Bedrock，不准叫真的。
三種被換掉的：沒引段落、引了白名單外的段落、_brain_ok 擋掉燈號；模型原文取自評審第 47 輪的快取。"""
import json

import pytest
from test_bot import bot
from test_sos_ask import ask

from cs_brain import brain

FIXED = (brain.NOT_FOUND, brain.SCAM_TIP, brain.CHAT, bot.PRIVATE_MISS)
NO_SRC = ("華南信用卡帳單我自己按了分期，後來想一次繳清，是直接多繳錢就好，還是要先跟銀行講？",
          {"answer": "這個問題我手上的資料沒有寫到信用卡分期提前還清要怎麼辦理，所以查不到確切流程，不敢亂講。建議直接打信用卡背面的客服電話，"
                     "或用華南銀行官網、APP 裡的聯絡方式，問清楚分期要不要先申請提前結清、怎麼算剩餘金額，比較不會繳錯。",
           "sources": [], "light": "none", "category": "", "why": "", "quote": ""})
OUTSIDE = ("我用華南網銀匯款給沒存過的戶頭，一天到底能匯多少，手機跟電腦是分開算ㄇ？",
           {"answer": "網路 ATM 對沒設約定的非約定帳戶，每次最高 5 萬、每日 10 萬、每月 20 萬；如果是先設好的約定帳號，每日最高 300 萬。"
                      "手機網銀怎麼算查不到，建議問華南銀行客服。", "sources": [1], "light": "none", "category": "", "why": "", "quote": ""})
NEWS = ("新聞說有人領錢時被教要跟行員說是修房子，其實是要交給辦案的人，這種假檢警為啥還要教人說謊啊？",
        {"answer": "因為詐騙集團怕你領錢時被行員問出破綻，行員一旦起疑就會通報或攔阻，他們就拿不到錢。公務機關不會用電話要你領錢或交出金融卡，"
                   "遇到這種要你瞞著銀行的指示，直接掛電話，改打 165 或自己查官方電話確認。",
         "sources": [1, 2], "light": "none", "category": "", "why": "", "quote": ""})
NEIGHBOR = ("有人傳照片來說是我以前鄰居，叫我幫忙匯住院費，可是照片看起來有像也有不像，我要怎麼確認？",
            {"answer": "對方只傳照片就要你匯錢，在確認是本人之前先不要匯。建議你先用手邊原本就有的電話，或透過共同認識的親友去問，不要用對方傳來的那個帳號聯絡。",
             "sources": [], "light": "yellow", "category": "猜猜我是誰", "why": "訊息裡有人用鄰居的名義叫你匯住院費。", "quote": "叫我幫忙匯住院費"})


@pytest.fixture
def model(monkeypatch, tmp_path):
    """假 Bedrock：回指定的 JSON；名額永遠空，快取指到空資料夾。"""
    box = {}
    monkeypatch.delenv("LINE_BRAIN", raising=False)
    monkeypatch.delenv("OFFLINE", raising=False)
    monkeypatch.delenv("FRAUD_OFFLINE", raising=False)
    monkeypatch.setattr(brain, "CACHE", tmp_path / "cache")
    monkeypatch.setattr(brain, "slot_wait", lambda *a, **k: 0)
    monkeypatch.setattr(brain, "bedrock", lambda system, prompt, **k: json.dumps(box["reply"], ensure_ascii=False))
    monkeypatch.setattr(bot, "_brain_last", {})
    brain._memory.clear()
    return box


def _say(model, case, caplog):
    model["reply"] = case[1]
    caplog.set_level("INFO", logger="line_bot")
    return ask(case[0])[0]["text"], [r.getMessage() for r in caplog.records if "brain=" in r.getMessage()]


@pytest.mark.parametrize("case", [NO_SRC, OUTSIDE, NEWS, NEIGHBOR], ids=["沒引段落", "白名單外", "新聞擋燈", "鄰居擋燈"])
def test_model_answer_is_kept_not_fixed_line(model, case, caplog):
    text, _ = _say(model, case, caplog)
    assert case[1]["answer"][:20] in text, text
    assert not any(text.startswith(f) for f in FIXED), text
    assert "來源：" in text  # 沒引段落的也要寫出處


@pytest.mark.parametrize("case", [NEWS, NEIGHBOR], ids=["新聞", "鄰居"])
def test_light_blocked_keeps_answer_without_light_and_logs_drop(model, case, caplog):
    text, logs = _say(model, case, caplog)
    assert "紅燈" not in text and "黃燈" not in text, text
    assert logs == ["brain=drop"], logs


def test_model_answer_with_made_up_number_still_falls_back(model, caplog):
    case = (NO_SRC[0], {**NO_SRC[1], "answer": "提前清償要付 3% 手續費，打 0800-123-456 就能辦。"})
    text, _ = _say(model, case, caplog)
    assert "0800-123-456" not in text and "3%" not in text, text


def test_sourceless_answer_gets_the_hotline_of_its_source(model, caplog):
    case = ("我爸半夜才說下午匯款給假的修繕師傅，華南分行已經關門，現在還有哪些管道能立刻通報？",
            {"answer": "這邊查不到資料，沒辦法確認夜間有哪些管道能立刻通報，我不想亂給你電話或流程，建議先問身邊懂的家人。",
             "sources": [], "light": "none", "category": "", "why": "", "quote": ""})
    text, _ = _say(model, case, caplog)
    assert "165" in text or "2181-0101" in text, text
