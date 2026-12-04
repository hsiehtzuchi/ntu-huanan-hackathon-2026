"""用 Bedrock 的 Stability 模型生一張圖，叫之前先排全機共用的請求名額（全隊每秒不超過 1 次）。

  python3 -I tools/bedrock_image.py --prompt "..." --out work/x.png [--ratio 16:9] [--seed 42]
      [--negative "text, watermark"] [--model stability.sd3-5-large-v1:0]

尺寸用長寬比給（Stability 在 Bedrock 只收 aspect_ratio，不收像素）；16:9 約 1344x768。
只用 us-west-2。提示詞不能放個資、真人臉部描述對到特定人、客戶或交易資料。
"""
import argparse
import base64
import json
import os
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bedrock_ask import take_slot  # noqa: E402

DEFAULT_MODEL = "stability.stable-image-ultra-v1:1"
REGION = "us-west-2"
RATIOS = ("16:9", "1:1", "21:9", "2:3", "3:2", "4:5", "5:4", "9:16", "9:21")


def build_body(prompt: str, ratio: str = "16:9", seed: int = 0, negative: str = "") -> dict:
    if ratio not in RATIOS:
        raise ValueError(f"長寬比只能是 {', '.join(RATIOS)}")
    body = {"prompt": prompt, "aspect_ratio": ratio, "seed": seed, "output_format": "png"}
    if negative:
        body["negative_prompt"] = negative
    return body


def generate(prompt: str, out: str, ratio: str = "16:9", seed: int = 0, negative: str = "",
             model: str = DEFAULT_MODEL, run=subprocess.run, slot=take_slot) -> str:
    tmp = tempfile.mkdtemp(prefix="bedrock_image_")
    req, resp = os.path.join(tmp, "req.json"), os.path.join(tmp, "resp.json")
    try:
        with open(req, "w", encoding="utf-8") as f:
            json.dump(build_body(prompt, ratio, seed, negative), f, ensure_ascii=False)
        slot()
        p = run(["aws", "bedrock-runtime", "invoke-model", "--profile", "hackathon",
                 "--region", REGION, "--model-id", model, "--content-type", "application/json",
                 "--accept", "application/json", "--cli-read-timeout", "300",
                 "--body", f"fileb://{req}", resp], capture_output=True, text=True)
        if p.returncode != 0:
            raise RuntimeError(p.stderr.strip()[-800:])
        with open(resp, encoding="utf-8") as f:
            data = json.load(f)
        imgs = data.get("images") or [None]
        if not isinstance(imgs[0], str) or not imgs[0]:
            raise RuntimeError(f"沒有圖：{data.get('finish_reasons')}")
        try:
            raw = base64.b64decode(imgs[0], validate=True)
        except ValueError as e:
            raise RuntimeError(f"圖片編碼壞掉：{e}") from e
        part = out + ".part"
        with open(part, "wb") as f:
            f.write(raw)
        os.replace(part, out)  # 寫完才換，失敗時舊檔不會被清空
        return out
    finally:
        for x in (req, resp):
            if os.path.exists(x):
                os.unlink(x)
        os.rmdir(tmp)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--prompt", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--ratio", default="16:9")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--negative", default="")
    ap.add_argument("--model", default=DEFAULT_MODEL)
    a = ap.parse_args(argv)
    try:
        generate(a.prompt, a.out, a.ratio, a.seed, a.negative, a.model)
    except (RuntimeError, ValueError) as e:
        print(f"生圖失敗：{e}", file=sys.stderr)
        return 1
    print(a.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
