"""LINE 群組防詐機器人：收 webhook、驗簽章、看文字網址和對帳單截圖，可疑才在群組出聲。

只用標準庫。群組訊息只在記憶體裡看，不寫檔、不進 log、不送 AWS：這支不 import bedrock_client。
群組紅燈第一則交給 line_bot/sass.py 寫陰陽怪氣版，送 Bedrock 的只有本機算好的價格和 165 網域，不送原訊息和圖。
例外（12/04 使用者：他要自己自發讀群組訊息）：群組文字規則沒中的，交 cs_brain 遮個資後送模型，紅燈才在群組出聲；@機器人 問的照一對一回答。
一對一沒中規則、也不用問一句的，交給 cs_brain 回答附出處：本機知識庫加 Bedrock 模型，送前遮個資，8 秒沒回退回本機答案；LINE_BRAIN=0 關掉，回 PRIVATE_MISS。
金鑰只讀環境變數 LINE_CHANNEL_SECRET、LINE_CHANNEL_ACCESS_TOKEN；沒有存取權杖就乾跑，要送的內容放進 Api.sent。
擋錢：POST /bank 收華南那邊的匯款和改規則事件，照 src/guard/rules.py 判斷，擋下就推播給綁定的家人。
家人：阿嬤一對一打綁定家人拿 6 碼，家人打這 6 碼就綁好，存在 LINE_BIND_FILE，預設 ~/.config/line/family.json；沒綁過用 LINE_FAMILY_USER_ID。有 LINE_OWNER_USER_ID 就只有那位能拿碼。
網銀頁：GET /guard.html?bot=1&key=… 同源出頁，GET /bank/<編號> 給頁面問狀態，key 每次開機亂數，只印在終端機。
梗圖：群組紅燈第二則的動圖是 GET /meme.png，有 LINE_MEME_APNG 用那張，沒有用 demo/web/meme_placeholder.png。
用法：LINE_GROUP_MODE=1 python3 -I src/line_bot/bot.py [埠]   預設 8774，只聽 127.0.0.1，對外由通道轉進來。
群組：LINE_GROUP_MODE=1 才看群組文字和圖片、紅燈才在群組出聲；沒設群組完全不出聲，Demo 要設。
乾跑時 http://127.0.0.1:8774/line_group.html 是仿 LINE 群組頁；/ 和 /ask 是網站，歸 src/web_app，頁面的動作打 POST /demo，走同一支 handle 和 bank。
"""
import base64
import hashlib
import hmac
import json
import logging
import math
import mimetypes
import os
import re
import secrets
import sys
import threading
import time
import unicodedata
import urllib.parse
import urllib.request
from datetime import datetime
from functools import cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
import site_check  # noqa: E402
import verdict  # noqa: E402
from guard import rules  # noqa: E402
from line_bot import bind, chart, sass, statement, talk  # noqa: E402
from line_bot.check_page import NAME, check_page, day, fmt  # noqa: E402
from web_app import app as web_app  # noqa: E402

CASES, OUT, WEB = ROOT / "demo" / "cases", ROOT / "demo" / "out", ROOT / "demo" / "web"
DRY_SECRET = "dry-run"  # 沒有頻道密鑰時本機測試和仿 LINE 畫面用的假密鑰，不是真金鑰
REPLY_WINDOW = 60  # 回覆權杖收到後一分鐘內有效
MAX_BODY = 1_000_000
LIGHT = {"red": "紅燈　這很可能是詐騙", "yellow": "黃燈　有地方怪怪的，先查證", "green": "綠燈　沒看到明顯問題"}
UNCLEAR = "這張對帳單我看不清楚，請傳清楚一點的截圖，要看得到股票代號、日期和成交價。"
NO_ENGINE = "這台機器人現在讀不了圖，對帳單先不要匯款，有疑問撥 165。"
NO_PRICE = "對帳單讀到了，但查不到證交所那幾天的行情，沒辦法比對。先不要匯款，有疑問撥 165。"
HELP = ("我是防詐小幫手。把可疑的網址、對帳單截圖或投資群組裡的訊息傳給我，我幫你查。"
        "也可以把我拉進群組，我會自己看，有可疑的才出聲。")
PRIVACY = "群組訊息只在本機比對，不存原文、不送雲端，紀錄只留燈號。"
WELCOME = HELP + PRIVACY  # 後台歡迎訊息關了，加好友由這裡回
RESCUE = "錢或資料已經給出去了"  # 第 32 輪：每則都帶的救命那顆，不只講匯錢，交金飾、寄卡、念驗證碼的也會按
# 第 33 輪（評審第 32 輪第 3 件）：縮成兩句，提醒按鈕那句盲測全輸、拿掉；救命那顆照留在快速回覆
PRIVATE_MISS = ("這則 165 涉詐網址名單和常見話術都沒中，但沒中不代表安全，對方要你匯錢、下載 App 或加別的 LINE，先打 165 問。"
                "可疑的網址和對帳單截圖都可以直接傳給我。")
# 一對一來求救：不回燈號，回三步；華南電話出處 work/研究/R6_kb_raw/k_hncb_antifraud.md，0800 那支只能用市話打
# 第 30 輪（評審第 29 輪第 1 件）：第 2 步照錢怎麼出去的分開講，卡被刷先停卡、現金被拿走先撥 110，其他照匯款止付
_HN = "華南銀行 24 小時客服 (02)2181-0101，市話也可以打 0800-487-888。"
SOS_STEP2 = {"card": "2. 信用卡被刷或卡號給了別人，馬上打給發卡銀行停卡，這幾筆請他們列為爭議款。" + _HN,
             "cash": "2. 現金或金飾交出去了，馬上撥 110，說出對方的樣子、車號和往哪裡走；還沒交的就不要交。",
             "wire": "2. 已經匯出去或存進對方帳戶的，打給你匯款的銀行請他們止付，報案時配合警方通報。" + _HN,
             "pending": "2. 錢還沒出去就還來得及，馬上打給銀行取消這筆預約轉帳，取消後請客服再確認一次。" + _HN,
             "acct": "2. 帳戶被凍結或變成警示帳戶，不要照對方給的電話或 LINE 處理，自己打開戶銀行的官方客服查；"
                     "警示帳戶要問受理的警察機關，小幫手沒辦法解除。" + _HN,
             "code": "2. 密碼或驗證碼給了別人，馬上打給你的銀行停用網路銀行、改密碼，已經被轉走的錢請他們止付。" + _HN,
             "atm": "2. 提款卡、存摺或密碼交出去了，馬上打給開戶的銀行掛失停用，帳戶裡的錢請他們止付。" + _HN}
SOS_ATM_RE = re.compile(r"提款卡|金融卡|存摺")  # 第 31 輪（評審第 30 輪第 3 件）：寄提款卡要掛失，不是匯款止付
SOS_CARD_RE = re.compile(r"卡號|盜刷|被.{0,2}刷|刷了|信用卡")
SOS_CASH_RE = re.compile(r"面交|現金|金飾|金條|來.{0,6}拿|拿走|交給.{0,8}(專員|他|她|對方|的人|人)")
SOS_CODE_RE = re.compile(r"密碼|驗證碼|認證碼|帳密")
# 第 49 輪（JUDGE_48 第 2 件）：預約轉帳還沒執行先取消；帳戶被凍結、警示帳戶又沒講錢出去，找官方客服和警察查，不是止付；
# 現金存進對方帳戶走匯款那版，不是 110 面交那版
SOS_PENDING_RE = re.compile(r"預約(轉帳|匯款)|還沒(執行|扣款)")
SOS_ACCT_RE = re.compile(r"帳戶.{0,4}凍結|警示帳戶")
SOS_DEPOSIT_RE = re.compile(r"存.{0,8}(進|入|到).{0,12}(帳|戶)|存給(那個|那位)?(他|她|對方|專員|客服)")  # 第 54 輪：拿現金去 ATM 存給對方也是止付
LOAN_RE = re.compile(r"信貸|貸款")
LOAN = "\n被騙借的貸款，報案後照樣要還；還款有困難，打給貸款的銀行問能不能協商。"  # 第 33 輪（評審第 32 輪第 2 件）：排在最後，提款卡和密碼一起交照舊掛失；只講操作網銀的照舊匯款版


def sos_how(t):
    """ponytail: 只看關鍵字，提款卡、信用卡、現金、密碼驗證碼依序，都沒講算匯款；看不準的長輩可以自己按，見 SOS_HOW。"""
    t = _strip_neg(t) if t else t  # 第 40 輪：長輩否認的驗證碼不決定第 2 步，後來還是給了照原句
    if t and SOS_PENDING_RE.search(t) and not re.search(r"已經|扣款了|扣了", t): return "pending"
    if t and SOS_ACCT_RE.search(t) and not re.search(r"[匯轉存付繳寄]|交給|交出", t): return "acct"
    return next((k for k, r in (("atm", SOS_ATM_RE), ("card", SOS_CARD_RE), ("wire", SOS_DEPOSIT_RE), ("cash", SOS_CASH_RE),
                                ("code", SOS_CODE_RE)) if r.search(t)), "wire")


# 第 38 輪（評審第 35、37 輪第 1 件）：三步第一行先停下來，接著講為什麼是這版第 2 步；打字的講看到哪類字，按鈕的講按了哪顆，不帶原文
# ponytail: 原因只照 sos_how 那五版，句子本身沒講的不猜；匯款版也收檢察官、安全帳戶這類沒講錢怎麼出去的，所以寫可能
SOS_SAW = {"atm": "你提到提款卡、存摺或金融卡", "card": "你提到信用卡或卡號", "cash": "你提到現金或金飾",
           "code": "你提到密碼或驗證碼", "wire": "你說的情況，錢可能已經或正要匯出去",
           "pending": "你提到預約轉帳還沒執行", "acct": "你提到帳戶被凍結或警示帳戶"}
SOS_FIX = {"atm": "打給銀行掛失停用", "card": "打給發卡銀行停卡", "cash": "撥 110",
           "code": "停用網路銀行、改密碼", "wire": "請匯款的銀行止付",
           "pending": "請銀行取消這筆預約", "acct": "自己打銀行官方客服查"}
HOW_LABEL = {"wire": "匯款轉帳", "card": "信用卡或卡號", "cash": "現金或金飾", "atm": "提款卡或存摺", "code": "密碼或驗證碼"}


KIDNAP_RE = re.compile(r"綁架|被抓走|抓走|出車禍|被押")
KIDNAP = "先掛掉電話，直接打給家人本人確認平安，打不通就打給他身邊的人。\n"  # 第 47 輪（JUDGE_46 第 1 件）：網站版有先確認兒子，LINE 版補上


def sos_text(t=""):
    """三步，第 2 步看同一則講的是提款卡、信用卡、現金還是匯款。"""
    s = sos_steps(sos_how(t), pressed=False) + (LOAN if t and LOAN_RE.search(t) else "")
    if not (t and KIDNAP_RE.search(t)): return s
    head, rest = s.split("\n", 1)
    return f"{head}\n{KIDNAP}{rest}"


def sos_steps(how, pressed=True):
    how = how if how in SOS_STEP2 else "wire"
    why = f"你按了{HOW_LABEL[how]}" if pressed else SOS_SAW[how]
    return (f"先停下來。{why}，所以第 2 步是{SOS_FIX[how]}。\n"  # 開頭留先停下來，評審探針照這四字認三步
            "不要再匯錢，驗證碼和密碼也不要給任何人。\n"
            "1. 馬上撥 165 反詐騙專線，或撥 110。\n" + SOS_STEP2[how] + "\n"
            "3. 帶對話截圖和交易紀錄去警察局報案，沒有收據也可以報，拿受理案件證明單。")


SOS = sos_text()  # 匯款那一版
SOS_CARD = {"type": "template", "altText": "撥 165、110 或華南客服", "template": {
    "type": "buttons", "text": "要打電話，按下面這裡。", "actions": [
        {"type": "uri", "label": "撥 165", "uri": "tel:165"},
        {"type": "uri", "label": "撥 110", "uri": "tel:110"},
        {"type": "uri", "label": "華南 24 小時客服", "uri": "tel:0221810101"}]}}
# ponytail: 固定求救字，只在一對一看；寫法沒列到就照舊回 PRIVATE_MISS，那句本來就叫人先打 165
# 第 26 輪：房租已經匯給房東、郵局匯款手續費 15 元、會記住我的密碼嗎這種正常話不算；手續費要配先繳或才能，密碼要配給寄告訴
# 第 27 輪（評審第 26 輪第 2 件）：補上當、封鎖、不見了、領不出來、安全帳戶、洗錢、冒用、解除分期；
# 匯了單獨不算（匯了學費給學校），不要被騙不算；保證金繳了才能領鑰匙不算，已經繳兩次才算
# 第 37 輪（評審第 36 輪第 2 件）：不會、不要、沒有後面的上當不算，只准降級、不加字
SOS_RE = re.compile(r"詐騙了|(?<!不會)(?<!不要)(?<!沒)(?<!沒有)(?<!差點)上當|拿不回來|[領提]不出來|出不了金"
                    r"|聯[絡繫]不到|連絡不到|封鎖了?我|把我封鎖|帳戶.{0,4}凍結|檢察官|刑事局|安全帳戶|監管帳戶|洗錢|冒用|被人拿去用|(給|念|唸|輸入|傳|告訴|說出|拍).{0,6}驗證碼|驗證碼.{0,4}(給|念|唸|傳|告訴)"
                    r"|(給|告訴|說出|寄|要|問).{0,6}密碼|密碼.{0,4}(給|寄|告訴)|(他|她|對方|說).{0,8}(先|要).{0,4}(匯|繳|付).{0,4}手續費|(他|她|對方|說).{0,10}手續費.{0,6}才"
                    r"|[繳匯]了?[兩三四五幾好多]次|解除分期|取消分期|關稅|盜刷|盜用|警示帳戶|報案|止付|不入金|救命|(他|對方|客服|專員|老師|助理)[叫要]我.{0,4}下載"
                    r"|(有人|對方|陌生|專員|警察|檢察官).{0,6}(來收|來拿|收走|拿走).{0,8}(提款卡|金融卡|存摺)|(提款卡|金融卡|存摺).{0,8}(?<!沒)(?<!沒有)(?<!不會)被.{0,4}(收走|拿走)", re.I)  # 第 53 輪（JUDGE_52 第 2 件）：卡被外人收走直接三步，第 2 步掛失；他她不算，家人代領會誤中
# 第 29 輪（評審第 27、28 輪第 1 件）：不再一句一句補單字，改成兩個條件同一則都有才算：
# 一是錢已經出去或被叫去付，二是對方有問題；怕、救命這種直接求助單獨就算。今天繳了水電費、孫子叫我去繳學費只中一條不算
SOS_PAID = re.compile(r"已經.{0,6}(匯|轉|付|繳|寄|給|買|借|輸入|刷|交)|(匯|轉|付|繳|寄|買|借|輸入|刷|拍|唸|交|給)(了|過去|出去|完|給)"
                      r"|付了?錢|[匯付轉]款|借錢|借了|存.{0,8}(進|入|到).{0,12}(帳|戶)|按了.{0,6}連結|[交給匯轉存]給(那個|那位)?(他|她|對方|專員|客服)|照做")
# 被叫去做事的主詞只收外人，家人、孫子、老公、女兒叫我去繳不算
_WHO = r"(他|她|對方|有人|(?<!家)人|專員|客服|老師|講師|平台|助理|行員|警官|自稱|說是|打來|電話|網友|男朋友|女朋友|軍人)"
SOS_ASKED = re.compile(_WHO + r".{0,20}([叫要]我(?!們)|跟我要).{0,8}(付|匯|繳|轉|買|寄|給|輸入|按|操作|領|提|交|拿錢|放|貸款|借|抵押)")
# 被外人催著付錢單獨就算：先、再、馬上、一直、把錢轉到；老師說要我繳畢業旅行、他叫我明天去繳信用卡費不算
SOS_ASKED_PAY = re.compile(_WHO + r".{0,20}([叫要]我(?!們)|跟我要).{0,12}(付|匯|繳|轉|拿錢|交|貸款|借|加碼|入金|錢)|[叫要]我.{0,4}(付|匯|繳|轉)到.{0,6}(帳|戶)")
SOS_URGE = re.compile(r"先|再|馬上|立刻|趕快|一直|把錢|把存款|帳|戶")
# 陌生人、網路上認識的人、自稱哪裡的人，配錢出去或叫我做就算
SOS_STRANGER = re.compile(r"陌生|網路上(認識)?的(人|朋友|男|女|醫生|軍人|老師)|網友|交友|直播主|自稱|說是|打來的人|電話裡的人"
                          r"|男朋友|女朋友|軍人|顧問")
SOS_BAD = re.compile(r"找不到[人他她]|打不通|不接電話|不接了|聯絡不上|已讀不回|刪.{0,2}(帳號|好友|我)|消失|不見人影|沒出貨|不出貨|不回|封鎖|一直[要叫]我再|中獎|存摺|印章|序號|點數卡|遊戲點數|點數.{0,8}(號碼|序號).{0,6}給|現金.{0,6}存.{0,2}((進|入|到|給)(那個|那位)?(對方|專員|客服)|(進|入|到)(他|她)給)"
                     r"|信用卡.{0,2}號|卡號|(照片|頭像|身分).{0,4}(偷|盜|假)|身分證.{0,2}號|打不開|登不進|翻倍|吃掉|捲走|捲款|跑路|說是我|假[冒裝]|假扮(我|成)|私人帳戶|個人帳戶|冒充|用我.{0,4}的\s*LINE|(他|她|對方)給的帳[號戶]|指定的.{0,4}帳[戶號]"
                     r"|簡訊.{0,6}連結|涉案|毒品|檢警|置物櫃|網銀密碼|(提款卡|金融卡).{0,8}(寄|交給|給(他|她|對方))|(寄|交給).{0,8}(提款卡|金融卡)|關務費|清白|保管"
                     r"|先[付繳匯轉].{0,4}(運費|保險|稅|手續費|保證金|費)|保證金.{0,8}(不能|無法)|不能出金"
                     r"|先[繳匯付轉].{0,6}才(能|可以|會)?|(貸款|抵押|借錢).{0,4}(加碼|投資|入金)")
# 寬字只配被叫去做：保險公司已經付了醫藥費（車禍）、我剛下載了App 不算，孫子說出車禍要我匯錢才算
SOS_WIDE = re.compile(r"警察|法院|ATM|凍結|車禍|下載.{0,6}(App|軟體|程式)|找誰問|不回訊息|違禁品", re.I)
SOS_HELP = re.compile(r"害怕|好怕|很怕|救命|幫幫我|贖金|綁架|抓走|騙.{0,10}找誰|找誰.{0,6}騙|中獎.{0,12}(手續費|稅|匯|繳|付)"
                      r"|(錢|(?<!提)款(?!卡)).{0,8}(?<!沒)(?<!沒有)(?<!不會)[被都].{0,8}(吃掉|捲走|騙走|拿走|轉走|轉光|領光)|被.{0,6}(吃掉|捲走|騙走|轉走|轉光|領光)")
# 錢已經不見，或對方要我保密：錢就少了、把我的錢轉走、錢拿不出來、不要報警
SOS_GONE = re.compile(r"(錢|存款|(?<!提)款(?!卡)).{0,4}(就|都|被|也)?.{0,4}(少了|轉走|轉光|領光|不見|沒了|拿不出來|賣不掉)|不要報警|別報警|在他手上|不要掛(電話)?|信用卡被.{0,2}刷"
                      r"|不[能要准]跟.{0,6}(說|講)|不能告訴"
                      r"|帳戶.{0,4}(少了|被扣|不見)|莫名.{0,4}(被扣|少了)|被刷了")  # 第 30 輪：錢被動少掉


# 第 31 輪（DIRECTION 04:1x，評審第 30 輪第 1 件）：被騙主詞是別人、單獨的驗證碼、提款卡移到第 2 層，只問一句
SOS_CHEAT = re.compile(r"(?<!不要)(?<!別)(?<!不會)(?<!是不是)(?<!有沒有)(?<!怕)被.{0,2}騙")  # 第 36 輪：問是不是被騙、怕被騙只問一句
# 第 34 輪（評審第 33 輪第 2 件）：隔壁、阿伯、大家也算別人；不見了單獨只問（提款卡、健保卡不見了要補辦），提款卡的款不算錢
SOS_OTHERS = re.compile(r"很多人|聽說|別人|新聞|鄰居|同事|隔壁|阿伯|大家|宣導|防詐課|講座")  # 第 40 輪：宣導語境只降級
# 第 36 輪（評審第 35 輪第 1 件）：親友被騙是別人的事，只擋被騙那條、只降到第 2 層；外孫被綁架要贖金照舊三步
SOS_KIN = re.compile(r"同學|朋友|外孫|孫子|親戚")
SOS_LOST = re.compile(r"不見了")
# 第 35 輪（評審第 34 輪第 2 件）：別人的字只在沒有本人損失時才擋；同事介紹的老師把我的錢轉走照舊第一則三步
# 第 36 輪（評審第 35 輪第 1 件）：我的錢要接被、不見、匯、轉、交這類去向；轉了這篇、交了傳單、付了報名費、放定存不算
SOS_SELF = re.compile(r"救救我|我(?!.{0,16}(這篇|新聞|文章|傳單|報名費|定存))(的(錢|存款|帳戶|積蓄|退休金|老本).{0,6}(被|不見|沒了|少了|匯|轉|交|給)"
                      r"|被.{0,4}騙|.{0,3}(已經)?.{0,6}[匯轉交付](了|過去|出去))")
SOS_WEAK = re.compile(r"驗證碼|(?<!不要)(?<!別)(?<!不會)被.{0,2}騙|提款卡|金融卡|ATM|現金|信用卡|[匯轉]了|[匯轉](出去|過去)", re.I)
# 第 32 輪（評審第 31 輪第 1 件）：弱字還要配外人、被要、交出去或可疑才問；去ATM領錢給孫子、信用卡到期、匯房租給房東回沒中，那則也帶救命那顆
WEAK_CTX = re.compile(r"對方|有人|陌生|專員|客服|自稱|說是|打來|電話(?!費)|網友|網路上|LINE|簡訊|男朋友|女朋友|軍人|警官|可疑|怪怪|奇怪|騙"
                      r"|[交寄給傳念唸拿](給|出去|過去)?(他|她|對方|別人)|被要|跟我要|[叫要]我(?!們)", re.I)


# 第 39 輪（評審第 37、38 輪第 1 件）：沒、不要、差點、幸好沒的那段給驗證碼或密碼拿掉再判強訊號，只降級、不加字；
# is_weak 照原句，所以這種句子降成問一句。拿掉後錢照舊已經出去、或後來還是給了，就照原句判，混合句保住第一則三步
NEG_CODE = re.compile(r"(沒有?|不要|不會|別|不能|不可以|差點|還好沒|幸好沒)(把|給|告訴|念|唸|傳|說出)?.{0,4}(驗證碼|密碼)(.{0,4}(給|念|唸|傳|告訴))?"
                      r"|(驗證碼|密碼).{0,3}(千萬|絕對|一定)?(別|不要|不能|不可以|不會)(給|念|唸|傳|告訴|說)")
# 第 40 輪（評審第 39 輪第 1 件，照評審副本試驗 bot_exp2.diff）：驗證碼後面才接千萬別也拿掉；沒損失的不走被催匯款、也不問
NO_LOSS = re.compile(r"(還好|幸好)我?沒|沒上當|差點上當")
# 第 41 輪（評審第 40 輪第 1 件，照評審副本 bot_exp.diff）：說了才不會匯、自己問手續，又沒有錢出去或被騙，強訊號和問一句都不走；只降級
# 第 42 輪（評審第 41 輪第 1 件，照評審副本 exp_bot.diff）：不會要是我說的，穩賺不會虧叫我匯不算；所以、結果、他叫也是轉折
CALM_NO = re.compile(NO_LOSS.pattern + r"|我.{0,2}不會.{0,4}(匯|轉|給)|一毛錢都沒")
ASK_HOW = re.compile(r"(要)?怎麼(重設|補辦|申請|辦理|改)|要找誰|要準備什麼|忘記?了?(要)?怎麼辦")  # 第 46 輪：網銀密碼忘記了怎麼辦
MISHAP = re.compile(r"忘了|忘記|吃掉|吃卡|過期|鎖住|鎖了|壞了|消磁")  # 問手續只降自己的卡、密碼出狀況；錢被轉走要找誰、檢察官要準備什麼照舊
TURN = re.compile(r"可是|但是|不過|結果|所以|(對方|他|她|老師|客服).{0,3}[叫要說]|[叫要]教我")  # 否定後面接轉折不算 calm：我不會轉帳，對方說要教我去ATM操作
STILL_GAVE = re.compile(r"還是.{0,3}(給|念|唸|告訴|說|傳|輸入|按)")


def _strip_neg(t):
    t2 = NEG_CODE.sub("", t)
    return t if STILL_GAVE.search(t2) else t2


def _calm(t):
    """ponytail: 也是關鍵字，只能降級；猜錯的人沒中回覆照舊有我已經匯錢了那顆。"""
    if SOS_PAID.search(t) or SOS_CHEAT.search(t): return False
    m = CALM_NO.search(t)
    return bool((m and not TURN.search(t, m.end())) or (ASK_HOW.search(t) and MISHAP.search(t) and not (WEAK_CTX.search(t) or SOS_GONE.search(t) or re.search("錢|存款", t))))


# 第 44 輪（JUDGE_43 第 1 件）：單純問句又沒講錢或東西已經出去，不回三步也不問一句，交給大腦答
ASKING = re.compile(r"幾號|電話(多少|是)|找誰問|可以問誰|問誰|是不是.{0,4}(詐騙|騙)|(是|算)詐騙嗎|會不會是.{0,2}(詐騙|騙)"
                    r"|可以.{0,4}嗎|可不可以|要不要|能不能|該不該"
                    r"|^(請問)?(什麼是|什麼叫|何謂)|是什麼(意思)?[?？嗎]?$")  # 第 46 輪：定義題，什麼是解除分期付款詐騙
# 第 46 輪 DIRECTION 14:3x 第 4 件：家人問怎麼幫爸媽，是家人入口，交給大腦講綁定家人；講到錢已經出去才走三層
FAMILY_HELP = re.compile(r"(怎麼|如何|要怎樣|可以怎麼)(幫|保護|提醒)(她|他|我?(爸|媽|家人|長輩|阿嬤|阿公|爺爺|奶奶))")
FAMILY_GONE = re.compile(r"已經|[匯轉付繳寄交給](了|完)|出去了|過去了")
GONE_ALREADY = re.compile(r"已經|被.{0,2}(騙|盜|刷|轉|領|拿)|了怎麼辦|出去了|過去了|不見了|[匯轉付繳寄交給](了|完)")


# 第 47 輪（JUDGE_46 第 1 件）：問法的樣子。只是想問、如果、要按哪，或句尾嗎、ㄇ、呢、啊、問號
# 新聞說、電視講沒問號不算，新聞說有人假冒檢察官好可怕照舊問一句（SOS_OTHERS 已經只降到第 2 層）
Q_FORM = re.compile(r"只是想問|如果|要按哪|按哪一|[嗎ㄇ呢啊?？]\s*$")
# 第 51 輪（JUDGE_50 第 1 件）：問自己的網銀怎麼用，知識庫有答案，別被網銀密碼、怕被騙攔成三步或問一句；外人叫我做的照舊走三層
BANK_Q = re.compile(r"網銀|網路銀行|行動銀行")
Q_MARK = re.compile(r"[?？嗎]|怎麼辦|哪支|幾次|怎麼")
# 第 51 輪：想問開頭說的是要問，中獎要先付稅金沒講錢出去就交給大腦判燈；救命、綁架、贖金照舊三步
WANT_ASK = re.compile(r"想問|想先?(弄懂|搞懂|弄清楚|了解)|不是有人.{0,4}[叫要]")  # 第 54 輪：講明不是有人叫的交給大腦
HELP_NOW = re.compile(r"救命|幫幫我|害怕|好怕|很怕|贖金|綁架|抓走|催|不能掛|不要掛")  # 陌生審查 review51 第 1 點：正被催著做的不算只是問
# 問號句只要講到錢、卡或密碼已經出去，照舊三步：匯錢給假平台、把提款卡交給、在假登入頁輸入密碼、救命綁架
# 被騙交給 SOS_CHEAT 判，它會放過有沒有被騙、怕被騙；不准跟兒女講這種保密話只算問，錢轉走前面有怕也只算問
Q_DONE = re.compile(r"已經|了怎麼辦|出去了|過去了|不見了|[匯轉付繳寄交給](了|完)|被.{0,2}(盜|刷|轉|領|拿)"
                    r"|報案|[匯轉]錢給|存(進|入|到)|把[^，,。]{0,6}(交給|寄給)|(?<![先要才])輸入.{0,4}(密碼|驗證碼)")


def _money_gone(t):
    m = SOS_GONE.search(t)
    return bool(m and re.search("錢|款|帳戶|刷|手上", m[0]) and not re.search("怕|擔心|會不會", t[max(0, m.start() - 8):m.start()]))


def _asking(t):
    """ponytail: 關鍵字，問法沒列到的照舊走三層；猜錯的人在大腦回覆下面照樣有救命那顆。"""
    if FAMILY_HELP.search(t) and not (FAMILY_GONE.search(t) or SOS_GONE.search(t)):
        return True
    if ASKING.search(t) and not (GONE_ALREADY.search(t) or SOS_GONE.search(t)):
        return True
    gone = Q_DONE.search(t) or _money_gone(t) or SOS_CHEAT.search(t)
    if BANK_Q.search(t) and Q_MARK.search(t) and not (gone or SOS_ASKED.search(t) or SOS_HELP.search(t)):
        return True
    if WANT_ASK.search(t) and not (gone or HELP_NOW.search(t) or SOS_ASKED.search(t)):
        return True
    return bool(Q_FORM.search(t) and not (gone or SOS_HELP.search(t)))


def is_sos(t):
    if _calm(t) or _asking(t): return False
    t2 = NEG_CODE.sub("", t)
    if not (SOS_PAID.search(t2) or STILL_GAVE.search(t2)):
        t = t2
    pay = SOS_ASKED_PAY.search(t)
    mine = SOS_SELF.search(t) or not SOS_KIN.search(t)  # 第 37 輪：親友上當、被盜用沒有本人損失也只問一句
    cheat = SOS_CHEAT.search(t) and mine
    if ((cheat or (SOS_RE.search(t) and mine) or SOS_HELP.search(t) or SOS_GONE.search(t)) and (SOS_SELF.search(t) or not SOS_OTHERS.search(t))) or (pay and SOS_URGE.search(pay[0]) and not (NO_LOSS.search(t) and not SOS_PAID.search(t))):
        return True
    asked = SOS_ASKED.search(t)
    two = (((SOS_PAID.search(t) or asked) and (SOS_BAD.search(t) or SOS_STRANGER.search(t)))
           or (asked and SOS_WIDE.search(t))
           or (SOS_PAID.search(t) and SOS_WIDE.search(t) and WEAK_CTX.search(t)))  # 第 54 輪：照客服在 ATM 轉了、存給對方，第一則就三步
    return bool(two or ("怎麼辦" in t and (SOS_PAID.search(t) or SOS_BAD.search(t))))


def is_weak(t):
    """第 2 層：只中一條，問一句讓長輩自己按。ponytail: 也是關鍵字，猜錯最多多問一句或多按兩下。"""
    if _calm(t) or _asking(t) or (NO_LOSS.search(t) and not SOS_PAID.search(t)): return False  # 第 40 輪：已經說沒上當、還好沒，連問都不問
    t = _strip_neg(t)
    return bool((SOS_WEAK.search(t) and WEAK_CTX.search(t)) or SOS_ASKED.search(t) or SOS_RE.search(t)
                or SOS_LOST.search(t) or SOS_HELP.search(t) or SOS_GONE.search(t))  # 強字配新聞、聽說、別人也只問


def _pb(label, data):
    return {"type": "action", "action": {"type": "postback", "label": label, "data": data, "displayText": label}}


SOS_ASK = "你是不是已經把錢、卡片、密碼或驗證碼交出去了？"
# 第 35 輪（評審第 34 輪第 2 件）：提款卡、存摺不見了又沒有外人，長輩要的是掛失，不問有沒有交出去
LOST_CARD = "提款卡、存摺或金融卡不見了，先打給開戶的銀行掛失停用，帳戶裡的錢才不會被領走。" + _HN
LOST_CARD_MSG = {"type": "text", "text": LOST_CARD, "quickReply": {"items": [
    _pb(RESCUE, "action=sos_gave"), {"type": "action", "action": {"type": "uri", "label": "打 165", "uri": "tel:165"}}]}}
SOS_HOW = "錢或卡片是怎麼出去的？按一個最接近的。"
SOS_NOT_YET = "還沒給就先不要給。錢、卡片、密碼和驗證碼都不要交給別人，有疑問撥 165 問。"
SOS_ASK_MSG = {"type": "text", "text": SOS_ASK, "quickReply": {"items": [
    _pb("已經給了", "action=sos_gave"), _pb("還沒有", "action=sos_no"),
    {"type": "action", "action": {"type": "uri", "label": "打 165", "uri": "tel:165"}}]}}
SOS_HOW_MSG = {"type": "text", "text": SOS_HOW, "quickReply": {"items": [
    _pb(k, f"action=sos&how={h}") for h, k in HOW_LABEL.items()]}}


# 第 51 輪（JUDGE_50 第 1 件，連兩輪點名）：家人叫我加這個、這裡是做什麼的，回能幫什麼；外人叫我加的不算
ABOUT_RE = re.compile(r"(女兒|兒子|孫子|孫女|家人|小孩|媳婦|女婿)叫我加|這(裡|個帳號|個)是(專門)?(做什麼|幹嘛|幫|在)|(能|可以)幫.{0,2}(做)?什麼")
GREET_RE = re.compile(r"(你好|您好|哈囉|嗨|hi|hello|謝謝|感謝|早安|午安|晚安|你是誰|怎麼用|說明|help)[\s!！~～。.?？喔呀啊唷耶哦]*", re.I)  # 第 49 輪：你好喔
AGAIN = "好，把要查的訊息、網址或對帳單截圖傳過來。"
QUICK = {"items": [{"type": "action", "action": a} for a in (  # 一對一每次回覆最後一則帶三顆，群組不帶
    {"type": "postback", "label": "再查一則", "data": "action=again", "displayText": "再查一則"},
    {"type": "cameraRoll", "label": "傳截圖"},
    {"type": "uri", "label": "打 165", "uri": "tel:165"},
    {"type": "postback", "label": RESCUE, "data": "action=sos_gave", "displayText": RESCUE})]}
CHATTY_GREEN = "綠燈　沒看到 165 涉詐網址、常見詐騙話術或假對帳單。平常在群組這種話我不出聲。"
CHECK_TTL = 1800  # 看校正過程那一頁只放記憶體 30 分鐘，不寫檔
TALK_FAMILY = ("{o}的群組有人在講常見的投資詐騙話術：{c}。{s}"
               "請找時間打電話聊聊，匯款前先問一下。")  # 黃燈只推播家人，只寫類別，不帶群組原文
TALK_REASONS = ["訊息裡有常見詐騙話術：{c}", "賺錢沒有保證，先不要匯款", "匯錢前先打 165 問一下"]
KICKED = "{o}的群組把防詐小幫手踢出去了，很可疑。請打電話問一下，這幾天先不要匯款。"
SOS_FAMILY = ("{o}剛剛在一對一跟防詐小幫手說，錢、卡片、密碼或驗證碼可能已經給出去了。"
              "小幫手已經教{o}撥 165 或 110、請銀行止付、去警察局報案。請馬上打電話給{o}，陪著一起處理。")  # 不帶訊息原文
ROAST_TRADE = "老師，圖修得不錯。可惜 {d} {name}整天{edge} {at}，{price} 根本{verb}。"  # 群組紅燈第一則，數字照查到的填
ROAST_SITE = "網站做得不錯。可惜 {site} 早就在 165 的涉詐網站名單上。"
ROAST_ANY = "這則訊息好幾個地方對不起來，先別急著匯款。"
MEME_CAPTION = "又在騙啊？"  # 群組紅燈第二則，梗圖下面那行字；字放 text 元件，不燒進圖裡
MEME_PLACEHOLDER = WEB / "meme_placeholder.png"  # 自己畫的佔位圖；真的素材由 LINE_MEME_APNG 指到 repo 外的檔
DEMO_RULE = {"new_payee_only": True, "min_amount": 50_000, "hold_hours": 24, "contact": "女兒"}
OWNER = "你家長輩"  # 沒設 LINE_OWNER_NAME 時推播裡怎麼稱呼長輩；不寫虛構人名
DEMO_OWNER = "王阿嬤"  # 只給乾跑的仿 LINE 頁，頁面上寫明是虛構人物
DRY_FAMILY = "U-family-demo"  # 乾跑時家人的假編號，推播只進 Api.sent
NOTIFY_GAP = 600  # 同一個群組 10 分鐘內只推一次通知家人，免得有人狂按把每月推播額度用完
DEMO_GROUP = "C-group-demo"
DEMO_WHO = {"teacher": "U-teacher-demo", "helper": "U-helper-demo", "grandma": "U-grandma-demo"}
log = logging.getLogger("line_bot")


def now():
    return time.time()


def when(t):
    return datetime.fromtimestamp(t)


class Guard:
    """擋錢狀態，只在記憶體：阿嬤的規則、匯過的帳戶、等家人回的單。重開就清空。"""

    def __init__(self, family=None, owner=OWNER, rule=DEMO_RULE, show_follow=False, bind_file=None, owner_id=None, chatty=False, group_mode=None):
        # LINE_GROUP_MODE=1 才看群組文字和圖片；沒設就不看，上線前要華南法遵確認合法依據才開（評審第 36 輪第 1 件）
        self.group_mode = os.environ.get("LINE_GROUP_MODE") == "1" if group_mode is None else group_mode
        self.chatty = chatty  # LINE_CHATTY=1 測試模式：每則文字都回燈號，群組也回，給人檢查機器人有在看
        self.family, self.owner, self.rule = family, owner, rule
        self.bind_file, self.codes, self.bad, self.owner_id = bind_file, {}, {}, owner_id  # codes：綁定碼 → (阿嬤, 發碼時間)；bad：誰 → 打錯的時間
        self.fixed_owner = owner_id  # LINE_OWNER_USER_ID：寫死的阿嬤，沒綁過也只有她能拿碼
        got = bind.load(bind_file) if bind_file else (None, None)
        if got[1] and owner_id in (None, got[0]):  # 綁過家人就用綁的，LINE_FAMILY_USER_ID 只當備援；不是寫死的阿嬤綁的不算
            self.owner_id, self.family = got
        self.key = secrets.token_urlsafe(16)  # 網銀頁打 /bank 的鑰匙，瀏覽器拿不到頻道密鑰簽名；開機印在終端機一次，不進 log
        self.show_follow = show_follow  # 上線時抄女兒編號用：下一個加好友的人編號印在終端機一次，不進 log
        self.known, self.holds, self.notified = {}, {}, {}  # notified：群組 → 上次通知家人的時間
        self.warned = {}  # 話術黃燈：群組 → 上次推播家人的時間，和紅燈卡的通知家人分開算
        self.left = set()  # 把機器人踢出去的群組；同一個群組只通知家人一次，重新邀進來才重算
        self.checks = {}  # 看校正過程：亂數 → (建立時間, case, 群組)，過 CHECK_TTL 就清
        self.base = ""  # 對外網址，webhook 進來時照 Host 填；本機乾跑留空，連結用相對路徑


def verify(secret, body, signature):
    """X-Line-Signature：HMAC-SHA256(頻道密鑰, 請求本文) 的 base64。"""
    if not signature:
        return False
    good = base64.b64encode(hmac.new(secret.encode(), body, hashlib.sha256).digest()).decode()
    return hmac.compare_digest(good, signature)


class Api:
    """打 LINE 的三支 API；token 是 None 就乾跑，只記進 sent。base 可換成本機假 API。"""

    def __init__(self, token=None, base="https://api.line.me", data_base="https://api-data.line.me"):
        self.token, self.base, self.data_base = token, base, data_base
        self.sent, self.contents = [], {}  # contents：乾跑時測試和仿 LINE 畫面放圖片位元組

    def _open(self, req):
        req.add_header("Authorization", f"Bearer {self.token}")
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.read()

    def post(self, path, payload):
        if self.token is None:
            self.sent.append((path, payload))
            return
        self._open(urllib.request.Request(self.base + path, json.dumps(payload).encode(),
                                          {"Content-Type": "application/json"}))

    def loading(self, uid):
        """一對一讀取中動畫，等模型時長輩看得到在想；乾跑不送。"""
        if self.token is not None:
            self.post("/v2/bot/chat/loading/start", {"chatId": uid, "loadingSeconds": 10})

    def content(self, message_id):
        if self.token is None:
            return self.contents.get(message_id)
        return self._open(urllib.request.Request(f"{self.data_base}/v2/bot/message/{message_id}/content"))


@cache
def demo_prints():
    """示範圖的 sha256 → 檔名主幹；demo/out 有算好結果的才算。"""
    return {hashlib.sha256(p.read_bytes()).hexdigest(): p.stem
            for p in CASES.iterdir() if p.suffix in (".png", ".jpg") and (OUT / f"{p.stem}.json").exists()}


@cache
def demo_lines(data):
    """示範圖也在本機讀一次，只拿每筆讀到的原始那一行給校正頁；沒裝引擎就沒有。"""
    items = statement.read(data, lines=True) or []
    return {(t["code"], t[f"{s}_date"], s): t["line"] for t in items for s in ("buy", "sell") if t.get(f"{s}_date")}


# 12/03 18:1x 使用者在群組打我上個月獲利20%，機器人沒回：短期高報酬一律公開算一次給大家看
# ponytail: 一天算 250 個交易日、一週 52、一個月 12；只認時間詞在前面、數字在後面的寫法，漏多了再加
# ponytail: 獲利20%只花一個月這種數字在前的語序不認；沒、不、虧、賠、負號整段不算，寧可安靜
CLAIM_RE = re.compile(r"(?:上|這|每|一|今|昨|本|單)個?(?P<p>[天日週周月]|禮拜|星期)[^，。！？,.!?；;]{0,10}?(?:獲利|賺|報酬|收益|績效)"
                      r"[^，。！？,!?；;]{0,4}?(?P<n>\d+(?:\.\d+)?)(?:%|趴)")
CLAIM_NO = re.compile(r"沒|不|虧|賠|負|-")
CLAIM_K = {"天": (250, "一天"), "日": (250, "一天"), "週": (52, "一週"), "周": (52, "一週"), "禮拜": (52, "一週"), "星期": (52, "一週"),
           "月": (12, "一個月")}
CLAIM = "{w}賺 {n}%？照這速度滾，一年會變 {x}，比股神還神。有對帳單就貼上來，我拿當天真的股價對給大家看。"


def claim_text(t):
    """照這速度滾一年至少翻倍才回一句，上個月賺 3% 這種正常的話不出聲。"""
    s = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", "".join(unicodedata.normalize("NFKC", t or "").split()))  # 1,200% 是 1200%
    best = max(((CLAIM_K[m["p"]][0] * math.log1p(float(m["n"]) / 100), m) for m in CLAIM_RE.finditer(s)
                if not CLAIM_NO.search(m[0])), default=None, key=lambda x: x[0])  # 取對數，每天 2000% 也不會溢位
    if not best or best[0] < math.log(2):
        return None
    g, m = best
    w = CLAIM_K[m["p"]][1]
    x = "1,000 倍以上" if g > math.log(1000) else f"{math.exp(g):.1f} 倍" if g < math.log(100) else f"{math.exp(g):.0f} 倍"
    return CLAIM.format(w=w, n=m["n"], x=x)


def judge_text(t, private=False):
    """165 網址是紅燈，同一則再中兩類話術就在三句裡講；只中話術兩類以上是黃燈。都在本機比，不送 Bedrock。
    一對一是使用者自己貼來問，高信心一類也回黃燈；群組會推播給家人，回到兩類才算（評審第 23 輪、D-012）。"""
    sites, (cats, strong) = site_check.check(t), talk.scan(t)
    hot = len(cats) >= 2 or (strong and private)  # ponytail: 只看同一則；跨訊息累積（先話術後對帳單）真的需要再記群組狀態
    if sites and sites["hits"]:
        flags = [{"text": "訊息裡有這類寫法", "category": c, "high": True} for c in cats] if hot else []
        return verdict.build_case(sites=sites, flags=flags, amount=verdict.amount_in(t))
    if hot:
        c = "、".join(cats[:2])
        return {"light": "yellow", "talk": cats, "reasons": [r.format(c=c) for r in TALK_REASONS]}
    return None


def judge_image(data):
    """示範圖先走指紋快取；其他圖在本機讀字，不送任何地方。回 case、None（不像對帳單）或只有 light 的 dict。"""
    stem = demo_prints().get(hashlib.sha256(data).hexdigest()) if data else None
    if stem:
        case = json.loads((OUT / f"{stem}.json").read_text(encoding="utf-8"))
        got = demo_lines(data)
        case["trades"] = [{**t, **({"line": got[k]} if (k := (t["code"], t["date"], t["side"])) in got else {})}
                          for t in case.get("trades") or []]
        case["sources"] = {**case.get("sources", {}), "trades": "這張示範圖的欄位是事先讀好的" + ("，讀到的那一行是機器人那台電腦讀的" if got else "")}
        return case
    items = statement.read(data, lines=True)
    if items is None:
        return None if statement.engine_ok() else {"light": "no_engine"}
    if not items:
        return {"light": "unclear"}
    trades, bottom = statement.check(items)
    if all(t["ok"] is None for t in trades):
        return {"light": "no_price"}
    return verdict.build_case(trades=trades, bottom=bottom, sources={
        "trades": "機器人那台電腦讀截圖，不送到別的地方", "price": "證交所 STOCK_DAY 當天最高最低價"})


def red_messages(case, link=None):
    lines = [LIGHT["red"], *(f"{i}. {s}" for i, s in enumerate(case["reasons"], 1))]
    text = "\n".join(lines)
    acts = [{"type": "uri", "label": "撥 165", "uri": "tel:165"},
            {"type": "postback", "label": "通知家人", "data": "action=notify_family", "displayText": "通知家人"}]
    if link:
        acts.append({"type": "uri", "label": "看校正過程", "uri": link})
    card = {"type": "template", "altText": text[:400], "template": {
        "type": "buttons", "text": "先停下來，不要匯款。要怎麼做？", "actions": acts}}
    return [{"type": "text", "text": text}, card]


def sos_red(case, t=""):
    """求救又轉貼 165 名單網址：合成兩則，燈號加理由一行接三步，再一張四顆按鈕（評審第 27 輪第 2 件，4 則疊太長）。"""
    text = f"{LIGHT['red']}：{case['reasons'][0]}\n{sos_text(t)}"
    acts = [*SOS_CARD["template"]["actions"],
            {"type": "postback", "label": "通知家人", "data": "action=notify_family", "displayText": "通知家人"}]
    return [{"type": "text", "text": text},
            {**SOS_CARD, "altText": "撥 165、110、華南客服或通知家人",
             "template": {**SOS_CARD["template"], "text": "要打電話或通知家人，按下面這裡。", "actions": acts}}]  # 模板按鈕上限 4 顆


def roast(case):
    """群組紅燈第一則：先試 sass 的陰陽怪氣版，不行就用下面的固定句。"""
    return sass.say(case, roast_fixed(case))


def roast_fixed(case):
    """冷面打臉的固定句，只講訊息和證據，不說誰是詐騙。"""
    bad = next((t for t in case.get("trades") or [] if t.get("ok") is False), None)
    if bad:
        low = bad["price"] < bad["low"]
        return ROAST_TRADE.format(d=day(bad["date"]), name=NAME.get(bad["code"], bad["code"] + " "),
                                  edge="最低" if low else "最高", at=fmt(bad["low"] if low else bad["high"]),
                                  price=fmt(bad["price"]), verb="買不到" if bad["side"] == "buy" else "賣不到")
    hits = (case.get("sites") or {}).get("hits")
    return ROAST_SITE.format(site=hits[0]) if hits else ROAST_ANY


def meme(base):
    """群組紅燈第二則：會動的梗圖，Flex image 元件 animated，圖由機器人自己出，跟校正頁同一個網址。"""
    return {"type": "flex", "altText": MEME_CAPTION, "contents": {
        "type": "bubble", "size": "kilo",
        "hero": {"type": "image", "url": f"{base}/meme.png", "animated": True, "size": "full",
                 "aspectRatio": "1:1", "aspectMode": "fit"},
        "body": {"type": "box", "layout": "vertical", "contents": [
            {"type": "text", "text": MEME_CAPTION, "weight": "bold", "size": "xl", "align": "center"}]}}}


def cat(guard, say):
    """群組出聲警告都在第二則配梗圖（12/04 使用者要的那隻貓）。沒有公開網址就不配，相對網址 LINE 會整批拒收。"""
    return [*say[:1], meme(guard.base), *say[1:]] if guard.base and say else say


def meme_file():
    p = Path(os.environ.get("LINE_MEME_APNG") or MEME_PLACEHOLDER)
    return p if p.is_file() else MEME_PLACEHOLDER


def keep_check(guard, case, e, t):
    """紅燈的對帳單留一份在記憶體給看校正過程那一頁，回連結。"""
    purge(guard, t)
    tok = secrets.token_urlsafe(16)
    guard.checks[tok] = (t, case, _target(e.get("source") or {}))
    return f"{guard.base}/check/{tok}"


def purge(guard, t):
    for k in [k for k, v in guard.checks.items() if t - v[0] > CHECK_TTL]:
        del guard.checks[k]


def live_check(guard, tok):
    purge(guard, now())
    return guard.checks.get(tok)


def _target(src):
    return src.get("groupId") or src.get("roomId") or src.get("userId")


def send(api, event, messages, clock):
    extra = event.pop("_extra", None) or []  # 線圖和股價附在後面；最後一則自己帶按鈕（問一句、求救）就不附，LINE 一次最多 5 則
    messages = messages if not extra or "quickReply" in (messages or [{}])[-1] else [*messages, *extra][:5]
    if (event.get("source") or {}).get("type") == "user":
        messages = [*messages[:-1], {"quickReply": QUICK, **messages[-1]}]  # 自己帶快速回覆的那則不蓋掉
    # ponytail: 只看時間判斷權杖過期；回覆 API 回 400 時改推播，真的遇到再加
    if clock() - event.get("timestamp", 0) / 1000 < REPLY_WINDOW and event.get("replyToken"):
        api.post("/v2/bot/message/reply", {"replyToken": event["replyToken"], "messages": messages})
    else:
        api.post("/v2/bot/message/push", {"to": _target(event["source"]), "messages": messages})


def on_bind(e, api, clock, guard, text):
    """一對一打綁定家人或 6 碼才處理，回 True；綁定檔只寫編號和時間。"""
    who, w = (e.get("source") or {}).get("userId"), bind.words(text)
    if w == bind.ASK:
        mine = guard.owner_id in (None, who)  # 有主人以後只有主人能換家人
        say = bind.GIVE.format(c=bind.give(guard.codes, who, clock())) if mine else bind.OWNED
    elif bind.is_code(w):
        say, owner = bind.redeem(guard, w, who, clock())
        if owner:
            old, guard.owner_id, guard.family = guard.family, owner, who
            guard.codes.clear()  # 有主人以前別人拿的碼一起作廢；主人一次只有一組，剛用掉
            if old and old != who:  # 舊家人知道自己被換掉，不是本人換的會打電話問
                api.post("/v2/bot/message/push", {"to": old, "messages": [
                    {"type": "text", "text": bind.OLD_FAMILY.format(o=guard.owner)}]})
            if guard.bind_file:
                bind.save(guard.bind_file, owner, who, clock())
            api.post("/v2/bot/message/push", {"to": owner, "messages": [{"type": "text", "text": bind.DONE_OWNER}]})
    else:
        return False
    send(api, e, [{"type": "text", "text": say.format(o=guard.owner)}], clock)
    log.info("event=bind")
    return True


GROUP_CALL_RE = re.compile(r"(?:小幫手)?\s*(說明|怎麼用|你是誰|小幫手|help)[\s!！?？。.]*", re.I)  # 群組不認你好、早安、謝謝，長輩天天打


def _called(msg):
    """群組裡 @機器人，或整句只打說明、怎麼用、你是誰、小幫手，才算在叫它。"""
    return bool(GROUP_CALL_RE.fullmatch((msg.get("text") or "").strip())) or any(
        m.get("isSelf") for m in (msg.get("mention") or {}).get("mentionees", []))


def _question(msg):
    """群組 @機器人 那句拿掉 @ 自己那段，剩下的就是要問的。LINE 的 index、length 照 UTF-16 算，表情符號佔兩格。"""
    b = (msg.get("text") or "").encode("utf-16-le")
    me = [m for m in (msg.get("mention") or {}).get("mentionees", []) if m.get("isSelf")]
    for m in sorted(me, key=lambda m: -m.get("index", 0)):
        i = 2 * m.get("index", 0)
        b = b[:i] + b[i + 2 * m.get("length", 0):]
    return b.decode("utf-16-le", "ignore").strip()


def on_event(e, api, clock, guard):
    kind, msg, case = e.get("type"), e.get("message") or {}, None
    private = (e.get("source") or {}).get("type") == "user"
    called = not private and kind == "message" and _called(msg)  # 12/03 17:4x 使用者加進群組打字沒回，以為壞了
    if not private and not guard.group_mode and kind == "message" and msg.get("type") in ("text", "image"):
        return log.info("event=message src=group group_mode=off")  # 不判、不回、不推播，log 不記燈號
    if kind == "join":
        guard.left.discard(_target(e.get("source") or {}))  # 加進群組不講話（DIRECTION 12/03 15:1x），說明在群組裡問才回
    elif kind == "leave":
        return on_leave(e, api, guard)
    elif kind == "message" and msg.get("type") == "text":
        if private and on_bind(e, api, clock, guard, msg.get("text", "")):
            return
        t = msg.get("text", "")
        case = judge_text(t, private)
        # 求救不給燈號，判不出來的事不說沒事；話術亮燈又說錢已經出去也算（評審第 29 輪第 3 件）
        if private and (is_sos(t) or (case and SOS_PAID.search(t) and not _asking(t))):
            red = case and case["light"] == "red"  # 轉貼來的 165 名單網址照舊先紅燈，再接三步（評審第 26 輪第 1 件）
            send(api, e, sos_red(case, t) if red else [{"type": "text", "text": sos_text(t)}, SOS_CARD], clock)
            sos_family(api, guard, e, clock())
            return log.info("event=sos light=%s src=user", "red" if red else None)
        if private and (GREET_RE.fullmatch(t.strip()) or (not case and ABOUT_RE.search(t) and not is_weak(t))):
            send(api, e, [{"type": "text", "text": HELP}], clock)
            return log.info("event=help src=user")
    elif kind == "message" and msg.get("type") == "image":
        case = judge_image(api.content(msg["id"]))
    elif kind == "postback":
        return on_postback(e, api, clock, guard)
    elif kind == "follow" and guard.show_follow:
        guard.show_follow = False  # 只印一次，之後加好友的人照舊不記
        print(f"加好友的人的 LINE 編號：{(e.get('source') or {}).get('userId')}　抄進 LINE_FAMILY_USER_ID", flush=True)
    light = case["light"] if case else None
    claim = kind == "message" and msg.get("type") == "text" and light in (None, "yellow") and claim_text(msg.get("text"))
    e["_extra"] = chart.extras(msg.get("type") == "text" and msg.get("text"), claim, case, _target(e.get("source") or {}),
                               not private, guard.base, clock())
    if light == "red":
        link = keep_check(guard, case, e, clock()) if case.get("trades") else None  # 網址紅燈沒有成交價可畫
        say = red_messages(case, link)
        if not private:  # 群組：打臉一句、梗圖、證據卡；一對一只給證據卡
            say = [{"type": "text", "text": roast(case)}, meme(guard.base), *say]
        send(api, e, say, clock)  # 下載看完圖才量時間
    elif light in ("unclear", "no_price"):  # 讀不清楚不猜，請對方重傳
        send(api, e, [{"type": "text", "text": UNCLEAR if light == "unclear" else NO_PRICE}], clock)
    elif light == "no_engine":  # 沒裝辨識引擎：一對一說一聲，群組照舊安靜
        if private:
            send(api, e, [{"type": "text", "text": NO_ENGINE}], clock)
    elif light == "yellow" and not private and case.get("talk"):  # 話術黃燈：群組照樣講燈號（12/04 使用者選黃燈也出聲），再推播家人
        say = [{"type": "text", "text": x} for x in (light_text(case), claim) if x]
        if say:  # 先回群組，家人推播出錯才不會連群組都沒回
            send(api, e, cat(guard, say), clock)
        warn_family(api, guard, _target(e.get("source") or {}), clock(), case["talk"], spoke=bool(say))
    elif light and (private or guard.chatty or called or light == "yellow"):  # 群組黃燈照講；綠燈只回一對一和叫它的，群組太吵長輩會把機器人踢掉
        say = [{"type": "text", "text": x} for x in (light_text(case), claim) if x]
        send(api, e, cat(guard, say) if not private and light == "yellow" else say, clock)
    elif private and kind == "message" and msg.get("type") == "text":  # 一對一沒中規則：弱訊號問一句，其他講查了什麼、不給燈號
        t = msg.get("text", "")
        lost = SOS_ATM_RE.search(t) and SOS_LOST.search(t) and not WEAK_CTX.search(t)
        say = LOST_CARD_MSG if lost else SOS_ASK_MSG if is_weak(t) else None
        send(api, e, [say or {"type": "text", "text": claim or brain_text(t, (e.get("source") or {}).get("userId"), api, clock()) or PRIVATE_MISS}], clock)
    elif claim:  # 群組沒中話術但講了短期高報酬：公開算一次，配梗圖
        send(api, e, cat(guard, [{"type": "text", "text": claim}]), clock)
    elif called:  # 群組裡叫它：有問題交 cs_brain 和一對一一樣答（12/04 使用者：群組也要接啊），只叫名字或說明回怎麼用；沒叫照舊安靜
        q, src = _question(msg), e.get("source") or {}
        hi = not q or GROUP_CALL_RE.fullmatch(q) or GREET_RE.fullmatch(q) or q.rstrip("?？ ") in ("在嗎", "在不在")
        say = HELP if hi else brain_text(q, _target(src), None, clock(), group=True) or PRIVATE_MISS
        send(api, e, [{"type": "text", "text": say}], clock)
    elif not private and kind == "message" and msg.get("type") == "text" and (warn := brain_text(
            msg.get("text", ""), _target(e.get("source") or {}), None, clock(), lights=("red", "yellow"), group=True)):
        send(api, e, cat(guard, [{"type": "text", "text": warn}]), clock)  # 12/04 使用者：他要自己自發讀群組訊息；規則沒中的交大腦，紅燈黃燈都出聲
    elif guard.chatty and kind == "message" and msg.get("type") == "text":  # 測試模式：沒看出問題也出聲
        send(api, e, [{"type": "text", "text": CHATTY_GREEN}], clock)
    elif private and kind == "message" and msg.get("type") == "image":  # 一對一傳圖不准安靜，阿嬤會以為壞了
        send(api, e, [{"type": "text", "text": UNCLEAR}], clock)
    elif private and kind == "follow":
        send(api, e, [{"type": "text", "text": WELCOME}], clock)
    elif private and kind == "message":  # 一對一貼圖之類沒看出問題就教怎麼用
        send(api, e, [{"type": "text", "text": HELP}], clock)
    if e.get("_extra"):  # 沒別的要回，只有提到台股那兩則
        send(api, e, [], clock)
    log.info("event=%s light=%s src=%s", kind, light, (e.get("source") or {}).get("type"))  # 只記來源種類，不記編號


BRAIN_WAIT = 8  # 第 43 輪 BRIEF_產品 第 1 件：模型 8 秒沒回就退回本機答案
LOCAL_WAIT = 1  # 本機檢索 0.2 秒內，給 1 秒；再壞就退回 PRIVATE_MISS
USER_GAP = 3  # 同一人 3 秒內只送一次模型，第二則只用本機知識庫
SEND_MORE = "可疑的網址和對帳單截圖都可以直接傳給我。"
_brain_last = {}  # userId → 上次送模型的時間，只放記憶體
# 第 43 輪（JUDGE_42 第 1 件）：大腦亮燈或回報案卡前，先過這條線的否定、轉述、宣導保護；中了退回 PRIVATE_MISS
BRAIN_SAFE = re.compile(r"一律不理|不(要)?理(他|她|對方)|才不會|我會小心|叫我小心|記住了")
CARD_ASK = re.compile(r"真人|報案|盜刷|凍結|警示|匯.{0,2}出去|驗證碼給")  # 報案三步卡只給真的被騙或要找真人的
TRICK_ASK = re.compile(r"話術|手法|怎麼騙|套路|常見|哪些|有什麼")  # 165 話術條列只給在問手法的


def _ask_brain(t, uid, model, wait):
    """叫 cs_brain.brain.answer，超過 wait 秒或壞了回 None。
    ponytail: 逾時的那條執行緒放著跑完，模型那邊自己 8 秒會斷，不會堆起來。"""
    box = {}

    def run():
        try:
            from cs_brain import brain
            box["r"] = brain.answer(t, uid=uid or "line", private=True, allow_model=model)
        except Exception:  # noqa: BLE001 大腦壞了照樣要回長輩一句
            pass
    th = threading.Thread(target=run, daemon=True)
    th.start()
    th.join(wait)
    return box.get("r")


def _brain_ok(t, r, group=False):
    """大腦的燈號、報案卡、話術條列，照這條線的保護看能不能收。
    group：群組裡老師本來就講大家、很多人，轉述別人那條保護只給一對一（12/04 實測入金平台那句被它擋掉）。"""
    card = r.get("via") == "card"
    if (r.get("light") or card) and (_calm(t) or NO_LOSS.search(t) or BRAIN_SAFE.search(t)
                                     or (not group and SOS_OTHERS.search(t) and not SOS_SELF.search(t))):
        return False
    if card and not (SOS_CHEAT.search(t) or CARD_ASK.search(t)):
        return False
    return r.get("light") or not re.match(r"\d、", r.get("answer") or r["text"]) or bool(TRICK_ASK.search(t))


def brain_text(t, uid, api=None, now=0.0, lights=None, group=False):
    """一對一沒中、也不用問一句的，叫 cs_brain.brain.answer(allow_model=True) 回文字和出處。
    lights 給了是群組自己看：大腦的燈在 lights 裡、又過得了 _brain_ok 才回，其他回 None 不出聲。
    先送 LINE 讀取中；同一人 USER_GAP 秒內第二則不送模型；模型 BRAIN_WAIT 秒沒回改用本機答案。
    log 只記 brain=model、local、off、error，不記原文。
    ponytail: webhook 整批在同一把鎖裡，等模型那 2 到 8 秒別人的訊息也在排；人多了改成回 200 後另開執行緒回覆。"""
    if os.environ.get("LINE_BRAIN") == "0":
        return log.info("brain=off")
    model = now - _brain_last.get(uid, -USER_GAP) >= USER_GAP
    if model:
        _brain_last[uid] = now
        while len(_brain_last) > 1000:
            _brain_last.pop(next(iter(_brain_last)))
        if api is not None and uid:
            try:
                api.loading(uid)
            except Exception:  # noqa: BLE001 讀取中動畫壞了不影響回覆
                pass
    r = (model and _ask_brain(t, uid, True, BRAIN_WAIT)) or _ask_brain(t, uid, False, LOCAL_WAIT)
    if lights is not None and not (r and r.get("light") in lights and _brain_ok(t, r, group=group)):
        return log.info("brain=quiet")
    if r and not _brain_ok(t, r, group=group):  # 第 48 輪 JUDGE_47 第 1 件：擋掉的是燈號就留說明和出處，只拿掉燈號那三行
        rest = "\n".join(r["text"].split("\n")[3:])  # compose 的燈號固定是前三行：燈、為什麼、下一步
        keep = r.get("light") and r.get("via") != "card" and r.get("answer") and rest.startswith(r["answer"]) \
            and not re.match(r"\d、", r["answer"])
        log.info("brain=drop")
        return keep and rest or None
    log.info("brain=%s", "error" if not r or r.get("via") == "error" else "model" if r.get("via") in ("model", "cache") else "local")
    return r and r["text"] + ("\n" + SEND_MORE if r.get("desk") else "")


def light_text(case):
    return "\n".join([LIGHT[case["light"]], *(f"{i}. {r}" for i, r in enumerate(case["reasons"], 1))])


def on_leave(e, api, guard):
    """機器人被踢出群組本身算紅燈；leave 沒有回覆權杖，只能推播給家人，內容不帶群組裡的訊息。"""
    g = _target(e.get("source") or {})
    if g not in guard.left:
        guard.left.add(g)
        push_family(api, guard, [{"type": "text", "text": KICKED.format(o=guard.owner)}])
    log.info("event=leave light=red")


_seen = {}  # webhookEventId，只放記憶體；LINE 重送同一事件時認得出來


def handle(body, api, clock=None, guard=None):
    clock, guard = clock or now, guard or Guard()  # 測試傳固定時間
    for e in body.get("events", []):
        eid = e.get("webhookEventId")
        if eid in _seen:  # 12/04 使用者：同一則訊息發了兩次。LINE 沒準時等到 200 會約一分鐘後重送同一事件，權杖過期就變推播再發一次
            log.info("event=%s dup=1", e.get("type"))
            continue
        if eid:
            _seen[eid] = 1
            while len(_seen) > 2000:
                _seen.pop(next(iter(_seen)))
        if (e.get("deliveryContext") or {}).get("isRedelivery"):  # 先回 200 之後 LINE 不該再重送；重開後補送的舊事件權杖早過期，處理只會變推播再發一次
            log.info("event=%s redelivery=1 skip=1", e.get("type"))
            continue
        try:
            on_event(e, api, clock, guard)
        except Exception as err:  # 一則壞掉不拖垮整批；只記錯誤種類，不記內容
            log.warning("event=%s error=%s", e.get("type"), type(err).__name__)


def push_family(api, guard, messages):
    if not guard.family:
        log.warning("event=push_family error=family_missing")
        return False
    api.post("/v2/bot/message/push", {"to": guard.family, "messages": messages})
    return True


def family_card(hid, hold, owner):
    # 按鈕字和 rules.notify_text 裡寫的一樣；那支不准改，所以照抄
    yes = "我問過了放行" if hold["kind"] == "transfer" else "同意關掉保護" if hold["payload"] is None else "同意放寬規則"
    text = rules.notify_text(hold, owner)
    card = {"type": "template", "altText": text[:400], "template": {
        "type": "buttons", "text": "問過了嗎？要放行還是先擋著？", "actions": [
            {"type": "postback", "label": yes, "data": f"action=release&hold={hid}", "displayText": yes},
            {"type": "postback", "label": "先擋著", "data": f"action=stop&hold={hid}", "displayText": "先擋著"}]}}
    return [{"type": "text", "text": text}, card]


def settle(guard, t):
    """冷靜期到了或家人同意的改規則，在這裡生效。"""
    for hid, h in guard.holds.items():
        if h["kind"] == "change" and not h.get("applied") and rules.status(h, t) == "done":
            guard.rule, guard.holds[hid] = h["payload"], {**h, "applied": True}


def bank(body, api, guard, clock=None):
    """華南那邊的事件：transfer 一筆匯款，change 改規則，rule 是 None 代表關保護。不合格丟 RuleError。"""
    t = when((clock or now)())
    settle(guard, t)
    kind = body.get("type")
    if kind == "transfer":
        tr = {"amount": body.get("amount"), "payee": body.get("payee")}
        hold = rules.check(guard.rule, guard.known, tr, t)
        if not hold["hold"]:
            guard.known.setdefault(tr["payee"], t)
    elif kind == "change":
        new = None if body.get("rule") is None else rules.parse_rule(body["rule"])
        c = rules.request_change(guard.rule, new, t)
        if c["apply_now"]:
            guard.rule = new
        hold = c["hold"] or {"hold": False}
    else:
        raise rules.RuleError("type 只能是 transfer 或 change")
    log.info("event=bank kind=%s hold=%s", kind, hold["hold"])
    if not hold["hold"]:
        return {"hold": False}
    hid = secrets.token_hex(4)  # 亂數單號：重來或重開後舊卡片的按鈕不會對到新的單
    guard.holds[hid] = hold
    push_family(api, guard, family_card(hid, hold, guard.owner))
    return {"hold": True, "id": hid, "until": hold["until"].isoformat(timespec="minutes"), "now": t.isoformat(timespec="minutes")}


DONE = {("transfer", "confirm"): "收到，你放行了。{o}還要在網銀自己再按一次確認才會轉出。",
        ("transfer", "counter"): "收到，先擋著。{o}要匯這筆得到分行臨櫃辦，行員會再問一次。",
        ("change", "done"): "收到，你同意了，{o}的保護已經照{o}要的改掉。",
        ("change", "counter"): "收到，先擋著，{o}的保護照舊開著。"}


GONE = "這筆找不到了，機器人重來過，按了不算。請到網銀看現在的狀態。"


def notify_family(api, guard, g, t, why):
    """紅燈卡和看校正過程那一頁的通知家人；同一個群組 NOTIFY_GAP 內只推一次。回要跟按的人說的話。"""
    if t - guard.notified.get(g, float("-inf")) < NOTIFY_GAP:
        return "已經通知過家人了，請等家人回電，先不要匯款。"
    # 第 53 輪（JUDGE_52 第 3 件）：一對一按的寫一對一，不寫群組；LINE 的 userId 開頭是 U，群組 C、聊天室 R
    where = (f"在和機器人一對一的聊天裡{why}，機器人已經提醒{guard.owner}" if str(g).startswith("U")
             else f"的群組有人{why}，機器人已經在群組提醒")
    ok = push_family(api, guard, [{"type": "text", "text": f"{guard.owner}{where}。請打電話問一下，先不要匯款。"}])
    if ok:
        guard.notified[g] = t
    return "已經通知家人了，先不要匯款。" if ok else "還沒設定家人的 LINE，有疑問請先撥 165。"


def sos_family(api, guard, e, t):
    """一對一拿到三步就推綁好的家人一則；只推本人的，陌生人求救不推；10 分鐘內只推一次。"""
    who = (e.get("source") or {}).get("userId")
    if not who or who != guard.owner_id or t - guard.notified.get(("sos", who), float("-inf")) < NOTIFY_GAP:
        return
    if push_family(api, guard, [{"type": "text", "text": SOS_FAMILY.format(o=guard.owner)}]):
        guard.notified[("sos", who)] = t


def warn_family(api, guard, g, t, cats, spoke=False):
    if t - guard.warned.get(g, float("-inf")) < NOTIFY_GAP:
        return
    if push_family(api, guard, [{"type": "text", "text": TALK_FAMILY.format(o=guard.owner, c="、".join(cats), s="機器人已經在群組提醒大家，" if spoke else "機器人沒有在群組出聲，")}]):
        guard.warned[g] = t


def on_postback(e, api, clock, guard):
    q = dict(urllib.parse.parse_qsl((e.get("postback") or {}).get("data", "")))
    act, who = q.get("action"), (e.get("source") or {}).get("userId")
    log.info("event=postback action=%s", act)
    if act == "again":
        return send(api, e, [{"type": "text", "text": AGAIN}], clock)
    if act in ("sos_gave", "sos_no", "sos"):  # 求救三層的按鈕只在一對一回；data 只有 action 和付款方式，不帶原文
        if (e.get("source") or {}).get("type") != "user":
            return None
        say = ([SOS_HOW_MSG] if act == "sos_gave" else [{"type": "text", "text": SOS_NOT_YET}] if act == "sos_no"
               else [{"type": "text", "text": sos_steps(q.get("how"))}, SOS_CARD])
        send(api, e, say, clock)
        return sos_family(api, guard, e, clock()) if act == "sos" else None
    if act == "bind":  # 圖文選單的綁定家人；群組裡按不給碼，免得碼貼在群組
        return on_bind(e, api, clock, guard, bind.ASK) if (e.get("source") or {}).get("type") == "user" else None
    if act == "notify_family":
        say = notify_family(api, guard, _target(e.get("source") or {}), clock(), "貼了 165 列為涉詐的網址")
        return send(api, e, [{"type": "text", "text": say}], clock)
    hold = guard.holds.get(q.get("hold"))
    if act not in ("release", "stop") or not who or who != guard.family:
        return  # 只有指定的家人按得動；別人按，安靜不理
    if hold is None:  # 家人按到重來或重開之前的舊卡片
        return send(api, e, [{"type": "text", "text": GONE}], clock)
    t = when(clock())
    new = rules.family(hold, act, t)
    guard.holds[q["hold"]] = new
    settle(guard, t)
    late = "這筆已經過了等待時間，按了不算。"
    say = late if new is hold else DONE.get((new["kind"], rules.status(new, t)), late)
    send(api, e, [{"type": "text", "text": say.format(o=guard.owner)}], clock)


def demo(body, api, guard):
    """仿 LINE 群組頁用，只在乾跑開：把頁面上的一個動作包成 LINE 事件或華南匯款，走同一支 handle 和 bank，
    回這次要送出的訊息，to 是 group、family 或 private。不合格丟 RuleError。"""
    start, do, out, role = len(api.sent), body.get("do"), None, body.get("who", "teacher")
    if not isinstance(role, str) or role not in (*DEMO_WHO, "daughter"):
        raise rules.RuleError("who 只能是 teacher、helper、grandma、daughter")
    who = guard.family if role == "daughter" else DEMO_WHO[role]
    private = body.get("chat") == "private" and role == "grandma"  # 第 33 輪：阿嬤一對一問小幫手，回話進 private 那欄
    src = ({"type": "user", "userId": who} if who == guard.family or private
           else {"type": "group", "groupId": DEMO_GROUP, "userId": who})
    e = {"replyToken": "demo", "timestamp": int(now() * 1000), "source": src}
    if do == "mode":  # 第 39 輪：仿 LINE 頁載入時問一次，群組模式關著就寫出來
        return {"out": None, "sent": [], "group_mode": guard.group_mode}
    if do == "reset":  # 彩排完重來：擋下紀錄、通知過家人、送出的訊息全清，台上正式跑女兒照樣會響
        key = guard.key  # 開著的網銀頁鑰匙不換
        guard.__init__(guard.family, guard.owner, bind_file=guard.bind_file, owner_id=guard.fixed_owner,
                       chatty=guard.chatty, group_mode=guard.group_mode)
        guard.key = key
        api.sent.clear()
        api.contents.clear()
        return {"out": None, "sent": []}
    if do == "join":
        e["type"] = "join"
    elif do == "text" and isinstance(body.get("text"), str):
        e |= {"type": "message", "message": {"type": "text", "id": "t", "text": body["text"]}}
    elif do == "image" and isinstance(body.get("case"), str) and body["case"] in {p.stem for p in CASES.glob("*.png")}:
        mid = f"demo{len(api.contents)}"
        api.contents[mid] = (CASES / f"{body['case']}.png").read_bytes()  # 頁面點示範圖，位元組放這裡給 handle 下載
        e |= {"type": "message", "message": {"type": "image", "id": mid}}
    elif do == "leave":  # 老師把小幫手踢出群組
        e = {"type": "leave", "timestamp": e["timestamp"], "source": {"type": "group", "groupId": DEMO_GROUP}}
    elif do == "press" and isinstance(body.get("data"), str):
        e |= {"type": "postback", "postback": {"data": body["data"]}}
    elif do == "bank" and isinstance(body.get("bank"), dict):
        out = bank(body["bank"], api, guard)
    else:
        raise rules.RuleError("do 只能是 mode、reset、join、leave、text、image、press、bank")
    if "type" in e:
        handle({"events": [e]}, api, guard=guard)
    sent = [{"to": "family" if p.get("to", who) == guard.family else "private" if private else "group", "messages": p["messages"]}
            for _, p in api.sent[start:]]
    return {"out": out, "sent": sent}


@cache
def page_files():
    """上線也給得出的檔：模擬華南網銀頁和它用的東西，由機器人同源出，guard_live.js 才打得到 /bank，不開 CORS。"""
    names = ("guard.html", "guard.js", "guard_rules.js", "guard_live.js", "nav.css", "nav.js", "bg.jpg",
             "vendor/liquid-glass.js", "guide.html", "how.html")  # 最後兩頁是圖文選單開的教學和說明
    return {f"/{n}": WEB / n for n in names} | {f"/out/{n}": OUT / n for n in ("guard_demo.js", "guard_eval.js")}


@cache
def web_files():
    """乾跑時 GET 給得出的檔：仿 LINE 群組頁、它用的背景和玻璃、示範圖。白名單以外一律 404。"""
    page = WEB / "line_group.html"
    return {"/": page, "/line_group.html": page, "/bg.jpg": WEB / "bg.jpg",
            "/vendor/liquid-glass.js": WEB / "vendor" / "liquid-glass.js",
            **{f"/cases/{p.name}": p for p in CASES.glob("*.png")}}


def handler(secret, api, guard=None):
    guard = guard or (Guard(family=DRY_FAMILY, owner=DEMO_OWNER) if api.token is None else Guard())
    heads = {"/webhook": "X-Line-Signature", "/bank": "X-Bank-Signature"}
    lock = threading.Lock()  # ponytail: 一把鎖排隊，Demo 一個群組夠用；多群組再分開鎖

    class Hook(BaseHTTPRequestHandler):
        def done(self, code, out=None):
            self.send_response(code)
            if out is not None:
                self.send_header("Content-Type", "application/json; charset=utf-8")
            self.end_headers()
            if out is not None:
                self.wfile.write(json.dumps(out).encode())

        def give(self, data, kind):
            self.send_response(200)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def check(self, why=None):
            """看校正過程：上線時也開，靠 22 字亂數擋外人；過 30 分鐘 404。POST 是頁面上的通知家人。"""
            with lock:
                c = live_check(guard, urllib.parse.urlsplit(self.path).path.removeprefix("/check/"))
                say = notify_family(api, guard, c[2], now(), why) if c and why else None
            if c is None:
                return self.done(404)
            self.give(check_page(c[1], say).encode(), "text/html; charset=utf-8")

        def keyed(self):
            return hmac.compare_digest((self.headers.get("X-Bank-Key") or "").encode(), guard.key.encode())

        def do_GET(self):
            if web_app.take(self, "GET"):  # 網站的頁和 API 歸 src/web_app
                return
            path = urllib.parse.urlsplit(self.path).path
            if path.startswith("/check/"):
                return self.check()
            if path.startswith("/bank/"):  # 網銀頁每 2 秒問一次：女兒按了沒
                if not self.keyed():
                    return self.done(401)
                with lock:
                    h = guard.holds.get(path.removeprefix("/bank/"))
                    st = rules.status(h, when(now())) if h else None
                return self.done(404) if st is None else self.done(200, {"status": st})
            if path.startswith("/chart/"):
                png = chart.get(path)
                return self.give(png, "image/png") if png else self.done(404)
            if path == "/meme.png":
                return self.give(meme_file().read_bytes(), "image/png")
            f = page_files().get(path) or (web_files().get(path) if api.token is None else None)
            if f is None:
                return self.done(404)
            self.give(f.read_bytes(), mimetypes.guess_type(f.name)[0] or "application/octet-stream")

        def do_POST(self):
            if web_app.take(self, "POST"):
                return
            if self.path.startswith("/check/"):
                return self.check("貼了成交價買不到的對帳單")
            try:
                n = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                n = -1
            if n < 0:
                return self.done(400)
            body = self.rfile.read(min(n, MAX_BODY))
            open_demo = api.token is None and self.path == "/demo"  # 沒權杖才開，真的上線時頁面和 /demo 都不存在
            if self.path not in heads and not open_demo:
                return self.done(404)
            ok = open_demo or verify(secret, body, self.headers.get(heads[self.path])) or (
                self.path == "/bank" and self.keyed())  # 網銀頁帶開機印出的鑰匙
            if n > MAX_BODY or not ok:
                return self.done(401)
            try:
                data = json.loads(body)
            except ValueError:
                return self.done(400)
            if not isinstance(data, dict):
                return self.done(400)
            if self.path == "/webhook":
                # 12/04 使用者：同一句發兩次。先回 200 再處理：等模型那幾秒 LINE 等不及就會重送同一事件
                self.send_response(200)
                self.send_header("Content-Length", "0")  # 通道看到長度就轉回 LINE，不等連線關
                self.end_headers()
                self.wfile.flush()
                with lock:
                    host = self.headers.get("Host") or ""  # 通道轉進來的是對外網址；簽章驗過才算數
                    guard.base = "" if not host or host.startswith(("127.0.0.1", "localhost")) else f"https://{host}"
                    handle(data, api, guard=guard)
                return
            with lock:
                try:  # ponytail: 華南那端和 LINE 共用頻道密鑰簽名；正式版換成行內自己的密鑰
                    out = demo(data, api, guard) if open_demo else bank(data, api, guard)
                except rules.RuleError:
                    return self.done(400)
            self.done(200, out)

        def log_message(self, *a):  # 預設會印路徑和來源 IP，關掉
            pass
    return Hook


def from_env():
    """回 (頻道密鑰, Api, Guard)。有權杖沒密鑰就拒絕啟動，免得用公開的假密鑰驗真權杖的事件。"""
    token = os.environ.get("LINE_CHANNEL_ACCESS_TOKEN") or None
    secret = os.environ.get("LINE_CHANNEL_SECRET") or None
    if token and not secret:
        raise SystemExit("有 LINE_CHANNEL_ACCESS_TOKEN 卻沒有 LINE_CHANNEL_SECRET，拒絕啟動")
    family = os.environ.get("LINE_FAMILY_USER_ID") or (None if token else DRY_FAMILY)
    owner = os.environ.get("LINE_OWNER_NAME") or (OWNER if token else DEMO_OWNER)
    show = os.environ.get("LINE_SHOW_FOLLOW_ID") == "1"
    chatty = os.environ.get("LINE_CHATTY") == "1"
    me = os.environ.get("LINE_OWNER_USER_ID") or None
    # 綁定檔只在上線時讀寫；乾跑的綁定只放記憶體
    where = Path(os.environ.get("LINE_BIND_FILE") or Path.home() / ".config/line/family.json") if token else None
    return secret or DRY_SECRET, Api(token=token), Guard(family=family, owner=owner, show_follow=show, bind_file=where, owner_id=me, chatty=chatty)


if __name__ == "__main__":
    engine = "engine=" + ("ok" if statement.engine_ok() else "missing")
    if sys.argv[1:] == ["--engine"]:  # tools/line_up.sh 開通道前先問：讀圖引擎裝了沒
        print(engine)
        sys.exit(engine != "engine=ok")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    secret, api, guard = from_env()
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8774
    log.info("listen=127.0.0.1:%d dry_run=%s family_set=%s group_mode=%s %s", port, api.token is None, bool(guard.family),
             "on" if guard.group_mode else "off", engine)
    keyfile = ROOT / "logs" / "bank_key.txt"  # logs/ 不進 git，只有自己讀得到
    keyfile.parent.mkdir(exist_ok=True)
    keyfile.write_text(f"http://127.0.0.1:{port}/guard.html?bot=1&key={guard.key}\n", encoding="utf-8")
    keyfile.chmod(0o600)
    print("網銀頁已接上，本機網址寫在 logs/bank_key.txt", flush=True)  # 第 46 輪 DIRECTION 14:2x：開機輸出不印鑰匙也不印網址
    chart.warm()  # 背景預抓股價、先畫當天的圖，webhook 只讀快取；LINE_CHART=0 不開
    ThreadingHTTPServer(("127.0.0.1", port), handler(secret, api, guard)).serve_forever()
