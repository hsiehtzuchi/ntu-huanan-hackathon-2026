#!/usr/bin/env python3
"""隱私黑名單：檔案裡出現 .personal-blocklist 任何一行就失敗（2026-10-14，從使用者一個產品迴圈專案的
no-personal-data 測試改成通用版；使用者：「可以，全加」）。

  python3 -I tools/blocklist_scan.py                  掃 git 追蹤的檔＋沒被 ignore 的新檔（不是 git 就掃整個資料夾）
  python3 -I tools/blocklist_scan.py <檔或資料夾> ...  只掃這些
  python3 -I tools/blocklist_scan.py --staged         掃 git 暫存區的內容（pre-commit 用）
  python3 -I tools/blocklist_scan.py --msg <檔>       掃 commit 訊息本體（commit-msg 用；略過 # 註解和 -v 附的 diff）
  python3 -I tools/blocklist_scan.py --history        掃 git 全部歷史：每個版本的檔、出現過的檔名、commit 訊息（推上去之前用）

黑名單：從目前資料夾往上找到的第一份 .personal-blocklist，再加上 ~/.personal-blocklist（全部專案共用，可有可無）。
一行一條，# 開頭是註解；不分大小寫，全形半形當成一樣。黑名單本身不准進 git。
規則全文在 details/rules.md「隱私黑名單」：
  - 只報「檔:行 第幾條」，**絕不印出黑名單的字**（輸出會進 log、對話、commit）。
  - 這個檢查不准刪、不准跳過、不准放寬，也不准用 git commit --no-verify 繞過。
  - 一份黑名單都找不到也算失敗；有檔但一條都沒有會提醒。
  - 檔名和路徑也會掃。Word／PowerPoint／Excel／zip／epub 展開來掃；PDF 用 pdftotext，沒有就用 macOS 的 PDFKit；
    圖片、影音只掃檔名。**內容沒掃到（不認得的二進位檔、PDF 讀不出字）也算沒過**：換成能掃的格式，或請使用者自己確認。
結束碼：0 乾淨、1 有命中、2 用法錯（路徑不存在等）、3 找不到黑名單、4 沒命中但有檔的內容沒掃到。
"""
import io, os, re, subprocess, sys, tempfile, unicodedata, zipfile

NAME = ".personal-blocklist"
GLOBAL = os.path.join(os.path.expanduser("~"), NAME)
MEDIA = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".heic", ".ico", ".mp4", ".mov", ".m4a", ".mp3", ".wav",
         ".glb", ".obj", ".blend", ".woff", ".woff2", ".ttf", ".otf"}
ZIPPED = {".docx", ".pptx", ".xlsx", ".odt", ".ods", ".odp", ".epub", ".zip"}
MARKUP = {".xml", ".html", ".htm", ".xhtml", ".svg", ".rels"}
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv"}
SCISSORS = "# ------------------------ >8 ------------------------"
PDFKIT = ('import PDFKit; let d = PDFDocument(url: URL(fileURLWithPath: CommandLine.arguments[1])); '
          'print(d?.string ?? "", terminator: "")')


def norm(s):
    return unicodedata.normalize("NFKC", s).casefold()


def find_blocklist(start):
    """從 start 往上找第一份 .personal-blocklist（到根目錄為止）。"""
    d = os.path.abspath(start)
    while True:
        p = os.path.join(d, NAME)
        if os.path.isfile(p):
            return p
        up = os.path.dirname(d)
        if up == d:
            return None
        d = up


def load(start):
    """回傳 [(標籤, 第幾條, 字串)]；一份都找不到回傳 None（有檔但沒有條目回傳 []）。"""
    own = find_blocklist(start)
    lists = [("專案黑名單", own)]
    if os.path.isfile(GLOBAL) and (not own or not os.path.samefile(own, GLOBAL)):
        lists.append(("全域黑名單", GLOBAL))
    out, found = [], False
    for label, path in lists:
        if not path:
            continue
        found = True
        n = 0
        for line in open(path, encoding="utf-8", errors="replace"):
            s = line.strip()
            if not s or s.startswith("#"):
                continue
            n += 1
            out.append((label, n, norm(s)))
    return out if found else None


def safe(snippet, entries):
    """要印出來的一段文字：裡面有黑名單字就整段換掉（給 deliver_gate 印禁字那一行時用）。"""
    low = norm(snippet)
    return "（這行有黑名單的字，不印內容）" if any(s in low for _, _, s in entries or []) else snippet


def decode(data):
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return data.decode("utf-16", "ignore")
    if data[:3] == b"\xef\xbb\xbf":
        return data[3:].decode("utf-8", "ignore")
    return data.decode("utf-8", "ignore")


def pdf_text(data):
    """回傳 (文字, 備註)。"""
    try:
        r = subprocess.run(["pdftotext", "-q", "-", "-"], input=data, capture_output=True, timeout=120)
        if r.returncode == 0:
            return r.stdout.decode("utf-8", "ignore"), None
    except (OSError, subprocess.TimeoutExpired):
        pass
    with tempfile.NamedTemporaryFile(suffix=".pdf") as f:
        f.write(data)
        f.flush()
        try:
            r = subprocess.run(["swift", "-e", PDFKIT, f.name], capture_output=True, timeout=180)
        except (OSError, subprocess.TimeoutExpired):
            return None, "PDF 內容沒掃到（沒有 pdftotext，也跑不了 PDFKit）"
    if r.returncode != 0:
        return None, "PDF 內容沒掃到（讀不開，可能加密或壞掉）"
    text = r.stdout.decode("utf-8", "ignore")
    if not text.strip():
        return None, "PDF 內容沒掃到（沒有文字層，可能是掃描圖）"
    return text, None


def text_of(name, data):
    """回傳 (文字, 備註)。備註不是 None＝內容沒掃到（不算乾淨）。"""
    ext = os.path.splitext(name)[1].lower()
    if ext in MEDIA:
        return "", None
    if ext in ZIPPED:
        try:
            z = zipfile.ZipFile(io.BytesIO(data))
        except zipfile.BadZipFile:
            return None, "內容沒掃到（壓縮檔打不開）"
        parts, missed = [], []
        for m in z.namelist():
            if m.endswith("/"):
                continue
            parts.append(m)                      # 壓縮檔裡的檔名也掃
            t, note = text_of(m, z.read(m))
            if note:
                missed.append(m)
            elif t:
                parts.append(re.sub(r"<[^>]+>", "", t) if os.path.splitext(m)[1].lower() in MARKUP else t)
        return "\n".join(parts), (f"裡面有 {len(missed)} 個檔內容沒掃到（例如 {missed[0]}）" if missed else None)
    if ext == ".pdf":
        return pdf_text(data)
    if data[:2] not in (b"\xff\xfe", b"\xfe\xff") and b"\0" in data[:8000]:
        return None, "內容沒掃到（不認得的二進位檔）"
    return decode(data), None


def scan(name, data, entries):
    """name＝顯示用的路徑，data＝內容 bytes（None＝只掃檔名）。回傳 (命中, 備註)；命中只有位置和條號。"""
    hits = []
    # 檔名只看專案裡的相對路徑；在專案外面（../、絕對路徑）就只看檔名本身，不掃上層資料夾
    low = norm(os.path.basename(name) if name.startswith(("..", "/")) else name)
    for label, n, s in entries:
        if s in low:
            hits.append(f"{name}（檔名）  {label}第 {n} 條")
    if data is None:
        return hits, None
    text, note = text_of(name, data)
    if text:
        for i, line in enumerate(norm(text).splitlines(), 1):
            for label, n, s in entries:
                if s in line:
                    hits.append(f"{name}:{i}  {label}第 {n} 條")
    return hits, note


def scan_path(path, rel, entries):
    if os.path.splitext(path)[1].lower() in MEDIA:
        return scan(rel, None, entries)
    try:
        with open(path, "rb") as f:
            data = f.read()
    except OSError as e:
        return [], f"內容沒掃到（讀不到：{e.strerror}）"
    return scan(rel, data, entries)


def commit_message(data):
    """commit 訊息本體：到 -v 的剪刀線為止，略過 # 註解。"""
    out = []
    for line in decode(data).splitlines():
        if line.startswith(SCISSORS):
            break
        if not line.startswith("#"):
            out.append(line)
    return "\n".join(out).encode()


def git(*args, cwd=None):
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, check=True).stdout


def git_root(cwd):
    try:
        return git("rev-parse", "--show-toplevel", cwd=cwd).decode().strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def zsplit(b):
    return [x for x in b.decode("utf-8", "surrogateescape").split("\0") if x]


def walk(p, base):
    if os.path.isfile(p):
        yield p, os.path.relpath(p, base)
        return
    for dp, dns, fns in os.walk(p):
        dns[:] = [d for d in dns if d not in SKIP_DIRS]
        for fn in fns:
            fp = os.path.join(dp, fn)
            yield fp, os.path.relpath(fp, base)


def main(argv):
    cwd = os.getcwd()
    entries = load(cwd)
    if entries is None:
        print(f"找不到 {NAME}（從 {cwd} 往上找，也沒有 ~/{NAME}）。"
              "沒有要擋的字也要建一份只有註解的；規則見 details/rules.md「隱私黑名單」。")
        return 3
    hits, missed = [], []

    def add(name, data):
        if os.path.basename(name) == NAME:
            hits.append(f"{name}  黑名單檔本身不准進 git")
            return
        h, note = scan(name, data, entries)
        hits.extend(h)
        if note:
            missed.append(f"{name}：{note}")

    mode = argv[0] if argv[:1] in (["--staged"], ["--history"], ["--msg"]) else None
    root = git_root(cwd) if mode in ("--staged", "--history") else None
    if mode in ("--staged", "--history") and not root:
        print(f"{mode} 要在 git 版本庫裡跑")
        return 2
    if mode == "--msg":
        if len(argv) != 2 or not os.path.isfile(argv[1]):
            print("用法：blocklist_scan.py --msg <commit 訊息檔>")
            return 2
        hits += scan("commit 訊息", commit_message(open(argv[1], "rb").read()), entries)[0]
    elif mode == "--staged":
        for f in zsplit(git("diff", "--cached", "--name-only", "-z", "--diff-filter=ACMR", cwd=root)):
            add(f, git("show", f":{f}", cwd=root))
    elif mode == "--history":
        for c in git("rev-list", "--all", cwd=root).decode().split():
            hits += scan(f"commit {c[:8]} 的訊息", git("log", "-1", "--format=%B", c, cwd=root), entries)[0]
        for p in sorted(set(zsplit(git("log", "--all", "--format=", "--name-only", "-z", cwd=root)))):
            hits += scan(f"{p}（歷史裡出現過的檔名）", None, entries)[0]
            if os.path.basename(p) == NAME:
                hits.append(f"{p}  黑名單檔本身進過 git")
        seen = set()
        for line in git("rev-list", "--all", "--objects", cwd=root).decode("utf-8", "surrogateescape").splitlines():
            sha, _, path = line.partition(" ")
            if not path or sha in seen or git("cat-file", "-t", sha, cwd=root).strip() != b"blob":
                continue
            seen.add(sha)
            if os.path.basename(path) != NAME:
                h, note = scan(f"{path}（歷史 {sha[:8]}）", git("cat-file", "-p", sha, cwd=root), entries)
                hits.extend(x for x in h if "（檔名）" not in x)   # 檔名上面已經掃過
                if note:
                    missed.append(f"{path}（歷史 {sha[:8]}）：{note}")
    else:
        items = []
        for a in argv:
            if not os.path.exists(a):
                print(f"沒有這個檔或資料夾：{a}")
                return 2
            items += list(walk(os.path.abspath(a), cwd))
        if not argv:
            r = git_root(cwd)
            if r:
                names = sorted(set(zsplit(git("ls-files", "-z", cwd=r))
                                   + zsplit(git("ls-files", "-z", "--others", "--exclude-standard", cwd=r))))
                items = [(os.path.join(r, f), f) for f in names]
            else:
                items = list(walk(cwd, cwd))
        for path, rel in items:
            if os.path.basename(path) == NAME or not os.path.isfile(path):
                continue
            h, note = scan_path(path, rel, entries)
            hits.extend(h)
            if note:
                missed.append(f"{rel}：{note}")
    if not entries:
        print(f"注意  黑名單是空的（0 條）：把本名、email、帳號、家人伴侶的名字寫進 {NAME} 或 ~/{NAME}")
    for m in missed[:50]:
        print(f"沒掃到  {m}")
    if hits:
        print(f"隱私黑名單：{len(hits)} 處命中（只列位置，不印出字串）")
        for h in hits[:200]:
            print(f"  {h}")
        return 1
    if missed:
        print(f"隱私黑名單：沒有命中，但 {len(missed)} 個檔的內容沒掃到。換成能掃的格式，或請使用者自己確認。")
        return 4
    print(f"隱私黑名單：乾淨（{len(entries)} 條）")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
