"""簡報和一頁 PDF 用的裁切副本：從 deck/assets 的原圖在乾淨的邊界裁下，整張放進外框，不再靠 CSS 切。
  uv run --no-project --with pillow python deck/crop.py
demo/cases 原檔不動，Bedrock 快取鍵不變。換了截圖就重看邊界再跑。
"""
from pathlib import Path

from PIL import Image

A = Path(__file__).resolve().parent / "assets"
CUTS = {  # 輸出檔: (原圖, 裁到第幾列，或從第幾列到第幾列)
    "crop_statement.png": ("statement.png", 670),            # 裁掉最下面那行半形括號的 Demo 用虛構圖片
    "crop_home.png": ("e2e_home.png", 830),                   # 五個案例按鈕下面的空白
    "crop_fake_statement_01.png": ("e2e_fake_statement_01.png", 998),  # 三顆打電話按鈕整顆到底
    "crop_scam_chat_01.png": ("e2e_scam_chat_01.png", 1000),
    "crop_fake_statement_01_edit.png": ("e2e_fake_statement_01_edit.png", 740),  # 黃燈三句加改過的 11/5 那筆和整個數字框，框下緣在第 721 列
    "crop_fake_statement_01_top.png": ("e2e_fake_statement_01.png", 533),  # 燈號和三句，看證據之前
    "crop_fake_statement_01_rejudge.png": ("e2e_fake_statement_01_edit.png", (1600, 1755)),  # 按過的按鈕字 1628 到 1650 列，下面沒有再送 AI 那句兩行到 1740 列，1762 列起是錢那行的框
}

for out, (src, h) in CUTS.items():
    im = Image.open(A / src)
    y0, y1 = h if isinstance(h, tuple) else (0, h)
    im.crop((0, y0, im.width, y1)).save(A / out)
    print(out, im.width, h)
