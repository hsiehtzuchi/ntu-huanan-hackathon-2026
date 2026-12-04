"""唯一叫 Bedrock 的地方：查快取 → 沒命中才排全機節流名額叫 → 寫快取。

FRAUD_OFFLINE 沒設：先查快取，沒命中才叫；=1：只查快取，沒命中報錯不連網；=refresh：重叫並覆寫。
快取 demo/cache/bedrock/<sha256>.json；只送 demo/cases 底下的假資料，其他路徑一律拒絕。
"""
import hashlib
import json
import os
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CASES = ROOT / "demo" / "cases"
CACHE = ROOT / "demo" / "cache" / "bedrock"
MODEL = "us.anthropic.claude-sonnet-5-5"
IMAGE = {".png", ".jpg", ".jpeg", ".webp"}

sys.path.insert(0, str(ROOT / "tools"))
import bedrock_ask  # noqa: E402  take_slot 節流和 aws CLI 呼叫都在這裡
from mask import mask  # noqa: E402


class OfflineMiss(RuntimeError):
    pass


def _case_file(f):
    p = Path(f).resolve()
    if not p.is_relative_to(CASES.resolve()):
        raise ValueError(f"只送 demo/cases 裡的假資料，拒絕：{Path(f).name}")
    return p


def cache_key(model, system, prompt, files):
    h = hashlib.sha256()
    for part in (model, system or "", prompt, *(hashlib.sha256(Path(f).read_bytes()).hexdigest() for f in files)):
        h.update(part.encode() + b"\0")
    return h.hexdigest()


def _request(model, system, prompt, files, max_tokens):
    # 文字檔內容先遮個資再接在提示後面（只帶檔名，不帶本機路徑）；圖片交給 bedrock_ask 當附件
    text = prompt + "".join(f"\n\n===== {p.name} =====\n{mask(p.read_text(encoding='utf-8'))}"
                            for p in files if p.suffix.lower() not in IMAGE)
    images = [str(p) for p in files if p.suffix.lower() in IMAGE]
    return bedrock_ask.build_request(model, text, images, system, max_tokens)


def ask(prompt, files=(), system=None, model=MODEL, max_tokens=2000, cache_dir=None, call=None):
    """回傳 {text, key, cached}。call 預設是 bedrock_ask.call（裡面先 take_slot）。"""
    mode = os.environ.get("FRAUD_OFFLINE", "")
    if mode not in ("", "1", "refresh"):
        raise ValueError(f"FRAUD_OFFLINE 只能是空、1 或 refresh，現在是 {mode}")
    files = [_case_file(f) for f in files]
    key = cache_key(model, system, prompt, files)
    path = Path(cache_dir or CACHE) / f"{key}.json"
    if mode != "refresh" and path.exists():
        return {"text": json.loads(path.read_text(encoding="utf-8"))["text"], "key": key, "cached": True}
    if mode == "1":
        raise OfflineMiss(f"離線模式沒有這筆快取：{key[:12]}（{', '.join(p.name for p in files)}）")
    text = (call or bedrock_ask.call)(_request(model, system, prompt, files, max_tokens))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"text": text, "model": model, "time": datetime.now().isoformat(timespec="seconds"),
                                "files": [p.name for p in files]}, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"text": text, "key": key, "cached": False}
