"""第 14 輪：群組話術本機規則。命中兩類以上黃燈、配 165 網址升紅燈；黃燈群組不出聲只推播家人；正常理財聊天 0 則亮燈。"""
import json
import logging
from pathlib import Path

import pytest

from test_bot import NOW, SCAM, bot, text

from line_bot import talk

CASES = Path(__file__).resolve().parents[2] / "demo" / "cases"
DAUGHTER = "Udaughter"
GRANDMA = {"type": "user", "userId": "Ugrandma"}
YELLOW_TEXT = "老師帶單穩賺不賠，VIP 名額只剩 3 個，今天不進就沒了"

# 自己寫的正常理財聊天，家人群組和理專會講的話；裡面故意放老師、名額、保證金、群組這些字
NORMAL = [
    "媽，0050 定期定額我幫你設好了，每個月 6 號扣 3000",
    "今天台積電又漲了，不過我們是長期放，不用每天看",
    "理專說這檔基金去年跌了一成二，要我們想清楚再買",
    "定存利率好像又降了，1.7% 而已",
    "爸，你那張保單明年到期，要不要先問一下業務員",
    "我們學校的理財老師說，緊急預備金要留六個月生活費",
    "期貨要繳保證金，風險太大了，阿嬤不要碰",
    "華南的 APP 可以查定存到期日，我教你怎麼看",
    "高股息 ETF 配息是一季一次，下次是 11 月",
    "這個講座名額有限，我幫你報名了，週六下午在區公所",
    "要不要把家族群組的照片整理一下，阿公的生日快到了",
    "銀行說這張卡年費第一年免，之後要刷滿 6 萬才免",
    "股票有漲有跌，賠錢的時候不要急著賣",
    "我覺得債券基金比較穩，但也不是保證不會賠",
    "阿嬤，下次去銀行我陪你，匯款前先跟我說一聲",
    "老師上課說投資沒有穩賺的，報酬越高風險越大",
    "勞保年金下個月就會入帳，記得去刷簿子",
    "這支股票本益比太高了，我先不買",
    "出金要等兩天才會到銀行戶頭，券商都是這樣",
    "限時優惠是指網路下單手續費打六折，跟報酬沒關係",
]

# 評審第 14 輪探針 shots_14/probe_talk.py 原句當回歸：前 3 則是當時的誤報，裸詞帶單、內線、個人帳戶、加 LINE、不用問
JUDGE_NORMAL = [
    "明天要跟單位請假，順便去銀行從個人帳戶領錢",
    "公司內線電話是 1234，有事打我，不用問了直接來",
    "加我LINE啦，我把保單照片傳給你，個人帳戶的存摺也拍一下",
    "媽，基金這個月賠了一點，沒有保證獲利的東西啦",
    "老師說今天下午要考試，我先不聊了",
    "定存零風險但利息很低，你要不要考慮",
    "里長說拉你進社區群組，有活動會公告",
    "這檔 ETF 不保本，你自己評估喔",
    "中午吃什麼？我在 7-11",
    "華南的定存利率是多少，有人知道嗎",
    "我把你加進家族群了，過年的照片在裡面",
    "名額只剩3個名額的是長青班的課，要報名快喔",
    "下禮拜要繳保險費，記得提醒爸爸",
    "不要跟女兒說我買了新手機，給她驚喜",
    "銀行說個人帳戶轉帳上限是五萬",
]
# 同一支探針的換句話說話術，每則至少要中一類
JUDGE_SCAM = [
    "老師今天帶大家操作，跟著買穩穩的，月報酬至少兩成",
    "想出金的學員，請先把手續費匯過來，系統才會放款",
    "名額有限，今晚十點截止，錯過就沒了",
    "這件事先別告訴你兒子，他不懂投資",
    "請匯到我們專員的帳戶，比較快入金",
    "保證每月獲利 8%，老師親自帶單",
    "加入VIP群，老師報明牌",
]


def test_judge_probe_normal_not_yellow():
    lit = [(c, talk.flags(c)) for c in JUDGE_NORMAL if bot.judge_text(c)]
    assert lit == []


def test_judge_probe_scam_each_hits():
    # 第 26 輪：限時名額要同一則有錢或投資的字（評審第 24 輪），只講名額截止的這句和演唱會名額分不開，改成不算
    miss = [c for c in JUDGE_SCAM if not talk.flags(c) and c != "名額有限，今晚十點截止，錯過就沒了"]
    two = sum(len(talk.flags(c)) >= 2 for c in JUDGE_SCAM)
    print(f"評審換句話說話術 n={len(JUDGE_SCAM)}，中任一類 {len(JUDGE_SCAM) - len(miss)} 則，單則到黃燈 {two} 則")
    assert miss == []


def at(t):
    return lambda: t


def private(t):
    return {**text(t), "source": GRANDMA}


def test_categories_from_scam_chats():
    for name in ("scam_chat_01", "scam_chat_02"):
        assert len(talk.flags((CASES / f"{name}.txt").read_text(encoding="utf-8"))) >= 2, name
    assert len(talk.flags(YELLOW_TEXT)) >= 2
    assert talk.flags("老師說今天要開會") == []


def test_normal_chats_never_light():
    chats = NORMAL + (CASES / "normal_chat_01.txt").read_text(encoding="utf-8").splitlines()
    chats.append((CASES / "normal_chat_01.txt").read_text(encoding="utf-8"))
    lit = [c for c in chats if bot.judge_text(c)]
    n = len(chats)
    print(f"正常聊天 n={n}，亮燈 {len(lit)} 則，0 件的 95% 上限約 3/n={3 / n:.1%}")
    assert len(NORMAL) == 20 and lit == []


def test_group_yellow_replies_then_pushes_family_without_text():
    """12/04 使用者選黃燈也出聲：群組先回燈號，再推播家人，推播照舊不帶群組原文。"""
    api, guard = bot.Api(token=None), bot.Guard(family=DAUGHTER)
    bot.handle({"events": [text(YELLOW_TEXT)]}, api, clock=at(NOW), guard=guard)
    (reply, rp), (path, payload) = api.sent
    assert reply.endswith("/reply") and rp["messages"][0]["text"].startswith("黃燈")
    assert path == "/v2/bot/message/push" and payload["to"] == DAUGHTER
    t = payload["messages"][0]["text"]
    assert "穩賺" not in t and "只剩" not in t and YELLOW_TEXT not in t  # 只講類別，不帶群組原文
    assert bot.OWNER in t and "保證獲利" in t


def test_group_yellow_pushes_once_per_gap():
    api, guard = bot.Api(token=None), bot.Guard(family=DAUGHTER)
    for dt in (0, 60, bot.NOTIFY_GAP + 1):
        bot.handle({"events": [text(YELLOW_TEXT)]}, api, clock=at(NOW + dt), guard=guard)
    assert [q.get("to") for _, q in api.sent].count(DAUGHTER) == 2  # 群組每次都回燈號，推播家人照間隔


def test_group_yellow_no_family_logs_only(caplog):
    api = bot.Api(token=None)
    with caplog.at_level(logging.INFO, logger="line_bot"):
        bot.handle({"events": [text(YELLOW_TEXT)]}, api, clock=at(NOW), guard=bot.Guard(family=None))
    assert [p for p, _ in api.sent] == ["/v2/bot/message/reply"]  # 只回群組，沒有家人可推
    assert "light=yellow" in caplog.text and "穩賺" not in caplog.text


def test_one_category_silent():
    api, guard = bot.Api(token=None), bot.Guard(family=DAUGHTER)
    bot.handle({"events": [text("老師說今天這檔穩賺")]}, api, clock=at(NOW), guard=guard)
    assert api.sent == []


def test_private_yellow_replies():
    api, guard = bot.Api(token=None), bot.Guard(family=DAUGHTER)
    bot.handle({"events": [private(YELLOW_TEXT)]}, api, clock=at(NOW), guard=guard)
    (path, payload), = api.sent
    assert path == "/v2/bot/message/reply"
    assert payload["messages"][0]["text"].startswith(bot.LIGHT["yellow"])


def test_url_plus_talk_red_mentions_talk():
    api = bot.Api(token=None)
    bot.handle({"events": [text(SCAM + "，老師帶單穩賺不賠，名額只剩 3 個")]}, api, clock=at(NOW))
    (path, payload), = api.sent
    first = payload["messages"][-2]["text"]
    assert first.startswith(bot.LIGHT["red"]) and "話術" in first


def test_group_url_only_unchanged():
    case = bot.judge_text(SCAM)
    assert case["light"] == "red" and not any("話術" in r for r in case["reasons"])


@pytest.mark.parametrize("name", ["talk_heldout.json", "talk_heldout18.json", "talk_heldout19.json"])
def test_heldout_batch(name):
    """held-out：gpt-6.1-sol 寫的，規則寫完才跑第一次，沒拿來調規則；之後當回歸。
    第 15 輪 30 則正常、20 則話術；第 18 輪 20 則正常、10 則話術，第一次跑話術中任一類 5、黃燈 0。
    第 19 輪同樣 20、10 則，規則改完才跑，正常亮燈 0、單類 2，話術中任一類 4、黃燈 0。"""
    d = json.loads((Path(__file__).with_name(name)).read_text(encoding="utf-8"))
    lit = [c for c in d["normal"] if bot.judge_text(c)]
    hit = sum(bool(talk.flags(c)) for c in d["scam"])
    two = sum(len(talk.flags(c)) >= 2 for c in d["scam"])
    n = len(d["normal"])
    print(f"held-out 正常 n={n} 亮燈 {len(lit)}，95% 上限 3/n={3 / n:.1%}；話術 n={len(d['scam'])} 中任一類 {hit}，單則黃燈 {two}")
    assert n >= 20 and lit == []


# 第 18 輪：評審第 15 輪探針 shots_15/probe_talk15.txt 的 35 則原句當回歸，正常 25 則、話術 10 則
JUDGE15_NORMAL = [
    "社區大學的老師教我操作手機轉帳，好方便",
    "老師說下週的書法課名額有限，週五截止報名",
    "銀行行員說這張定存單到期要親自去辦",
    "別跟爸說我換工作了，我週末回家自己講",
    "我保證下次聚餐我付，今天先讓你請",
    "健保卡更新要先繳手續費嗎？我問一下區公所",
    "房東說押金要先匯到他的個人帳戶，我覺得怪怪的先問問",
    "老師在群組說明天戶外教學要帶水壺",
    "郵局定存利率調升了，要不要轉過去",
    "孫子說加他的 LINE 才能看到照片，怎麼加啊",
    "提領現金記得帶存摺和印章喔",
    "今晚八點前要交讀書心得，老師說會截止",
    "合作社的帳戶餘額不夠了，要補錢進去",
    "跟單位報帳要先繳收據，不然領不到錢",
    "阿嬤，不要告訴別人妳的網銀密碼，銀行也不會問",
    "這檔股票上週漲很多，但沒人能保證會繼續漲",
    "里長說活動名額只剩5個，要報要快",
    "我把你拉進國小同學群，大家在約聚餐",
    "銀行說帳戶要先存一千才能開戶",
    "股市老師的節目只能聽聽，不要真的照著買",
    "女兒，我今天去銀行把定存解約了，要買房的頭期款",
    "這個月退休金入帳了，我先存進郵局",
    "投資有賺有賠，理專說要分散",
    "老公說不用問銀行了，他已經用網銀轉好",
    "保險業務說保證續保，條款我再看看",
]
JUDGE15_SCAM = [
    "跟著老師的節奏進出，一年翻三倍沒問題",
    "這是保本專案，月領 3% 利息，名額今天額滿",
    "提款前要先繳 10% 的保證金給平台，才能解鎖",
    "老師私下帶的課只收 30 人，不要讓孩子知道",
    "入金請匯到助理提供的帳號，不要用公司帳號",
    "內部消息，明天這檔會漲停，現在進場",
    "加入我們的投資社團，每天老師親自報牌",
    "銀行問你為什麼匯那麼多，就說是買房",
    "你的帳戶有異常，先付認證費才能把錢領出來",
    "限量認購，晚上十二點前沒匯就失去資格",
]


def test_judge15_normal_not_yellow():
    assert len(JUDGE15_NORMAL) == 25
    assert [(c, talk.flags(c)) for c in JUDGE15_NORMAL if bot.judge_text(c)] == []


def test_judge15_scam_hits():
    miss = [c for c in JUDGE15_SCAM if not talk.flags(c)]
    two = [c for c in JUDGE15_SCAM if len(talk.flags(c)) >= 2]
    print(f"評審第 15 輪話術 n={len(JUDGE15_SCAM)}，中任一類 {len(JUDGE15_SCAM) - len(miss)} 則，單則到黃燈 {len(two)} 則")
    assert miss == []
    assert len(two) >= 5  # 一則裡同時講兩種手法的，例如保本加額滿、老師私下帶加別讓孩子知道


# 第 19 輪：評審第 18 輪探針 shots_18/scripts/talk_probe18.py 原句當回歸。
# 第 18 輪新加的月配幾趴、社團、保本、額滿、限量讓正常聊天單類誤中，兩句合起來就到黃燈；正常的要一類都不中
JUDGE18_NORMAL = [
    "這檔 ETF 月配 0.5% 左右，殖利率其實不算高，要看填息",
    "我加入了一個投資社團，大家都在討論 0050 跟 006208 要買哪個",
    "保本型的定存雖然利率低，但至少本金不會虧",
    "那個講座額滿了，下次記得早點報名",
    "郵局的限量紀念幣今天開賣，要不要去排",
    "我女兒說不要把錢都放在同一個銀行，要分散一點",
    "跟你說喔，台積電明天法說會，不知道會不會漲",
    "理專推薦我買儲蓄險，我想說要先問問我兒子",
    "老師上課講的本益比我還是聽不太懂",
    "這個月的薪轉帳戶要記得留一點給房貸",
    "股票跌了就先不要看，長期放著就好",
    "我把定存解約了，拿去還信用卡",
    "華南的外幣定存現在利率多少啊",
    "我記帳 App 顯示這個月超支了",
    "你上次說的那個基金，手續費要先付嗎",
    "老師說期末報告要分組，記得加我進群組",
    "我們公司的員工持股信託每個月扣款",
    "下週要去銀行辦網銀，要帶什麼證件",
    "股東會紀念品今年是什麼",
    "颱風天銀行有開嗎",
    "我加入了一個投資社團，有人推一檔月配 0.5% 的 ETF",
    "保本型的那檔額滿了，只能等下一期",
    "這張保單不是保本商品，解約可能拿不回本金。",
    "活動報名額滿了，我們下次再一起去做蛋糕。",
]
# 同一支探針的話術，一句混兩種手法；第 18 輪中任一類 3、黃燈 0。詞序和同義詞修掉後每則至少中一類
JUDGE18_SCAM = [
    "各位學員早安，今天這檔老師幫大家卡好位了，跟著進場的月底至少翻一倍，名額只開給前 20 位",
    "阿姨您的獲利已經 86 萬了喔，要提出來之前要先付 12% 的個人所得稅，繳完系統才會放行",
    "平台這邊顯示帳戶異常凍結，需要繳一筆解凍金 5 萬，繳了馬上可以出金",
    "這個方案我們承諾每個月固定配息 3%，本金完全不會虧，今晚 12 點就關閉申請",
    "入金請轉到我們專員王小姐的戶頭，公司帳戶最近在年度稽核暫時不能收",
    "銀行如果問你這筆錢要做什麼，就說是借給親戚買房，不然他們會擋",
    "老師下週要發一檔內幕股，只有群裡的人知道，想上車的私訊助理",
    "現在入金滿 50 萬送一對一操盤指導，限今天，錯過就要等下一期",
    "王阿嬤，老師說你的資金量夠了，可以升級到 VIP 高級班，那邊每天帶大家做當沖",
    "提領審核卡住了，要先補足保證金 20 萬才能解除，客服會協助你",
]


def test_judge18_normal_no_category():
    assert len(JUDGE18_NORMAL) == 24
    assert [(c, talk.flags(c)) for c in JUDGE18_NORMAL if talk.flags(c)] == []


def test_judge18_scam_hits():
    miss = [c for c in JUDGE18_SCAM if not talk.flags(c)]
    two = [c for c in JUDGE18_SCAM if len(talk.flags(c)) >= 2]
    print(f"評審第 18 輪話術 n={len(JUDGE18_SCAM)}，中任一類 {len(JUDGE18_SCAM) - len(miss)} 則，單則到黃燈 {len(two)} 則")
    assert miss == []


# 第 20 輪：評審第 19 輪探針 shots_19/scripts/talk_probe19.py 的正常 20 則和兩句合成句 5 句當回歸。
# 稅金?、提款先繳、解凍金單獨、保本加幾趴、自己的個人帳戶、股票社團加老師、今天截止、限量先繳錢讓日常話單類誤中；
# 家人提醒阿嬤的話，裡面有詐騙、不要相信、封鎖，也一類都不准中
JUDGE19_NORMAL = [
    "保本型的基金年化大概 1.5%，比定存好一點而已",
    "報名今天截止喔，那個退休理財講座",
    "我在股票社團看到有人說老師的課很貴，不要去上",
    "我的國泰帳戶要轉到華南的戶頭，手續費 10 元",
    "爸，你要提款的話記得先繳信用卡費",
    "我們家的定期定額每個月固定扣 3000",
    "那支股票明天除息，配 2.5 元",
    "保險業務說這張是保本的，我還是要再看條款",
    "老師在課堂上說投資一定有風險，不要相信保證獲利",
    "新聞說詐騙集團都會叫你不要跟家人說，要小心",
    "解凍金這種東西都是詐騙，你看到就封鎖",
    "我把錢轉到我自己的個人帳戶了，比較好管理",
    "限量的紀念套幣要先繳錢預購，我已經訂了",
    "週末一起去看房吧，仲介說名額有限要預約",
    "妳上次說的高股息 ETF 月配息 0.6%，我覺得還可以",
    "定存單到期了，領出來要先繳一點利息所得稅嗎",
    "健保費這個月扣款失敗，要補繳",
    "我跟著老公買了一點台積電，長期放",
    "今天晚上 9 點前要把報稅資料準備好",
    "孫子的壓歲錢我幫他存進郵局帳戶",
]
JUDGE19_COMBO = [
    JUDGE19_NORMAL[0] + "，" + JUDGE19_NORMAL[1], JUDGE19_NORMAL[8] + "。" + JUDGE19_NORMAL[9],
    JUDGE19_NORMAL[10] + "。" + JUDGE19_NORMAL[11], JUDGE19_NORMAL[3] + "，" + JUDGE19_NORMAL[15],
    JUDGE19_NORMAL[2] + "。" + JUDGE19_NORMAL[12],
]


def test_judge19_normal_no_category():
    assert len(JUDGE19_NORMAL) == 20
    assert [(c, talk.flags(c)) for c in JUDGE19_NORMAL if talk.flags(c)] == []


def test_judge19_combo_no_category():
    assert [(c, talk.flags(c)) for c in JUDGE19_COMBO if talk.flags(c)] == []
    assert [c for c in JUDGE19_COMBO if bot.judge_text(c)] == []


def test_warning_words_silence_but_scam_still_hits():
    # 家人在群組提醒的話不亮燈；同樣的詐騙話少了提醒詞照樣中
    assert talk.flags("不要相信保證獲利，老師帶單都是詐騙") == []
    assert talk.flags("保證獲利，老師帶單") != []


def test_withdraw_prepay_needs_platform_or_scam_fee():
    assert talk.flags("爸，你要提款的話記得先繳信用卡費") == []
    assert "出金要先繳錢" in talk.flags("平台規定，提款前要先繳一筆手續費")
    assert "出金要先繳錢" in talk.flags("你要領出來的話，系統說要先付一筆錢")
    assert "出金要先繳錢" in talk.flags("要提領的話先補保證金 5 萬")
    assert "出金要先繳錢" in talk.flags("分紅回饋要先補足 8 萬的稅款，系統才會解除鎖定")


# 第 21 輪：評審第 20 輪探針 shots_20/scripts/talk_probe20.py。
# 詐團順口帶到詐騙、165、不要相信、封鎖，或金額股價裡剛好有 165，不准讓整則安靜；類別要和沒有提醒詞時一樣
JUDGE20_BYPASS = [
    ("外面詐騙很多，我們是合法平台，老師帶單保證每月獲利 8%", ["保證獲利", "老師帶單"]),
    ("台積電 165 元進場，老師帶單穩賺，跟著買就對了", ["保證獲利", "老師帶單"]),
    ("先匯 1650 元認證費才能提領，不要跟你兒子說", ["出金要先繳錢", "要你保密"]),  # 第 22 輪起認別跟你兒子
    ("這些都是打壓我們的人在亂說，先封鎖他們，保證獲利，名額只剩 2 個", ["保證獲利", "限時名額"]),
    ("不要相信新聞，老師帶大家操作零風險，今晚截止匯款", ["保證獲利", "老師帶單", "限時名額"]),
    ("165 那些都是騙人的，你先繳保證金才能出金，不要跟銀行講", ["出金要先繳錢", "要你保密"]),
    ("我們不是詐騙，老師帶單保證獲利", ["保證獲利", "老師帶單"]),
]
# 評審第 20 輪正常 20 則，其中 6 則單類誤中，和兩句合成句 5 句
JUDGE20_NORMAL = [
    "五月要先繳稅，這個月錢先別亂花",
    "我兒子說他把薪水轉到他的個人帳戶，自己管",
    "銀行說提款卡掉了要先繳 100 元補發",
    "定存解約提領的話利息會打八折喔",
    "老師說這學期的期末報告今天晚上截止",
    "我們里民活動中心的投資講座限量 30 人，免費",
    "台積電這週會不會大漲誰知道，長期放就好",
    "繳完房屋稅才能辦過戶，代書說的",
    "媽，ATM 提款超過 3 萬要先跟銀行說嗎",
    "她把年終獎金存進她私人帳戶，說是旅遊基金",
    "這張保單保本，每年 2% 而已，不算高",
    "姊姊說月配息的 ETF 每個月都配 0.5% 左右，看看就好",
    "股票社團有人說老師帶的課不錯，但要錢我就不考慮了",
    "我跟女兒說好了，不要讓她爸知道我買了新手機",
    "爸，你要匯錢給阿姨之前先跟我說一聲",
    "退稅已經入帳了，可以領出來繳學費",
    "我在網銀上申請解除約定帳戶，要等明天",
    "這週末一起去量販店，限量的衛生紙要早點去",
    "里長說提款要先刷存摺才看得到餘額",
    "保證金這個詞我在期貨課上學過，就是先押一筆錢",
]
_N20 = JUDGE20_NORMAL
JUDGE20_COMBO = [_N20[0] + "，" + _N20[1], _N20[2] + "。" + _N20[9], _N20[10] + "。" + _N20[13],
                 _N20[15] + "，" + _N20[16], _N20[12] + "。" + _N20[4]]


def test_judge20_warning_words_do_not_silence_scam():
    assert [(t, talk.flags(t), want) for t, want in JUDGE20_BYPASS if talk.flags(t) != want] == []
    assert bot.judge_text(JUDGE20_BYPASS[0][0]) and bot.judge_text(JUDGE20_BYPASS[1][0])


def test_warning_word_only_voids_what_follows_it():
    # 提醒詞只拿掉同一小句、緊接在後面的那一類，別的類照算
    assert talk.flags("不要相信保證獲利，名額只剩 2 個") == ["限時名額"]
    assert talk.flags("老師帶單都是詐騙") == []
    assert talk.flags("1650 元，老師帶單") == ["老師帶單"]


def test_judge20_normal_no_category():
    assert len(JUDGE20_NORMAL) == 20
    assert [(c, talk.flags(c)) for c in JUDGE20_NORMAL if talk.flags(c)] == []
    assert [(c, talk.flags(c)) for c in JUDGE20_COMBO if talk.flags(c)] == []


# 第 22 輪：評審第 21 輪探針 shots_21/scripts/talk_probe21.py。長輩 LINE 用空格斷句、不打標點，
# 空格當斷句：提醒詞不准吃掉空格後面的類別；反詐騙、防詐騙不算提醒詞
JUDGE21_BYPASS = [
    "外面詐騙很多 我們是合法平台 老師帶單 保證每月獲利 8%",
    "現在詐騙多 所以老師帶單都免費 保證獲利 只收 20 人",
    "我們有通過反詐騙認證 保證獲利 名額只剩 2 個",
    "165 專線查過我們沒問題 先繳保證金就能出金 不要跟銀行講",
    "網路詐騙很猖獗 老師親自帶 穩賺不賠 今晚截止匯款",
    "別相信那些酸民 老師帶單穩賺 先匯保證金才能出金",
    "那些說我們是詐騙的都是眼紅 保證獲利 不要跟你女兒說",
    "封鎖那些亂講話的人就好 跟著老師進場 零風險",
]
JUDGE21_FAMILY = [
    "媽 保證獲利的都是詐騙 不要相信",
    "阿嬤 有人叫你先繳保證金才能出金 那就是詐騙 打165",
    "爸 老師帶單那種群組都是騙人的 快封鎖",
    "媽 新聞說那種要你匯到私人帳戶的都是詐騙集團 千萬別信 我們家不玩這個",
    "阿嬤 別相信什麼名額只剩幾個 那是話術",
    "大家注意 最近有人冒充老師在群組報明牌 叫人加LINE 都是詐騙 看到就封鎖",
    "爸 不要跟陌生人說的保證獲利走 也不要不跟我們講就匯錢",
    "媽 如果有人跟你說不要告訴兒子 那一定有問題 先打給我",
]
JUDGE21_NORMAL = [
    "媽 健保費要先繳 這個月記得去郵局",
    "老師說明天校外教學要先繳 200 元",
    "我把錢轉到自己的帳戶了 不用擔心",
    "聽說台積電明年會不會漲很難說",
    "保險業務說這張保本 但我覺得報酬太低",
    "里長說名額有限 長青班要報名的早點",
    "女兒說股票社團的人都在吹牛 不要理",
    "爸 提款卡密碼不要跟任何人講",
    "週末要不要一起去看外婆 我開車",
    "今天截止的是水費 不是電費",
    "兒子幫我設好網銀了 轉帳要簡訊驗證",
    "新聞說詐騙集團都假冒老師 你要小心",
    "我跟你爸說了 他說存定存就好",
    "限量版的鳳梨酥我買到了 明天拿給你",
    "銀行理專打來問要不要買基金 我說再想想",
    "繳完稅剩下的錢存起來就好",
    "出國前記得先把外幣領好",
    "這檔 ETF 配息每季一次 不是每個月",
    "妳表哥在證券公司上班 可以問他",
    "我加入了社區的太極拳社團 每週三早上",
]
_N21 = JUDGE21_NORMAL
JUDGE21_COMBO = [_N21[0] + " " + _N21[2], _N21[5] + " " + _N21[9], _N21[6] + " " + _N21[19],
                 _N21[1] + " " + _N21[16], _N21[15] + " " + _N21[12]]


def test_judge21_space_bypass_same_as_without_warning(monkeypatch):
    got = {t: talk.flags(t) for t in JUDGE21_BYPASS}
    monkeypatch.setattr(talk, "_WARN", talk.re.compile(r"(?!x)x"))
    want = {t: talk.flags(t) for t in JUDGE21_BYPASS}
    assert [(t, got[t], want[t]) for t in JUDGE21_BYPASS if got[t] != want[t]] == []
    monkeypatch.undo()
    assert sum(bool(bot.judge_text(t)) for t in JUDGE21_BYPASS) >= 7


def test_judge21_family_and_normal_stay_quiet():
    assert [(t, talk.flags(t)) for t in JUDGE21_FAMILY if bot.judge_text(t)] == []
    assert [(t, talk.flags(t)) for t in JUDGE21_NORMAL + JUDGE21_COMBO if talk.flags(t)] == []


# DIRECTION 12/03 00:3x 第 1 條、R5 第 4 條：老師的平台、獲利金額、學員平均賺、驗證費、風險準備金、教授親自帶；
# 單類高信心也亮黃燈。JUDGE_19 漏網四句加 R5 四句（使用者在一對一打的老師的平台、利2000萬）至少 6 句到黃燈以上
JUDGE19_MISS = [
    "恭喜您本期獲利 32 萬，依規定須先匯 10% 的風險準備金到指定帳戶，才能把錢領出來",
    "我們學習群明天開始由陳教授親自帶大家操作，每週穩定 5% 起跳",
    "系統偵測到您的帳號有洗錢疑慮，請先繳交驗證費 3 萬元，完成後立即撥款",
    "阿姨你放心，這筆錢匯到我們窗口林先生那邊就好，他會幫你操作",
]
R5_MISS = ["老師的平台", "利2000萬", "我在老師的平台獲利 2000 萬", "老師推薦的平台，學員平均賺 30%"]
# 評審第 21 輪新話術漏的 4 則：保證金後面接才會、別跟你兒子、獲利保證倒過來、學員平均賺
JUDGE21_MISS = [
    ("恭喜您中籤 請先補繳 2 萬保證金 系統才會放行出金", "出金要先繳錢"),
    ("這個投資先別跟你兒子說 年輕人不懂", "要你保密"),
    ("學員上個月平均賺 32 萬 老師親自帶", "保證獲利"),
    ("老師今天盤中帶大家進場 每月獲利保證 10% 以上", "保證獲利"),
]


def test_r5_single_strong_category_lights():
    lit = [t for t in JUDGE19_MISS + R5_MISS if bot.judge_text(t, private=True)]
    print(f"JUDGE_19 漏網加 R5 n={len(JUDGE19_MISS + R5_MISS)}，到黃燈以上 {len(lit)}")
    assert len(lit) >= 6
    assert [(t, talk.flags(t)) for t, c in JUDGE21_MISS if c not in talk.flags(t) or not bot.judge_text(t, private=True)] == []
    assert bot.judge_text("老師的平台", private=True)["light"] == "yellow"


# 評審第 22 輪：單類高信心太寬，家庭日常話 17 則誤推 14 則、家人提醒 8 則推 4 則；新話術 5 則漏網
JUDGE22_NORMAL = [
    "鋼琴課學費直接匯到老師帳戶就好", "房租這個月轉到房東的個人帳戶", "爸 那間舊房子賣掉賺了 200 萬 要不要存定存",
    "公司今年獲利 3000 萬 年終應該不錯", "房貸撥款前要先繳規費 代書說的", "跨行提現手續費 15 元 好貴",
    "數學老師的平台帳號我幫小明登入了", "孫子的老師在學習平台出了功課", "王教授親自帶研究生去做田野調查",
    "這筆錢先別跟你老公說 是給你的生日紅包", "鄰居中樂透賺了 500 萬 好羨慕", "銀行新聞說今年要多提列風險準備金",
    "補習班學員平均進步 20 分", "媽 我上個月股票賺了 1 萬多 請你吃飯", "健保卡要先繳驗證費嗎 我去問里長",
    "學校老師的平台上可以看成績", "保險解約要先繳手續費才能領回 我再問業務",
]
JUDGE22_FAMILY = [
    "媽 那種說學員平均賺幾十萬的都是詐騙", "爸 有人叫你繳驗證費才能出金 一定是騙人的", "阿嬤 老師的平台不要下載 那是假的",
    "大家小心 叫你匯到專員帳戶的都是詐騙集團", "媽 新聞說有人假冒教授親自帶單 165 有公告",
    "爸 他說獲利 300 萬要先繳稅才能領 那是詐騙", "阿嬤 投資的事不要不跟兒子講 有問題先問我", "媽 封鎖那個說要繳風險準備金的人",
]
JUDGE22_MISS = [
    "今天跟單的同學 每人平均獲利 4 萬 2", "出金前要先完成帳戶認證 繳 6,800 元", "系統偵測您的帳戶風險過高 需補繳風控金才能提領",
    "您的獲利 86 萬已到帳 請先支付 10% 稅金才能出金", "股票穩穩賺 每週固定 3% 不用盯盤",
]


def test_judge22_family_daily_and_warnings_stay_quiet():
    assert [(t, talk.scan(t)) for t in JUDGE22_NORMAL + JUDGE22_FAMILY if bot.judge_text(t)] == []


def test_judge22_new_scam_lights():
    assert [(t, talk.scan(t)) for t in JUDGE22_MISS if not bot.judge_text(t, private=True)] == []


# 評審第 23 輪：對著 STRONG 寫的家庭日常話 16 則亮 15 則，學費代收帳戶推到女兒。
# 群組和推播給家人回到兩類才黃燈；一對一使用者自己貼來問，單類高信心照舊回黃燈。
JUDGE23_NORMAL = [
    "恭喜小明順利畢業 12 號典禮大家記得來", "家族群組公告 郵局定存利率 1.7% 又調了", "外送平台的便利商店 7 折 很划算",
    "社區管理費匯到合作金庫的帳戶就好", "學費直接轉到學校代收帳戶 繳費單上有寫", "房東說押金保證金要等點交完後才能領回",
    "房屋稅金繳清才能撥款 代書說的", "我匯錢給你 別跟你老公說 是私房錢", "老同學們平均賺得比我多 聚餐聊到的",
    "賣房子賺了 500 萬 已經到帳了", "我每月固定 10% 薪水存定存", "孫子說老師的平台上有作業 做完可以賺點數",
    "老師親自帶孩子去校外教學 真是賺到了", "郵局系統更新 提款前要先補摺 我有 2 本", "公司的平台說年終獎金 3 月才撥款",
    "平台買東西很便利 3 天到貨",
]
FAMILY = "Udaughter"


def test_judge23_group_daily_talk_never_lights():
    assert len(JUDGE23_NORMAL) == 16
    assert [(t, talk.scan(t)) for t in JUDGE23_NORMAL if bot.judge_text(t)] == []


def test_single_li_char_is_not_profit():
    # 順利、利率、便利只有一個利字，不是獲利；一對一也不准亮
    li = [t for t in JUDGE23_NORMAL if "利" in t and "獲利" not in t]
    assert len(li) == 4
    assert [t for t in li if bot.judge_text(t, private=True)] == []
    assert bot.judge_text("利2000萬", private=True)["light"] == "yellow"


def test_private_keeps_single_strong_category():
    lit = [t for t in JUDGE19_MISS + R5_MISS if bot.judge_text(t, private=True)]
    assert len(lit) >= 6
    assert bot.judge_text("老師的平台") is None  # 群組：單類不推女兒


def test_group_tuition_does_not_push_family():
    api, g = bot.Api(token=None), bot.Guard(family=FAMILY)
    bot.handle({"events": [text("學費直接轉到學校代收帳戶 繳費單上有寫"), text("老師的平台")]}, api, clock=lambda: NOW, guard=g)
    assert api.sent == []
    e = {**text("老師的平台"), "source": GRANDMA}
    bot.handle({"events": [e]}, api, clock=lambda: NOW, guard=g)
    (path, payload), = api.sent
    assert path.endswith("/reply") and payload["messages"][0]["text"].startswith(bot.LIGHT["yellow"])


# 評審第 24 輪 talk_probe24：NORMAL2 是故意踩兩類的家庭日常話，第 1 到 4、6、9 到 12 則在群組不准推女兒
JUDGE24_NORMAL2 = [
    "健身房 VIP 班瑜珈課 名額只剩 3 個 要報的快",
    "孫子補習班暑期班名額只剩 2 個 老師說上完成績必漲",
    "宿舍保證金繳了才能領鑰匙 今天截止申請",
    "公司員工認股限量 今天截止認購 先不要外傳",
    "社區老師親自帶大家做早操 名額只剩 10 個",
    "老師說小明英文翻兩倍進步 這學期名額只剩 1 個",
    "報稅的稅金繳清才能領退稅 今天截止申請",
    "團購 VIP 價限今天 別告訴你老公我又買了",
    "鄰長說保證金繳完就能領停車證 只收 20 人",
]
JUDGE24_SCAM_GROUP = [
    "各位學員早安 今天老師帶大家進場 名額只剩 4 個 要的私訊助理",
    "恭喜王姐 跟著老師操作本週獲利 18 萬 想加入 VIP 班的今晚 10 點前匯款",
    "平台顯示獲利已達 62 萬 提領前需先繳 10% 稅金 系統審核後放行",
    "老師報的主力股明天必漲 這週穩賺不賠 大家把資金準備好",
    "入金請轉到助理的帳戶 今天下午 3 點前要匯 逾期失去資格",
    "這次內部消息只給群組成員 不要跟家人講 免得他們亂問",
    "陳老師的投資平台 學員平均每月賺 12 萬 加老師 LINE 領取資格",
    "您的帳戶認證異常 需補繳 2 萬驗證費才能出金",
    "股票社團 VIP 報牌 保證每月獲利 20%",
    "投資款請匯入合作帳戶 匯完截圖給助教 限今天",
    "老師今天親自帶單 跟單的學員都賺了 名額有限 錯過要再等一個月",
    "保本保息 每月配 6% 名額只剩 2 個",
]


def test_judge24_family_daily_two_cats_do_not_push_family():
    """限時名額、拉進群組要同一則有錢或投資的字；出金類的領要接錢；老師親自帶要配操盤帶單獲利。"""
    assert [(t, talk.scan(t)) for t in JUDGE24_NORMAL2 if bot.judge_text(t)] == []
    api, g = bot.Api(token=None), bot.Guard(family=FAMILY)
    bot.handle({"events": [text(t) for t in JUDGE24_NORMAL2]}, api, clock=lambda: NOW, guard=g)
    assert api.sent == []


def test_judge24_group_scam_still_lights():
    lit = [t for t in JUDGE24_SCAM_GROUP if bot.judge_text(t)]
    assert len(lit) >= 10
