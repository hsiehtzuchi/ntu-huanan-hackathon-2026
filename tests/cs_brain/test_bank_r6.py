"""R6 題庫回歸（DIRECTION 第 3 輪）：正常聊天 40 則至少 37 則不亮燈、紅燈題不准綠燈、每類詐騙至少一半亮燈、使用者問題不亂亮。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import cs_bank  # noqa: E402


def test_r6_bank_offline():
    s, per, miss = cs_bank.run()
    assert s["normal"] == 40 and s["normal_flag"] <= 3, s
    assert s["red_green"] == 0, (s, miss)
    assert s["worst_type"] >= 0.5, per
    assert s["user_flag"] == 0, s


def test_probes_outside_the_bank():
    """題庫外自己寫的 52 則日常話和 30 則換句話說的詐騙，防止規則只背題庫。"""
    import json
    from cs_brain import scam_types
    d = json.loads((Path(__file__).parent / "probes_r6.json").read_text(encoding="utf-8"))
    assert [t for t in d["normal"] if scam_types.light(t)] == []
    assert [t for t in d["scam"] if not scam_types.light(t)] == []


def test_chat_page_port_differs_from_line_simulator_and_readme_says_how():
    """評審第 1、2 輪：web.py 預設埠不能和 LINE 模擬頁 8774 撞，README 要有開客服頁那一行。"""
    root = Path(__file__).resolve().parents[2]
    from cs_brain import web
    assert web.PORT != 8774
    assert f"python3 -I src/cs_brain/web.py" in (root / "README.md").read_text(encoding="utf-8")
    assert f"127.0.0.1:{web.PORT}/" in (root / "README.md").read_text(encoding="utf-8")


def test_coached_bank_questions_exam():
    """DIRECTION 第 7 輪驗收：先提交的考題，被教著問銀行的至少 17/20 亮燈，真的問銀行的誤判最多 2/20。12/03 第一次跑 18/20、0/20。"""
    import json
    from cs_brain import scam_types
    d = json.loads((Path(__file__).parent / "probes_coached.json").read_text(encoding="utf-8"))
    assert sum(bool(scam_types.light(t)) for t in d["coached"]) >= 17
    assert sum(bool(scam_types.light(t)) for t in d["bank"]) <= 2


def test_third_person_daily_bank_questions_exam():
    """第 8 輪驗收：先提交的有第三個人在說話的日常銀行問題，誤判最多 2/20；改規則前第一次跑 4/20。"""
    import json
    from cs_brain import scam_types
    d = json.loads((Path(__file__).parent / "probes_coached.json").read_text(encoding="utf-8"))
    assert sum(bool(scam_types.light(t)) for t in d["third"]) <= 2


def test_round9_third_person_with_product_and_hurry_words_exam():
    """第 9 輪驗收：先提交的考題，身分字加外幣帳戶、無卡提款、解約、保證金、今天一定要的日常銀行問題，誤判最多 2/20、紅燈 0；
    改規則前第一次跑 14/20 紅燈。被教著那組照樣至少 18/20。"""
    import json
    from cs_brain import scam_types
    d = json.loads((Path(__file__).parent / "probes_coached.json").read_text(encoding="utf-8"))
    lit = [scam_types.light(t) for t in d["third9"]]
    assert sum(bool(x) for x in lit) <= 2 and not any(x and x["light"] == "red" for x in lit)
    assert sum(bool(scam_types.light(t)) for t in d["coached"]) >= 18


def test_about_card_numbers_come_from_the_one_on_one_runs():
    """第 13 輪，DIRECTION 第 13 輪：說明卡換成真打 Bedrock 一對一的數字，每個數字附 n 和寫題的人，
    數字出處.md 同一行寫得到，旁邊指到原始結果檔。離線舊數字拿掉，只留速度那句。"""
    root = Path(__file__).resolve().parents[2]
    page = (root / "demo" / "web" / "chat.html").read_text(encoding="utf-8")
    src = (root / "docs" / "cs_brain" / "數字出處.md").read_text(encoding="utf-8").splitlines()
    for num in ("亮燈 17/20", "二次詐騙和車手 20 則，亮燈 17/20", "誤判 0/20", "39/39 轉華南客服", "亮燈 20/20"):
        assert num in page, num
        assert any(num in x and ("live12j.json" in x or "live.json" in x or "live12.json" in x) for x in src), num
    assert "gpt-6.1-sol" in page and "看過這組題" in page
    assert "考題和規則是同一組人寫的" not in page and "離線回一則都不到 0.1 秒，共 60 則" in page


def test_about_card_has_the_estimate_with_sources():
    """評審第 9 輪第 2 件：估算那行在說明卡和 PRD 上，數字追得到 docs/cs_brain/數字出處.md 的原文行。"""
    root = Path(__file__).resolve().parents[2]
    page = (root / "demo" / "web" / "chat.html").read_text(encoding="utf-8")
    prd = (root / "docs" / "cs_brain" / "PRD.md").read_text(encoding="utf-8")
    src = (root / "docs" / "cs_brain" / "數字出處.md").read_text(encoding="utf-8")
    for doc in (page, prd):
        assert "估算" in doc and "390 件" in doc and "3 億 4,000 萬" in doc and "14,264 件" in doc and "假設" in doc
        assert "340 萬" in doc and "1,020 萬" in doc and "1,700 萬" in doc
        assert "https://www.cna.com.tw/news/afe/202602140052.aspx" in doc
    assert "華南銀去年成功攔阻詐騙件數約390件、成功攔阻金額逾3億4000萬元" in src
    assert "114年攔阻件數14,264件，攔阻金額新臺幣(以下同)112億元" in src


def test_offline_answer_under_a_tenth_of_a_second(monkeypatch):
    """說明卡寫離線回一則都不到 0.1 秒，共 60 則，這裡重量一次。"""
    import json
    import time
    from cs_brain import brain
    d = json.loads((Path(__file__).parent / "probes_coached.json").read_text(encoding="utf-8"))
    monkeypatch.setenv("OFFLINE", "1")
    brain.answer("暖機", private=False)
    ts = []
    for t in d["coached"] + d["bank"] + d["third"]:
        t0 = time.perf_counter()
        brain.answer(t, private=False)
        ts.append(time.perf_counter() - t0)
    assert len(ts) == 60 and max(ts) < 0.1
