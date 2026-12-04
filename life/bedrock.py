"""叫 Bedrock converse。

金鑰不在這個 repo：照 AWS 預設的順序找（環境變數 → ~/.aws → EC2 的 IAM role），要指定 profile 就設 AWS_PROFILE。
這台機器上叫 Bedrock 的程式共用一個節流鎖檔，
兩次請求之間至少隔 GAP 秒（全隊每秒不超過 1 次）。有 aws 指令就用它，沒有就用 boto3。
"""
import fcntl
import json
import os
import shutil
import subprocess
import tempfile
import time

# Haiku 4.5 寫一段旁白或一批事件約 4 秒，Sonnet 5.5 要 15 秒以上（2026-12 實測），現場要快所以預設用 Haiku
MODEL = os.environ.get("LIFE_MODEL", "us.anthropic.claude-haiku-4-5-20251001-v1:0")
REGION = os.environ.get("LIFE_AWS_REGION", "us-west-2")
GAP = max(1.2, float(os.environ.get("BEDROCK_SLOT_GAP", "2.0") or 2.0))
LOCK = os.environ.get("BEDROCK_SLOT_LOCK", "/tmp/hackathon_bedrock_slot.lock")
TIMEOUT = 120

# 這台開發機的金鑰只存在 ~/.aws 的 hackathon profile（沒有 default）。環境裡沒有任何憑證設定時才改用它；
# Docker、EC2 沒有這個 profile，照樣走 AWS 預設順序。
if not any(k in os.environ for k in ("AWS_PROFILE", "AWS_ACCESS_KEY_ID")):
    _creds = os.path.expanduser("~/.aws/credentials")
    if os.path.exists(_creds) and "[hackathon]" in open(_creds, encoding="utf-8").read():
        os.environ["AWS_PROFILE"] = "hackathon"


def take_slot(lock=LOCK, gap=GAP, now=time.time, sleep=time.sleep):
    """排到下一個請求名額才回來；上次請求的時間記在鎖檔裡。"""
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


def _via_cli(req):
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
        json.dump(req, f)
        path = f.name
    try:
        p = subprocess.run(["aws", "bedrock-runtime", "converse", "--region", REGION,
                            "--cli-input-json", f"file://{path}", "--output", "json"],
                           capture_output=True, text=True, timeout=TIMEOUT, stdin=subprocess.DEVNULL)
    finally:
        os.unlink(path)
    if p.returncode != 0:
        raise RuntimeError(p.stderr.strip()[-800:] or "aws 指令失敗")
    return json.loads(p.stdout)


def _via_boto3(req):
    import boto3  # 只有沒裝 aws 指令的機器才需要

    client = boto3.client("bedrock-runtime", region_name=REGION)
    return client.converse(**req)


def converse(system, prompt, max_tokens=800, tries=2, slot=take_slot, send=None, sleep=time.sleep, model_id=None):
    """送一則訊息給模型，回傳文字。被節流會等一下再試一次，其他錯誤直接丟 RuntimeError。"""
    send = send or (_via_cli if shutil.which("aws") else _via_boto3)
    req = {
        "modelId": model_id or MODEL,
        "system": [{"text": system}],
        "messages": [{"role": "user", "content": [{"text": prompt}]}],
        "inferenceConfig": {"maxTokens": max_tokens},
    }
    err = ""
    for i in range(tries):
        slot()
        try:
            resp = send(req)
        except Exception as e:  # noqa: BLE001 — aws 指令和 boto3 的錯誤種類不同，統一包成 RuntimeError
            err = str(e)
            if "Throttl" in err or "TooManyRequests" in err:
                if i + 1 < tries:
                    sleep(5 * (i + 1))
                continue
            raise RuntimeError(err) from e
        return "".join(p.get("text", "") for p in resp["output"]["message"]["content"])
    raise RuntimeError("一直被節流：" + err)
