"""評審第 12 輪第 1 件：docs/line/講稿.md 字數、去 AI 味、標的畫面都找得到。
python3 tests/line_bot/test_script.py 印兩份字數。"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "docs/line/講稿.md"
BANNED = ("賦能 一站式 無縫 全方位 打造 助力 生態圈 生態系 深度融合 革命性 顛覆 智慧化解決方案 扮演 關鍵角色 里程碑 見證").split()


def parts():
    """回 {段名: [(畫面那行, 念的字)]}，段名是 ## 標題。"""
    out, part, scene = {}, None, None
    for line in SCRIPT.read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            part = line[3:].strip()
            out[part] = []
        elif line.startswith("畫面："):
            scene = line[3:]
        elif part and line.strip() and not line.startswith(("#", "- ")) and scene is not None:
            out[part].append((scene, line.strip()))
            scene = None
    return out


def count(part):
    return sum(len(re.sub(r"\s", "", said)) for _, said in parts()[part])


def test_lengths_and_first_line():
    p = parts()
    assert 0 < count("3 分鐘示範") <= 750 and 0 < count("1 分鐘電梯簡報") <= 250
    for name in ("3 分鐘示範", "1 分鐘電梯簡報"):
        assert p[name][0][1].startswith("王阿嬤住在板橋"), name  # 第一句是人和地點
    first = p["3 分鐘示範"][0][1].split("。")[0]
    assert "30 萬" in first and "女兒" in first, first  # 評審第 13、14 輪：開場第一句就講要匯 30 萬、女兒不知道


def test_no_ai_tells():
    text = SCRIPT.read_text(encoding="utf-8")
    assert not [w for w in BANNED if w in text]
    assert not re.search(r"[「」『』“”\"—–]|──", text)  # 引號、破折號
    assert not re.search(r"[（(]", text)  # 名詞後面不加括號
    assert text.count("**") <= 4


def test_every_scene_is_on_screen():
    html = (ROOT / "demo/web/line_group.html").read_text(encoding="utf-8")
    steps = set(re.findall(r'data-step="(\w+)"', html))
    scenes = [s for v in parts().values() for s, _ in v]
    used = {m for s in scenes for m in re.findall(r"步驟 (\w+)", s)}
    assert used and used <= steps, used - steps
    assert {"join", "site", "statement", "transfer", "kick", "off"} <= used  # 3 分鐘把六步都走到


if __name__ != "__main__":  # 直接跑只印字數，不用裝 pytest
    from test_check import served  # noqa: E402,F401  fixture


def test_check_page_words_exist(served):
    from test_check import statement_red, get
    api, guard, url = served
    page = get(url + statement_red(api, guard))[1]
    words = [w for v in parts().values() for s, _ in v if "校正頁 " in s for w in s.split("校正頁 ", 1)[1].split("、")]
    assert words and not [w for w in words if w not in page]


if __name__ == "__main__":
    for name in ("3 分鐘示範", "1 分鐘電梯簡報"):
        print(f"{name}：{count(name)} 字", file=sys.stdout)
