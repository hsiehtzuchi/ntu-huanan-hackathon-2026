"""假對話 → 紅旗句和劇本第幾步（F6 第一版），經 bedrock_client（有快取、可離線）。

回覆壞掉重問一次，還是壞就報錯不亂判；紅旗找到率和劇本判對率由 src/eval.py 對答案算。
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bedrock_client

ASK = """下面是一段對話。找出投資詐騙的紅旗句，只輸出一個 JSON 物件，不要其他字：
{"flags": [{"text": "對話裡的原句片段，一字不改", "category": "類別", "high": true 或 false}],
 "stage": {"step": 0 到 6 的整數, "name": "這一步叫什麼", "next": "下一步他會叫你做什麼，20 字內"}}
詐騙劇本六步：1 搭訕、2 建立信任、3 拉進群組、4 小額獲利、5 要求下載 APP 或加碼、6 出金受阻。
high 只給高風險：保證獲利、匯款給私人或代操、下載不明 APP、要你保密不跟家人或行員說、出金要先繳錢、製造急迫。
正常的理財對話沒有詐騙跡象：flags 給空陣列，step 給 0，name 寫沒有詐騙跡象，next 給空字串。"""


RETRY = ASK + "\n上一次的回覆不是合法的 JSON。這次只輸出那個 JSON 物件，第一個字是左大括號。"


def read(chat_path, ask=bedrock_client.ask):
    """回傳 {flags, stage, key}；格式不對重問一次，換了提示所以快取鍵不同；還是不對就丟 ValueError。"""
    try:
        return _parse(ask(ASK, [chat_path]))
    except ValueError:
        return _parse(ask(RETRY, [chat_path]))


def _parse(r):
    text = r["text"]
    try:
        d = json.loads(text[text.index("{"): text.rindex("}") + 1])
        flags, stage = d["flags"], d["stage"]
        ok = (isinstance(flags, list) and all(isinstance(f, dict) and f.get("text") for f in flags)
              and isinstance(stage.get("step"), int) and 0 <= stage["step"] <= 6)
    except (ValueError, KeyError, TypeError, AttributeError) as e:
        raise ValueError(f"讀不出對話分析：{e}") from e
    if not ok:
        raise ValueError("讀不出對話分析：欄位格式不對")
    return {"flags": flags, "stage": stage, "key": r["key"]}
