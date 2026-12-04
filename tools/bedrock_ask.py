"""打一次 Bedrock converse，全機共用節流，兩次請求之間至少隔 GAP 秒（全隊每秒不超過 1 次）。

  python3 -I tools/bedrock_ask.py --prompt-file p.md [--attach a.md b.png ...] [--out r.md]
      [--model us.openai.gpt-6.2-sol] [--system s.md] [--max-tokens 4000]
  python3 -I tools/bedrock_ask.py --slot      只排一個請求名額就結束（給直接叫 aws 的腳本用）

文字附件直接接在提示後面，png/jpg/webp 附件當圖片送。用 aws CLI 叫，不需要 boto3。
"""
import argparse
import base64
import fcntl
import json
import os
import subprocess
import sys
import tempfile
import time

# 大批評測可設 BEDROCK_SLOT_GAP 拉長間隔，最少 1.2 秒
GAP = max(1.2, float(os.environ.get("BEDROCK_SLOT_GAP", "2.0") or 2.0))  # 預設 2 秒：Claude 工人自己也在打，腳本只能用一半額度
LOCK = os.environ.get("BEDROCK_SLOT_LOCK", "/tmp/hackathon_bedrock_slot.lock")
IMAGE = {".png": "png", ".jpg": "jpeg", ".jpeg": "jpeg", ".webp": "webp"}


def take_slot(lock=LOCK, gap=GAP, now=time.time, sleep=time.sleep):
    """拿到下一個請求名額才回來；上次請求時間記在鎖檔裡。"""
    with open(lock, "a+") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        f.seek(0)
        try:
            last = float(f.read().strip() or 0)
        except ValueError:
            last = 0.0
        wait = last + gap - now()
        if wait > 0:
            sleep(wait)
        f.seek(0)
        f.truncate()
        f.write(repr(now()))
        f.flush()


def build_content(prompt, attach):
    blocks = [{"text": prompt}]
    for path in attach:
        ext = os.path.splitext(path)[1].lower()
        if ext in IMAGE:
            with open(path, "rb") as f:
                data = base64.b64encode(f.read()).decode()
            blocks.append({"text": f"[圖片 {os.path.basename(path)}]"})
            blocks.append({"image": {"format": IMAGE[ext], "source": {"bytes": data}}})
        else:
            with open(path, encoding="utf-8", errors="replace") as f:
                blocks.append({"text": f"\n\n===== 附件 {path} =====\n{f.read()}"})
    return blocks


def build_request(model, prompt, attach, system=None, max_tokens=4000):
    req = {
        "modelId": model,
        "messages": [{"role": "user", "content": build_content(prompt, attach)}],
        "inferenceConfig": {"maxTokens": max_tokens},
    }
    if system:
        req["system"] = [{"text": system}]
    return req


def reply_text(resp):
    parts = resp["output"]["message"]["content"]
    return "".join(p.get("text", "") for p in parts)


# 12/02 實測：us.openai.gpt-6.2-sol 從 us-west-2 叫有時報 private marketplace 不符，從 us-east-1 叫得通
REGIONS = ("us-east-1", "us-west-2")


def call(req, tries=2, run=subprocess.run, slot=take_slot, sleep=time.sleep):
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
        json.dump(req, f)
        path = f.name
    try:
        err = ""
        for i in range(tries):
            region = REGIONS[i % len(REGIONS)]
            slot()
            p = run(["aws", "bedrock-runtime", "converse", "--profile", "hackathon",
                     "--region", region, "--cli-input-json", f"file://{path}",
                     "--cli-read-timeout", "600", "--output", "json"],
                    capture_output=True, text=True)
            if p.returncode == 0:
                return reply_text(json.loads(p.stdout))
            err = p.stderr.strip()[-800:]
            if "Throttling" in err or "TooManyRequests" in err:
                sleep(5 * (i + 1))
                continue
            if "marketplace" in err:
                continue
            raise RuntimeError(err)
        raise RuntimeError("試了幾次都不行：" + err)
    finally:
        os.unlink(path)


SKIP = os.environ.get("BEDROCK_SKIP_FILE", "/tmp/hackathon_bedrock_skip.json")
SKIP_SECONDS = 1800  # 被 marketplace 擋的模型 30 分鐘內不再試：失敗的請求也算進全隊請求量


def skipped(skip_file=SKIP, now=time.time):
    try:
        with open(skip_file) as f:
            d = json.load(f)
    except (OSError, ValueError):
        return {}
    return {m: t for m, t in d.items() if isinstance(t, (int, float)) and now() - t < SKIP_SECONDS} if isinstance(d, dict) else {}


def mark_skip(model, skip_file=SKIP, now=time.time):
    d = skipped(skip_file, now)
    d[model] = now()
    with open(skip_file, "w") as f:
        json.dump(d, f)


def ask(models, prompt, attach, system=None, max_tokens=4000, caller=None, skip_file=SKIP):
    """依序試每個模型；遇到 marketplace 擋就記下來換下一個，回傳（模型, 回答）。"""
    caller = caller or call
    last = None
    skip = skipped(skip_file)
    todo = [m for m in models if m not in skip] or models[-1:]
    for m in todo:
        try:
            return m, caller(build_request(m, prompt, attach, system, max_tokens))
        except RuntimeError as e:
            last = e
            if "marketplace" not in str(e) and "試了幾次" not in str(e):
                raise
            mark_skip(m, skip_file)
    raise last


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--slot", action="store_true")
    ap.add_argument("--prompt-file")
    ap.add_argument("--attach", nargs="*", default=[])
    ap.add_argument("--out")
    # 12/02 02:2x 實測 gpt-6.2-sol 一陣子全被 marketplace 擋，gpt-6.1-sol 叫得通，所以排第二順位
    ap.add_argument("--model", default="us.openai.gpt-6.2-sol,us.openai.gpt-6.1-sol")
    ap.add_argument("--system")
    ap.add_argument("--max-tokens", type=int, default=4000)
    a = ap.parse_args(argv)
    if a.slot:
        take_slot()
        return 0
    if not a.prompt_file:
        ap.error("要給 --prompt-file 或 --slot")
    with open(a.prompt_file, encoding="utf-8") as f:
        prompt = f.read()
    system = open(a.system, encoding="utf-8").read() if a.system else None
    try:
        model, text = ask(a.model.split(","), prompt, a.attach, system, a.max_tokens)
    except RuntimeError as e:
        print(f"Bedrock 失敗：{e}", file=sys.stderr)
        return 1
    print(f"模型：{model}", file=sys.stderr)
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            f.write(text)
    else:
        print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
