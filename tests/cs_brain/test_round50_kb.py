"""第 50 輪：JUDGE_49 第 1 件，知識庫補華南網銀帳務和產品自己的說明。
假模型照資料段第 1 段回答並引它；看陌生評審點名的句子檢索得到新段、不回退路句。"""
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from cs_brain import brain, kb  # noqa: E402

FALLBACKS = (brain.CHAT, brain.SCAM_TIP, brain.NOT_FOUND)


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    brain._memory.clear()
    monkeypatch.delenv("OFFLINE", raising=False)
    monkeypatch.delenv("FRAUD_OFFLINE", raising=False)


def ask(text, tmp_path):
    seen = []

    def fake(system, prompt):
        seen.append(prompt)
        m = re.search(r"\[1\] [^：\n]+：(.+)", prompt)
        return json.dumps({"answer": m[1][:120] if m else "查不到", "sources": [1] if m else [], "light": "none",
                           "category": "", "why": "", "quote": ""}, ensure_ascii=False)
    r = brain.answer(text, uid="u50", call=fake, cache_dir=tmp_path)
    return r, "".join(seen)


CASES = [  # （問句, 資料段標題要有的字）；JUDGE_49 新第 10、24、25、26、27 句，舊第 19、21、22 句，新第 17、19 句
    ("我用華南網銀匯款給沒存過的戶頭，一天到底能匯多少，手機跟電腦是分開算ㄇ？", "網銀轉帳限額"),
    ("想幫爸媽弄懂華南的限制，網銀非約定轉帳的單筆、單日、每月額度各是多少，繳費也會占同一個額度嗎？", "網銀轉帳限額"),
    ("我爸拿華南提款卡去超商 ATM 匯款，跟去華南自己的 ATM，限額跟手續費有差嗎，跨行轉帳失敗還會收費嗎？", "手續費"),
    ("華南網銀新增約定帳號，是辦完立刻就能大額匯款嗎，有沒有生效等待時間，爸媽可以只開小額不用約定嗎？", "網銀轉帳限額"),
    ("我爸接電話容易被催著匯錢，華南能不能讓他保留提款，但把網銀轉帳先停掉，之後恢復一定要本人辦嗎？", "暫停網銀"),
    ("綁定後如果半夜出現高風險提醒，家人收到的是一般 LINE 訊息嗎，沒讀的話還有其他通知方式嗎？", "家人什麼時候會收到通知"),
    ("如果我爸問你匯款的問題，但其實只是要付管理費，我也會收到警報嗎，通知裡會寫你判斷可疑的理由嗎？", "家人什麼時候會收到通知"),
    ("家族群裡有以前傳的存摺照片，邀你進群後你會讀到加入前的紀錄嗎，我們要先清掉哪些東西比較安全？", "加入前"),
    ("爸爸以為把照片傳給你只是手機自己判斷，實際上是不是會另外存一份、送到雲端，他送出前會看到說明嗎？", "照片"),
    ("家族群是舅舅開的，我想把防詐小幫手拉進去，要請他操作還是我就能邀請，群組設定有什麼要先改的嗎？", "加進家人群組"),
]


@pytest.mark.parametrize("text,title", CASES)
def test_judge49_questions_reach_new_segments(text, title, tmp_path):
    r, prompt = ask(text, tmp_path)
    docs = prompt.split("資料段：", 1)[-1]
    assert title in docs, (text, docs[:300])
    assert r["answer"] not in FALLBACKS, r["text"]


def test_product_no_longer_claims_bot_blocks_transfers():
    text = "".join(s["text"] for s in kb.load()[0] if s["id"].startswith("product#"))
    assert "匯款被擋下" not in text
    assert "不會擋匯款" in text


def test_ebank_segments_quote_official_numbers():
    segs = {s["title"]: s for s in kb.load()[0] if s["id"].startswith("hncb_ebank#")}
    lim = next(s for t, s in segs.items() if "網銀轉帳限額" in t)
    assert all(k in lim["text"] for k in ("5 萬", "10 萬", "20 萬", "300 萬", "合併計算"))
    assert lim["url"].startswith("https://www.hncb.com.tw/")
