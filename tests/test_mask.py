import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
import bedrock_client as bc  # noqa: E402
from mask import mask  # noqa: E402

RAW = ("姓名：陳美玲 電話 0912-345-678，市話 (02)2371-3111，"
       "身分證 A123456789，匯到 012-3456-7890-12 或 1234567890123，信箱 lin.ayi@example.com")
KEEP = "11/05 用 1,440 買 2330，0050 每月 10%，匯 500,000，打 165"


def test_mask_hides_phone_account_id_email_name_keeps_prices_and_codes():
    out = mask(RAW + " " + KEEP)
    for secret in ("陳美玲", "0912-345-678", "2371-3111", "A123456789", "3456-7890", "1234567890123", "lin.ayi"):
        assert secret not in out
    assert KEEP in out
    assert "〔電話〕" in out and "〔帳號〕" in out and "〔身分證〕" in out


def test_text_sent_to_bedrock_is_masked(tmp_path, monkeypatch):
    monkeypatch.delenv("FRAUD_OFFLINE", raising=False)
    monkeypatch.setattr(bc, "CASES", tmp_path)
    case = tmp_path / "chat.txt"
    case.write_text(RAW, encoding="utf-8")
    sent = []
    bc.ask("讀對話", [case], cache_dir=tmp_path / "c", call=lambda req: sent.append(json.dumps(req, ensure_ascii=False)) or "ok")
    assert len(sent) == 1 and "0912-345-678" not in sent[0] and "陳美玲" not in sent[0] and "〔電話〕" in sent[0]
