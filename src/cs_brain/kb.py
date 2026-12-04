"""客服大腦的知識庫：建庫（切段、每段三百字內、帶來源網址和抓取日期）和本機檢索（單字加兩字一組的 BM25）。

  python3 -I src/cs_brain/kb.py build     重建 demo/cs_kb/kb.json，可以重跑
  python3 -I src/cs_brain/kb.py search 被騙了怎麼辦

兩種來源檔：
- demo/cs_kb/src/*.md 手寫整理：開頭幾行 title、url、fetched，之後每個 ## 標題一段；段落第一行可以寫 url: 蓋掉整份的網址。
- kb/k_*.md 研究工人抓的公開網頁原文（work/研究/R6_kb_raw 的複本，c_ 開頭的對手頁不收）：--- 包起來的
  來源網址、抓取日期；建庫時拿掉圖片、連結網址和選單短行，重複的行只留一次，標題切段。
"""
import json
import math
import re
import sys
import unicodedata
from collections import Counter
from functools import cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = [ROOT / "demo" / "cs_kb" / "src", ROOT / "kb"]
OUT = ROOT / "demo" / "cs_kb" / "kb.json"
HEAD = re.compile(r"^(title|url|fetched|note|來源網址|抓取日期|抓取方式|備註):\s*(.+)$")
KEY = {"來源網址": "url", "抓取日期": "fetched"}
TITLES = {"k_165home": "165 全民防騙網", "k_3434": "證券商業同業公會 非法業者警示", "k_dash_method": "165 打詐儀錶板 詐騙手法",
          "k_dashboard": "165 打詐儀錶板", "k_datagov_160055": "政府資料開放平臺 165 反詐騙資料集",
          "k_datagov_78432": "政府資料開放平臺 78432 資料集", "k_hncb_antifraud": "華南銀行信用卡防範詐騙專區",
          "k_hnfhc_6no": "華南銀行六不原則", "k_moneywise": "金管會金融智慧網 防詐騙專區",
          "k_sfb_legal": "金管會證期局 合法業者查詢", "k_sitca": "投信投顧公會 非法業者警示"}
MAX_LEN = 300
MIN_CJK = 6  # 中文字少於這麼多的行當選單丟掉，有編號的清單項目例外；ponytail: 字數判斷，網站改版選單變長再加 DROP_LINE
IMG = re.compile(r"!\[[^\]]*\]\([^)]*\)")
LINK = re.compile(r"\[([^\]]*)\]\(([^)\s]*)[^)]*\)")
IMG_HEAD = re.compile(r"^!\[[^\]]*\]\([^)]*\)\s*([^\s\[!]{2,15})$")  # 165 儀錶板：圖片後面接類別名當標題
NAV = re.compile(r"^[-*+\s]*\[[^\]]{0,12}\]\([^)]*\)\s*$")  # 整行只有一個短連結的是選單
GO = re.compile(r"^\[前往[^\]]*\]\((https?://[^)\s]+)[^)]*\)$")  # 類別底下的前往防詐秘笈，當這段的網址
# 網頁上跟防詐無關的區塊（利率表、試算、留言串、選單、統計圖）和雜行，整段或整行不收
DROP_TITLE = re.compile(r"試算|匯率|利率|條塊|語音操作|^回應$|友站|謹慎理財|預防宣導|月統計|各縣市|打詐成效|每十萬人|^首頁$|內容區|行動選單|新聞快訊|檔案下載|宣導素材")
DROP_LINE = re.compile(r"^\S{2,10}(專區|下載區|瀏覽|資料集)$|經理人之設置|政策、聲明及宣言|下載連結|Cookie|隱私權保護|往左捲動|跳到主要|進入內容|中央內容|請選擇類型")
K1, B = 1.2, 0.75
# 問句的虛字和每頁都有的行名，不算查不查得到（評審第 5 輪：忘記網銀密碼靠怎麼辦對到綁定碼過期了怎麼辦）；排序照樣算
QWORDS = set("怎麼 麼辦 什麼 麼時 時候 要怎 可以 是什 會不 不會 我的 我要 有哪 哪些 了怎 一下 怎樣 如何 請問 我想 想要 要去 去哪 哪裡 華南 南的 銀行 行的".split())


def cjk(t):
    return len(re.findall(r"[一-鿿]", t))


def clean(line):
    """一行 markdown 變成純文字：拿掉圖片、連結只留字、拿掉網址、表格線、清單符號和 HTML。"""
    t = LINK.sub(r"\1", IMG.sub("", line))
    t = re.sub(r"<[^>]+>|https?://\S+|[*_`>|#]+|\]\(", " ", t)
    t = re.sub(r"\\(.)", r"\1", t)
    t = re.sub(r"^\s*([-+]|\d+[.、])\s+", "", t)
    return re.sub(r"\s+", " ", t).strip(" -")


def chunks(text, n=MAX_LEN):
    """切在 n 字內的句號；一句就超過的硬切。"""
    out, cur = [], ""
    for sent in re.findall(r"[^。！？]+[。！？]?", text):
        for piece in (sent[i:i + n] for i in range(0, len(sent), n)):
            if len(cur) + len(piece) > n:
                out.append(cur)
                cur = ""
            cur += piece
    return [x for x in out + [cur] if x.strip()]


def keep(raw_line, text):
    """網頁的一行留不留：選單連結、雜行不留；短行只留有編號的清單項目，像 165 話術清單的 2、賭石直播。"""
    if NAV.match(raw_line) or DROP_LINE.search(text):
        return False
    return cjk(text) >= MIN_CJK or (cjk(text) >= 2 and re.match(r"^\s*\d+[、.]", raw_line) is not None)


def parse_raw(lines, name):
    """研究工人抓的網頁：標題或圖片後接類別名開新段，前往防詐秘笈當這段網址，重複的行只留一次。"""
    segs, cur, seen = [], None, set()
    for line in lines:
        s = line.strip()
        h = re.match(r"^#+\s+(.*)", s) or IMG_HEAD.match(s)
        if h and cjk(clean(h[1])) >= 2:
            cur = {"title": clean(h[1]), "lines": [], "url": None}
            cur["drop"] = bool(DROP_TITLE.search(cur["title"]))
            segs.append(cur)
        elif (go := GO.match(s)) and cur is not None and not cur["lines"]:
            cur["url"] = go[1]
        elif (c := clean(s)) not in seen and keep(s, c):
            seen.add(c)
            if cur is None:
                cur = {"title": TITLES.get(name, name), "lines": [], "url": None}
                segs.append(cur)
            cur["lines"].append(c if re.search(r"[。！？；：]$", c) else c + "。")  # 清單一項一行，接起來要斷句
    return segs


def parse_plain(lines, meta):
    """手寫整理：開頭 title、url、fetched，每個 ## 一段，段落第一行 url: 蓋掉整份的網址。"""
    segs, cur = [], None
    for line in lines:
        m = HEAD.match(line.strip())
        if line.startswith("## "):
            cur = {"title": line[3:].strip(), "lines": [], "url": None}
            segs.append(cur)
        elif m and cur is None:
            meta[m[1]] = m[2].strip()
        elif m and m[1] == "url" and not cur["lines"]:
            cur["url"] = m[2].strip()
        elif cur is not None and line.strip():
            cur["lines"].append(line.strip())
    return segs


def parse(text, name):
    """一份 md 切成段，每段三百字內；沒有 url 或 fetched 的整份不收，免得出現沒出處的回答。"""
    lines, meta = text.splitlines(), {}
    if text.lstrip().startswith("---"):  # --- 檔頭 ---
        end = lines.index("---", 1)
        meta = {KEY.get(m[1], m[1]): m[2].strip() for m in map(HEAD.match, lines[1:end]) if m}
        segs = parse_raw(lines[end + 1:], name)
    else:
        segs = parse_plain(lines, meta)
    if not (meta.get("url") and meta.get("fetched")):
        return []
    doc = meta.get("title") or TITLES.get(name, name)
    return [{"id": f"{name}#{i}.{j}", "doc": doc, "title": s["title"], "text": t,
             "url": s["url"] or meta["url"], "fetched": meta["fetched"]}
            for i, s in enumerate(segs, 1) if s["lines"] and not s.get("drop")
            for j, t in enumerate(chunks("".join(s["lines"])), 1)]


def build(src=SRC, out=OUT):
    segs = [s for d in src if Path(d).is_dir() for f in sorted(Path(d).glob("*.md")) if not f.name.startswith("c_")
            for s in parse(f.read_text(encoding="utf-8"), f.stem)]
    Path(out).write_text(json.dumps(segs, ensure_ascii=False, indent=1), encoding="utf-8")
    load.cache_clear()
    return segs


def grams(t):
    """中文單字加兩字一組，英數整個字；全形半形先統一。"""
    t = unicodedata.normalize("NFKC", t).lower()
    out = re.findall(r"[a-z0-9]+", t)
    for run in re.findall(r"[一-鿿]+", t):
        out += list(run) + [run[i:i + 2] for i in range(len(run) - 1)]
    return out


@cache
def load(path=OUT):
    segs = json.loads(Path(path).read_text(encoding="utf-8"))
    docs = [Counter(grams(s["title"] * 2 + s["text"])) for s in segs]  # 標題算兩次，問句常常就是標題
    df = Counter(g for d in docs for g in d)
    avg = sum(sum(d.values()) for d in docs) / max(len(docs), 1)
    return segs, docs, df, avg


def urls(path=OUT):
    """知識庫裡所有的來源網址，模型回答裡的網址要在這裡面。"""
    return {s["url"] for s in load(path)[0]}


def search(q, k=3, path=OUT):
    """回分數由高到低的前 k 段，每段多 score（單字加兩字一組，拿來排）和 match（只算兩字一組，拿來判斷查不查得到：
    單字太容易對到，閒聊也會有分）。ponytail: 全掃一遍，幾千段內都在毫秒級，再大才建倒排索引。"""
    segs, docs, df, avg = load(path)
    n, qg = len(segs), set(grams(q))
    scored = []
    for s, d in zip(segs, docs):
        L = sum(d.values())
        part = {g: math.log(1 + (n - df[g] + .5) / (df[g] + .5)) * d[g] * (K1 + 1) / (d[g] + K1 * (1 - B + B * L / avg))
                for g in qg if g in d}
        if part:
            scored.append({**s, "score": round(sum(part.values()), 3),
                           "match": round(sum(v for g, v in part.items() if len(g) > 1 and g not in QWORDS), 3)})
    return sorted(scored, key=lambda s: -s["score"])[:k]


if __name__ == "__main__":
    if sys.argv[1:2] == ["build"]:
        print(f"建好 {len(build())} 段 → {OUT.relative_to(ROOT)}")
    elif sys.argv[1:2] == ["search"]:
        for s in search(" ".join(sys.argv[2:])):
            print(s["score"], s["title"], s["url"])
