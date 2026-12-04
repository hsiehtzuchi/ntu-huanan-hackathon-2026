import json
from pathlib import Path

CASES = Path(__file__).resolve().parent.parent / "demo" / "cases"


def test_scam_chat_answer_keys_match_their_chat():
    """每份答案的紅旗原句都要真的出現在對話裡，劇本步數 1 到 6。"""
    answers = sorted(CASES.glob("**/*.answer.json"))  # 含 holdout/ 留出案例
    assert answers
    for a in answers:
        key = json.loads(a.read_text(encoding="utf-8"))
        chat = (a.parent / a.name.replace(".answer.json", ".txt")).read_text(encoding="utf-8")
        assert "虛構" in chat.splitlines()[0]
        if key["expect_light"] == "green":  # 正常對話防誤報：沒有紅旗、劇本第 0 步
            assert key["flags"] == [] and key["stage"]["step"] == 0
            continue
        assert 1 <= key["stage"]["step"] <= 6
        assert len(key["flags"]) >= 3
        for f in key["flags"]:
            assert f["text"] in chat, f["text"]
