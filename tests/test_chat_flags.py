import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
import chat_flags as cf  # noqa: E402

CHAT = ROOT / "demo" / "cases" / "scam_chat_01.txt"


def fake(reply):
    def ask(prompt, files, **kw):
        assert [Path(f).suffix for f in files] == [".txt"]  # 只送對話，不送 answer.json
        return {"text": reply, "key": "k"}
    return ask


def test_parses_flags_and_stage():
    r = cf.read(CHAT, ask=fake('好的```json\n{"flags":[{"text":"穩賺不賠","category":"保證獲利","high":true}],'
                               '"stage":{"step":5,"name":"要求下載 APP 或加碼","next":"叫你匯更多"}}\n```'))
    assert r["flags"][0]["high"] is True and r["stage"]["step"] == 5 and r["key"] == "k"


@pytest.mark.parametrize("reply", ["不是 JSON", '{"flags": "x", "stage": {"step": 2}}', '{"flags": [], "stage": {"step": 9}}'])
def test_bad_reply_raises(reply):
    with pytest.raises(ValueError):
        cf.read(CHAT, ask=fake(reply))


def test_broken_json_asks_once_more_then_gives_up():
    good = '{"flags":[{"text":"穩賺不賠","category":"保證獲利","high":true}],"stage":{"step":5,"name":"x","next":"y"}}'
    asked = []

    def ask(prompt, files, **kw):
        asked.append(prompt)
        return {"text": "壞掉" if len(asked) == 1 else good, "key": f"k{len(asked)}"}
    r = cf.read(CHAT, ask=ask)
    assert len(asked) == 2 and asked[0] == cf.ASK and asked[1] != cf.ASK and r["key"] == "k2"

    asked.clear()
    with pytest.raises(ValueError):
        cf.read(CHAT, ask=lambda p, f, **kw: (asked.append(p), {"text": "壞掉", "key": "k"})[1])
    assert len(asked) == 2
