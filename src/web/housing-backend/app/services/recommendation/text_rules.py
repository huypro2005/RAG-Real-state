r"""Quy tắc tất định trên câu người dùng (docs/tasks/hybrid-search.md mục 9 #14-#29).

Regex hậu tố `_FOLDED` chạy trên `fold(message)` (bỏ dấu, chữ thường, khoảng trắng đơn, nên viết
`\s` thay dấu cách); `_RAW` chạy trên bản có dấu để phân biệt từ bỏ dấu bị trùng ("chợ"/"chỗ").
"""

import re
import unicodedata
from collections.abc import Sequence
from difflib import SequenceMatcher
from typing import NamedTuple

from app.services.address import (
    DISTRICTS_ONLY,
    AddressBook,
    AddressMode,
    Areas,
    WardChoice,
    plain,
)
from app.services.area_text import SPELLED_NUMBERS, AreaReader, complete_district
from app.services.recommendation.schemas import (
    POI_NAMES,
    PROPERTY_TYPES,
    ConstraintDelta,
    PlaceRequest,
    SearchConstraints,
    TurnPlan,
)

PRICE_APPROX_LOW = 0.20   # "tầm X" = từ X x (1 - 20%) ...
PRICE_APPROX_HIGH = 0.05  # ... đến X x (1 + 5%) (spec 9 #15)
LISTING_ID_MIN_DIGITS = 7   # mã tin 7-9 chữ số; ngắn hơn là số thứ tự ("căn 3")
MAX_CONFIRM_WORDS = 6       # quá dài thì không còn là câu chỉ để xác nhận/hủy

NUMBER_WORDS = SPELLED_NUMBERS | {"nhat": 1, "tu": 4}  # "căn thứ nhất", "căn thứ tư"
_WORD = "|".join(NUMBER_WORDS)
_INT = rf"\d+|{_WORD}"
_DECIMAL = rf"\d+(?:[.,]\d+)?|{_WORD}"
# "củ"/"tỏi" bỏ dấu trùng "cũ"/"tôi", nên chỉ tính khi đi sau một số.
_MONEY_UNIT = r"(?:ty|ti|trieu|tr|toi|cu)(?![a-z])"  # "2ty5": sau đơn vị có thể là chữ số
_REF_NOUN = r"(?:can|tin|cai|lo)"
# Một vị trí: "thứ hai", "số 3", "2", "đầu tiên", "cuối". Số viết bằng chữ chỉ nhận sau
# "thứ/số" vì "tầm" bỏ dấu trùng "tám".
_POSITION = rf"(?:(?:thu|so)\s(?:{_INT})|\d+|dau\stien|dau|cuoi\scung|cuoi)(?![a-z0-9])"

LISTING_ID_PATTERN = re.compile(r"\b\d{7,9}\b")  # mã tin 7-9 chữ số, dùng cho cả bản fold/có dấu
# "tìm lại từ đầu", "bỏ hết điều kiện"; "xóa điều kiện bệnh viện" chỉ bỏ một điều kiện
RESET_PATTERN_FOLDED = re.compile(r"""
    \b(?: tim\slai\stu\sdau | lam\slai\stu\sdau | bat\sdau\slai
        | bo\shet\s(?:cac\s)?dieu\skien | bo\shet(?=\s,|\stim|\sroi|$)
        | xoa\s(?:het\s)?(?:cac\s)?dieu\skien
          (?!\s(?:benh|truong|cho|gia|dien|phong|khu|quan|loai))
    )\b""", re.VERBOSE)
# "toàn thành phố", "quận nào cũng được", "đâu cũng được"
ANY_AREA_PATTERN_FOLDED = re.compile(r"""
    \b(?: toan\s(?:thanh\spho|tp|tphcm|sai\sgon)(?!\sthu\sduc)
        | (?:quan|khu\svuc|khu)\snao\scung\sduoc | dau\scung\sduoc )\b""", re.VERBOSE)
OWN_HOME_PATTERN_FOLDED = re.compile(r"\b(?:dinh\sgia|nha\s(?:cua\s)?toi|ban\sduoc\sbao\snhieu)\b")
# Bí danh địa điểm → tên (không dấu) có trong pois; khoá so với cả cụm sau khi bỏ từ đệm
ALIASES = {
    "uit": "cong nghe thong tin", "cntt": "cong nghe thong tin", "bk": "dai hoc bach khoa",
    "bach khoa": "dai hoc bach khoa", "hcmut": "dai hoc bach khoa",
    "khtn": "khoa hoc tu nhien", "hcmus": "khoa hoc tu nhien", "kinh te": "kinh te thanh pho",
    "ueh": "kinh te thanh pho", "xhnv": "khoa hoc xa hoi", "ussh": "khoa hoc xa hoi",
    "tdtu": "ton duc thang", "spkt": "cong nghe ky thuat thanh pho",  # SPKT nay đổi tên (OSM)
    "su pham ky thuat": "cong nghe ky thuat thanh pho",
}
# Viết tắt KHÔNG tra bằng pois mà để Goong: "đhqg" gần nhất trong pois là Bách khoa (Q10), trong
# khi ĐHQG-HCM ở Thủ Đức. Giá trị là tên đầy đủ gửi Goong và dùng để kiểm kết quả.
GOONG_ONLY = {"dhqg": "dai hoc quoc gia thanh pho ho chi minh"}
# "gần <từ chỉ loại> <tên riêng>": nhóm poi là từ chỉ loại, nhóm rest là phần còn lại của câu
POI_ALT = "dai hoc|dh|cao dang|hoc vien|thpt|thcs|truong|benh vien|bv|cho"
PLACE_PATTERN_FOLDED = re.compile(
    rf"\b(?:gan|canh|sat|quanh|toi|den|cach)\s+(?:(?P<poi>{POI_ALT})\s+)?(?P<rest>[a-z0-9 ]+)")
# Phần sau "gần trường" không phải tên: "trong vòng 1km", "cho con đi học"
NOT_A_NAME_FOLDED = re.compile(r"""
    \b(?: trong\s(?:\d\S*|vong|ban\skinh|khoang|pham\svi|tam)
        | cho\s(?:con|be|chau|tre|cac|em|gia\sdinh|nguoi|tien) )\b.*""", re.VERBOSE)
REMOVE_PLACE_PATTERN_FOLDED = re.compile(
    r"\b(?:bo|xoa|khong can)\s+(?:(?:dieu\skien|yeu\scau)\s+)?gan\b")
# Cụm cho phép coi câu là làm lại từ đầu khi câu không nêu điều kiện mới
RESET_HINTS_FOLDED = re.compile(r"""
    \b(?: reset | tu\sdau | (?:lam|tim|bat\sdau)\s(?:lai|moi) | bat\sdau | xoa | quen
        | bo\s(?:het|tat\sca) | huy\s(?:het|tat\sca) | (?:cai|can|nha|nhu\scau|yeu\scau)\skhac
    )\b""", re.VERBOSE)
SAME_NAME_RATIO = 0.85   # LLM chép sai một chữ: "etow2" cho "etown2"
AREA_ONLY_FOLDED = re.compile(r"(?:quan|huyen|q|phuong|p|xa)\s?\w+")  # "mình làm ở Quận 1"
MAX_CLEARED_FIELDS = 5  # bỏ nhiều hơn chừng này trong một câu thì không khác gì làm lại từ đầu
POI_KINDS = {"truong": "truong_hoc", "thpt": "truong_hoc", "thcs": "truong_hoc",
             "dai hoc": "truong_hoc", "dh": "truong_hoc", "cao dang": "truong_hoc",
             "hoc vien": "truong_hoc", "benh vien": "benh_vien", "bv": "benh_vien", "cho": "cho"}
KEEP_POI_WORD = {"dai hoc", "dh", "cao dang", "hoc vien", "thpt", "thcs"}  # nằm trong tên riêng
# Hết tên riêng: từ nối, quận, giá, số lượng
NAME_STOP = {"o", "tai", "quan", "huyen", "phuong", "q", "duoi", "tren", "khoang", "tam", "gia",
             "co", "voi", "de", "va", "ma", "can", "thi", "khong", "nhe", "nua", "hon", "gan",
             "ban", "den", "ra", "len", "xuong", "thoi"}
# "tu", "nha" cũng là tên ("bệnh viện Từ Dũ", "chợ Nhà Bè"): chỉ là từ nối khi đứng sau tên
LATE_STOP = {"tu", "nha", "cho"}  # "cho": "gần trường học cho con"
NAME_UNITS = {"ty", "tr", "trieu", "pn", "phong", "m2", "km", "m", "met", "tang", "lau"}
# Phần đầu chỉ là mô tả loại ("trường học", "bệnh viện lớn"): không phải tên riêng. "đa khoa"
# chỉ là mô tả khi đứng cuối; "bệnh viện đa khoa Sài Gòn" là tên. "từ" không có ("bệnh viện Từ Dũ").
GENERIC_NAME = re.compile(r"^(?:(?:hoc|lon|nho|tot|cong|tu nhan|quoc te|dan lap|chat luong|mam non|"
                          r"tieu hoc|ban tru)\b\s*|(?:da khoa|chuyen khoa)\s*$)")
# Câu có số + đơn vị khoảng cách: "8 km", "tầm 12 km", "500m", "3 cây số" (không phải "60 m vuông")
DISTANCE_PATTERN_FOLDED = re.compile(
    r"\b(\d+(?:[.,]\d+)?)\s*(km|met|cay\sso|m(?!\s*(?:2|vuong)))\b")
# Câu có nhắc loại BĐS: khớp "căn hộ", "nhà", "loại nào cũng được"; không khớp "bệnh viện".
PROPERTY_WORDS_PATTERN_FOLDED = re.compile(
    r"\b(?:loai|can\sho|chung\scu|nha|dat|biet\sthu|lien\ske|shophouse|kho|xuong)\b"
)
# "loại (nhà đất) nào cũng được", "không nhất thiết căn hộ", "bỏ điều kiện loại nhà đất" của
# phương án nới: bỏ điều kiện loại (spec 9 #32b)
ANY_KIND_PATTERN_FOLDED = re.compile(r"""
    \b(?: loai\s(?:nha\s(?:dat\s)?)?(?:nao|gi)\scung\sduoc | khong\snhat\sthiet
        | bo\sdieu\skien\sloai\snha\sdat )\b""", re.VERBOSE)
# Từ khóa loại BĐS theo thứ tự ưu tiên (cụ thể trước chung sau); "đất" xử lý riêng ở _RAW.
KIND_KEYWORDS_FOLDED = (
    (re.compile(r"\bdat\snen\b"), "dat_nen_du_an"),
    (re.compile(r"\b(?:biet\sthu|lien\ske)\b"), "biet_thu_lien_ke"),
    (re.compile(r"\b(?:shophouse|nha\spho\sthuong\smai)\b"), "shophouse"),
    (re.compile(r"\bnha\smat\s(?:pho|tien)\b"), "nha_mat_pho"),
    (re.compile(r"\b(?:can\sho|chung\scu)\b"), "can_ho"),
    (re.compile(r"\bnha\s(?:rieng|pho(?!\sthuong)|hem|trong\shem)\b"), "nha_rieng"),
    (re.compile(r"\b(?:nha\skho|nha\sxuong|kho\sxuong|kho\sbai)\b"), "kho_xuong"),
)
# "đất"/"dat" nhưng không phải "đạt"/"đặt"; "nhà đất" là bất động sản nói chung
LAND_PATTERN_RAW = re.compile(r"(?<!\bnhà )(?<!\bnha )\b(?:đất|dat)\b")
# Phần câu đứng TRƯỚC từ khóa: "không cần căn hộ", "bỏ nhà phố" -> từ khóa bị phủ định
NEGATED_PATTERN_FOLDED = re.compile(r"(?:khong\s(?:can|lay|muon|phai)|bo|tru)\s$")
CHEAPER_PATTERN_FOLDED = re.compile(r"\b(?:re|giam|bot|thap\shon)\b")  # "rẻ hơn", "giảm bớt"
# Số + đơn vị tiền: "3 tỷ", "một tỷ rưỡi", "900tr"; không khớp "2 phòng ngủ", "70m2".
MONEY_PATTERN_FOLDED = re.compile(rf"\b(?:{_DECIMAL}|chuc|tram|vai)\s?{_MONEY_UNIT}")
# price_min chỉ nhận khi có "trên/từ/ít nhất/tối thiểu <số> <tiền|đến>" (spec 9 #24):
# "trên 6 tỷ", "từ 4 đến 6 tỷ", "tối thiểu phải 8 tỷ"; không khớp "trên 100m2".
MIN_PRICE_PATTERN_FOLDED = re.compile(rf"""
    \b(?:tren|tu|it\snhat|toi\sthieu|hon)\s(?:phai\s|la\s)?(?:{_DECIMAL})\s?
    (?:{_MONEY_UNIT}|(?:den|toi)\b)""", re.VERBOSE)
# "tầm/khoảng/xấp xỉ/gần 3 tỷ"; "cỡ"/"độ" chỉ nhận có dấu (bỏ dấu trùng "có"/"đó").
APPROX_PATTERN_FOLDED = re.compile(rf"""
    \b(?:tam|khoang|xap\sxi|gan)\s(?:la\s|muc\s)?(?:{_DECIMAL})\s?{_MONEY_UNIT}""",
                                   re.VERBOSE)
APPROX_PATTERN_RAW = re.compile(rf"\b(?:cỡ|độ)\s(?:{_DECIMAL})\s?(?:tỷ|triệu|tr|ty|trieu)(?![a-z])")
EXACT_PRICE_PATTERN_FOLDED = re.compile(r"\bdo\slai\b")  # "6 tỷ đổ lại" = giá tối đa
# Số tiền đầu tiên trong câu: "3 tỷ", "2 tỷ rưỡi", "3 tỷ 8", "900tr"; làm gốc của "tầm X"
FIRST_MONEY_PATTERN_FOLDED = re.compile(
    r"(\d+(?:[.,]\d+)?)\s?(ty|ti|toi|trieu|tr|cu)(?![a-z])"
    r"(?:\s?(ruoi|\d{1,3})\b(?!\s?(?:m|pn|phong|tang|lau|tr|ty)))?")
# Câu ngắn chỉ để xác nhận / hủy giá trị đang chờ (spec 9 #29d)
YES_PATTERN_FOLDED = re.compile(r"\b(?:u|um|uh|dung|ok|oke|oki|okay|vang|chuan|dong\sy)\b")
# Câu chỉ để bảo "tìm đi": có cụm đồng ý và mọi từ còn lại chỉ là từ đệm (search-confirm.md S2)
CONFIRM_SEARCH_FOLDED = re.compile(
    r"\b(?:ok|oke|oki|okay|okie|okela|chot|dong\sy|xong|du\sroi|duoc|vang|da|u|uh|um"
    r"|tim(?:\skiem)?(?=\s(?:di|luon|ngay|giup|nhe|thoi)\b|$))\b")
CONFIRM_FILLERS = {"tim", "di", "luon", "ngay", "nhe", "nha", "nhen", "roi", "giup", "cho", "minh",
                   "toi", "ban", "em", "e", "anh", "chi", "a", "oi", "thoi", "do", "kiem", "du",
                   "thong", "tin", "y", "dong"}
# "tìm nhà đi" cũng là bảo tìm; "tìm nhà" mới là câu mở đầu
SEARCH_HOUSE_RAW = re.compile(r"\b(?:tìm|tim) (?:nhà|nha) (?=(?:đi|di|luôn|luon|ngay)\b)")
SEARCH_NOW_FOLDED = re.compile(r"\btim\s(?:luon|ngay|di)\b")
NOT_YET_FOLDED = re.compile(r"\b(?:khong|chua|khoan|dung|ko)\s(?:\w+\s)?tim\s(?:luon|ngay|di)\b")
# "bỏ qua", "không biết", "sao cũng được": sang câu gợi ý kế tiếp (S3)
SKIP_FOLDED = re.compile(r"""
    (?: bo\squa | skip | chua\s(?:biet|ro|nghi) | tuy\sban
        | (?:khong|ko)(?:\s(?:biet|ro|can|co|quan\strong|phai))?
        | (?:sao|gi|the\snao|bao\snhieu)\s(?:cung\sduoc|cung\sok) )
    (?:\s(?:nhe|nha|di|a|ban|lam|nua|dau|cau|nay))*""", re.VERBOSE)
# Số trong câu cộc lốc, kể cả "bảy mươi", "mười hai", "một trăm hai mươi"
_SHORT = rf"(?:(?:{_WORD})\s)?(?:muoi|tram)(?:\s(?:{_WORD}|tram|linh|lam))*|{_DECIMAL}"
_SHORT_END = r"(?:\s(?:thoi|nhe|nha|a))*"
# `??`: thử không có từ đứng trước đã, vì "tám mươi" bỏ dấu trùng "tầm mươi"
SHORT_NUMBER_FOLDED = re.compile(
    rf"((?:(?:tam|khoang|duoi|tren|tu|it\snhat|toi\sda)\s)??({_SHORT})){_SHORT_END}")
SHORT_RANGE_FOLDED = re.compile(
    rf"(?:tu\s)?({_SHORT})\s(?:den|toi)\s({_SHORT}){_SHORT_END}")
SHORT_DIGIT_RANGE_FOLDED = re.compile(  # "3-5" bỏ dấu "-" còn "3 5"
    rf"(\d+(?:[.,]\d+)?)\s(\d+(?:[.,]\d+)?){_SHORT_END}")
# Diện tích LLM đọc phải có trong câu: "60", "1.000", "5x20", "tám mươi mét vuông"
NUMBER_RAW = re.compile(r"(?<![\d.,])\d+(?:[.,]\d+)*")
SIZE_RAW = re.compile(r"(\d+(?:[.,]\d+)?)\s?[x×]\s?(\d+(?:[.,]\d+)?)")
APPROX_AREA_FOLDED = re.compile(r"\b(?:tam|khoang|xap\sxi|gan|co)\s\d[\d.,]*\s?(?:m|met)")
SPELLED_AREA_FOLDED = re.compile(rf"\b(?:{_WORD}|tram|linh|lam)\s(?:m2|m|met)\b")
APPROX_AREA_MARGIN = 10  # "khoảng 80m2" -> 70-90 (prompt của TurnInterpreter)
NO_PATTERN_FOLDED = re.compile(r"\b(?:khong|thoi|giu\snguyen|huy)\b")
# "lệch 10%", "sai số 5": tỷ lệ người dùng tự nói cho khoảng "tầm X"
RATIO_PATTERN_FOLDED = re.compile(r"\b(?:lech|sai\sso|chenh\slech)\s(\d+(?:[.,]\d+)?)\b")
# "nâng/tăng ngân sách" và "giảm/hạ ngân sách"; "tang" bỏ dấu trùng "tầng" nên chỉ nhận có dấu.
RAISE_PATTERN_RAW = re.compile(r"\b(?:nâng|tăng)\b|\bnang\s(?:ngan|len|gia)")
LOWER_PATTERN_RAW = re.compile(
    r"\b(?:giảm|hạ)\s(?:ngân sách|xuống|giá)|\b(?:giam|ha)\s(?:ngan|xuong|gia)"
)
# Số + "PN/phòng ngủ/phòng" (trừ phòng tắm/vệ sinh/khách); "2 lầu", "tầng 12" không khớp.
BEDROOMS_PATTERN_FOLDED = re.compile(rf"""
    \b({_INT})\s?(?:pn|phong\sngu|phong(?!\s(?:tam|ve\ssinh|khach|wc)))(?![a-z])""",
                                     re.VERBOSE)
MAX_BEDROOMS_FOLDED = re.compile(
    rf"\b(?:duoi|toi\sda|khong\squa|it\shon)\s{BEDROOMS_PATTERN_FOLDED.pattern}", re.VERBOSE)
# "căn 1, 2 và 4", "căn thứ 2 với căn thứ 3", "lô 2 với lô 4"
REF_PATTERN_FOLDED = re.compile(rf"""
    \b{_REF_NOUN}\s({_POSITION}
        (?:\s(?:,|va|voi|hoac)\s(?:{_REF_NOUN}\s)?{_POSITION})*)""", re.VERBOSE)
POSITION_PATTERN_FOLDED = re.compile(_POSITION)
FIRST_N_PATTERN_FOLDED = re.compile(rf"\b({_INT})\s{_REF_NOUN}\sdau\b")  # "3 căn đầu"
# POI chỉ hợp lệ khi câu nhắc đúng từ, để phân biệt "chợ" với "cho con" (spec 9 #18).
POI_MENTIONS_RAW = {
    "truong_hoc": re.compile(r"\b(?:trường|truong|trg)\b"),
    "benh_vien": re.compile(r"\b(?:bệnh viện|benh vien|bv)\b"),
    "cho": re.compile(r"\bchợ\b|\b(?:gần|gan|cách|cach)\s+cho\b"),
}
# Nơi không thuộc 3 loại POI: không bao giờ là điều kiện cứng, chuyển vào sở thích mềm. Cụm
# viết đúng cách tin đăng gọi nơi đó (không kèm "gần") để xếp hạng theo từ khóa khớp được.
SOFT_PLACES_FOLDED = (
    (re.compile(r"\b(?:trung\stam\sthuong\smai|tttm)\b"), "trung tâm thương mại, tttm"),
    (re.compile(r"\bcong\svien\b"), "công viên"),
    (re.compile(r"\bsieu\sthi\b"), "siêu thị"),
    (re.compile(r"\bmetro\b"), "metro"),
)


def fold(text: str) -> str:
    """'Phường Thủ Đức, Q.7' -> 'phuong thu duc , q 7'; giữ dấu , . giữa hai chữ số."""
    text = plain(text)
    text = re.sub(r"(?<!\d)[.,]|[.,](?!\d)", lambda m: " , " if m.group() == "," else " ", text)
    return " ".join(re.sub(r"[^a-z0-9,.]+", " ", text).split())


def phrases(soft_query: str | None) -> list[str]:
    """'yên tĩnh, view sông' -> ['yên tĩnh', 'view sông'] (sở thích mềm ngăn cách bằng dấu phẩy)."""
    return [part.strip() for part in (soft_query or "").split(",") if part.strip()]


class Correction(NamedTuple):
    """Kết quả MessageRules.correct: plan đã sửa + những gì code đã bác/đọc lại từ câu."""

    plan: TurnPlan
    ignored: list[str]        # điều kiện LLM đề xuất nhưng câu không nói rõ, nên chưa áp dụng
    typed_price: float | None  # số tiền khách gõ (triệu), để báo lỗi bằng đúng số đó
    areas: Areas = Areas()     # khu vực trong câu, đã phân loại cũ/mới


def complete_short_answer(message: str, asking: str | None) -> str:
    """Câu cộc lốc viết đủ ý theo câu vừa hỏi: "3" -> "3 phòng ngủ", "3-5" -> "từ 3 đến 5 tỷ" (S4).

    Từ "dưới", "khoảng"... được giữ nguyên; chỉ diện tích là số trần mới hiểu là "trên"."""
    if asking == "ward_district":
        return complete_district(message)
    said = fold(message)
    if asking == "amenities" and "gan" not in said.split() and len(said.split()) <= 4:
        raw = unicodedata.normalize("NFC", message).lower()
        if any(pattern.search(raw) for pattern in POI_MENTIONS_RAW.values()):
            return f"gần {message}"
    if match := SHORT_NUMBER_FOLDED.fullmatch(said):
        bare, last = match[1] == match[2], match[2]
        words = message.split()[:len(match[1].split())]  # bỏ "thôi", "nhé" ở cuối
        rooms = amount = " ".join(words).strip(" .,!")
    elif match := SHORT_RANGE_FOLDED.fullmatch(said) or SHORT_DIGIT_RANGE_FOLDED.fullmatch(said):
        bare, rooms, last = False, f"từ {match[1]}", match[2]
        amount = f"từ {match[1]} đến {last}"
    else:
        return message
    if asking == "bedrooms":
        return f"{rooms} phòng ngủ"
    if asking == "area_size":
        return f"diện tích {'trên ' if bare else ''}{amount} m2"
    if asking == "budget":
        in_million = "tram" in last.split() or last.isdigit() and int(last) >= 100
        return f"{amount} {'triệu' if in_million else 'tỷ'}"
    return message


class MessageRules:
    """Quy tắc tất định trên tin nhắn của lượt này; code có quyền bác đề xuất của LLM."""

    def __init__(self, message: str):
        self.message = message
        self.raw = unicodedata.normalize("NFC", message).lower()
        self.text = fold(message)

    def correct(
        self, plan: TurnPlan, current: SearchConstraints, book: AddressBook = DISTRICTS_ONLY,
        mode: AddressMode = "old", pending: Sequence[WardChoice] = (),
    ) -> Correction:
        """TurnPlan đã sửa kèm ghi chú; `pending` là phường đang chờ người dùng chọn quận."""
        plan = plan.model_copy(deep=True)
        if RESET_PATTERN_FOLDED.search(self.text):  # C45: LLM hay coi đó là search + chép lại
            plan.intent = "reset"
        delta = plan.set_fields
        reset = plan.intent == "reset"
        ignored: list[str] = []
        typed_price = self._correct_price(delta, current, ignored)
        # "giảm xuống 3 tỷ" là giá tối đa mới (spec 9 #16), không phải "rẻ hơn 10%"
        delta.cheaper = (delta.cheaper and bool(CHEAPER_PATTERN_FOLDED.search(self.text))
                         and delta.price_max is None and delta.price_min is None)
        self._correct_bedrooms(delta, ignored)
        self._correct_area_size(delta, current, ignored)
        self._correct_places(delta, current, ignored)
        self._correct_pois(delta, current, ignored)
        self._correct_property_kinds(plan, delta, reset)
        areas = Areas() if ANY_AREA_PATTERN_FOLDED.search(self.text) else AreaReader(book).read(
            self.message, mode, [*delta.district_names, *delta.ward_names],
            () if reset else pending, () if reset else book.old_districts(current.area_ids),
            [place.name for place in delta.near_places])
        delta.district_names = list(areas.districts)  # chỉ giữ tên code đã xác nhận
        delta.ward_names = [pick.ward.full_name for pick in areas.wards]
        self._correct_clear_fields(plan, areas.adds)
        asks_area = bool(areas.unclear or areas.unknown)
        new_area = asks_area or any(areas[:2]) and book.ids(areas) != current.area_ids
        if self._wipes_without_being_asked(plan, current, new_area):
            plan.intent, plan.clear_fields, reset = "refine", [], False
        own_home = plan.intent == "other_mode" and OWN_HOME_PATTERN_FOLDED.search(self.text)
        if plan.intent in ("chitchat", "other_mode") and not own_home and (
                self._adds_conditions(plan, current, new_area)):
            plan.intent = "refine" if current != SearchConstraints() else "search"
        if (plan.intent in ("search", "refine") and "?" in self.raw and not plan.clear_fields
                and not asks_area
                and delta.model_copy(update={"soft_query": None}) == ConstraintDelta()):
            plan.intent = "ask_detail"  # câu hỏi không có điều kiện mới thì không có gì để tìm lại
        if reset:  # sở thích cũ mà LLM chép lại không được rò sang (spec 9 #1)
            old = {fold(part) for part in phrases(current.soft_query)}
            delta.soft_query = ", ".join(
                part for part in phrases(delta.soft_query) if fold(part) not in old
            ) or None
        return Correction(plan, ignored, typed_price, areas)

    def _wipes_without_being_asked(
        self, plan: TurnPlan, current: SearchConstraints, new_area: bool
    ) -> bool:
        """LLM muốn xóa sạch điều kiện mà câu không bảo vậy ("đã bán", "tìm nhà")."""
        wipes = plan.intent == "reset" or len(plan.clear_fields) > MAX_CLEARED_FIELDS
        return wipes and not RESET_HINTS_FOLDED.search(self.text) and not self._adds_conditions(
            plan.model_copy(update={"clear_fields": []}), current, new_area)

    @staticmethod
    def _adds_conditions(plan: TurnPlan, current: SearchConstraints, new_area: bool) -> bool:
        """Plan có điều kiện tìm MỚI; LLM chép lại điều kiện đang có (câu "hi") thì không tính."""
        delta = plan.set_fields.model_copy(update={
            "soft_query": None, "district_names": [], "ward_names": []})
        kinds = {t for kind in delta.property_kinds for t in PROPERTY_TYPES[kind]}
        if kinds <= set(current.property_types):
            delta.property_kinds = []
        same = [f for f in ("price_min", "price_max", "area_min", "area_max", "bedrooms_min")
                if getattr(delta, f) == getattr(current, f)]
        delta = delta.model_copy(update=dict.fromkeys(same))
        return new_area or bool(plan.clear_fields) or delta != ConstraintDelta()

    def references(self, last_results: list[str]) -> tuple[list[str], list[str]]:
        """(listing_id hợp lệ, tham chiếu không có); không tham chiếu nào thì xét mọi tin (#25)."""
        positions = list(dict.fromkeys(self._positions(len(last_results))))
        listing_ids = list(dict.fromkeys(LISTING_ID_PATTERN.findall(self.text)))
        if not positions and not listing_ids:
            return list(last_results), []
        ids = [last_results[p - 1] for p in positions if 1 <= p <= len(last_results)]
        ids += [i for i in listing_ids if i in last_results]
        missing = [f"căn thứ {p}" for p in positions if not 1 <= p <= len(last_results)]
        missing += [f"tin {i}" for i in listing_ids if i not in last_results]
        return list(dict.fromkeys(ids)), missing

    def names_listing(self, available: int) -> bool:
        """Câu có nói căn nào ("căn 2") hoặc mã tin."""
        return bool(self._positions(available) or LISTING_ID_PATTERN.search(self.text))

    def confirmation(self) -> str | None:
        """"yes"/"no" khi câu ngắn chỉ để xác nhận/hủy (không kèm số tiền); ngược lại None."""
        if len(self.text.split()) > MAX_CONFIRM_WORDS or MONEY_PATTERN_FOLDED.search(self.text):
            return None
        if NO_PATTERN_FOLDED.search(self.text):
            return "no"
        return "yes" if YES_PATTERN_FOLDED.search(self.text) else None

    def confirms_search(self) -> bool:
        """Câu chỉ để bảo tìm: "ok", "tìm luôn nhé"; "tìm căn hộ Quận 7" thì không."""
        raw = SEARCH_HOUSE_RAW.sub("tìm ", self.raw)
        text = fold(raw)
        if not CONFIRM_SEARCH_FOLDED.search(text) or {"nhà", "đã"} & set(raw.split()):
            return False  # bỏ dấu thì "nhà" trùng "nha" ("tìm đi nha"), "đã" trùng "dạ"
        rest = CONFIRM_SEARCH_FOLDED.sub(" ", text).replace(",", " ")
        return set(rest.split()) <= CONFIRM_FILLERS

    def asks_search_now(self) -> bool:
        """Câu nêu điều kiện kèm "tìm luôn/ngay/đi"."""
        return bool(SEARCH_NOW_FOLDED.search(self.text)) and not NOT_YET_FOLDED.search(self.text)

    def skips_question(self) -> bool:
        return bool(SKIP_FOLDED.fullmatch(self.text))

    def reverses_budget(self, new_max: float | None, current_max: float | None) -> bool:
        """"Nâng ngân sách" mà mức mới thấp hơn hiện tại (hoặc "giảm" mà cao hơn): mâu thuẫn."""
        if new_max is None or current_max is None:
            return False
        return (bool(RAISE_PATTERN_RAW.search(self.raw)) and new_max < current_max) or (
            bool(LOWER_PATTERN_RAW.search(self.raw)) and new_max > current_max
        )

    def _positions(self, available: int) -> list[int]:
        """Vị trí 1..N người dùng nói ("căn thứ hai", "3 căn đầu", "căn cuối")."""
        positions: list[int] = []
        for match in FIRST_N_PATTERN_FOLDED.finditer(self.text):
            word = match.group(1)
            positions += range(1, (NUMBER_WORDS.get(word) or int(word)) + 1)
        for match in REF_PATTERN_FOLDED.finditer(self.text):
            for token in POSITION_PATTERN_FOLDED.findall(match.group(1)):
                token = token.removeprefix("thu ").removeprefix("so ")
                if token.startswith("cuoi"):
                    positions.append(available)
                elif token.startswith("dau"):
                    positions.append(1)
                elif len(token) < LISTING_ID_MIN_DIGITS:
                    positions.append(NUMBER_WORDS.get(token) or int(token))
        return positions

    def _correct_price(
        self, delta: ConstraintDelta, current: SearchConstraints, ignored: list[str]
    ) -> float | None:
        """Giá chỉ nhận khi câu có tiền, price_min khi có "trên/từ" (#24); trả số tiền khách gõ."""
        if not MONEY_PATTERN_FOLDED.search(self.text):  # giá chép lại từ ngữ cảnh
            if delta.price_max not in (None, current.price_max):
                ignored.append("ngân sách")
            delta.price_min = delta.price_max = None
        if not MIN_PRICE_PATTERN_FOLDED.search(self.text):  # "trên 100m2" không phải giá
            delta.price_min = None
        approx = not EXACT_PRICE_PATTERN_FOLDED.search(self.text) and bool(
            APPROX_PATTERN_FOLDED.search(self.text) or APPROX_PATTERN_RAW.search(self.raw)
        )
        low, high, base = PRICE_APPROX_LOW, PRICE_APPROX_HIGH, delta.price_max
        if money := FIRST_MONEY_PATTERN_FOLDED.search(self.text):  # không tin giá LLM đã nhân
            number = float(money.group(1).replace(",", "."))
            if tail := money.group(3):  # "rưỡi" = nửa đơn vị; "3 tỷ 8" = 3,8
                number += 0.5 if tail == "ruoi" else int(tail) / 10 ** len(tail)
            base = number * (1000 if money.group(2) in ("ty", "ti", "toi") else 1)
            if approx and delta.price_min is None:
                delta.price_max = base
        delta.price_approx = delta.price_max is not None and delta.price_min is None and approx
        if delta.price_approx:  # "tầm X" -> khoảng giá do code tính (spec 9 #15)
            if ratio := RATIO_PATTERN_FOLDED.search(self.text):  # người dùng tự nói tỷ lệ
                low = high = float(ratio.group(1).replace(",", ".")) / 100
            delta.price_min = round(base * (1 - low), 2)
            delta.price_max = round(base * (1 + high), 2)
        return base if money else None

    def _correct_bedrooms(self, delta: ConstraintDelta, ignored: list[str]) -> None:
        """Số phòng ngủ phải có trong câu ("2PN"), không thì lấy số trong câu hoặc bỏ.

        Chỉ lọc được mức tối thiểu: "dưới 3 phòng ngủ" thì báo, không đảo thành "từ 3"."""
        if MAX_BEDROOMS_FOLDED.search(self.text):
            delta.bedrooms_min = None
            ignored.append("số phòng ngủ tối đa")
            return
        if delta.bedrooms_min is None:
            return
        found = [NUMBER_WORDS.get(w) or int(w) for w in BEDROOMS_PATTERN_FOLDED.findall(self.text)]
        if delta.bedrooms_min not in found:
            delta.bedrooms_min = found[0] if found else None

    def _correct_area_size(
        self, delta: ConstraintDelta, current: SearchConstraints, ignored: list[str]
    ) -> None:
        """Diện tích phải có số đó trong câu; "khoảng 80m2" được nhận 70 và 90."""
        if SPELLED_AREA_FOLDED.search(self.text):  # "tám mươi mét vuông": không đọc lại số chữ
            return
        said = set()
        for number in NUMBER_RAW.findall(self.raw):  # "1.000" là một nghìn, "62,5" là số lẻ
            grouped = re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+", number)
            said.add(float(re.sub(r"[.,]", "", number) if grouped
                           else re.sub(r"[.,]", ".", number, count=1).rstrip(".,")))
        said |= {float(a.replace(",", ".")) * float(b.replace(",", "."))
                 for a, b in SIZE_RAW.findall(self.raw)}
        if APPROX_AREA_FOLDED.search(self.text):
            said |= {n + margin for n in said for margin in (-APPROX_AREA_MARGIN,
                                                             APPROX_AREA_MARGIN)}
        read = (delta.area_min, delta.area_max)
        delta.area_min, delta.area_max = (value if value in said else None for value in read)
        if (delta.area_min, delta.area_max) == (None, None) and not (
                set(read) <= {None, current.area_min, current.area_max}):
            ignored.append("diện tích")

    def _correct_places(
        self, delta: ConstraintDelta, current: SearchConstraints, ignored: list[str]
    ) -> None:
        """Địa điểm có tên: bỏ tên kèm chỉ thị (N9); LLM không đặt thì dựng từ câu ("gần bv chợ
        rẫy", "gần UIT"); loại (kind) theo từ loại đứng ngay trước tên trong câu; bán kính chỉ nhận
        khi câu có số + km/m (LLM hay điền mặc định 2 km) và đổi được bán kính địa điểm đang có."""
        places = [p.model_copy(update={"name": self._as_typed(p.name)})
                  for p in delta.near_places if not re.search(r"[;!?\n]", p.name)
                  and not AREA_ONLY_FOLDED.fullmatch(fold(p.name))]
        dropping = REMOVE_PLACE_PATTERN_FOLDED.search(self.text)  # "bỏ điều kiện gần X"
        distance = DISTANCE_PATTERN_FOLDED.search(self.text)
        meters = distance and float(distance[1].replace(",", ".")) * (
            1000 if distance[2] in ("km", "cay so") else 1)
        radius = int(meters) if distance else None  # "cách chợ Tân Bình 800m"
        # "gần chỗ làm": bỏ dấu thì "chỗ" trùng "chợ"
        text = fold(re.sub(r"\bchỗ\b", "nơi", self.raw))
        for match in [] if places or dropping else PLACE_PATTERN_FOLDED.finditer(text):
            words, tokens = NOT_A_NAME_FOLDED.sub("", match["rest"]).split(), []
            for i, token in enumerate(words):
                stop = token in NAME_STOP or re.fullmatch(r"q?\d+[a-z]+", token) or len(tokens) >= 6
                stop = stop or (tokens and token in LATE_STOP)
                if stop or (token.isdigit() and words[i + 1:i + 2] and words[i + 1] in NAME_UNITS):
                    break
                tokens.append(token)
            poi, name = match["poi"], " ".join(tokens)
            if poi not in KEEP_POI_WORD:  # "trường học", "bệnh viện lớn": mô tả loại, không có tên
                name = GENERIC_NAME.sub("", name)
            if poi and name:
                name = f"{poi} {name}" if poi in KEEP_POI_WORD else name
                places.append(PlaceRequest(name=name, kind=POI_KINDS[poi], max_distance_m=radius))
            elif not poi and (" ".join(tokens) in ALIASES or " ".join(tokens) in GOONG_ONLY):
                places.append(PlaceRequest(name=" ".join(tokens), kind=None, max_distance_m=radius))
        skip = {"truong", "dai", "hoc", "benh", "vien", "bv", "dh"}
        for i, place in enumerate(places):  # "chợ rẫy" khi đang có "Bệnh viện Chợ Rẫy": một nơi
            words = set(fold(place.name).split()) - skip
            same = [c for c in current.near_places
                    if words and words <= set(fold(c.name).split())]
            if same:
                places[i] = place.model_copy(update={
                    "name": same[0].name, "max_distance_m": place.max_distance_m or radius})
        if not places and distance and current.near_places and not re.search(
                rf"\b(?:{POI_ALT})\b", self.text):  # "gần hơn nữa, 1 km thôi": đổi bán kính
            targets = current.near_places if len(current.near_places) == 1 else [
                c for c in current.near_places if self._mentions(c.name)]
            if len(targets) == 1:
                places = [PlaceRequest(name=targets[0].name, kind=None, max_distance_m=int(meters))]
            else:
                ignored.append("bán kính (quanh địa điểm nào?)")
        delta.near_places = [self._place_kind(p).model_copy(update={
            # một địa điểm + một số km trong câu: tin số trong câu, LLM hay cộng dồn ("nới ra 3 km")
            "max_distance_m": radius if distance and len(places) == 1 else (
                p.max_distance_m if distance else None)}) for p in places]

    def _as_typed(self, name: str) -> str:
        """Tên đúng như trong câu khi LLM chép lệch ("Etown 2", "etow2" cho "etown2"); chữ số phải
        giống hệt. Không có cụm nào giống thì giữ nguyên để bước tra địa điểm bác."""
        wanted = re.sub(r"[^a-z0-9]", "", fold(name))
        if fold(name) in self.text or len(wanted) < 5:
            return name
        words, best = re.findall(r"[^\W_]+", self.raw), (SAME_NAME_RATIO, name)
        size = len(fold(name).split())
        for start in range(len(words)):
            for end in range(start + 1, min(start + size + 1, len(words)) + 1):
                typed = plain("".join(words[start:end]))
                if re.sub(r"\D", "", typed) != re.sub(r"\D", "", wanted):
                    continue
                ratio = SequenceMatcher(None, typed, wanted).ratio()
                if ratio > best[0]:
                    best = (ratio, " ".join(words[start:end]))
        return best[1]

    def _place_kind(self, place: PlaceRequest) -> PlaceRequest:
        """Từ loại ngay trước tên ("bệnh viện Hùng Vương") hoặc đầu tên thắng kind "khac"/None."""
        name = re.escape(fold(place.name))
        before = re.search(rf"\b(?:({POI_ALT})\s+)?{name}\b", self.text)
        leading = re.match(rf"({POI_ALT})\b", fold(place.name))
        word = (before and before.group(1)) or (leading and leading.group(1))
        if place.kind in (None, "khac") and word:
            return place.model_copy(update={"kind": POI_KINDS[word]})
        return place

    def _mentions(self, name: str) -> bool:
        """Câu nhắc tên địa điểm đang có (một từ riêng của tên, hoặc bí danh của nó)."""
        words = set(fold(name).split()) - {"truong", "dai", "hoc", "benh", "vien", "cao", "dang"}
        said = set(self.text.split())
        return any(len(w) > 2 and w in said for w in words) or any(
            key in said and set(value.split()) <= words for key, value in ALIASES.items())

    def _correct_pois(
        self, delta: ConstraintDelta, current: SearchConstraints, ignored: list[str]
    ) -> None:
        """POI chỉ khi câu nhắc trường/bệnh viện/chợ; TTTM, công viên... thành sở thích mềm."""
        known = {poi.poi_type for poi in current.near_pois}
        mentioned = [r for r in delta.near_pois if POI_MENTIONS_RAW[r.poi_type].search(self.raw)
                     and r.poi_type not in {p.kind for p in delta.near_places}]  # tên riêng thắng
        explained = delta.near_places or any(p.search(self.text) for p, _ in SOFT_PLACES_FOLDED)
        if "gan" in self.text.split() and not explained:  # "gần <nơi lạ>": báo, không bỏ im
            ignored += [f"gần {POI_NAMES[r.poi_type]}" for r in delta.near_pois
                        if r not in mentioned and r.poi_type not in known]
        delta.near_pois = mentioned
        for pattern, phrase in SOFT_PLACES_FOLDED:
            if pattern.search(self.text):  # thay cách LLM viết ("gần TTTM") bằng cụm chuẩn
                kept = [p for p in phrases(delta.soft_query) if not pattern.search(fold(p))]
                delta.soft_query = ", ".join([*kept, phrase])

    def _correct_property_kinds(
        self, plan: TurnPlan, delta: ConstraintDelta, reset: bool
    ) -> None:
        """Loại BĐS suy từ từ khóa trong câu (spec 9 #23, #32); bảng map của code thắng LLM."""
        if ANY_KIND_PATTERN_FOLDED.search(self.text):  # "loại nào cũng được": bỏ, không suy lại
            delta.property_kinds = []
            plan.clear_fields = list(dict.fromkeys([*plan.clear_fields, "property_types"]))
            return
        kinds = []
        for pattern, kind in KIND_KEYWORDS_FOLDED:
            match = pattern.search(self.text)
            if match and not NEGATED_PATTERN_FOLDED.search(self.text[:match.start()]):
                kinds.append(kind)
        if "dat_nen_du_an" not in kinds and LAND_PATTERN_RAW.search(self.raw):
            kinds.append("dat")
        if kinds or reset:  # sau reset chỉ tính câu nói (loại nêu trong câu thắng "bỏ hết", B6)
            delta.property_kinds = kinds

    def _correct_clear_fields(self, plan: TurnPlan, adds_area: bool) -> None:
        """Bỏ khu vực khi câu nói "toàn thành phố"; không bỏ loại BĐS nếu câu không nhắc loại."""
        if ANY_AREA_PATTERN_FOLDED.search(self.text):  # C42#2
            plan.clear_fields = list(dict.fromkeys([*plan.clear_fields, "areas"]))
        elif adds_area:  # "xem thêm cả Quận 10": giữ quận đang lọc
            plan.clear_fields = [f for f in plan.clear_fields if f != "areas"]
        if not PROPERTY_WORDS_PATTERN_FOLDED.search(self.text):
            plan.clear_fields = [f for f in plan.clear_fields if f != "property_types"]
