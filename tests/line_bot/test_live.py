"""第 16 輪錄影前置：家人綁定碼、網銀頁接真機器人、紅燈群組三則加梗圖、line_up.sh --url 固定網址。全程假 LINE API。"""
import json
import os
import stat
import urllib.error
import urllib.request

import pytest

from test_bot import GROUP, NOW, ROOT, SCAM, _serve, bot, ev, image, text
from test_family import BIG, press, pushes_to
from test_line_up import FAKE_URL, run_up

GRANDMA, DAUGHTER, SON = "Ugrandma", "Udaughter", "Uson"


def dm(t, who, at=NOW):
    e = text(t)
    e["source"], e["timestamp"] = {"type": "user", "userId": who}, int(at * 1000)  # 事件時間跟著時鐘，才走回覆
    return e


def replies(api):
    return [p["messages"][0]["text"] for path, p in api.sent if path.endswith("reply")]


def code_from(api):
    import re
    return re.search(r"\d{6}", replies(api)[-1]).group()


# 家人綁定碼

def test_bind_code_then_family_types_it(tmp_path):
    api, guard = bot.Api(), bot.Guard(family="Ufallback", bind_file=tmp_path / "family.json")
    bot.handle({"events": [dm("綁定家人", GRANDMA)]}, api, lambda: NOW, guard)
    code = code_from(api)
    assert "10 分鐘" in replies(api)[-1]
    bot.handle({"events": [dm(f" {code} ", DAUGHTER, NOW + 60)]}, api, lambda: NOW + 60, guard)
    assert guard.family == DAUGHTER
    assert "綁好了" in replies(api)[-1]  # 女兒那邊回一句
    assert any("綁好了" in p["messages"][0]["text"] for p in pushes_to(api, GRANDMA))  # 阿嬤那邊推一句
    saved = json.loads((tmp_path / "family.json").read_text())
    assert saved == {"owner": GRANDMA, "family": DAUGHTER, "at": NOW + 60}  # 只存編號和時間
    assert stat.S_IMODE(os.stat(tmp_path / "family.json").st_mode) == 0o600
    g2 = bot.Guard(family="Ufallback", bind_file=tmp_path / "family.json")
    assert g2.family == DAUGHTER  # 重開機器人還記得


def test_bind_code_expired_or_wrong(tmp_path):
    api, guard = bot.Api(), bot.Guard(family="Ufallback", bind_file=tmp_path / "family.json")
    bot.handle({"events": [dm("綁定家人", GRANDMA)]}, api, lambda: NOW, guard)
    code = code_from(api)
    wrong = f"{(int(code) + 1) % 1_000_000:06d}"
    bot.handle({"events": [dm(wrong, DAUGHTER)]}, api, lambda: NOW + 10, guard)
    assert "不對" in replies(api)[-1] and guard.family == "Ufallback"
    bot.handle({"events": [dm(code, DAUGHTER, NOW + bot.bind.TTL + 1)]}, api, lambda: NOW + bot.bind.TTL + 1, guard)
    assert "過期" in replies(api)[-1] and guard.family == "Ufallback"
    assert not (tmp_path / "family.json").exists()


def test_bind_code_brute_force_voids_codes(tmp_path):
    api, guard = bot.Api(), bot.Guard(bind_file=tmp_path / "family.json")
    bot.handle({"events": [dm("綁定家人", GRANDMA)]}, api, lambda: NOW, guard)
    code = code_from(api)
    others = [f"{n:06d}" for n in range(1000, 1000 + bot.bind.MAX_BAD + 1) if f"{n:06d}" != code][:bot.bind.MAX_BAD]
    bot.handle({"events": [dm(c, "Uattacker") for c in others]}, api, lambda: NOW + 1, guard)
    bot.handle({"events": [dm(code, "Uattacker")]}, api, lambda: NOW + 2, guard)
    assert guard.family is None  # 猜太多次的人，打對的碼也不算


def _bound(tmp_path):
    api, guard = bot.Api(), bot.Guard(bind_file=tmp_path / "family.json")
    bot.handle({"events": [dm("綁定家人", GRANDMA)]}, api, lambda: NOW, guard)
    bot.handle({"events": [dm(code_from(api), DAUGHTER)]}, api, lambda: NOW, guard)
    assert guard.family == DAUGHTER
    return api, guard


def test_bind_stranger_cannot_take_over(tmp_path):
    api, guard = _bound(tmp_path)  # 評審第 16 輪探針：陌生人拿碼、另一個陌生人打碼
    bot.handle({"events": [dm("綁定家人", "Ustranger1")]}, api, lambda: NOW + 5, guard)
    assert "已經有主人" in replies(api)[-1] and not guard.codes
    bot.handle({"events": [dm("123456", "Ustranger2")]}, api, lambda: NOW + 6, guard)
    assert guard.family == DAUGHTER and guard.owner_id == GRANDMA
    bot.bank(BIG, api, guard, clock=lambda: NOW + 7)
    assert api.sent[-1][1]["to"] == DAUGHTER  # 擋錢卡片照舊推給女兒
    assert json.loads((tmp_path / "family.json").read_text())["family"] == DAUGHTER


def test_bind_stranger_code_from_before_owner_is_dead(tmp_path):
    api, guard = bot.Api(), bot.Guard(bind_file=tmp_path / "family.json")
    bot.handle({"events": [dm("綁定家人", "Ustranger1")]}, api, lambda: NOW, guard)
    early = code_from(api)  # 阿嬤還沒綁，陌生人先拿一組
    bot.handle({"events": [dm("綁定家人", GRANDMA)]}, api, lambda: NOW + 1, guard)
    bot.handle({"events": [dm(code_from(api), DAUGHTER)]}, api, lambda: NOW + 2, guard)
    bot.handle({"events": [dm(early, "Ustranger2")]}, api, lambda: NOW + 3, guard)
    assert guard.family == DAUGHTER and guard.owner_id == GRANDMA


def test_bind_wrong_guesses_counted_per_person(tmp_path):
    api, guard = bot.Api(), bot.Guard(bind_file=tmp_path / "family.json")
    bot.handle({"events": [dm("綁定家人", GRANDMA)]}, api, lambda: NOW, guard)
    code = code_from(api)
    others = [f"{n:06d}" for n in range(1000, 1000 + bot.bind.MAX_BAD + 1) if f"{n:06d}" != code][:bot.bind.MAX_BAD]
    bot.handle({"events": [dm(c, "Urandom") for c in others]}, api, lambda: NOW + 1, guard)
    bot.handle({"events": [dm(code, DAUGHTER)]}, api, lambda: NOW + 2, guard)
    assert guard.family == DAUGHTER  # 別人亂猜，阿嬤手上的碼照樣能用


def test_rebind_tells_old_family(tmp_path):
    api, guard = _bound(tmp_path)
    bot.handle({"events": [dm("綁定家人", GRANDMA)]}, api, lambda: NOW + 10, guard)
    bot.handle({"events": [dm(code_from(api), SON)]}, api, lambda: NOW + 11, guard)
    assert guard.family == SON
    old = [p["messages"][0]["text"] for p in pushes_to(api, DAUGHTER)]
    assert old and "不會再" in old[-1]  # 舊家人收到一句


def test_rebind_replaces_family_and_own_code_refused(tmp_path):
    api, guard = bot.Api(), bot.Guard(bind_file=tmp_path / "family.json")
    for who in (DAUGHTER, SON):
        bot.handle({"events": [dm("綁定家人", GRANDMA)]}, api, lambda: NOW, guard)
        code = code_from(api)
        bot.handle({"events": [dm(code, GRANDMA)]}, api, lambda: NOW, guard)  # 阿嬤自己打不算
        assert "家人" in replies(api)[-1] and guard.family != GRANDMA
        bot.handle({"events": [dm(code, who)]}, api, lambda: NOW, guard)
        assert guard.family == who
    assert json.loads((tmp_path / "family.json").read_text())["family"] == SON


def test_bind_words_in_group_ignored(tmp_path):
    api, guard = bot.Api(), bot.Guard(bind_file=tmp_path / "family.json")
    bot.handle({"events": [text("綁定家人"), text("123456")]}, api, lambda: NOW, guard)
    assert api.sent == [] and not guard.codes


def test_from_env_prefers_bound_family(monkeypatch, tmp_path):
    f = tmp_path / "family.json"
    f.write_text(json.dumps({"owner": GRANDMA, "family": DAUGHTER, "at": NOW}))
    monkeypatch.setenv("LINE_CHANNEL_ACCESS_TOKEN", "fake-token")
    monkeypatch.setenv("LINE_CHANNEL_SECRET", "s3cret")
    monkeypatch.setenv("LINE_FAMILY_USER_ID", "Uenv")
    monkeypatch.setenv("LINE_BIND_FILE", str(f))
    assert bot.from_env()[2].family == DAUGHTER
    monkeypatch.setenv("LINE_BIND_FILE", str(tmp_path / "none.json"))
    assert bot.from_env()[2].family == "Uenv"  # 沒綁過就用環境變數當備援


def _owner_env(monkeypatch, f):
    for k, v in {"LINE_CHANNEL_ACCESS_TOKEN": "fake-token", "LINE_CHANNEL_SECRET": "s3cret",
                 "LINE_FAMILY_USER_ID": DAUGHTER, "LINE_OWNER_USER_ID": GRANDMA, "LINE_BIND_FILE": str(f)}.items():
        monkeypatch.setenv(k, v)
    return bot.from_env()[2]


def test_owner_env_stranger_cannot_grab_before_bind(monkeypatch, tmp_path):
    guard, api = _owner_env(monkeypatch, tmp_path / "none.json"), bot.Api()  # 評審第 17 輪情境 4、5：沒綁定檔、剛開機陌生人先搶
    bot.handle({"events": [dm("綁定家人", "Ustranger1")]}, api, lambda: NOW, guard)
    assert "已經有主人" in replies(api)[-1] and not guard.codes
    bot.handle({"events": [dm("123456", "Ustranger2")]}, api, lambda: NOW + 1, guard)
    assert guard.family == DAUGHTER and guard.owner_id == GRANDMA
    bot.handle({"events": [dm("綁定家人", GRANDMA)]}, api, lambda: NOW + 2, guard)  # 真的阿嬤照樣拿得到碼
    bot.handle({"events": [dm(code_from(api), SON)]}, api, lambda: NOW + 3, guard)
    assert guard.family == SON


def test_owner_env_ignores_bind_file_from_someone_else(monkeypatch, tmp_path):
    f = tmp_path / "family.json"
    f.write_text(json.dumps({"owner": "Ustranger1", "family": "Ustranger2", "at": NOW}))  # 之前被搶走留下的檔
    guard = _owner_env(monkeypatch, f)
    assert guard.owner_id == GRANDMA and guard.family == DAUGHTER
    f.write_text(json.dumps({"owner": GRANDMA, "family": SON, "at": NOW}))
    assert _owner_env(monkeypatch, f).family == SON  # 阿嬤自己綁的照用


# 網銀頁接真機器人

class MemApi(bot.Api):
    def post(self, path, payload):
        self.sent.append((path, payload))


@pytest.fixture
def live():
    """有權杖的上線模式，但 Api 換成記憶體：測網銀頁那幾支不需要乾跑的 /demo。"""
    api = MemApi(token="fake-token")
    guard = bot.Guard(family=DAUGHTER)
    s, url = _serve(bot.handler("s3cret", api, guard))
    yield api, guard, url
    s.shutdown()


def call(url, path, body=None, key=None):
    heads = {"Content-Type": "application/json", **({"X-Bank-Key": key} if key else {})}
    req = urllib.request.Request(url + path, None if body is None else json.dumps(body).encode(), heads)
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, json.loads(r.read() or b"null")
    except urllib.error.HTTPError as e:
        return e.code, None


def test_bank_page_key_transfer_push_postback_status(live):
    api, guard, url = live
    assert call(url, "/bank", BIG)[0] == 401  # 沒鑰匙也沒簽章
    assert call(url, "/bank", BIG, key="wrong")[0] == 401
    code, out = call(url, "/bank", BIG, key=guard.key)
    assert code == 200 and out["hold"]
    card = pushes_to(api, DAUGHTER)[-1]["messages"]
    assert card[1]["type"] == "template"  # 女兒手機收到 LINE 卡片
    assert call(url, f"/bank/{out['id']}")[0] == 401
    assert call(url, f"/bank/{out['id']}", key=guard.key) == (200, {"status": "waiting"})
    bot.handle({"events": [press(f"action=release&hold={out['id']}")]}, api, guard=guard)
    assert call(url, f"/bank/{out['id']}", key=guard.key) == (200, {"status": "confirm"})
    code, off = call(url, "/bank", {"type": "change", "rule": None}, key=guard.key)
    bot.handle({"events": [press(f"action=stop&hold={off['id']}")]}, api, guard=guard)
    assert call(url, f"/bank/{off['id']}", key=guard.key) == (200, {"status": "counter"})
    assert call(url, "/bank/nope", key=guard.key)[0] == 404


def test_bot_serves_guard_page_same_origin_when_live(live):
    _, _, url = live
    for path in ("/guard.html", "/guard.js", "/guard_rules.js", "/guard_live.js", "/nav.css", "/nav.js",
                 "/out/guard_demo.js", "/out/guard_eval.js", "/vendor/liquid-glass.js", "/bg.jpg"):
        with urllib.request.urlopen(url + path, timeout=5) as r:
            assert r.status == 200, path
            assert "Access-Control-Allow-Origin" not in r.headers  # 同源，不開 CORS
    with pytest.raises(urllib.error.HTTPError):
        urllib.request.urlopen(url + "/line_group.html", timeout=5)  # 仿 LINE 頁照舊只在乾跑開


def test_guard_html_adds_only_live_script():
    page = (ROOT / "demo/web/guard.html").read_text(encoding="utf-8")
    assert page.count('<script src="guard_live.js"></script>') == 1
    assert page.index("guard.js") < page.index("guard_live.js")  # 主流程先綁好按鈕
    live = (ROOT / "demo/web/guard_live.js").read_text(encoding="utf-8")
    assert 'get("bot") !== "1"' in live and "2000" in live and "X-Bank-Key" in live


# 群組紅燈三則加梗圖

def flex_of(msgs):
    return next(m for m in msgs if m["type"] == "flex")


def test_group_red_roast_then_meme_then_evidence():
    api = bot.Api()
    api.contents["img1"] = (ROOT / "demo/cases/fake_statement_01.png").read_bytes()
    guard = bot.Guard()
    guard.base = "https://bot.example"
    bot.handle({"events": [image()]}, api, lambda: NOW, guard)
    (_, payload), = api.sent
    roast, meme, evidence, card = payload["messages"]
    assert roast["text"] == "老師，圖修得不錯。可惜 11/5 台積電整天最低 1,455，1,440 根本買不到。"
    assert meme["type"] == "flex" and len(meme["altText"]) <= 400
    img = meme["contents"]["hero"]
    assert img["type"] == "image" and img["animated"] is True and img["url"] == "https://bot.example/meme.png"
    assert meme["contents"]["body"]["contents"][0]["text"] == bot.MEME_CAPTION == "又在騙啊？"
    assert evidence["text"].startswith("紅燈") and card["type"] == "template"
    assert "看校正過程" in [a["label"] for a in card["template"]["actions"]]
    assert "詐騙集團" not in roast["text"] + evidence["text"]  # 只講訊息和證據，不說誰是詐騙


def test_group_red_site_roast():
    api = bot.Api()
    bot.handle({"events": [text(SCAM)]}, api, lambda: NOW, bot.Guard())
    roast, meme, evidence, card = api.sent[0][1]["messages"]
    assert "web.hanlve-touzi.tw" in roast["text"] and "165" in roast["text"]
    assert meme["contents"]["hero"]["url"] == "/meme.png"  # 本機乾跑留相對路徑


def test_private_red_has_no_meme():
    api = bot.Api()
    e = text(SCAM)
    e["source"] = {"type": "user", "userId": GRANDMA}
    bot.handle({"events": [e]}, api, lambda: NOW, bot.Guard())
    assert [m["type"] for m in api.sent[0][1]["messages"]] == ["text", "template"]


def test_meme_served_from_env_or_placeholder(live, monkeypatch, tmp_path):
    _, _, url = live
    placeholder = ROOT / "demo/web/meme_placeholder.png"
    data = placeholder.read_bytes()
    assert len(data) <= 300_000 and b"acTL" in data[:200]  # 是會動的 APNG，在 LINE 上限 300 KB 內
    with urllib.request.urlopen(url + "/meme.png", timeout=5) as r:
        assert r.headers["Content-Type"] == "image/png" and r.read() == data
    mine = tmp_path / "m.png"
    mine.write_bytes(data[:100] + b"x")
    monkeypatch.setenv("LINE_MEME_APNG", str(mine))
    with urllib.request.urlopen(url + "/meme.png", timeout=5) as r:
        assert r.read() == mine.read_bytes()


def test_tests_never_read_real_meme_asset():
    src = (ROOT / "src/line_bot/bot.py").read_text(encoding="utf-8")
    assert "meme_ref" not in src and "scuba" not in src.lower()


# line_up.sh 固定網址

def test_line_up_fixed_url_skips_cloudflared(tmp_path):
    out, got, _, alive = run_up(tmp_path, extra=("--url", "https://desk.tail1234.ts.net/"))
    assert "上線好了" in out, out
    assert not (tmp_path / "bin" / "cf_ran").exists()  # 沒開臨時通道
    put = [g for g in got if g["method"] == "PUT"]
    assert json.loads(put[0]["body"]) == {"endpoint": "https://desk.tail1234.ts.net/webhook"}
    assert [g for g in got if g["method"] == "POST"]
    assert FAKE_URL not in out


@pytest.mark.parametrize("bad", ["http://desk.ts.net", 'https://a.b/"x', ""])
def test_line_up_fixed_url_must_be_https(tmp_path, bad):
    out, got, _, _ = run_up(tmp_path, extra=("--url", bad))
    assert "https" in out and got == [] and not (tmp_path / "bin" / "cf_ran").exists(), out
