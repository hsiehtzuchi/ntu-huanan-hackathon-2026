"""人物照片檢查：先看照片自己帶的事實，再看偵測模型。

check(image_bytes) -> {light, reasons, sources}
- light：evidence 有證據、suspicious 有點可疑、unclear 看不出來。
- 做法一三項事實檢查：C2PA 來源標記、EXIF 和圖檔文字欄位裡的生成工具名字、比對已知詐騙照片庫。
- 做法二偵測模型：只能點亮有點可疑，事實那邊有證據時以事實為準；機器沒裝模型就跳過。
全部在本機跑，照片不送去別的偵測服務。
"""
from __future__ import annotations

import functools
import io
import json
import logging
import re
from collections.abc import Callable
from pathlib import Path

from PIL import Image, ImageOps

from photo_check import model as M

MAX_BYTES = 20 * 1024 * 1024  # LINE 原圖也遠小於這個；擋掉亂丟的大檔
MATCH_BITS = 10  # 64 位元 dHash 差幾位以內算同一張；測試裡 20 張色塊圖縮 720 寬加品質 70 實測差 0 位，不同圖差 25 到 39 位；真人照的數字見 docs/photo/評測.md 第 21 到 25 行
PLAIN_BITS = 8  # 雜湊裡 1 少於 8 個或多於 56 個是純色或單純漸層，比了會亂撞，不比
LIBRARY_FILE = Path(__file__).with_name("known_photos.json")

LABELS = {"evidence": "有證據", "suspicious": "有點可疑", "unclear": "看不出來"}
NAMES = {"c2pa": "來源標記", "metadata": "圖檔資訊", "known_photos": "示範詐騙照片庫", "model": "偵測模型"}  # 上傳頁和理由句共用
TOO_BIG = f"這張圖太大了，超過 {MAX_BYTES // 2**20} MB，沒有檢查。"
NOT_CHECKED = "沒檢查"  # 讀不出或太大：燈號仍是 unclear，畫面字和查過但看不出來分開
REMINDER = "電腦也可能看錯，但真正的老師不會叫您把錢匯到私人帳戶。"
NOT_CHECKED_REMINDER = "這張沒檢查，不代表沒問題。可以截圖後再傳一次，但截圖會洗掉圖檔裡的資訊，來源標記和圖檔資訊兩項就查不到了。"  # 太大和讀不出兩種都說得通
# 評審第 14 輪：有證據要說是哪種證據，長輩才不會讀成已證實詐騙
# 評審第 15 輪：欄位是誰寫的不知道；雜湊相近只證明掛過不同名字，說不到盜來的
# 評審第 17 輪：有證據三句在寬 390 不超過 4 行；審查第 18 輪：後來加的是那一欄，他改說對方
# 評審第 21 輪第 1 件：第 20 輪拿掉提醒句的不能證明，盲測 8 次全選舊版；放回來，44 字內，寬 320 也 4 行內
AI_TRACE_REMINDER = "圖檔欄位寫著用 AI 做過或改過，這欄可能是後來加的，不代表對方詐騙，請先別照他說的做。"
# 評審第 19 輪第 2 件：中來源標記時範圍句說來源標記，提醒句也要說標記；兩種都中說標記這句，和範圍句同一種
C2PA_REMINDER = "來源標記寫著用 AI 做過或改過，標記可能是後來加的，不代表對方詐騙，請先別照他說的做。"
# 評審第 18 輪第 3 件：寬 375 也要 4 行內；審查第 22 輪：主詞寫對方，和範圍句同一個人，44 字
STOLEN_REMINDER = "這張和照片庫裡掛過不同名字的一張幾乎一樣，對方可能不是本人，但不能證明詐騙，請先別照做。"
# 評審第 16 輪：庫裡那筆只有 1 個名字時說不到掛過不同名字
LIKE_REMINDER = "這張和照片庫裡的一張幾乎一樣，不能確認對方身分，也不能證明對方詐騙，請先別照他說的做。"
# 評審第 18 輪第 2 件：大字有證據下面補一行範圍，長輩才不會讀成已證實詐騙
# 評審第 20 輪第 1 件：照片庫那種講清楚只是比對圖片，幾乎一樣留給理由和提醒句；寬 320 一行 11 字，逗號前後各一行
# 評審第 22 輪第 1 件：盲測四組都選找到的是開頭那版，改回找到的是；逗號前連逗號 11 字內，照片庫那句寫庫裡
SCOPES = {"c2pa": "找到的是來源標記，還不能證明對方詐騙。", "metadata": "找到的是圖檔裡的欄位，還不能證明對方詐騙。",
          "known_photos": "找到的是庫裡的一張，還不能證明對方詐騙。"}  # 審查第 21 輪：不說很像，和理由的幾乎一樣不同程度

# IPTC 的生成來源代碼，C2PA 和 XMP 都用這幾個字串標示 AI 生成
AI_SOURCE_TYPES = ("trainedAlgorithmicMedia", "compositeWithTrainedAlgorithmicMedia")
AI_TOOLS = ("midjourney", "dall-e", "dall·e", "chatgpt", "openai",
            "adobe firefly", "gemini", "novelai", "comfyui", "automatic1111",
            "invokeai", "leonardo.ai", "ideogram", "black forest labs", "stability ai")
# 評審第 17 輪：整個字比，修膚外掛 Imagenomic 不能比成 Imagen；審查第 18 輪：後面直接接版本號如 Imagen3、MidjourneyV6 照算
# 評審第 18 輪第 1 件：imagen 是西班牙文的影像，前面是 Google 或後面接版本號才算；Stable Diffusion 中間可以沒空白
# 審查第 19 輪：Editor de imagen 2.0 也帶版本號，所以接版本號的 imagen 要是欄位第一個字；3D 這種數字接字母不算
TOOL_RE = re.compile(r"(?<![a-z0-9])(?:" + "|".join(map(re.escape, AI_TOOLS))
                     + r"|google[\s_-]?imagen|^\s*imagen(?=[\s_-]?v?[0-9]+(?![a-z]))|stable[\s_-]*diffusion(?:xl)?)(?=v?[0-9]|[^a-z0-9]|$)",
                     re.IGNORECASE)
# 只看寫製作軟體的欄位，描述和作者欄位裡提到工具名字不算
EXIF_TOOL_TAGS = (305,)  # 只看軟體欄；評審第 18 輪：機型欄會寫 Gemini PDA、OpenAI-Camera 這種相機名字
XMP_TOOL = re.compile(r"(?:CreatorTool|softwareAgent)\s*(?:=\s*[\"']|>)([^\"'<]+)")
HASH_RE = re.compile(r"[0-9a-f]{16}")
MODEL_REASON = "電腦模型覺得這張像 AI 做的，但模型常常看錯，只當提醒。"
MODEL_MISS = "電腦模型沒看出 AI 生成的痕跡，但這不代表照片是真的。"
SMALL_SIDE = 384  # 模型吃 384 見方；評審第 5 輪量到假照縮到 250 見方後 LINE 版只抓到 1/100


def check(image_bytes: bytes, library: list[dict] | None = None,
          scorer: Callable[[bytes], float] | None | str = "auto") -> dict:
    """scorer：auto 是有裝模型就用；None 不跑模型；也可以傳自己的函式，收位元組回 0 到 1。"""
    if not isinstance(image_bytes, (bytes, bytearray)):
        raise TypeError("check() 要收圖片的位元組，不是檔名")
    if len(image_bytes) > MAX_BYTES:
        return _unclear(TOO_BIG)
    try:
        im = Image.open(io.BytesIO(image_bytes))
        im.load()
    except (OSError, Image.DecompressionBombError, ValueError):
        return _unclear("讀不出這張圖，可能不是照片檔，或是這台電腦讀不了的格式，例如 iPhone 的照片格式。")

    lib = load_library() if library is None else library
    sources = [_c2pa(bytes(image_bytes)), _metadata(im), _known(im, lib), _model(bytes(image_bytes), scorer)]
    hits = [s["detail"] for s in sources[:3] if s["hit"]]
    if hits:
        return {"light": "evidence", "reasons": hits, "sources": sources}
    # 評審第 12 輪：說出是哪幾項沒檢查，LINE 一對一沒有展開區
    skipped = [NAMES[s["check"]] for s in sources if s["hit"] is None]
    unchecked = f"另有{'、'.join(skipped)}{'一兩三四'[len(skipped) - 1]}項沒檢查。" if skipped else ""
    if sources[3]["hit"]:
        return {"light": "suspicious", "reasons": [MODEL_REASON] + ([unchecked] if skipped else []), "sources": sources}
    found = f"已查的項目沒找到可疑跡象，{unchecked}" if skipped else "沒找到可疑跡象。"
    reasons = [f"{found}這不代表照片是真的：如果是 LINE 轉傳過的照片，標記常常會被洗掉。"]
    if sources[3]["detail"] == M.WARMING:  # 要等一下再傳這句不能只藏在展開區
        reasons.append(M.WARMING)
    side = min(im.size)
    if side < SMALL_SIDE and sources[3]["detail"] == MODEL_MISS:  # 模型真的跑過、沒亮才講
        small = f"照片太小，短邊只有 {side} 點，偵測模型在這種小圖上看不準。"
        reasons.append(small)
        sources[3] = {**sources[3], "detail": f"{sources[3]['detail']}{small}"}
    return {"light": "unclear", "reasons": reasons, "sources": sources}


def label(result: dict) -> str:
    """上傳頁和 LINE 照片卡共用的燈號字；sources 是空的＝根本沒查。"""
    return LABELS[result["light"]] if result["sources"] else NOT_CHECKED


def reminder(result: dict) -> str:
    """燈號下那句；沒檢查時不說電腦看錯，請對方再傳一次；有證據時說是 AI 痕跡還是掛過不同名字的照片，兩種都中說照片庫那句；
    照片庫那筆只有 1 個名字時說不到不同名字，有 AI 痕跡就說 AI 痕跡那句，沒有就說幾乎一樣、不能確認身分。"""
    if not result["sources"]:
        return NOT_CHECKED_REMINDER
    hits = {s["check"]: s for s in result["sources"][:3] if s["hit"]}
    known = hits.pop("known_photos", None)
    if known and len(known.get("names") or []) > 1:  # 沒有 names 的舊格式當 1 個名字；2 個以上時照片庫那句比較重
        return STOLEN_REMINDER
    if hits:
        return C2PA_REMINDER if "c2pa" in hits else AI_TRACE_REMINDER
    return LIKE_REMINDER if known else REMINDER


def scope(result: dict) -> str:
    """有證據時大字下面那行，說找到的是哪種證據；和提醒句同一種，提醒說 AI 痕跡就不說照片庫。其他燈號回空字串。"""
    if result["light"] != "evidence":
        return ""
    hits = [s["check"] for s in result["sources"][:3] if s["hit"]]
    if "known_photos" in hits and reminder(result) in (STOLEN_REMINDER, LIKE_REMINDER):
        return SCOPES["known_photos"]
    return SCOPES[hits[0]]


def _unclear(reason: str) -> dict:
    return {"light": "unclear", "reasons": [reason], "sources": []}


def _model(data: bytes, scorer: Callable[[bytes], float] | None | str) -> dict:
    if scorer == "auto":
        why = M.why_missing()
        if why:
            return {"check": "model", "hit": None, "detail": why}  # None＝沒檢查，和沒找到分開
        state = M.state()
        if state == "warming":  # 伺服器剛開、模型在背景載入：不讓長輩乾等十幾秒
            return {"check": "model", "hit": None, "detail": M.WARMING}
        if state == "failed":  # 暖機就失敗了，每張重載只會又等十幾秒
            return {"check": "model", "hit": None, "detail": "偵測模型這次沒跑成。"}
        scorer = M.score
    if scorer is None:
        return {"check": "model", "hit": None, "detail": M.OFF}
    try:
        hit = scorer(data) >= M.THRESHOLD
    except Exception as e:  # noqa: BLE001 模型出錯不能讓整個檢查掛掉，事實那三項照樣回
        logging.getLogger(__name__).warning("偵測模型沒跑成：%s", e)
        return {"check": "model", "hit": None, "detail": "偵測模型這次沒跑成。"}
    return {"check": "model", "hit": hit,
            "detail": MODEL_REASON if hit else MODEL_MISS}


def _c2pa(data: bytes) -> dict:
    # ponytail: 只在 C2PA 規定放的地方找字串，沒驗簽章；想驗簽或讀完整內容時改接 c2pa-python。
    # WebP 這類其他格式的 C2PA 區塊沒讀，回 None＝沒檢查；LINE 轉傳後標記本來也幾乎都被洗掉。HEIC 沒裝外掛時 Pillow 開不了，走讀不出。
    if data[:2] != b"\xff\xd8" and data[:8] != b"\x89PNG\r\n\x1a\n":
        return {"check": "c2pa", "hit": None, "detail": "這種圖檔格式的來源標記這版沒讀。"}
    box = _jumbf(data)
    has_c2pa = b"c2pa" in box
    ai = has_c2pa and any(t.encode() in box for t in AI_SOURCE_TYPES)
    if ai:
        detail = f"圖檔的來源標記寫著這張圖{_ai_kind(box)}，這版沒驗簽章。"
    elif has_c2pa:
        detail = "這張圖帶有來源標記，沒寫是 AI 生成，這版沒驗簽章。"
    else:
        detail = "沒有來源標記。"
    return {"check": "c2pa", "hit": ai, "detail": detail}


def _jumbf(data: bytes) -> bytes:
    """收集 JPEG 的 APP11 區段或 PNG 的 caBX 區塊，C2PA 只放在這兩個地方。"""
    parts = []
    if data[:2] == b"\xff\xd8":
        i = 2
        while i + 4 <= len(data) and data[i] == 0xFF:
            marker = data[i + 1]
            if marker in (0xDA, 0xD9):  # 開始放影像資料或檔尾，後面沒有標頭區段
                break
            if marker == 0xFF or marker == 0x01 or 0xD0 <= marker <= 0xD7:  # 填充或沒有長度的標記
                i += 1 if marker == 0xFF else 2
                continue
            end = i + 2 + int.from_bytes(data[i + 2:i + 4], "big")
            if marker == 0xEB:
                parts.append(data[i + 4:end])
            i = end
    elif data[:8] == b"\x89PNG\r\n\x1a\n":
        i = 8
        while i + 8 <= len(data):
            n, kind = int.from_bytes(data[i:i + 4], "big"), data[i + 4:i + 8]
            if kind == b"caBX":
                parts.append(data[i + 8:i + 8 + n])
            if kind == b"IEND":
                break
            i += 12 + n
    return b"".join(parts)


def _metadata(im: Image.Image) -> dict:
    info = im.info
    xmp = info.get("xmp") or info.get("XML:com.adobe.xmp") or ""
    if isinstance(xmp, bytes):
        xmp = xmp.decode("utf-8", "ignore")
    if any(t in xmp for t in AI_SOURCE_TYPES):
        return _meta_hit(f"圖檔資訊標明這張圖{_ai_kind(xmp)}。")
    # 評審第 16 輪：欄位是誰寫的不知道，只說是哪種格式
    if "Steps:" in str(info.get("parameters", "")):
        return _meta_hit("圖檔裡有 Stable Diffusion 格式的提示詞欄位。")
    if any(_comfy(info.get(k)) for k in ("prompt", "workflow")):
        return _meta_hit("圖檔裡有 ComfyUI 格式的流程欄位。")
    exif = im.getexif()
    fields = [str(exif[t]) for t in EXIF_TOOL_TAGS if t in exif]
    fields += [str(info.get("Software", ""))] + XMP_TOOL.findall(xmp)
    for value in fields:
        m = TOOL_RE.search(value)
        if m:
            return _meta_hit(f"圖檔資訊寫著製作軟體是 {m.group()}，這是 AI 繪圖工具。")
    return {"check": "metadata", "hit": False, "detail": "圖檔資訊沒有生成工具的名字。"}


def _ai_kind(text: str | bytes) -> str:
    """評審第 16 輪：composite 是真照片加 AI 合成，不能說整張是 AI 生成的。"""
    trained, composite = (t if isinstance(text, str) else t.encode() for t in AI_SOURCE_TYPES)
    if composite not in text:
        return "用 AI 生成"
    return "用 AI 生成或合成過" if trained in text else "有一部分用 AI 合成"  # trained 小寫 t，不是 composite 的子字串


def _meta_hit(detail: str) -> dict:
    return {"check": "metadata", "hit": True, "detail": detail}


def _comfy(v: object) -> bool:
    """ComfyUI 自己的結構才算：prompt 的節點帶 class_type，或 workflow 有 nodes 陣列；一般 JSON 和空的 {} 不算。"""
    try:
        d = json.loads(v) if isinstance(v, str) else None
    except (ValueError, RecursionError):  # 很深的巢狀 [[[[ 會丟 RecursionError，不是 ValueError
        return False
    nodes = d.get("nodes") if isinstance(d, dict) else None
    return isinstance(d, dict) and ((isinstance(nodes, list) and any(isinstance(n, dict) and "type" in n for n in nodes))
                                    or any(isinstance(n, dict) and "class_type" in n for n in d.values()))


def _known(im: Image.Image, lib: list) -> dict:
    usable = [e for e in lib if isinstance(e, dict) and isinstance(e.get("hash"), str)
              and HASH_RE.fullmatch(e["hash"]) and _names(e)]  # 沒寫帳號名字的那筆不算，不然理由會寫掛過 0 個名字
    entries = [e for e in usable if isinstance(e.get("vhash"), str) and HASH_RE.fullmatch(e["vhash"])]  # 評審第 20 輪第 3 件：沒有或壞掉的 vhash 整筆不比，不退回只比橫向
    stale = len(usable) - len(entries)  # 評審第 21 輪第 3 件：被丟掉幾筆要說出來，行員才看得出是格式太舊
    if stale:
        _warn_stale(stale)
    if not entries:
        detail = f"示範詐騙照片庫有 {stale} 筆資料格式太舊，沒比對。" if stale else "示範詐騙照片庫沒有能比對的資料，沒比對。"
        return {"check": "known_photos", "hit": None, "detail": detail}
    up = ImageOps.exif_transpose(im)
    faces = [(_dhash_upright(f), _vhash_upright(f)) for f in (up, ImageOps.mirror(up))]  # 詐團常把盜來的照片左右翻，兩面都比
    ones = int(faces[0][0], 16).bit_count()
    if ones < PLAIN_BITS or ones > 64 - PLAIN_BITS:
        return {"check": "known_photos", "hit": None, "detail": "這張圖太單調，沒辦法和照片庫比對。"}
    # ponytail: 逐筆比對，示範庫幾十張夠快；上萬張時換 BK 樹或向量索引。
    for entry in entries:
        if any(_close(h, v, entry) for h, v in faces):
            names = _names(entry)
            # 評審第 16 輪：示範庫只有一串名字，沒有帳號紀錄；只有 1 個名字時說不到不同名字
            said = f"記著那張掛過 {len(names)} 個名字：" if len(names) > 1 else "那張只記了 1 個名字："
            return {"check": "known_photos", "hit": True, "names": names,
                    "detail": f"這張照片和示範詐騙照片庫裡的一張幾乎一樣，庫裡{said}{'、'.join(names)}。"}
    return {"check": "known_photos", "hit": False,
            "detail": f"沒比到示範詐騙照片庫裡的 {len(entries)} 張；裁切或加框過的同一張也可能比不到。"  # 評審第 20 輪第 2 件：加框 0/10
            + (f"另有 {stale} 筆格式太舊沒比。" if stale else "")}


@functools.cache
def _warn_stale(n: int) -> None:
    """同一個筆數只警告一次；每張照片都載一次庫，不快取會洗版。
    ponytail: 整個程序只記筆數，log 輪替掉就不再出現；要更穩改成每 N 分鐘最多一次。"""
    logging.getLogger(__name__).warning("照片庫有 %d 筆資料格式太舊，vhash 沒有或寫壞了，沒比對；請重產或補上 vhash", n)


def _close(h: str, v: str, entry: dict) -> bool:
    """橫向和直向都差 MATCH_BITS 以內才算；評審第 19 輪造出只有橫向撞上的條紋圖。"""
    return hamming(h, entry["hash"]) <= MATCH_BITS and hamming(v, entry["vhash"]) <= MATCH_BITS


def _names(entry: dict) -> list[str]:
    """照片庫那筆的帳號名字，只收字串，去掉空白和重複，保留原本順序。"""
    accounts = entry.get("accounts")
    return list(dict.fromkeys(n.strip() for n in accounts if isinstance(n, str) and n.strip())) if isinstance(accounts, list) else []


def dhash(image_bytes: bytes) -> str:
    """64 位元差異雜湊，十六進位字串；縮圖和重壓後幾乎不變。"""
    return _dhash_image(Image.open(io.BytesIO(image_bytes)))


def _dhash_image(im: Image.Image) -> str:
    # ponytail: 自己寫 dHash 九行，省掉 imagehash 連帶的 numpy、scipy；要抗裁切時再換 imagehash 的 phash。
    return _dhash_upright(ImageOps.exif_transpose(im))  # 手機直拍帶轉向標記，LINE 轉正後重壓；先轉正兩邊才比得到


def vhash(image_bytes: bytes) -> str:
    """直向的 64 位元差異雜湊，照片庫每筆和 dhash 一起存。"""
    return _vhash_upright(ImageOps.exif_transpose(Image.open(io.BytesIO(image_bytes))))


def _vhash_upright(im: Image.Image) -> str:
    return _dhash_upright(im.transpose(Image.Transpose.ROTATE_90))  # 轉 90 度後同一支算，比的是上下明暗


def _dhash_upright(im: Image.Image) -> str:
    px = im.convert("L").resize((9, 8), Image.Resampling.LANCZOS).tobytes()
    bits = 0
    for row in range(8):
        for col in range(8):
            bits = bits << 1 | (px[row * 9 + col] > px[row * 9 + col + 1])
    return f"{bits:016x}"


def hamming(a: str, b: str) -> int:
    return (int(a, 16) ^ int(b, 16)).bit_count()


def load_library(path: Path = LIBRARY_FILE) -> list:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []
    except (OSError, ValueError) as e:
        logging.getLogger(__name__).warning("照片庫讀不出來，當成空的：%s", e)
        return []
    return data if isinstance(data, list) else []
