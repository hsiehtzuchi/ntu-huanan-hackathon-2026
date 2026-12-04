"""群組紅燈第一則的陰陽怪氣版（src/line_bot/sass.py）。全程假模型，不真的叫 Bedrock；快取寫在 tmp_path。"""
import time

import pytest

from test_bot import NOW, ROOT, SCAM, bot, image, text  # 先載 test_bot，它把 src 加進路徑

from line_bot import sass  # noqa: E402

TRADE = {"light": "red", "trades": [{"code": "2330", "date": "2025-11-05", "side": "buy", "price": 1440.0,
                                    "low": 1455.0, "high": 1480.0, "ok": False}]}
SITE = {"light": "red", "sites": {"hits": ["web.hanlve-touzi.tw"]}}
GOOD = "老師真厲害～ 11/5 台積電整天最低 1,455，您是怎麼用 1,440 買到的呢？想跟您請教一下。"
FALLBACK = "固定句"


@pytest.fixture(autouse=True)
def _on(monkeypatch):
    monkeypatch.delenv("LINE_SASS", raising=False)
    monkeypatch.delenv("OFFLINE", raising=False)
    monkeypatch.delenv("FRAUD_OFFLINE", raising=False)


def model(reply, box=None):
    def call(system, prompt):
        if box is not None:
            box.append((system, prompt))
        return reply
    return call


def test_only_computed_facts_are_sent(tmp_path):
    box = []
    assert sass.say(TRADE, FALLBACK, call=model(GOOD, box), cache_dir=tmp_path) == GOOD
    (system, prompt), = box
    assert "Lv1" in system and "1,440" in prompt and "1,455" in prompt and "台積電" in prompt
    assert set(prompt.splitlines()) >= {"<事實>", "</事實>"}


def test_whole_numbers_not_digit_fragments(tmp_path):
    half = {"light": "red", "trades": [{"code": "2330", "date": "2026-11-05", "side": "buy", "price": 1085.5,
                                       "low": 1090.0, "high": 1100.0, "ok": False}]}
    good = "老師好厲害～ 11/5 台積電最低 1,090，您是怎麼用 1,085.5 買到的呢？"
    assert sass.say(half, FALLBACK, call=model(good), cache_dir=tmp_path) == good
    cut = "老師好厲害～ 11/5 台積電最低 1,090，您是怎麼用 1,085 買到的呢？"  # 1085.5 被砍成 1085，5 不准拿日期湊
    assert sass.say(half, FALLBACK, call=model(cut), cache_dir=tmp_path / "c") == FALLBACK
    high = {"light": "red", "trades": [{"code": "2454", "date": "2025-11-05", "side": "sell", "price": 1500.0,
                                       "low": 1400.0, "high": 1450.0, "ok": False}]}
    ok_high = "想請教一下～ 11/5 聯發科最高 1,450，您 1,500 是賣給誰的呢？"
    assert sass.say(high, FALLBACK, call=model(ok_high), cache_dir=tmp_path / "h") == ok_high
    wrong_edge = "想請教一下～ 11/5 聯發科最低 1,450，您 1,500 是賣給誰的呢？"
    assert sass.say(high, FALLBACK, call=model(wrong_edge), cache_dir=tmp_path / "w") == FALLBACK


def test_site_reply_must_name_the_domain(tmp_path):
    good = "這個 web.hanlve-touzi.tw 好像有在 165 的名單上呢，想請您幫忙確認一下～"
    assert sass.say(SITE, FALLBACK, call=model(good), cache_dir=tmp_path) == good
    assert sass.say(SITE, FALLBACK, call=model("這網站做得真用心呢～"), cache_dir=tmp_path / "b") == FALLBACK
    assert sass.say(SITE, FALLBACK, call=model(good + "也可以看 safe-check.tw"), cache_dir=tmp_path / "c") == FALLBACK


@pytest.mark.parametrize("bad", [
    "老師真厲害～ 用 1,440 買到台積電呢。",  # 少了當天最低價
    "老師真厲害～ 11/5 最低 1,455，您用 1,440 買到，賺了 20% 呢。",  # 編出事實段沒有的數字
    "老師，1,455 和 1,440 對不起來，你這騙子。",  # 罵人
    "老師 1,455 和 1,440 的事，詳見 https://x.tw",  # 網址
    "老師，當天最低 1,455，您用 1,440 買到真厲害，請到 evil.tw 看詳情。",  # 沒寫 http 的網域
    "老師 11/5 用 1,455 買到，證交所說最低 1,440 喔，好厲害～",  # 宣稱價和當天價對調
    "老師真厲害～ 11/5 用 1,440 買到台積電，當天才 1,455 呢。",  # 當天價沒接在最低後面
    "老師，1,455 和 1,440 對不起來，這是在騙人吧。",  # 指控
    "好",  # 太短
    "老師" * 45 + "1,455 1,440",  # 太長
])
def test_bad_model_reply_falls_back(tmp_path, bad):
    assert sass.say(TRADE, FALLBACK, call=model(bad), cache_dir=tmp_path) == FALLBACK
    assert not list(tmp_path.glob("*.json"))  # 不合格的不寫快取


def test_switch_off_and_nothing_to_say(monkeypatch, tmp_path):
    called = []
    assert sass.say({"light": "red"}, FALLBACK, call=model(GOOD, called), cache_dir=tmp_path) == FALLBACK
    monkeypatch.setenv("LINE_SASS", "0")
    assert sass.say(TRADE, FALLBACK, call=model(GOOD, called), cache_dir=tmp_path) == FALLBACK
    assert not called


def test_offline_reads_cache_only(monkeypatch, tmp_path):
    def boom(system, prompt):
        raise AssertionError("離線不准叫模型")
    monkeypatch.setenv("FRAUD_OFFLINE", "1")
    assert sass.say(TRADE, FALLBACK, call=boom, cache_dir=tmp_path) == FALLBACK
    monkeypatch.delenv("FRAUD_OFFLINE")
    sass.say(TRADE, FALLBACK, call=model(GOOD), cache_dir=tmp_path)  # 有網路時寫進快取
    monkeypatch.setenv("FRAUD_OFFLINE", "1")
    assert sass.say(TRADE, FALLBACK, call=boom, cache_dir=tmp_path) == GOOD


def test_error_and_timeout_fall_back(tmp_path):
    def broken(system, prompt):
        raise RuntimeError("NoCredentialsError")

    def slow(system, prompt):
        time.sleep(1)
        return GOOD
    assert sass.say(TRADE, FALLBACK, call=broken, cache_dir=tmp_path) == FALLBACK
    t0 = time.perf_counter()
    assert sass.say(TRADE, FALLBACK, call=slow, wait=0.1, cache_dir=tmp_path / "s") == FALLBACK
    assert time.perf_counter() - t0 < 0.5


def test_group_red_uses_sass_line_then_meme_then_evidence(monkeypatch, tmp_path):
    seen = []
    monkeypatch.setattr(sass, "CACHE", tmp_path)
    monkeypatch.setattr(sass, "say", lambda case, fallback, **k: seen.append(fallback) or GOOD)
    api = bot.Api()
    api.contents["img1"] = (ROOT / "demo/cases/fake_statement_01.png").read_bytes()
    bot.handle({"events": [image()]}, api, lambda: NOW, bot.Guard())
    roast, meme, evidence, card = api.sent[0][1]["messages"]
    assert roast["text"] == GOOD and meme["type"] == "flex" and evidence["text"].startswith("紅燈")
    assert seen == ["老師，圖修得不錯。可惜 11/5 台積電整天最低 1,455，1,440 根本買不到。"]  # 固定句照舊是退路


def test_private_red_does_not_roast(monkeypatch):
    monkeypatch.setattr(sass, "say", lambda *a, **k: pytest.fail("一對一不打臉"))
    e = text(SCAM)
    e["source"] = {"type": "user", "userId": "Ux"}
    api = bot.Api()
    bot.handle({"events": [e]}, api, lambda: NOW, bot.Guard())
    assert api.sent
