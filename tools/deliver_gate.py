#!/usr/bin/env python3
"""交件關卡：交給使用者或對外發布前，成品一律先跑這個；有 FAIL 就不算完成
（奶娃專案 2026-10-14 的 reel_gate 改成通用版）。

  python3 -I tools/deliver_gate.py <檔> [<檔> ...]

設定在 tools/deliver_gate.json：
  max_mb       檔案大小上限
  text_ext     哪些副檔名當文字檔檢查
  forbidden    文字檔裡出現就 FAIL（不分大小寫），例如 TODO、待補、沒填的 {{佔位}}
  warn         出現就 WARN，例如替使用者寫的字不准有引號
  forbidden_regex / warn_regex   同上，用 Python regex
  checks       額外指令：{"ext": ".py", "cmd": ["python3", "-m", "py_compile", "{file}"]}，結束碼不是 0 就 FAIL
隱私黑名單（2026-10-14）：每個檔都用 tools/blocklist_scan.py 掃 .personal-blocklist（和 ~/.personal-blocklist），
  出現任何一條就 FAIL，只報「第幾條 第幾行」、不印出字串；找不到黑名單、檔的內容沒掃到（PDF 讀不出字、不認得的二進位檔）
  也 FAIL；黑名單是空的給 WARN。禁字那一行有黑名單的字也不印。這條不准拿掉、不准改成 WARN（details/rules.md「隱私黑名單」）。
每個檔記一行到 logs/deliver_gate.tsv（Stop hook 用它判斷這個 session 改過的成品有沒有跑過關卡）。
結束碼：有 FAIL＝1，否則 0。WARN 要照實告訴使用者。
"""
import datetime, json, os, re, subprocess, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # -I 不會自己加，blocklist_scan 在同一層
import blocklist_scan

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CFG = os.path.join(ROOT, "tools/deliver_gate.json")
LOG = os.path.join(ROOT, "logs/deliver_gate.tsv")


def load_cfg():
    try:
        return json.load(open(CFG, encoding="utf-8"))
    except (OSError, ValueError) as e:
        print(f"讀不到 {CFG}：{e}；只做基本檢查", file=sys.stderr)
        return {}


def find_lines(text, needle, regex=False, blocklist=None):
    hits = []
    for n, line in enumerate(text.splitlines(), 1):
        if (re.search(needle, line) if regex else needle.lower() in line.lower()):
            hits.append(f"{n}: {blocklist_scan.safe(line.strip()[:80], blocklist)}")
    return hits


def check(path, c, blocklist):
    fails, warns = [], []
    if not os.path.isfile(path):
        return ["檔案不存在"], warns
    if blocklist is None:
        fails.append("找不到 .personal-blocklist：隱私沒掃（沒有要擋的字也要建一份只有註解的）")
    else:
        hits, note = blocklist_scan.scan_path(path, os.path.relpath(path, ROOT), blocklist)
        fails += [f"隱私黑名單 {h}" for h in hits[:10]]
        if note:
            fails.append(f"隱私黑名單：{note}。換成能掃的格式，或請使用者自己確認")
        if not blocklist:
            warns.append("隱私黑名單是空的（0 條）：把本名、email、帳號、家人伴侶的名字寫進 .personal-blocklist")
    size = os.path.getsize(path)
    if size == 0:
        fails.append("檔案是空的")
    if size > c.get("max_mb", 200) * 1024 * 1024:
        fails.append(f"檔案 {size / 1048576:.1f} MB，超過上限 {c.get('max_mb', 200)} MB")
    ext = os.path.splitext(path)[1].lower()
    if ext in [e.lower() for e in c.get("text_ext", [])]:
        text = open(path, encoding="utf-8", errors="replace").read()
        for w in c.get("forbidden", []):
            for h in find_lines(text, w, False, blocklist)[:3]:
                fails.append(f"禁字「{w}」 第 {h}")
        for w in c.get("forbidden_regex", []):
            for h in find_lines(text, w, True, blocklist)[:3]:
                fails.append(f"禁止格式 /{w}/ 第 {h}")
        for w in c.get("warn", []):
            for h in find_lines(text, w, False, blocklist)[:3]:
                warns.append(f"注意「{w}」 第 {h}")
        for w in c.get("warn_regex", []):
            for h in find_lines(text, w, True, blocklist)[:3]:
                warns.append(f"注意 /{w}/ 第 {h}")
    for chk in c.get("checks", []):
        if chk.get("ext", "").lower() != ext:
            continue
        cmd = [a.replace("{file}", path) for a in chk["cmd"]]
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=chk.get("timeout", 300))
            if r.returncode != 0:
                last = (r.stderr or r.stdout).strip().splitlines()[-1:] or [""]
                fails.append(f"{' '.join(chk['cmd'][:3])} 失敗（rc={r.returncode}）：{blocklist_scan.safe(last[0][:120], blocklist)}")
        except (OSError, subprocess.TimeoutExpired) as e:
            fails.append(f"{chk['cmd'][0]} 跑不起來：{e}")
    return fails, warns


def main():
    files = sys.argv[1:]
    if not files:
        print(__doc__)
        return 2
    c = load_cfg()
    blocklist = blocklist_scan.load(ROOT)
    any_fail = False
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    for f in files:
        p = os.path.abspath(f)
        fails, warns = check(p, c, blocklist)
        verdict = "FAIL" if fails else ("WARN" if warns else "PASS")
        any_fail |= bool(fails)
        print(f"{verdict}  {os.path.relpath(p, ROOT)}")
        for x in fails:
            print(f"  FAIL  {x}")
        for x in warns:
            print(f"  WARN  {x}")
        with open(LOG, "a", encoding="utf-8") as lf:
            lf.write("\t".join([datetime.datetime.now().strftime("%Y-%m-%d %H:%M"), os.path.relpath(p, ROOT),
                                verdict, "；".join(fails + warns)[:500].replace("\t", " ")]) + "\n")
    return 1 if any_fail else 0


if __name__ == "__main__":
    sys.exit(main())
