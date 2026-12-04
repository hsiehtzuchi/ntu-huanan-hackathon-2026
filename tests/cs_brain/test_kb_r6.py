"""單元：R6 知識庫（kb/ 的 k_ 檔）讀中文檔頭、只收 k_、每段三百字內；拒答不叫模型；模型回的網址要在知識庫裡。
題庫 R6_題庫.jsonl 是研究工人 work/研究/ 那份的複本。全部用假 Bedrock，不連網。"""
import json
import re
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from cs_brain import brain, kb  # noqa: E402

BANK = [json.loads(x) for x in (Path(__file__).parent / "R6_題庫.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
USER_Q = [b for b in BANK if b["類別"].startswith("使用者問題")]
RAW = """---
來源網址: https://example.gov.tw/a
抓取日期: 2026-12-03
抓取方式: firecrawl
---

[跳到主要內容](https://example.gov.tw/#AC "跳到主要內容")
- 首頁
## 防詐專區
請撥打 [165 專線](https://165.npa.gov.tw/) 查證，不要把驗證碼給任何人。![圖](https://x/y.png)
請撥打 [165 專線](https://165.npa.gov.tw/) 查證，不要把驗證碼給任何人。
![method_warn](https://x/list.png)假網拍詐騙

[前往防詐秘笈](https://example.gov.tw/method/1)

""" + "對方要你先匯款保留商品，匯款後就封鎖你，這是常見的假網拍手法。" * 12


@pytest.fixture(autouse=True)
def clean(monkeypatch, tmp_path):
    brain._memory.clear()
    monkeypatch.setattr(brain, "CACHE", tmp_path / "cache")
    monkeypatch.delenv("OFFLINE", raising=False)
    monkeypatch.delenv("FRAUD_OFFLINE", raising=False)


def fake(reply):
    calls = []

    def call(system, prompt):
        calls.append(prompt)
        return json.dumps(reply, ensure_ascii=False)
    call.calls = calls
    return call


def test_parse_reads_chinese_front_matter_and_strips_links():
    segs = kb.parse(RAW, "k_a")
    assert segs and all(s["fetched"] == "2026-12-03" for s in segs)
    first = segs[0]
    assert first["title"] == "防詐專區" and first["url"] == "https://example.gov.tw/a"
    assert "](" not in first["text"] and "165 專線" in first["text"] and first["text"].count("驗證碼") == 1  # 重複的行只留一次
    assert "跳到主要內容" not in "".join(s["text"] for s in segs)


def test_parse_image_heading_and_method_link_become_their_own_segment():
    net = [s for s in kb.parse(RAW, "k_a") if s["title"] == "假網拍詐騙"]
    assert net and all(s["url"] == "https://example.gov.tw/method/1" for s in net)


def test_every_segment_is_at_most_300_chars():
    assert all(len(s["text"]) <= 300 for s in kb.parse(RAW, "k_a"))
    assert len([s for s in kb.parse(RAW, "k_a") if s["title"] == "假網拍詐騙"]) >= 2


def test_build_takes_only_k_files(tmp_path):
    (tmp_path / "k_a.md").write_text(RAW, encoding="utf-8")
    (tmp_path / "c_rival.md").write_text(RAW.replace("example.gov.tw", "rival.com"), encoding="utf-8")
    segs = kb.build(src=[tmp_path], out=tmp_path / "kb.json")
    kb.load.cache_clear()
    assert segs and not any("rival.com" in s["url"] for s in segs)


def test_real_kb_has_r6_pages_with_url_and_date():
    segs, *_ = kb.load()
    urls = {s["url"] for s in segs}
    assert any("hnfhc.com.tw" in u for u in urls) and any("165dashboard.tw" in u for u in urls)
    assert all(s["url"] and s["fetched"] and len(s["text"]) <= 300 for s in segs)


def test_grams_have_single_chars_too():
    g = kb.grams("詐騙")
    assert "詐騙" in g and "詐" in g and "騙" in g


@pytest.mark.parametrize("item", USER_Q, ids=[b["id"] for b in USER_Q])
def test_every_user_question_gets_a_kb_url_offline(monkeypatch, item):
    monkeypatch.setenv("OFFLINE", "1")
    r = brain.answer(item["問句"])
    assert r["answer"] != brain.NOT_FOUND and r["sources"], item["id"]
    assert all(s["url"] in kb.urls() for s in r["sources"])


@pytest.mark.parametrize("q, url", [("華南的六不原則是什麼？", "hnfhc.com.tw"), ("綁定碼過期了怎麼辦？", "PRD")])
# 警示帳戶、被凍結 12/03 第 5 輪改走被騙了三步卡，見 test_brain.py 的 HELP
def test_known_mismatches_now_hit_the_right_page(monkeypatch, q, url):
    monkeypatch.setenv("OFFLINE", "1")
    assert url in brain.answer(q)["sources"][0]["url"]


@pytest.mark.parametrize("q", ["今天天氣好嗎", "台積電股價多少", "明天會下雨嗎", "幫我查一下匯率"])
def test_off_topic_gets_fixed_line_and_no_model_call(q):
    call = fake({"answer": "晴天", "sources": [1], "light": "none"})
    r = brain.answer(q, call=call)
    assert r["answer"] in (brain.NOT_FOUND, brain.CHAT) and call.calls == []  # 第 44 輪：匯率是帳務，天氣股價是閒聊
    assert "華南" in r["text"] and "定存" not in r["text"] or "匯率" in q


def test_model_url_not_in_kb_is_removed():
    call = fake({"answer": "請看 https://evil.example.com/x 或 https://165.npa.gov.tw/ 查證。", "sources": [1], "light": "none"})
    r = brain.answer("華南有哪些防詐服務", call=call)
    assert "evil.example.com" not in r["text"] and "https://165.npa.gov.tw/" in r["answer"]


def test_search_under_200ms():
    kb.search("暖身")
    t = time.perf_counter()
    for b in BANK[:50]:
        kb.search(b["問句"])
    assert (time.perf_counter() - t) / 50 < 0.2


def test_latency_tool_reads_r6_bank(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("OFFLINE", "1")
    sys.path.insert(0, str(ROOT / "tools"))
    import cs_latency
    bank = tmp_path / "bank.jsonl"
    bank.write_text("\n".join(json.dumps(b, ensure_ascii=False) for b in [USER_Q[0], BANK[40], BANK[-1]]), encoding="utf-8")
    rows = cs_latency.main([str(bank), "--out", str(tmp_path / "out.jsonl")])
    assert [r["id"] for r in rows] == [USER_Q[0]["id"], BANK[40]["id"], BANK[-1]["id"]]
    assert rows[0]["hit"] and rows[2]["hit"]  # 使用者問題有出處、正常聊天不亮燈
    assert "p50" in capsys.readouterr().out


# 第 4 輪：評審第 2、3 輪點的回答字面和出處
def test_offline_bank_answers_have_no_quotes_or_halfwidth_brackets(monkeypatch):
    monkeypatch.setenv("OFFLINE", "1")
    bad = [b["id"] for b in BANK if re.search(r"[「」『』“”\"《》]|[A-Za-z一-鿿]\(|[一-鿿],",
                                              brain.answer(b["問句"], uid="t" + b["id"])["text"])]
    assert bad == []


def test_own_docs_are_cited_as_plain_label_not_file_name(monkeypatch):
    monkeypatch.setenv("OFFLINE", "1")
    r = brain.answer("這個機器人要怎麼用？")
    assert "來源：本服務說明" in r["text"] and "PRD.md" not in r["text"]


def test_six_no_lists_all_six_offline(monkeypatch):
    monkeypatch.setenv("OFFLINE", "1")
    r = brain.answer("華南的六不原則是什麼？")
    assert all(w in r["answer"] for w in ["不借用", "不要點", "不提供", "不聽話", "不貪婪", "不相信"])
    assert "hnfhc.com.tw" in r["sources"][0]["url"]


def test_lit_offline_answer_hides_raw_kb_paragraph(monkeypatch):
    monkeypatch.setenv("OFFLINE", "1")
    r = brain.answer("您好這裡是臺北地檢署，您名下帳戶被用來洗錢，請把存款提出來交給我們派去的書記官保管")
    assert r["light"] == "red" and r["sources"] and "接到來電者自稱法院" not in r["text"]


def test_money_words_without_kb_still_ask_model():
    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(kb, "search", lambda q, k=3: [])
    try:
        call = fake({"answer": "查不到", "sources": [], "light": "red", "category": "假冒親友", "why": "要你匯錢", "quote": "要先匯三萬"})
        r = brain.answer("阿公我是小明，我出車禍了，要先匯三萬和解金給對方", call=call)
        assert call.calls and r["light"] == "red" and "這題我查不到" not in r["text"]
        assert brain.answer("今天晚上吃什麼", call=call)["light"] is None and len(call.calls) == 1
    finally:
        monkeypatch.undo()
