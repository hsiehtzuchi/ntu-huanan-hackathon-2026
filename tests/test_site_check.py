"""165 遭停止解析涉詐網站比對：網址讀法、子網域命中、快照筆數和日期、燈號接法。"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import site_check as s  # noqa: E402
import verdict as v  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def test_domains_in_text():
    t = "請上 https://WWW.Web.Hanlve-Touzi.tw/vip?id=3 開戶，或 hncb.com.tw。匯 5 萬，賺 6 萬 2，0050 也行"
    assert s.domains_in(t) == ["web.hanlve-touzi.tw", "hncb.com.tw"]
    assert s.domains_in("每個月穩賺 10%，本金 100 萬") == []


def test_snapshot_count_and_date_locked():
    meta = json.loads((ROOT / "demo/fixtures/165/meta.json").read_text(encoding="utf-8"))
    assert meta["rows"] == 113991 and meta["months"] == "114 年 12 月到 115 年 11 月"
    assert meta["downloaded"] == "2026-12-02" and len(s.load()) == meta["domains"] == 105869


def test_hit_subdomain_and_miss():
    r = s.check("到 a.web.hanlve-touzi.tw 和 www.hncb.com.tw 看看")
    assert r["hits"] == ["a.web.hanlve-touzi.tw"] and r["checked"] == ["a.web.hanlve-touzi.tw", "hncb.com.tw"]
    assert r["months"] and r["domains"] == 105869
    assert s.check("沒有網址") is None
    assert s.check("hanlve-touzi.tw")["hits"] == []  # 名單是子網域，不往上擴大


def test_verdict_hit_is_red_with_list_date():
    c = v.build_case(sites=s.check("請上 web.hanlve-touzi.tw 開戶"))
    assert c["light"] == "red" and any("165" in r and "涉詐網站" in r for r in c["reasons"])
    assert any("115 年 11 月" in e and "105,869" in e for e in c["evidence"])


def test_verdict_miss_says_not_found_and_never_safe():
    c = v.build_case(sites=s.check("華南銀行官網 www.hncb.com.tw"))
    assert c["light"] == "green" and any("沒查到" in e for e in c["evidence"])
    assert "安全" not in json.dumps(c, ensure_ascii=False)


def test_claim_case_hits_offline():
    c = json.loads((ROOT / "demo/out/claim_monthly_01.json").read_text(encoding="utf-8"))
    assert c["light"] == "red" and c["sites"]["hits"] == ["web.hanlve-touzi.tw"]
    assert any("165" in r for r in c["reasons"]) and "sites" in c["sources"]


def test_domain_followed_by_dot_and_more_is_not_read_short():
    """第 31 輪評審第 1 件：web.hanlve-touzi.tw.abc123 是別的網址，不能讀成名單裡的網域。"""
    assert s.domains_in("https://web.hanlve-touzi.tw.abc123/") == []
    assert s.domains_in("上 hncb.com.tw。再說") == ["hncb.com.tw"]  # 句尾句號照舊讀得到


def test_fullwidth_dot_and_letters_are_read():
    """詐騙訊息常用全形句點躲過濾。"""
    assert s.domains_in("請上 ｗｅｂ．hanlve-touzi．tw 開戶") == ["web.hanlve-touzi.tw"]


def test_reason_names_listed_domain_and_evidence_goes_first():
    c = v.build_case(trades=[{"code": "2330", "date": "2025-11-05", "ok": True, "say": "落在範圍內"}],
                     sites=s.check("到 a.web.hanlve-touzi.tw 看看"))
    assert c["reasons"][0] == "web.hanlve-touzi.tw 被 165 列為涉詐網站"  # 子網域命中寫名單裡那個上層網域
    assert len(c["reasons"][0]) <= v.MAX_LEN
    assert c["evidence"][0].startswith("網址 a.web.hanlve-touzi.tw 在 165")
    assert c["sites"]["listed"] == ["web.hanlve-touzi.tw"]


def test_claim_case_first_reason_and_evidence_name_the_domain():
    c = json.loads((ROOT / "demo/out/claim_monthly_01.json").read_text(encoding="utf-8"))
    assert c["reasons"][0] == "web.hanlve-touzi.tw 被 165 列為涉詐網站"
    assert c["evidence"][0].startswith("網址 web.hanlve-touzi.tw 在 165")
