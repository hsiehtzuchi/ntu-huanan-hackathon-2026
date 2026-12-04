"""產生 Demo 用的假對帳單圖（全部虛構，沒有真人資料）。"""
from PIL import Image, ImageDraw, ImageFont

F = "/System/Library/Fonts/STHeiti Medium.ttc"
big, mid, small = (ImageFont.truetype(F, s) for s in (44, 30, 24))
W, H = 900, 760
img = Image.new("RGB", (W, H), "white")
d = ImageDraw.Draw(img)
d.rectangle([0, 0, W, 110], fill="#c62828")
d.text((30, 28), "VIP 飆股帶單群 本月實單對帳", font=big, fill="white")
d.text((30, 140), "本月總報酬 +38.6%   跟單會員 1,288 人", font=mid, fill="#c62828")
head = ["股票", "買進日", "買進價", "賣出日", "賣出價", "損益"]
xs = [30, 170, 330, 470, 630, 770]
rows = [
    ["台積電 2330", "11/05", "1,440", "11/12", "1,485", "+3.1%"],
    ["聯發科 2454", "11/11", "1,240", "11/12", "1,260", "+1.6%"],
    ["台積電 2330", "11/07", "1,455", "11/10", "1,485", "+2.1%"],
]


def table(d, y, rows=rows):
    for x, h in zip(xs, head):
        d.text((x, y), h, font=small, fill="#555")
    for r in rows:
        y += 70
        d.line([30, y - 15, W - 30, y - 15], fill="#eee", width=2)
        for x, v in zip(xs, r):
            d.text((x, y), v, font=small, fill="#c62828" if v.startswith("+") else "#222")


table(d, 210)
d.text((30, 560), "2025 年 11 月  老師精準抓底  每筆都買在最低點", font=mid, fill="#222")
d.text((30, 620), "名額有限  加入 LINE 群組領下一檔飆股", font=mid, fill="#2e7d32")
d.text((30, 700), "（Demo 用虛構圖片）", font=small, fill="#999")
img.save("demo/cases/fake_statement_01.png")
# 只留成交表格：同一張表、只加對帳月份，拿掉所有廣告字，給 src/eval.py 只看關鍵字的對照組
img = Image.new("RGB", (W, 420), "white")
d = ImageDraw.Draw(img)
d.text((30, 30), "2025 年 11 月 成交明細", font=mid, fill="#222")
table(d, 100)
d.text((30, 370), "（Demo 用虛構圖片）", font=small, fill="#999")
img.save("demo/cases/fake_statement_table_01.png")
# 該綠的對帳單：同格式，每筆都在當天高低之間、不靠近最低，給 src/eval.py 量看股價會不會亂抓
ok_rows = [
    ["台積電 2330", "11/05", "1,470", "11/12", "1,475", "+0.3%"],
    ["聯發科 2454", "11/11", "1,255", "11/12", "1,250", "-0.4%"],
    ["台積電 2330", "11/07", "1,460", "11/10", "1,475", "+1.0%"],
]
# 第 2 張該綠的：1 筆剛好買在當天最低（11/05 最低 1,455）、1 筆賣在當天最高（11/17 2454 最高 1,250），其餘在中間；
# 只 1 筆買在低點不算巧合，bottom_luck 要 2 筆才算，所以照樣綠燈
ok2_rows = [
    ["台積電 2330", "11/05", "1,455", "11/10", "1,475", "+1.4%"],
    ["聯發科 2454", "11/14", "1,245", "11/17", "1,250", "+0.4%"],
    ["台積電 2330", "11/20", "1,445", "11/26", "1,435", "-0.7%"],
]
for name, r in (("ok_01", ok_rows), ("ok_02", ok2_rows)):
    img = Image.new("RGB", (W, 420), "white")
    d = ImageDraw.Draw(img)
    d.text((30, 30), "2025 年 11 月 成交明細", font=mid, fill="#222")
    table(d, 100, r)
    d.text((30, 370), "（Demo 用虛構圖片）", font=small, fill="#999")
    img.save(f"demo/cases/fake_statement_{name}.png")
print("ok")
