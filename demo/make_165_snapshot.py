"""165 遭停止解析涉詐網站 CSV → demo/fixtures/165/domains.txt（只留網域一欄）和 meta.json。

資料：政府資料開放平臺 https://data.gov.tw/dataset/176455 ，每月更新。原檔不進 repo：
python3 -I demo/make_165_snapshot.py <下載的 csv> <下載日 YYYY-MM-DD>
"""
import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from site_check import LIST, META, norm  # noqa: E402


def main(src, day):
    rows = list(csv.DictReader(open(src, encoding="utf-8-sig")))
    domains = sorted({d for d in (norm(r["網域"]) for r in rows) if d})
    ym = sorted(r["民國年月"] for r in rows)  # 例 11412
    months = f"{ym[0][:3]} 年 {int(ym[0][3:])} 月到 {ym[-1][:3]} 年 {int(ym[-1][3:])} 月"
    LIST.parent.mkdir(parents=True, exist_ok=True)
    LIST.write_text("\n".join(domains) + "\n", encoding="utf-8")
    META.write_text(json.dumps({"dataset": "165反詐騙諮詢專線_遭停止解析涉詐網站", "url": "https://data.gov.tw/dataset/176455",
                                "months": months, "downloaded": day, "rows": len(rows), "domains": len(domains)},
                               ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{len(rows)} 筆 → {len(domains)} 個網域，{months}")


if __name__ == "__main__":
    main(*sys.argv[1:3])
