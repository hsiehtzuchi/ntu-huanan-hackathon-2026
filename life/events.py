"""每一年的事件：叫 Bedrock 寫、檢查格式、斷網時用內建事件。"""
import json
import math

from .engine import STATS, stage

STAT_LIMIT = 20  # 一個選項讓健康、快樂、智力各變多少，上限
MONEY_LIMIT = 10_000_000  # 一個選項讓存款變多少新台幣，上限
HISTORY = 12  # 叫模型時附最近幾年的紀錄

SYSTEM = """你是一款文字人生模擬器的事件編劇，用台灣的繁體中文，背景是台灣（學制、職場、物價用新台幣）。
每次只寫主角這一歲遇到的一件事，給 2 到 3 個選項。事件要符合年紀和人生階段，接得上之前發生的事，不要重複。
有好事也有壞事，偶爾荒謬好笑。不要讓某個選項明顯最好。
只回一個 JSON 物件，不要任何其他文字：
{"event": "一到三句，用「你」稱呼主角", "choices": [{"label": "選項，十五字以內", "result": "選了之後發生什麼，一到兩句", "effects": {"health": 0, "happiness": 0, "smarts": 0, "money": 0}}]}
health、happiness、smarts 是 -20 到 20 的整數變化量；money 是新台幣的整數變化量，小孩通常是 0。"""


def build_prompt(life):
    lines = [
        f"主角：{life.name}，{life.age} 歲（{stage(life.age)}）",
        f"健康 {life.health}/100、快樂 {life.happiness}/100、智力 {life.smarts}/100、存款 NT${life.money:,}",
        "最近發生的事：",
    ]
    recent = life.log[-HISTORY:]
    lines += [f"- {e['age']} 歲：{e['event']} 你選了「{e['choice']}」，{e['result']}" for e in recent] or ["- 還沒有，剛出生"]
    lines.append(f"寫 {life.age} 歲這一年的事件。")
    return "\n".join(lines)


def _int(v, limit):
    """模型給的數字轉成 -limit 到 limit 的整數；不是數字、是 true/false 或 NaN 都當 0。"""
    if isinstance(v, bool) or not isinstance(v, (int, float)) or (isinstance(v, float) and not math.isfinite(v)):
        return 0
    return int(max(-limit, min(limit, v)))


def parse_event(text):
    """把模型的回答轉成事件；格式不對就丟 ValueError。數字超過上限會被壓回上限。"""
    start, end = text.find("{"), text.rfind("}")  # 模型有時會包在 ```json 裡或前後加字
    if start < 0 or end < start:
        raise ValueError("回答裡沒有 JSON")
    data = json.loads(text[start:end + 1])
    if not isinstance(data, dict):
        raise ValueError("回答不是 JSON 物件")
    event, choices = data.get("event"), data.get("choices")
    if not isinstance(event, str) or not event.strip():
        raise ValueError("沒有事件內容")
    if not isinstance(choices, list) or not 2 <= len(choices) <= 3:
        raise ValueError("選項要 2 到 3 個")
    return {"event": event.strip(), "choices": [_parse_choice(c) for c in choices]}


def _parse_choice(c):
    """選項一定要有文字；結果可以沒有。效果缺的、不是數字的當 0，多的欄位丟掉。"""
    if not isinstance(c, dict) or not isinstance(c.get("label"), str) or not c["label"].strip():
        raise ValueError("選項缺少文字")
    effects = c.get("effects") if isinstance(c.get("effects"), dict) else {}
    fx = {k: _int(effects.get(k), STAT_LIMIT) for k in STATS}
    fx["money"] = _int(effects.get("money"), MONEY_LIMIT)
    result = c.get("result") if isinstance(c.get("result"), str) else ""
    return {"label": c["label"].strip(), "result": result.strip(), "effects": fx}


def _choice(label, result, health=0, happiness=0, smarts=0, money=0):
    return {"label": label, "result": result,
            "effects": {"health": health, "happiness": happiness, "smarts": smarts, "money": money}}


# 斷網或 Bedrock 失敗時用：(最小年紀, 最大年紀, 事件)
OFFLINE = [
    (0, 5, {"event": "家裡的貓一直盯著你看。", "choices": [
        _choice("伸手抓牠尾巴", "貓抓了你一下，你哭了很久。", health=-3, happiness=-5),
        _choice("對牠笑", "貓躺下來讓你摸肚子。", happiness=8)]}),
    (0, 5, {"event": "阿嬤帶你去夜市，攤販請你吃一顆雞蛋糕。", "choices": [
        _choice("一口吞掉", "噎到了，阿嬤嚇一跳。", health=-4, happiness=3),
        _choice("慢慢吃", "你記住了這個味道。", happiness=6)]}),
    (6, 17, {"event": "段考前一晚，同學約你去網咖。", "choices": [
        _choice("去網咖", "玩得很開心，考卷一題都不會。", happiness=10, smarts=-6),
        _choice("留在家念書", "考得還不錯，但有點悶。", happiness=-4, smarts=8),
        _choice("念到十點再去", "兩邊都沒做好，睡眠也不夠。", health=-5, happiness=3, smarts=2)]}),
    (6, 17, {"event": "班上要選幹部，有人提名你當班長。", "choices": [
        _choice("接下來", "很忙，但學會跟人溝通。", happiness=-2, smarts=5),
        _choice("推給別人", "下課時間都是你自己的。", happiness=5)]}),
    (18, 29, {"event": "第一份工作的主管叫你週末來加班，沒有加班費。", "choices": [
        _choice("乖乖去", "主管記住你了，但你很累。", health=-6, happiness=-6, money=3000),
        _choice("直接拒絕", "週一的氣氛有點尷尬。", happiness=4),
        _choice("去勞工局檢舉", "公司補了加班費，你也開始找新工作。", happiness=2, money=8000)]}),
    (18, 29, {"event": "朋友說有個穩賺不賠的投資，每月保證 10%。", "choices": [
        _choice("投十萬", "兩個月後對方失聯了。", happiness=-15, money=-100000),
        _choice("先查清楚", "你發現那是詐騙，順便提醒了朋友。", smarts=6)]}),
    (30, 49, {"event": "房東說下個月起房租漲三千。", "choices": [
        _choice("忍著繼續住", "每個月手頭緊一點。", happiness=-4, money=-36000),
        _choice("咬牙買房", "背了三十年房貸，但有自己的家了。", happiness=8, money=-3000000),
        _choice("搬到郊區", "通勤變長，但存得下錢。", health=-3, money=20000)]}),
    (30, 49, {"event": "健康檢查報告寫著血壓偏高。", "choices": [
        _choice("開始每天運動", "三個月後瘦了五公斤。", health=10, happiness=2),
        _choice("改天再說", "報告被你夾進抽屜。", health=-6)]}),
    (50, 64, {"event": "公司要你提早退休，給一筆遣散費。", "choices": [
        _choice("拿錢走人", "突然多出很多時間。", happiness=5, money=800000),
        _choice("拚到最後", "又多領了幾年薪水，也多了幾根白頭髮。", health=-5, money=1500000)]}),
    (50, 110, {"event": "老同學約你去爬山。", "choices": [
        _choice("一起去", "山頂風景很好，膝蓋有點痛。", health=4, happiness=8),
        _choice("在家看電視", "舒服，但有點寂寞。", health=-2, happiness=-3)]}),
    (65, 110, {"event": "孫子教你用手機視訊。", "choices": [
        _choice("認真學", "現在每天都跟家人視訊。", happiness=10, smarts=3),
        _choice("叫他直接打電話", "你還是習慣聽聲音。", happiness=2)]}),
]


def offline_event(life, rng):
    """從符合年紀的內建事件隨機挑一件，走和模型回答同一套檢查。"""
    fits = [e for lo, hi, e in OFFLINE if lo <= life.age <= hi]
    return parse_event(json.dumps(rng.choice(fits), ensure_ascii=False))
