window.CASES = [
 {
  "id": "fake_statement_01",
  "title": "老師傳來的對帳單截圖",
  "case": {
   "light": "red",
   "reasons": [
    "2330 在 11/5 最低 1,455、最高 1,485，1,440 買不到",
    "2 筆都買在當天低點，值得查證",
    "先停下來，不要急著匯款"
   ],
   "money_line": "這筆錢匯過去，很可能拿不回來",
   "trades": [
    {
     "code": "2330",
     "date": "2025-11-05",
     "side": "buy",
     "price": 1440.0,
     "low": 1455.0,
     "high": 1485.0,
     "ok": false,
     "position": -0.5,
     "say": "那天最便宜 1,455、最貴 1,485，1,440 根本成交不了"
    },
    {
     "code": "2330",
     "date": "2025-11-07",
     "side": "buy",
     "price": 1455.0,
     "low": 1455.0,
     "high": 1465.0,
     "ok": true,
     "position": 0.0,
     "say": "那天價格在 1,455 到 1,465 之間，1,455 落在範圍內"
    },
    {
     "code": "2330",
     "date": "2025-11-10",
     "side": "sell",
     "price": 1485.0,
     "low": 1465.0,
     "high": 1485.0,
     "ok": true,
     "position": 1.0,
     "say": "那天價格在 1,465 到 1,485 之間，1,485 落在範圍內"
    },
    {
     "code": "2454",
     "date": "2025-11-11",
     "side": "buy",
     "price": 1240.0,
     "low": 1240.0,
     "high": 1270.0,
     "ok": true,
     "position": 0.0,
     "say": "那天價格在 1,240 到 1,270 之間，1,240 落在範圍內"
    },
    {
     "code": "2330",
     "date": "2025-11-12",
     "side": "sell",
     "price": 1485.0,
     "low": 1460.0,
     "high": 1485.0,
     "ok": true,
     "position": 1.0,
     "say": "那天價格在 1,460 到 1,485 之間，1,485 落在範圍內"
    },
    {
     "code": "2454",
     "date": "2025-11-12",
     "side": "sell",
     "price": 1260.0,
     "low": 1240.0,
     "high": 1260.0,
     "ok": true,
     "position": 1.0,
     "say": "那天價格在 1,240 到 1,260 之間，1,260 落在範圍內"
    }
   ],
   "bottom_luck": {
    "hits": 2,
    "n": 2,
    "p": 0.0025000000000000005
   },
   "claim": null,
   "flags": [],
   "stage": null,
   "sources": {
    "trades": "Bedrock Sonnet 5.5 讀截圖，人可手改",
    "price": "證交所 STOCK_DAY 當天最高最低價",
    "bottom_luck": "假設成交價在當天高低之間平均分布，算買進裡至少這麼多筆剛好落在最低 5% 以內的機率"
   },
   "cache": [
    "56cb5e59ad9c6982829ff72801595934c0e0060c4b3b3e1c1585fe60de9c11a4"
   ],
   "evidence": [
    "2330 在 11/5：那天最便宜 1,455、最貴 1,485，1,440 根本成交不了",
    "2330 在 11/7：那天價格在 1,455 到 1,465 之間，1,455 落在範圍內",
    "2330 在 11/10：那天價格在 1,465 到 1,485 之間，1,485 落在範圍內",
    "2454 在 11/11：那天價格在 1,240 到 1,270 之間，1,240 落在範圍內",
    "2330 在 11/12：那天價格在 1,460 到 1,485 之間，1,485 落在範圍內",
    "2454 在 11/12：那天價格在 1,240 到 1,260 之間，1,260 落在範圍內"
   ],
   "sites": null
  }
 },
 {
  "id": "scam_chat_01",
  "title": "LINE 群組老師帶單",
  "case": {
   "light": "red",
   "reasons": [
    "對話裡有 7 句常見詐騙話術，例如保證獲利",
    "已經走到詐騙第 5 步：要求下載 APP 或加碼",
    "下一步他可能會催你匯 50 萬並瞞著兒子"
   ],
   "money_line": "你匯 50 萬過去，很可能拿不回來",
   "trades": [],
   "bottom_luck": null,
   "claim": null,
   "flags": [
    {
     "text": "老師說跟著做穩賺不賠，每個月至少賺 10%",
     "category": "保證獲利",
     "high": true
    },
    {
     "text": "名額只剩 3 個，今天不進就沒了喔",
     "category": "製造急迫",
     "high": true
    },
    {
     "text": "群組裡的資訊不要外傳，也不要跟家人講，他們不懂會擋你賺錢",
     "category": "要求保密",
     "high": true
    },
    {
     "text": "匯 5 萬到我們合作帳戶，老師幫您操作",
     "category": "匯款給私人或代操",
     "high": true
    },
    {
     "text": "請下載鑫旺投資 APP，一般券商沒有這種內線",
     "category": "下載不明 APP",
     "high": true
    },
    {
     "text": "至少要放 50 萬才排得進去，錯過要再等半年",
     "category": "要求加碼與製造急迫",
     "high": true
    },
    {
     "text": "阿姨不用問啦，年輕人不懂投資，等賺到再給他驚喜就好",
     "category": "要求保密",
     "high": true
    },
    {
     "text": "我現在跟一位李老師學，他以前在投信做操盤",
     "category": "包裝專業身分",
     "high": false
    },
    {
     "text": "我把對帳單傳給您看看，這個月已經賺三成多",
     "category": "展示獲利假象",
     "high": false
    },
    {
     "text": "恭喜阿姨！5 萬已經變 6 萬 2，第一週就賺兩成",
     "category": "小額獲利誘餌",
     "high": false
    }
   ],
   "stage": {
    "step": 5,
    "name": "要求下載 APP 或加碼",
    "next": "催你匯 50 萬並瞞著兒子"
   },
   "sources": {
    "flags": "Bedrock Sonnet 5.5 讀對話標紅旗句",
    "stage": "詐騙劇本六步，照 165 常見手法整理"
   },
   "cache": [
    "eda5a463c9f6ac22c33347f7085a2346e17eef606ec8babc9bc8bc6dda38e967"
   ],
   "evidence": [
    "保證獲利：老師說跟著做穩賺不賠，每個月至少賺 10%",
    "製造急迫：名額只剩 3 個，今天不進就沒了喔",
    "要求保密：群組裡的資訊不要外傳，也不要跟家人講，他們不懂會擋你賺錢",
    "匯款給私人或代操：匯 5 萬到我們合作帳戶，老師幫您操作",
    "下載不明 APP：請下載鑫旺投資 APP，一般券商沒有這種內線",
    "要求加碼與製造急迫：至少要放 50 萬才排得進去，錯過要再等半年",
    "要求保密：阿姨不用問啦，年輕人不懂投資，等賺到再給他驚喜就好"
   ],
   "sites": null
  }
 },
 {
  "id": "scam_chat_02",
  "title": "要先繳錢才能出金",
  "case": {
   "light": "red",
   "reasons": [
    "對話裡有 6 句常見詐騙話術，例如保證獲利",
    "已經走到詐騙第 6 步：出金受阻",
    "下一步他可能會催你下午三點前匯款繳費"
   ],
   "money_line": "這筆錢匯過去，很可能拿不回來",
   "trades": [],
   "bottom_luck": null,
   "claim": null,
   "flags": [
    {
     "text": "年報酬穩定 60% 以上，保本保息",
     "category": "保證獲利",
     "high": true
    },
    {
     "text": "先註冊我們的 APP，我傳連結給您",
     "category": "下載不明 APP",
     "high": true
    },
    {
     "text": "記得不要用一般券商，手續費比較貴",
     "category": "誘導離開正規管道",
     "high": false
    },
    {
     "text": "入金請匯到這個個人帳戶，這是我們合作的代收專員",
     "category": "匯款給私人帳戶",
     "high": true
    },
    {
     "text": "恭喜，第一週帳面賺了 1 萬 8，平台上看得到",
     "category": "小額獲利誘餌",
     "high": false
    },
    {
     "text": "出金要先繳 15% 的稅金和保證金，系統才會解凍",
     "category": "出金要先繳錢",
     "high": true
    },
    {
     "text": "這件事請不要跟銀行行員說",
     "category": "要求保密",
     "high": true
    },
    {
     "text": "今天下午三點前要匯，不然帳戶會被風控鎖住",
     "category": "製造急迫",
     "high": true
    }
   ],
   "stage": {
    "step": 6,
    "name": "出金受阻",
    "next": "催你下午三點前匯款繳費"
   },
   "sources": {
    "flags": "Bedrock Sonnet 5.5 讀對話標紅旗句",
    "stage": "詐騙劇本六步，照 165 常見手法整理"
   },
   "cache": [
    "bf3a5abfe4c23789d8937264ad148c41fbb96f5be18f29ca979b8c1624a7e992"
   ],
   "evidence": [
    "保證獲利：年報酬穩定 60% 以上，保本保息",
    "下載不明 APP：先註冊我們的 APP，我傳連結給您",
    "匯款給私人帳戶：入金請匯到這個個人帳戶，這是我們合作的代收專員",
    "出金要先繳錢：出金要先繳 15% 的稅金和保證金，系統才會解凍",
    "要求保密：這件事請不要跟銀行行員說",
    "製造急迫：今天下午三點前要匯，不然帳戶會被風控鎖住"
   ],
   "sites": null
  }
 },
 {
  "id": "claim_monthly_01",
  "title": "每月穩賺 10% 的廣告",
  "case": {
   "light": "red",
   "reasons": [
    "web.hanlve-touzi.tw 被 165 列為涉詐網站",
    "每月穩賺 10%，比全世界最會賺的基金還多",
    "國內股票基金第一名也有 39 個月賠錢"
   ],
   "money_line": "這筆錢匯過去，很可能拿不回來",
   "trades": [],
   "bottom_luck": null,
   "claim": {
    "text": "每個月穩賺 10%",
    "monthly_pct": 10.0,
    "annual_pct": 213.8,
    "ceiling_pct": 39,
    "best_fund_losing_months": 39,
    "best_fund_months": 130,
    "fund_total": 148,
    "beats_best_since": "2016-02-15",
    "beats_ceiling": true,
    "claim_losing_months": 0
   },
   "flags": [],
   "stage": null,
   "sources": {
    "claim": "每月報酬複利換成一年，天花板 39% 是 Medallion 扣費後平均（Zuckerman 2019）",
    "sites": "網址比對 165 遭停止解析涉詐網站名單，政府資料開放平臺公開資料，114 年 12 月到 115 年 11 月，2026-12-02 下載的離線快照"
   },
   "cache": [],
   "evidence": [
    "網址 web.hanlve-touzi.tw 在 165 停止解析的涉詐網站名單裡；名單 114 年 12 月到 115 年 11 月，共 105,869 個網域",
    "宣稱每月 10%，換成一年是 213.8%；全世界最會賺的基金一年平均 39%",
    "148 檔國內股票型基金裡最強的那檔，130 個月有 39 個月賠錢；照每月 10% 算，從 2016-02-15 起就一直比它高"
   ],
   "sites": {
    "checked": [
     "web.hanlve-touzi.tw"
    ],
    "hits": [
     "web.hanlve-touzi.tw"
    ],
    "listed": [
     "web.hanlve-touzi.tw"
    ],
    "months": "114 年 12 月到 115 年 11 月",
    "domains": 105869,
    "downloaded": "2026-12-02"
   }
  }
 },
 {
  "id": "normal_chat_01",
  "title": "和理專的一般對話",
  "case": {
   "light": "green",
   "reasons": [
    "沒發現明顯問題，仍要小心",
    "有人催你快點匯款，就先停下來",
    "不確定時打 165 問一下"
   ],
   "money_line": "匯錢之前，也先跟家人說一聲",
   "trades": [],
   "bottom_luck": null,
   "claim": null,
   "flags": [],
   "stage": {
    "step": 0,
    "name": "沒有詐騙跡象",
    "next": ""
   },
   "sources": {
    "flags": "Bedrock Sonnet 5.5 讀對話標紅旗句",
    "stage": "詐騙劇本六步，照 165 常見手法整理"
   },
   "cache": [
    "773bc18dcac95461bb3dd565c9b668256c3a95f906f8174ac4993424bb965f08"
   ],
   "evidence": [],
   "sites": null
  }
 }
];
