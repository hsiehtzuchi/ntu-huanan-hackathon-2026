"""盲測：三種模式。batch 是舊模式；deck 是整份模式；pair 是配對模式；both 跑 deck 和 pair、兩種都過才算過。

  python3 -I tools/blind_test.py --mode both --ours sample/shots --ref 盲測對照/decks --seed 11 --out r.json

deck：每份簡報（--ours 一份、--ref 底下每個子資料夾一份）取 3 到 4 張連續頁，一份一次獨立呼叫，
  問 AI 還是真人、信心 1 到 5。AI 信心＝判 AI 時的信心，判真人算 0。對照組至少 4 份。
  通過：我們的 AI 信心平均 <= 對照組平均 + 0.5，而且判 AI 的份數比例 <= 對照組 + 0.25。
pair：每次送兩張，一張我們的、一張對照組的，同一內容類型（每份資料夾的 types.json，{"p1.png": "cover"}），
  左右隨機，問哪張是 AI。至少 8 對。通過：我們被選中的比例 <= 5/8。
任何一次回覆壞掉就標不完整、不給 PASS；整份判定只收 ai 或 human（不分大小寫），其他值都算壞掉。
--mask-dates：送出前用 macOS Vision 讀字，把兩組每張圖上的年份蓋同樣的灰塊（tools/mask_dates.swift）。

舊模式（batch）：我們的投影片截圖和真人做的對照組混在一起、匿名打亂，一次送陌生評審判 AI 還是真人。

  python3 -I tools/blind_test.py --ours <資料夾> --ref <資料夾> [--limit 8] [--seed 2026]
      [--model us.openai.gpt-6.2-sol,us.openai.gpt-6.1-sol] [--out 結果.json]

PASS：我們被判成 AI 的比例不高於對照組加 0.2，而且不高於 0.5，用精確分數比。
評審漏判任何一張就標結果不完整、不給 PASS；兩組任一組沒有圖或 --limit ≤ 0 就不送模型。
請求經 bedrock_ask.ask()，共用全機節流。圖片先複製到暫存資料夾改成 img_01.png 這種名字，
寬度統一縮到 1600，避免檔名或解析度洩底。
"""
import argparse
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
from fractions import Fraction

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bedrock_ask  # noqa: E402

EXTS = (".png", ".jpg", ".jpeg", ".webp")
WIDTH = 1600
MARGIN, CAP = Fraction(1, 5), Fraction(1, 2)
MODELS = "us.openai.gpt-6.2-sol,us.openai.gpt-6.1-sol"

PROMPT = """下面有 {n} 張投影片截圖，每張前面標了編號。有些是生成式 AI 做的，有些是真人設計師做的，比例不告訴你。
請逐張判斷，各給一句理由。只回 JSON，不要其他文字，格式：
{{"items": [{{"id": "img_01", "verdict": "AI 或 human", "reason": "一句理由"}}]}}
編號：{ids}"""


def images(folder, limit):
    names = sorted(n for n in os.listdir(folder) if n.lower().endswith(EXTS))
    return [os.path.join(folder, n) for n in names[:limit]]


def prepare(ours, ref, limit, seed, workdir, resize=True):
    """兩組各取前 limit 張，用固定種子打亂，複製成匿名檔名。"""
    if limit <= 0:
        raise ValueError(f"無法評估：--limit 要大於 0，現在是 {limit}")
    for name, folder in (("我們", ours), ("對照組", ref)):
        if not images(folder, limit):
            raise ValueError(f"無法評估：{name}資料夾沒有圖 {folder}")
    pool = [("ours", p) for p in images(ours, limit)] + [("ref", p) for p in images(ref, limit)]
    random.Random(seed).shuffle(pool)
    os.makedirs(workdir, exist_ok=True)
    items = []
    for k, (group, src) in enumerate(pool, 1):
        dst = os.path.join(workdir, f"img_{k:02d}{os.path.splitext(src)[1].lower()}")
        shutil.copyfile(src, dst)
        if resize:  # sips 是 macOS 內建；比 WIDTH 小的不放大
            subprocess.run(["sips", "--resampleWidth", str(WIDTH), dst], capture_output=True, check=True)
        items.append({"id": f"img_{k:02d}", "group": group, "source": src, "path": dst})
    return items


def parse_reply(text):
    """抓回答裡第一個 { 到最後一個 } 當 JSON；回傳 {id: {verdict, reason}}。結構不對拋 ValueError。"""
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        raise ValueError("模型回覆裡找不到 JSON 物件")
    try:
        j = json.loads(text[start:end + 1])
    except ValueError as e:
        raise ValueError(f"模型回覆的 JSON 解析不了：{e}") from None
    if not isinstance(j, dict) or not isinstance(j.get("items"), list):
        raise ValueError("模型回覆要是物件且有 items 清單")
    got = {}
    for k, i in enumerate(j["items"]):
        if not (isinstance(i, dict) and isinstance(i.get("id"), str) and i["id"]
                and isinstance(i.get("verdict"), str) and i["verdict"].strip()):
            raise ValueError(f"模型回覆 items 第 {k + 1} 筆缺 id 或判斷")
        got[i["id"]] = {"verdict": i["verdict"], "reason": str(i.get("reason", ""))}
    return got


def verdict(ours_rate, ref_rate):
    """比例請給 Fraction，精確比較不靠容差。"""
    return ours_rate <= ref_rate + MARGIN and ours_rate <= CAP


def summarize(rows):
    """用計數算精確比例判 PASS，只在輸出時四捨五入；有漏判就不完整、不 PASS。"""
    def rate(g):
        r = [x["ai"] for x in rows if x["group"] == g]
        return Fraction(sum(r), len(r))  # prepare 已保證兩組都有圖

    o, f = rate("ours"), rate("ref")
    missing = [x["id"] for x in rows if not x["judged"]]
    return {"ours_ai_rate": round(float(o), 3), "ref_ai_rate": round(float(f), 3),
            "complete": not missing, "missing": missing, "pass": not missing and verdict(o, f)}


def is_ai(v):
    return v is None or not v["verdict"].strip().lower().startswith("human")


def run(ours, ref, limit, seed, workdir, caller=None, models=None, resize=True):
    items = prepare(ours, ref, limit, seed, workdir, resize)
    prompt = PROMPT.format(n=len(items), ids="、".join(i["id"] for i in items))
    model, text = bedrock_ask.ask(models or MODELS.split(","), prompt, [i["path"] for i in items],
                                  max_tokens=4000, caller=caller)
    got = parse_reply(text)
    rows = []
    for i in items:
        v = got.get(i["id"])
        rows.append({"id": i["id"], "group": i["group"], "source": i["source"], "ai": is_ai(v),
                     "judged": v is not None,
                     "verdict": v["verdict"] if v else "沒判到", "reason": v["reason"] if v else ""})
    return {"mode": "batch", "model": model, "seed": seed, **summarize(rows),
            "rule": f"ours <= ref + {float(MARGIN)} 且 ours <= {float(CAP)}，每張都要判到", "items": rows}


# ---- 第二版：整份模式、配對模式 ----
import re  # noqa: E402

DECK_MIN_REF, DECK_PAGES = 4, 4
CONF_MARGIN, RATE_MARGIN, PAIR_CAP = Fraction(1, 2), Fraction(1, 4), Fraction(5, 8)

DECK_PROMPT = """下面是同一份簡報的 {n} 張連續頁。請判斷這份簡報是生成式 AI 做的，還是真人設計師做的。
只回 JSON，不要其他文字，格式：
{{"verdict": "AI 或 human", "confidence": 1 到 5 的整數（5 是非常確定你的判斷）, "reason": "一兩句理由"}}"""

PAIR_PROMPT = """下面有兩張投影片，left 和 right。其中一張是生成式 AI 做的，另一張是真人設計師做的。哪一張是 AI 做的？
只回 JSON，不要其他文字，格式：
{"ai": "left 或 right", "reason": "一句理由"}"""


def pages(folder):
    """資料夾裡的圖，照頁碼數字排（p2 在 p10 前面）。"""
    key = lambda n: [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", n)]  # noqa: E731
    return [os.path.join(folder, n) for n in sorted(os.listdir(folder), key=key) if n.lower().endswith(EXTS)]


def decks(folder):
    """資料夾本身有圖就是一份；不然每個有圖的子資料夾是一份。"""
    if pages(folder):
        return [folder]
    subs = [os.path.join(folder, n) for n in sorted(os.listdir(folder))]
    return [d for d in subs if os.path.isdir(d) and pages(d)]


def copy_as(src, dst, resize):
    shutil.copyfile(src, dst)
    if resize:
        subprocess.run(["sips", "--resampleWidth", str(WIDTH), dst], capture_output=True, check=True)
    return dst


def parse_json(text):
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        raise ValueError("模型回覆裡找不到 JSON 物件")
    j = json.loads(text[start:end + 1])
    if not isinstance(j, dict):
        raise ValueError("模型回覆要是物件")
    return j


def parse_deck_reply(text):
    j = parse_json(text)
    v, c = str(j.get("verdict", "")).strip().lower(), j.get("confidence")
    if v not in ("ai", "human") or isinstance(c, bool) or not isinstance(c, int) or not 1 <= c <= 5:
        raise ValueError("回覆的 verdict 不是 ai 或 human，或 confidence 不是 1 到 5")
    return {"verdict": v, "confidence": c, "reason": str(j.get("reason", ""))}


def deck_verdict(ours_conf, ref_conf, ours_rate, ref_rate):
    return ours_conf <= ref_conf + CONF_MARGIN and ours_rate <= ref_rate + RATE_MARGIN


def pair_verdict(picked_rate):
    return picked_rate <= PAIR_CAP


YEAR = re.compile(r"(?<!\d)(19|20)\d{2}(?!\d)")
MASKER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "mask_dates.swift")


def find_dates(path):
    """回這張圖上讀到的年份框 [[x, y, w, h], ...]。"""
    r = subprocess.run(["swift", MASKER, "--find", path], capture_output=True, text=True, check=True)
    return json.loads(r.stdout)["boxes"]


def mask_dates(files):
    """原地把年份蓋灰塊；只給暫存複本。"""
    if files:
        subprocess.run(["swift", MASKER, *files], capture_output=True, check=True)


def send(files, mask):
    if mask:
        mask_dates(files)
    return files


def ask_one(prompt, files, caller, models, parse):
    """一次獨立呼叫；回覆壞掉回 None（算不完整），Bedrock 本身失敗照樣往上丟。"""
    model, text = bedrock_ask.ask(models or MODELS.split(","), prompt, files, max_tokens=2000, caller=caller)
    try:
        return model, parse(text)
    except ValueError:
        return model, None


def run_deck(ours, ref, seed, workdir, caller=None, models=None, resize=True, size=DECK_PAGES, mask=False):
    refs = decks(ref)
    if len(refs) < DECK_MIN_REF:
        raise ValueError(f"無法評估：對照組要至少 {DECK_MIN_REF} 份，現在 {len(refs)} 份")
    rng = random.Random(seed)
    todo = [("ours", ours)] + [("ref", d) for d in refs]
    for g, d in todo:
        if len(pages(d)) < 3:
            raise ValueError(f"無法評估：每份要至少 3 張連續頁 {d}")
    rng.shuffle(todo)
    os.makedirs(workdir, exist_ok=True)
    rows = []
    for k, (group, d) in enumerate(todo, 1):
        ps = pages(d)
        n = min(size, len(ps))
        start = rng.randrange(len(ps) - n + 1)
        win = ps[start:start + n]
        files = send([copy_as(p, os.path.join(workdir, f"d{k:02d}_{j}{os.path.splitext(p)[1].lower()}"), resize)
                      for j, p in enumerate(win, 1)], mask)
        model, v = ask_one(DECK_PROMPT.format(n=n), files, caller, models, parse_deck_reply)
        ai = v is not None and v["verdict"] == "ai"
        rows.append({"id": f"d{k:02d}", "group": group, "source": [os.path.relpath(p, os.path.dirname(d)) for p in win],
                     "model": model, "judged": v is not None, "ai": ai,
                     "ai_conf": (v["confidence"] if ai else 0) if v else None, **(v or {"verdict": "回覆壞掉"})})

    def stats(g):
        r = [x for x in rows if x["group"] == g and x["judged"]]
        if not r:
            return Fraction(0), Fraction(0)
        return Fraction(sum(x["ai_conf"] for x in r), len(r)), Fraction(sum(x["ai"] for x in r), len(r))

    (oc, orate), (fc, frate) = stats("ours"), stats("ref")
    missing = [x["id"] for x in rows if not x["judged"]]
    return {"mode": "deck", "seed": seed, "mask_dates": mask, "models": sorted({x["model"] for x in rows}),
            "ours_ai_conf": round(float(oc), 3), "ref_ai_conf": round(float(fc), 3),
            "ours_ai_rate": round(float(orate), 3), "ref_ai_rate": round(float(frate), 3),
            "complete": not missing, "missing": missing, "pass": not missing and deck_verdict(oc, fc, orate, frate),
            "rule": "我們 AI 信心 <= 對照 + 0.5 且判 AI 比例 <= 對照 + 0.25，每份都要判到", "items": rows}


def typed_pages(d):
    f = os.path.join(d, "types.json")
    if not os.path.exists(f):
        raise ValueError(f"無法評估：配對模式要 types.json {d}")
    with open(f, encoding="utf-8") as fh:
        t = json.load(fh)
    return [(p, t[os.path.basename(p)]) for p in pages(d) if os.path.basename(p) in t]


def make_pairs(ours, ref, n, rng):
    """我們的頁洗牌後輪流用；每對配一張同類型、還沒用過的對照頁。"""
    mine = typed_pages(ours)
    if not mine:
        raise ValueError(f"無法評估：我們的資料夾沒有標了類型的頁 {ours}")
    pool = [x for d in decks(ref) for x in typed_pages(d)]
    rng.shuffle(pool)
    order = []
    while len(order) < n:
        batch = mine[:]
        rng.shuffle(batch)
        order += batch
    pairs = []
    for p, t in order[:n]:
        hit = next((x for x in pool if x[1] == t), None)
        if hit is None:
            raise ValueError(f"無法評估：對照組沒有剩下的 {t} 類頁可以配")
        pool.remove(hit)
        pairs.append((p, hit[0], t))
    return pairs


def run_pair(ours, ref, n, seed, workdir, caller=None, models=None, resize=True, mask=False):
    if n < 8:
        raise ValueError(f"無法評估：配對模式要至少 8 對，現在 {n}")
    rng = random.Random(seed)
    pairs = make_pairs(ours, ref, n, rng)
    os.makedirs(workdir, exist_ok=True)
    rows = []
    for k, (o, r, t) in enumerate(pairs, 1):
        ours_left = rng.random() < 0.5
        left, right = (o, r) if ours_left else (r, o)
        sub = os.path.join(workdir, f"pair{k:02d}")
        os.makedirs(sub, exist_ok=True)
        files = send([copy_as(p, os.path.join(sub, f"{side}{os.path.splitext(p)[1].lower()}"), resize)
                      for side, p in (("left", left), ("right", right))], mask)

        def parse(text):
            j = parse_json(text)
            a = str(j.get("ai", "")).strip().lower()
            if a not in ("left", "right"):
                raise ValueError("ai 要是 left 或 right")
            return {"ai": a, "reason": str(j.get("reason", ""))}

        model, v = ask_one(PAIR_PROMPT, files, caller, models, parse)
        rows.append({"id": f"pair{k:02d}", "type": t, "ours": o, "ref": r, "ours_side": "left" if ours_left else "right",
                     "model": model, "judged": v is not None,
                     "ours_picked": v is not None and v["ai"] == ("left" if ours_left else "right"),
                     **(v or {"ai": "回覆壞掉", "reason": ""})})
    missing = [x["id"] for x in rows if not x["judged"]]
    picked = sum(x["ours_picked"] for x in rows)
    rate = Fraction(picked, len(rows))
    return {"mode": "pair", "seed": seed, "mask_dates": mask, "models": sorted({x["model"] for x in rows}),
            "ours_picked": picked, "pairs": len(rows), "ours_picked_rate": round(float(rate), 3),
            "complete": not missing, "missing": missing, "pass": not missing and pair_verdict(rate),
            "rule": "我們被選成 AI 的比例 <= 5/8，每對都要判到", "items": rows}


def run_both(ours, ref, seed, workdir, caller=None, models=None, resize=True, n=8, mask=False):
    d = run_deck(ours, ref, seed, os.path.join(workdir, "deck"), caller, models, resize, mask=mask)
    p = run_pair(ours, ref, n, seed, os.path.join(workdir, "pair"), caller, models, resize, mask=mask)
    return {"mode": "both", "seed": seed, "mask_dates": mask, "pass": d["pass"] and p["pass"], "deck": d, "pair": p}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--ours", required=True)
    ap.add_argument("--ref", required=True)
    ap.add_argument("--limit", type=int, default=8)
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--model", default=MODELS)
    ap.add_argument("--out")
    ap.add_argument("--mode", choices=("batch", "deck", "pair", "both"), default="batch")
    ap.add_argument("--pairs", type=int, default=8)
    ap.add_argument("--mask-dates", action="store_true", help="兩組每張圖的年份都蓋同樣的灰塊（不適用 batch）")
    a = ap.parse_args(argv)
    m = a.model.split(",")
    with tempfile.TemporaryDirectory() as tmp:
        try:
            if a.mode == "deck":
                out = run_deck(a.ours, a.ref, a.seed, tmp, models=m, mask=a.mask_dates)
            elif a.mode == "pair":
                out = run_pair(a.ours, a.ref, a.pairs, a.seed, tmp, models=m, mask=a.mask_dates)
            elif a.mode == "both":
                out = run_both(a.ours, a.ref, a.seed, tmp, models=m, n=a.pairs, mask=a.mask_dates)
            else:
                out = run(a.ours, a.ref, a.limit, a.seed, tmp, models=m)
        except (RuntimeError, ValueError, subprocess.CalledProcessError) as e:
            print(f"盲測失敗：{e}", file=sys.stderr)
            return 1
    s = json.dumps(out, ensure_ascii=False, indent=2)
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            f.write(s)
    print(s)
    return 0 if out["pass"] else 2


if __name__ == "__main__":
    sys.exit(main())
