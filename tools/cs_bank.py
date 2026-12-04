"""R6 題庫離線回歸：每題叫 brain.answer（不經模型），印一行數字。
用法：OFFLINE=1 python3 -I tools/cs_bank.py [題庫.jsonl] [-v]（預設 tests/cs_brain/R6_題庫.jsonl）
一行裡：正常聊天亮燈幾則、詐騙亮燈幾則、紅燈題變綠燈幾則、紅黃對上幾則、最差的那類亮幾成、使用者問題亂亮燈幾則。
"""
import json
import os
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
os.environ["OFFLINE"] = "1"
from cs_brain import brain  # noqa: E402

BANK = ROOT / "tests" / "cs_brain" / "R6_題庫.jsonl"


def run(path=BANK):
    rows = [json.loads(x) for x in Path(path).read_text(encoding="utf-8").splitlines() if x.strip()]
    per, miss, out = defaultdict(lambda: [0, 0]), [], {"normal": 0, "normal_flag": 0, "scam": 0, "scam_flag": 0,
                                                       "red_green": 0, "light_match": 0, "user_flag": 0}
    for r in rows:
        got = brain.answer(r["問句"], uid="bank" + r["id"], allow_model=False)["light"]
        kind = r["類別"].split("-")[0]
        if kind == "正常聊天":
            out["normal"] += 1
            out["normal_flag"] += got is not None
        elif kind == "詐騙說法":
            want = "red" if r["該答的重點"].startswith("紅燈") else "yellow"
            out["scam"] += 1
            out["scam_flag"] += got is not None
            out["red_green"] += want == "red" and got is None
            out["light_match"] += got == want
            per[r["類別"]][0] += got is not None
            per[r["類別"]][1] += 1
            if got is None:
                miss.append(r["id"])
        else:
            out["user_flag"] += got is not None
    out["worst_type"] = min(round(h / n, 2) for h, n in per.values())
    return out, dict(per), miss


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "-v"]
    s, per, miss = run(args[0] if args else BANK)
    print(" ".join(f"{k}={v}" for k, v in s.items()))
    if "-v" in sys.argv:
        print(per, "沒亮：", miss)
