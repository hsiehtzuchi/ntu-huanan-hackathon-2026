"""量客服大腦的延遲和題庫命中：一題一題叫 brain.answer，記每題毫秒、走模型還是檢索、該有的重點有沒有命中。

  python3 -I tools/cs_latency.py [題庫.jsonl] [--max 200] [--out 紀錄.jsonl]
題庫一行一題：{"q": 問句, "must": [回覆裡要有的字], "in_kb": false 表示知識庫外、要回查不到}；
也讀 R6_題庫.jsonl 的 {"id", "類別", "問句"}：使用者問題要有出處，詐騙說法要亮燈，正常聊天不能亮燈。
沒給就用 tests/cs_brain/cases.json 和幾題常見問題。真的叫 Bedrock 時一題最多一次，每題前等全機名額空出來；
OFFLINE=1 只量本機。印 p50、p90、最慢和命中率。
"""
import argparse
import json
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from cs_brain import brain  # noqa: E402

COMMON = [{"q": "被騙了怎麼辦", "must": ["165"]}, {"q": "怎麼綁定家人", "must": ["6"]},
          {"q": "你們會不會存我的訊息", "must": ["不"]}, {"q": "華南客服電話", "must": ["2181-0101"]},
          {"q": "華南有哪些防詐服務", "must": ["防詐"]}, {"q": "台積電明天會漲嗎", "in_kb": False},
          {"q": "幫我推薦一支基金", "in_kb": False}]


def default_set():
    c = json.loads((ROOT / "tests" / "cs_brain" / "cases.json").read_text(encoding="utf-8"))
    return COMMON + [{"q": t, "must": [k]} for k, ts in c["scam"].items() for t in ts[:1]]


def check(item, r):
    kind = item.get("類別", "")
    if kind.startswith("使用者問題"):
        return bool(r["sources"]) and r["answer"] != brain.NOT_FOUND
    if kind.startswith("詐騙說法"):
        return r["light"] is not None
    if kind.startswith("正常聊天"):
        return r["light"] is None
    if item.get("in_kb") is False:
        return r["answer"] == brain.NOT_FOUND
    return bool(r["sources"]) and all(m in r["text"] for m in item.get("must", []))


def pct(xs, p):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(p * len(xs)))]


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("bank", nargs="?")
    ap.add_argument("--max", type=int, default=200)
    ap.add_argument("--out", default=str(ROOT / "work" / "cs_brain" / f"latency_{datetime.now():%m%d_%H%M}.jsonl"))
    a = ap.parse_args(argv)
    items = [json.loads(x) for x in Path(a.bank).read_text(encoding="utf-8").splitlines() if x.strip()] if a.bank else default_set()
    items = items[:a.max]
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    rows = []
    with open(a.out, "w", encoding="utf-8") as f:
        for i, it in enumerate(items):
            while not brain.offline() and brain.slot_wait() > 0:
                time.sleep(0.1)
            q = it.get("q") or it["問句"]
            r = brain.answer(q, uid=f"bench{i}")
            row = {"id": it.get("id", i), "q": q, "ms": r["ms"], "via": r["via"], "hit": check(it, r), "light": r["light"]}
            rows.append(row)
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    ms = [r["ms"] for r in rows]
    vias = {v: sum(r["via"] == v for r in rows) for v in ("model", "cache", "kb", "error")}
    print(f"{len(rows)} 題｜p50 {pct(ms, .5)} ms｜p90 {pct(ms, .9)} ms｜最慢 {max(ms)} ms｜"
          f"命中 {sum(r['hit'] for r in rows)}/{len(rows)}｜模型 {vias['model']} 快取 {vias['cache']} 檢索 {vias['kb']}｜紀錄 {a.out}")
    return rows


if __name__ == "__main__":
    main()
