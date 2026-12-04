"""截圖或對話裡的網址，比對 165 公布、遭停止解析的涉詐網站名單（離線快照，斷網照跑）。

命中：網址本身或它的上層網域在名單裡（名單有 web.x.tw，a.web.x.tw 也算；x.tw 不算）。
沒命中只寫沒查到：名單只收已經被停掉的，不在名單不代表沒問題。
"""
import json
import re
import unicodedata
from functools import cache
from pathlib import Path

DIR = Path(__file__).resolve().parent.parent / "demo" / "fixtures" / "165"
LIST, META = DIR / "domains.txt", DIR / "meta.json"
# ponytail: 只認英數網域加 2 字以上英文結尾；中文網域、IP、短網址展開都不讀，要讀再加
DOMAIN = re.compile(r"(?<![a-z0-9.-])(?:https?://)?((?:[a-z0-9-]+\.)+[a-z]{2,})(?![a-z0-9-]|\.[a-z0-9])", re.I | re.A)


def norm(d):
    d = d.strip().lower().lstrip("?*. ").rstrip(".")
    d = d[4:] if d.startswith("www.") else d
    return d if DOMAIN.fullmatch(d) else ""


def domains_in(text):
    text = unicodedata.normalize("NFKC", text)  # 全形句點和全形英數換成半形，詐騙訊息常這樣躲過濾
    return list(dict.fromkeys(norm(m) for m in DOMAIN.findall(text) if norm(m)))


@cache
def load():
    return frozenset(LIST.read_text(encoding="utf-8").split())


def _listed(d, names):
    """名單裡對到的那個網域（本身或上層），沒有回 None。"""
    parts = d.split(".")
    return next((u for u in (".".join(parts[i:]) for i in range(len(parts) - 1)) if u in names), None)


def check(text):
    """文字裡沒有網址回 None；有就回 checked、hits 和名單的月份、筆數。"""
    got = domains_in(text)
    if not got:
        return None
    names, meta = load(), json.loads(META.read_text(encoding="utf-8"))
    found = {d: _listed(d, names) for d in got}
    return {"checked": got, "hits": [d for d in got if found[d]], "listed": [found[d] for d in got if found[d]],
            "months": meta["months"], "domains": meta["domains"], "downloaded": meta["downloaded"]}
