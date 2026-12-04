"""建 LINE 圖文選單：三格，查一則訊息開教學頁、綁定家人送 postback 拿綁定碼、怎麼用開說明頁含隱私說明。
用法：
  python3 -I tools/line_richmenu.py https://固定網址            只印選單 JSON，不連 LINE
  python3 -I tools/line_richmenu.py https://固定網址 --upload   建選單、上傳圖、設成所有人的預設，三個請求
  python3 -I tools/line_richmenu.py --draw                      重畫 demo/web/richmenu.png，要 Pillow 和 Mac 內建黑體
--upload 讀環境變數 LINE_CHANNEL_ACCESS_TOKEN，只放 Authorization 標頭，不印；LINE_API_BASE、LINE_API_DATA_BASE 給測試換假 API。
真的上傳由總管帶使用者做，建造和測試只打假 API。電腦版 LINE 不顯示圖文選單，手機才看得到。"""
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PNG = ROOT / "demo/web/richmenu.png"
W, H = 2500, 1686
CELL = (833, 834, 833)  # 三格加起來 2500


def menu(base):
    """base 是機器人伺服器的 https 網址；教學頁和說明頁由它出。"""
    if not re.fullmatch(r"https://[A-Za-z0-9.-]+(:[0-9]+)?", base.rstrip("/")):
        raise SystemExit("網址要 https 開頭、只有主機名和埠，例如 https://desk.tail1234.ts.net")
    base = base.rstrip("/")
    acts = [{"type": "postback", "label": "查一則訊息", "data": "action=again", "displayText": "查一則訊息"},
            {"type": "postback", "label": "綁定家人", "data": "action=bind", "displayText": "綁定家人"},
            {"type": "uri", "label": "怎麼用", "uri": f"{base}/how.html"}]
    xs = [sum(CELL[:i]) for i in range(3)]
    return {"size": {"width": W, "height": H}, "selected": True, "name": "防詐小幫手", "chatBarText": "防詐小幫手選單",
            "areas": [{"bounds": {"x": x, "y": 0, "width": w, "height": H}, "action": a} for x, w, a in zip(xs, CELL, acts)]}


def _call(url, token, data, kind):
    req = urllib.request.Request(url, data, {"Content-Type": kind, "Authorization": f"Bearer {token}"}, method="POST")
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read()


def upload(m, png, token, api="https://api.line.me", data_base="https://api-data.line.me"):
    """建選單、上傳圖、設成預設，回選單編號。LINE 回錯時 urllib 丟 HTTPError，訊息本文由呼叫的人印。"""
    rid = json.loads(_call(f"{api}/v2/bot/richmenu", token, json.dumps(m).encode(), "application/json"))["richMenuId"]
    _call(f"{data_base}/v2/bot/richmenu/{rid}/content", token, png, "image/png")
    _call(f"{api}/v2/bot/user/all/richmenu/{rid}", token, b"", "application/json")
    return rid


def draw(out=PNG):
    """照 Apple 設定 App：淺灰底、白色圓角卡、系統藍圖示、黑字。ponytail: 字型寫死 Mac 內建黑體，圖畫好進 git，別台不用重畫。"""
    from PIL import Image, ImageDraw, ImageFont
    font = ImageFont.truetype("/System/Library/Fonts/STHeiti Medium.ttc", 128)
    small = ImageFont.truetype("/System/Library/Fonts/STHeiti Medium.ttc", 72)
    img = Image.new("RGB", (W, H), "#f2f2f7")
    d = ImageDraw.Draw(img)
    blue, soft = "#0066cc", "#636366"
    words = (("查一則訊息", "網址、截圖、話術"), ("綁定家人", "有事通知家人"), ("怎麼用", "還有隱私說明"))
    for i, (big, sub) in enumerate(words):
        x0 = sum(CELL[:i])
        d.rounded_rectangle((x0 + 40, 60, x0 + CELL[i] - 40, H - 60), 64, fill="#ffffff")
        cx, cy = x0 + CELL[i] // 2, 560
        d.ellipse((cx - 230, cy - 230, cx + 230, cy + 230), fill="#e0ecf9")
        if i == 0:  # 放大鏡
            d.ellipse((cx - 110, cy - 120, cx + 70, cy + 60), outline=blue, width=34)
            d.line((cx + 50, cy + 40, cx + 140, cy + 130), fill=blue, width=44)
        elif i == 1:  # 兩個人
            for dx, r in ((-70, 62), (80, 52)):
                d.ellipse((cx + dx - r, cy - 120 - r, cx + dx + r, cy - 120 + r), fill=blue)
                d.pieslice((cx + dx - r * 1.6, cy + 130 - r * 2.6, cx + dx + r * 1.6, cy + 130 + r * 2.6), 180, 360, fill=blue)
        else:  # 問號
            d.text((cx, cy), "?", font=ImageFont.truetype("/System/Library/Fonts/STHeiti Medium.ttc", 300),
                   fill=blue, anchor="mm")
        d.text((cx, 1060), big, font=font, fill="#000000", anchor="mm")
        d.text((cx, 1250), sub, font=small, fill=soft, anchor="mm")
    img.save(out, optimize=True)


if __name__ == "__main__":
    args = sys.argv[1:]
    if args == ["--draw"]:
        draw()
        sys.exit(print(f"畫好 {PNG.relative_to(ROOT)}"))
    if not args or args[0].startswith("--"):
        sys.exit(__doc__)
    m = menu(args[0])
    if "--upload" not in args:
        sys.exit(print(json.dumps(m, ensure_ascii=False, indent=1)))
    token = os.environ.get("LINE_CHANNEL_ACCESS_TOKEN")
    if not token:
        sys.exit("沒有 LINE_CHANNEL_ACCESS_TOKEN，先 source ~/.config/line/hackathon.env，沒上傳")
    try:
        rid = upload(m, PNG.read_bytes(), token, os.environ.get("LINE_API_BASE", "https://api.line.me"),
                     os.environ.get("LINE_API_DATA_BASE", "https://api-data.line.me"))
    except urllib.error.HTTPError as e:  # 印 LINE 回的錯誤本文，不印權杖
        sys.exit(f"LINE 回 {e.code}：{e.read().decode(errors='replace')[:500]}")
    print(f"圖文選單上傳好了，設成所有人的預設：{rid}")
