"""群組紅燈第一則的陰陽怪氣版：把本機算好的證據交給 Bedrock，寫一句 Lv1 微陰回給貼假對帳單的老師。

送出去的只有本機判斷完的事實：日期、股名、宣稱價、當天最低或最高價，或是 165 名單上命中的網域。
群組原訊息、圖片、誰貼的都不送。寫法照 yinyang-guaiqi skill 的 Lv1：字面禮貌、截圖給別人看也挑不出毛病、貼著數字打。
模型回的句子要過 ok()：數字只能是事實裡的、宣稱價和當天價都要在、沒有網址、不罵人；不過就退回固定句。
LINE_SASS=0 關掉；OFFLINE=1 或 FRAUD_OFFLINE=1 只讀快取 demo/cache/sass，沒有就退回固定句；模型 SASS_WAIT 秒沒回也退回。
"""
import logging
import os
import re
import threading
import unicodedata
from pathlib import Path

from line_bot.check_page import NAME, day, fmt

ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / "demo" / "cache" / "sass"
SASS_WAIT = 5  # 群組回覆權杖一分鐘內有效，紅燈要快；模型 5 秒沒回就用固定句
MAX_LEN = 90
log = logging.getLogger("line_bot")

# 濃縮自 ~/Programming/skills/skills/yinyang-guaiqi/SKILL.md 的 Lv1 微陰、台灣口吻和界線，加上這個產品自己的規矩
SYSTEM = """你是 LINE 群組裡的防詐小幫手。有人在投資群組貼了對不起來的對帳單或涉詐網址，你要回他一句陰陽怪氣的話，讓群組裡的長輩看出破綻。
寫法是 Lv1 微陰：字面完全禮貌、甚至很客氣，就算被截圖給第三者看，也只讀得到禮貌；懂的人一看就知道對不起來。
- 貼著事實段的數字打：宣稱價和當天最低或最高價兩個數字都要寫進去，數字照抄，不要換算、不要四捨五入、不要自己編別的數字。
- 當天的價要寫成「最低 X」或「最高 X」，緊接在最低、最高後面，不要把對帳單寫的價放在最低、最高後面。
- 用一招就好，從這幾招挑：過度客氣、假裝虛心請教、過度精確、假關心、捧殺。請教句最好，讓對方自己去解釋。
- 台灣口吻，可以用「～」「呢」「喔」點一次；不用表情符號，不用對岸網路用語。
- 不帶髒字，不罵人，不說對方是騙子、詐騙集團，不酸外貌、年齡、身分，只講這筆數字或這個網址。
- 不寫網址以外的連結，不寫電話，不叫人匯款或點連結。
- 一到兩句，60 字內。只輸出那句話本身，不要引號、不要解釋招式。"""

# 12/04 審查：沒寫 http 的網域也擋，網址紅燈只准命中的那個（ok() 先把它拿掉才比）
BANNED = re.compile(r"騙子|騙人|詐騙集團|詐團|白癡|白痴|智障|笨蛋|垃圾|去死|靠北|https?://|www\.|[A-Za-z0-9-]+\.[A-Za-z]{2,}|\d{2,4}-\d{3,4}-?\d{3,4}")


def enabled():
    return os.environ.get("LINE_SASS") != "0"


def facts(case):
    """紅燈 case → 送模型的事實段，只有本機算好的數字和命中的網域；沒有可講的就回 None。"""
    bad = next((t for t in case.get("trades") or [] if t.get("ok") is False), None)
    if bad:
        low = bad["price"] < bad["low"]
        side = "買進" if bad["side"] == "buy" else "賣出"
        at = bad["low"] if low else bad["high"]
        return {"kind": "trade", "need": [fmt(bad["price"]), fmt(at)], "price": float(bad["price"]), "at": float(at),
                "edge": "最低" if low else "最高",
                "text": (f"種類：對帳單成交價在當天買賣不到\n日期：{day(bad['date'])}\n股票：{NAME.get(bad['code'], bad['code'])}\n"
                         f"對帳單寫：用 {fmt(bad['price'])} {side}\n證交所當天{'最低' if low else '最高'}：{fmt(bad['low'] if low else bad['high'])}")}
    hits = (case.get("sites") or {}).get("hits")
    if hits:
        return {"kind": "site", "need": [hits[0]],
                "text": f"種類：訊息裡的網址在 165 公布的涉詐網站名單上\n網址：{hits[0]}"}
    return None


NUM = r"\d+(?:\.\d+)?"


def _plain(s):
    return re.sub(r"(?<=\d),(?=\d)", "", unicodedata.normalize("NFKC", s))


def _nums(s):
    """整串數字當一個數比，1,085.5 是 1085.5，不拆成 1085 和 5；11/5 是 11 和 5。"""
    return [float(x) for x in re.findall(NUM, _plain(s))]


def clean(text):
    """去掉頭尾引號和換行；全形標點照留，NFKC 只用在 _nums 比數字。"""
    return " ".join((text or "").strip().strip("「」\"'“”").split())


def ok(reply, f):
    """模型那句能不能用：長度、沒網址電話髒字、每個數都出自事實段、該有的數或網域都在；
    對帳單那種還要「最低」「最高」後面緊接的數就是當天價，宣稱價和當天價對調就不收。"""
    t = clean(reply)
    if not 8 <= len(t) <= MAX_LEN:
        return False
    body = t.replace(f["need"][0], "") if f["kind"] == "site" else t  # 網域本身可能帶數字和 www
    if BANNED.search(body):
        return False
    got, pool = _nums(body), _nums(f["text"])
    if not all(n in pool for n in got):
        return False
    if f["kind"] == "site":
        return f["need"][0] in t
    if f["price"] not in got or f["at"] not in got:
        return False
    after = [float(m) for m in re.findall(r"(?:最低|最高)\D{0,6}?(" + NUM + ")", _plain(t))]
    edge = [float(m) for m in re.findall(f["edge"] + r"\D{0,6}?(" + NUM + ")", _plain(t))]
    return bool(edge) and all(n == f["at"] for n in after)


def _ask(f, call, cache_dir):
    from cs_brain import brain  # 第一次紅燈才載入，不拖慢開機；brain 管全機節流、快取和離線
    return brain.cached_ask(SYSTEM, f"<事實>\n{f['text']}\n</事實>", call or brain.bedrock, cache_dir,
                            ok=lambda x: ok(x, f))


def say(case, fallback, call=None, wait=SASS_WAIT, cache_dir=CACHE):
    """回群組紅燈第一則：模型那句過得了 ok() 就用，不然回 fallback。log 只記 sass=來源，不記內容。"""
    f = facts(case) if enabled() else None
    if not f:
        log.info("sass=%s", "off" if not enabled() else "none")
        return fallback
    box = {}

    def run():
        try:
            box["r"] = _ask(f, call, cache_dir)
        except Exception as e:  # noqa: BLE001 離線沒快取、逾時、沒金鑰都一樣退回固定句
            box["e"] = type(e).__name__

    th = threading.Thread(target=run, daemon=True)
    th.start()
    th.join(wait)
    if "r" not in box:
        log.info("sass=%s", "error" if "e" in box else "timeout")
        return fallback
    text, via = box["r"]
    if not ok(text, f):
        log.info("sass=drop")
        return fallback
    log.info("sass=%s", via)
    return clean(text)
