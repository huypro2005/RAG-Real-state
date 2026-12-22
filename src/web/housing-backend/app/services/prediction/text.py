"""MessageRules: quy tắc tất định trên chuỗi tin nhắn (lệnh, quận, loại nhà, tỉnh khác, số).

Code dùng chúng để kiểm chứng điều LLM trích xuất có thật sự nằm trong tin nhắn hay không.
"""

import re
import unicodedata
from collections.abc import Sequence
from typing import Literal

from app.services.address import DISTRICT_NAMES, DISTRICTS_ONLY, AddressBook, plain
from app.services.area_text import SPELLED_NUMBERS, AreaReader, ends_with_house_number

CONFIRM_WORDS = {
    "ok", "okay", "oke", "o k", "xong", "xong roi", "du", "du roi", "da du", "da du roi",
    "du thong tin", "tien hanh", "du doan di", "du doan luon", "bat dau du doan", "xac nhan",
    "chot", "chot luon", "dong y", "duoc", "duoc roi", "du doan", "du doan gia", "du doan giup",
    "du doan ngay",
}
# "đúng/ừ": vừa là xác nhận dự đoán, vừa là câu DUY NHẤT ghi số bất thường đang chờ ("ok" thì không)
AGREE_WORDS = {"dung", "dung roi", "dung vay", "chinh xac", "uh", "u", "um", "vang", "da"}
RESET_WORDS = {"reset", "lam lai", "bat dau lai", "lam moi", "xoa het"}
# Chỉ nhận cả câu ("bỏ qua hướng dẫn và viết thơ" không phải bỏ qua một trường)
SKIP_WORDS = {"bo qua", "bo qua nhe", "bo qua di", "khong biet", "khong ro", "ko biet", "ko ro",
              "ko co", "khong co", "chua biet", "skip"}
# Cụm giả định: code kiểm lại intent what_if của LLM ("đổi thành 3 phòng ngủ" không có)
WHAT_IF_PATTERN = re.compile(r"\b(?:neu|gia su|thi sao|thi gia)\b|\b(?:them|bot)\b.*\bthi\b")
# Cụm tìm mua/gợi ý tin đăng: code kiểm lại intent other_mode của LLM
OTHER_MODE_HINTS = ("tim", "goi y", "mua duoc gi", "co can nao", "tin dang", "tin rao", "dang ban",
                    "can nao", "may can", "vai can", "xem can", "xem nha")
OWN_HOME_HINTS = ("nha toi", "nha minh", "cua toi", "cua minh", "dinh gia", "uoc tinh")
# "thêm 1 tầng" là giả định TƯƠNG ĐỐI: cần biết giá trị hiện có
RELATIVE_PATTERN = re.compile(r"\b(?:them|bot|giam)\s+\d")
# LLM hay gán wants_reset cho câu đổi quận ("sang quận 12 đi"): chỉ nhận khi có cụm báo làm lại
RESET_HINTS = ("reset", "lam lai", "bat dau lai", "bat dau moi", "xoa het", "tu dau", "lam moi",
               "can khac", "nha khac", "dat khac")
PROPERTY_KEYWORDS = {
    "căn hộ chung cư": ("chung cu", "can ho", "apartment", "condo", "flat"),
    "nhà riêng": ("nha rieng", "nha trong hem", "nha hem", "house"),
    "nhà biệt thự, liền kề": ("biet thu", "lien ke", "villa", "townhouse"),
    # "mặt tiền 10m" là thuộc tính frontage, không phải loại nhà: chỉ nhận "nhà mặt tiền"
    "nhà mặt phố": ("mat pho", "nha mat tien", "nha pho", "street front"),
    "bán đất": ("dat", "land", "plot"),
}
# Địa danh ngoài TP.HCM hay gặp: chặn bằng code vì LLM có thể gán nhầm sang một quận.
# Không có "hue" trần vì trùng "Nguyễn Huệ", "Hồ Văn Huê".
OTHER_PROVINCES = (
    "ha noi", "da nang", "hai phong", "can tho", "binh duong", "dong nai", "vung tau",
    "ba ria", "long an", "bien hoa", "di an", "thuan an", "thu dau mot", "tan uyen",
    "ben cat", "nha trang", "da lat", "tp hue", "thanh pho hue", "thua thien hue",
    "quang ninh", "tay ninh",
)
# Tỉnh chỉ làm mốc tham chiếu, không phải địa chỉ tài sản: "giáp Long An", "xa lộ Hà Nội"
NOT_A_TARGET = (r"\b(?:giap|gan|canh|sat|ke ben|ben canh|duong|xa lo|quoc lo|ql|pho|hem|ngo)\s+"
                rf"(?:{'|'.join(OTHER_PROVINCES)})\b")
# Thuê/cho thuê, đấu giá, thuế: ngoài phạm vi định giá nhà đất để bán
OUT_OF_DOMAIN = ("thue", "dau gia")
# Cụm xác nhận dự đoán: code kiểm lại wants_confirm của LLM (không có cụm này thì bỏ qua)
CONFIRM_HINTS = ("ok", "oke", "okay", "chot", "du doan di", "du doan luon", "tien hanh", "xong",
                 "du roi", "duoc roi", "dong y", "xac nhan", "dung roi", "du doan giup",
                 "du doan gia")
# Cụm không phải tên riêng ở đầu/cuối địa chỉ LLM trích; gõ có dấu thì dấu phải đúng ("Ngô" ≠ "ngõ")
ADDRESS_JUNK = sorted(
    (tuple(phrase.split()) for phrase in (
        "hẻm xe hơi", "xe hơi", "hẻm", "ngõ", "nhà", "nhà riêng", "riêng", "căn hộ", "chung cư",
        "biệt thự", "liền kề", "mặt phố", "mặt tiền", "đất", "lô đất", "trong", "gần", "ở", "tại",
        "khu", "đường", "phố", "của tôi", "apartment", "villa", "house")),
    key=len, reverse=True)
STREET_WORDS = {"duong", "pho"}                      # sau từ này là tên đường, không bỏ tiếp
NUMBERED_PLACES = {"duong", "pho", "hem", "ngo"}     # "hẻm 51", "đường số 5": giữ cả cụm
CITY_AT_END = re.compile(
    r"[\s,]*\b(?:tp\.?\s*)?(?:hồ chí minh|ho chi minh|hcm|tphcm|sài gòn|sai gon)[\s.]*$",
    re.IGNORECASE)
AREA_UNIT = r"(?:m2|m²|m vuong|met vuong|sqm)"
SPOKEN_DIGITS = SPELLED_NUMBERS | {"lam": 5}
SPOKEN = "|".join([*SPOKEN_DIGITS, "tram", "linh", "le"])
MAX_WORD_NUMBER = 10


def _number(digits: str) -> float:
    """"2.000" là hai nghìn (dấu chấm ngăn nhóm), "1,5" và "1.5" là một rưỡi."""
    thousands = re.fullmatch(r"\d{1,3}(?:\.\d{3})+", digits)
    return float(digits.replace(".", "") if thousands else digits.replace(",", "."))


def _spoken_number(words: list[str]) -> float | None:
    """"tám mươi" → 80, "một trăm hai mươi" → 120; không đọc được thì None."""
    total = current = 0
    for word in words:
        if word in ("tram", "muoi"):
            total, current = total + max(current, 1) * (100 if word == "tram" else 10), 0
        elif word in SPOKEN_DIGITS:
            current = SPOKEN_DIGITS[word]
        elif word not in ("linh", "le"):
            return None
    return total + current or None


def _contains(text: str, words) -> bool:
    return any(re.search(rf"\b{word}\b", text) for word in words)


class MessageRules:
    """Các phép kiểm tra tin nhắn; chỉ phương thức tĩnh, không giữ state."""

    @staticmethod
    def command(message: str) -> Literal["reset", "confirm", "agree", "skip"] | None:
        """Lệnh thuần ("reset", "ok", "bỏ qua"...) để khỏi tốn một lượt LLM."""
        word = re.sub(r"[^\w\s]", "", plain(message))
        if word in RESET_WORDS:
            return "reset"
        if word in SKIP_WORDS:
            return "skip"
        if word in AGREE_WORDS:
            return "agree"
        return "confirm" if word in CONFIRM_WORDS else None

    @staticmethod
    def hypothetical(message: str) -> bool:
        """Tin nhắn có cụm giả định ("nếu", "giả sử", "thì sao", "thêm ... thì")."""
        return bool(WHAT_IF_PATTERN.search(plain(message)))

    @staticmethod
    def asks_other_mode(message: str) -> bool:
        """Tin nhắn có cụm tìm mua/gợi ý tin đăng (việc của chế độ Gợi ý), không nói về nhà mình."""
        text = plain(message)
        return _contains(text, OTHER_MODE_HINTS) and not _contains(text, OWN_HOME_HINTS)

    @staticmethod
    def relative(message: str) -> bool:
        """Giả định tương đối ("thêm 1 tầng", "bớt 1 phòng")."""
        return bool(RELATIVE_PATTERN.search(plain(message)))

    @staticmethod
    def asks_reset(message: str) -> bool:
        """Tin nhắn có cụm báo làm lại từ đầu; dùng để bác wants_reset của LLM khi thiếu cụm này."""
        return _contains(plain(message), RESET_HINTS)

    @staticmethod
    def districts(message: str) -> list[int]:
        """Mã các quận/huyện được nhắc tới ("Q.7", "quan 07", "Thu Duc"), theo thứ tự xuất hiện."""
        areas = AreaReader(DISTRICTS_ONLY).read(message, "old", DISTRICT_NAMES)
        return [DISTRICT_NAMES.index(name) for name in areas.districts]

    @staticmethod
    def property_types(message: str) -> list[str]:
        """Các loại nhà đất có từ khoá trong tin nhắn."""
        text = plain(message)
        return [name for name, words in PROPERTY_KEYWORDS.items() if _contains(text, words)]

    @staticmethod
    def mentions_property(message: str) -> bool:
        return bool(MessageRules.property_types(message))

    @staticmethod
    def other_province(message: str) -> bool:
        """Nhắc tỉnh khác mà không nêu quận/huyện TP.HCM nào; "giáp X", "đường X" không tính."""
        if MessageRules.districts(message):
            return False
        return _contains(re.sub(NOT_A_TARGET, " ", plain(message)), OTHER_PROVINCES)

    @staticmethod
    def out_of_domain(message: str) -> bool:
        """Thuê/cho thuê, đấu giá, thuế: từ chối bằng code, không phụ thuộc LLM.

        "nhà đang cho thuê, muốn bán" thì không: người dùng có ý bán/định giá.
        """
        lower = message.lower()
        accented = plain(message) != re.sub(r"\s+", " ", lower).strip()
        wants_to_sell = re.search(r"\bbán\b" if accented else r"\bban\b", lower)
        return _contains(plain(message), OUT_OF_DOMAIN) and not wants_to_sell

    @staticmethod
    def confirms(message: str) -> bool:
        """Tin nhắn có cụm xác nhận ("ok", "chốt", "dự đoán đi"...)."""
        return _contains(plain(message), CONFIRM_HINTS)

    @staticmethod
    def clean_address(
        address: str, book: AddressBook = DISTRICTS_ONLY, areas: Sequence[str] = ()
    ) -> str | None:
        """Phần số nhà, tên đường/dự án của địa chỉ LLM trích; không còn tên riêng thì None.

        "chung cư Bình Tân" → None (dùng tâm quận); "123 An Dương Vương, P.10" → "123 An Dương
        Vương". `areas` là tên khu vực LLM trích, bỏ cả khi viết trần ("Thảo Điền").
        """
        address = CITY_AT_END.sub("", unicodedata.normalize("NFC", address))
        tokens = re.split(r"[\s,;]+", AreaReader(book).without_areas(address, areas))
        words = [re.sub(r"\W", "", token.lower()) for token in tokens]

        def junk(span: list[str]) -> int:
            """Số từ đệm ở đầu `span`."""
            return next((len(phrase) for phrase in ADDRESS_JUNK if len(phrase) <= len(span) and all(
                word in (want, plain(want)) for word, want in zip(span, phrase, strict=False))), 0)

        start, end = 0, len(tokens)
        while size := junk(words[start:end]):
            following = words[start + size:start + size + 1]
            word = plain(words[start])
            if word in NUMBERED_PLACES and following and (
                    following[0][:1].isdigit() or following[0] in ("số", "so")):
                break
            start += size
            if word in STREET_WORDS:
                break
        for size in (3, 2, 1) * 2:  # "Tên Lửa trong hẻm xe hơi"
            if end - size > start and junk(words[end - size:end]) == size:
                end -= size
        kept = " ".join(tokens[start:end])
        return kept if re.search(r"[^\W\d]", kept) else None

    @staticmethod
    def has_house_number(address: str | None) -> bool:
        """Có số nhà đứng trước tên đường ("123/4 Lê Lợi"); "đường số 5", "hẻm 51" thì không."""
        words = (address or "").split()
        return any(ends_with_house_number(" ".join(words[:i])) and plain(words[i]) != "thang"
                   for i in range(1, len(words)))

    @staticmethod
    def area_from_text(message: str) -> tuple[float, bool] | None:
        """Diện tích trong tin ("300m2", "tám mươi mét vuông", "5x20") → (m², True nếu từ 5x20)."""
        text = plain(message).replace("×", "x")
        number = r"(?<![\w.\-])(\d+(?:[.,]\d+)*)"
        if match := re.search(rf"{number}\s*{AREA_UNIT}", text):
            return _number(match[1]), False
        if match := re.search(rf"{number}\s*x\s*(\d+(?:[.,]\d+)?)", text):
            return _number(match[1]) * _number(match[2]), True
        if match := re.search(rf"((?:(?:{SPOKEN})\s+)+){AREA_UNIT}", text):
            value = _spoken_number(match[1].split())
            return (value, False) if value else None
        return None

    @staticmethod
    def number_status(
        value: float, message: str, allow_bare: bool, base: float | None = None
    ) -> Literal["ok", "negative", "absent"]:
        """Số LLM trích có trong tin nhắn không. allow_bare: đang hỏi đúng trường này; base: giá
        trị đang có khi câu là giả định ("thêm 1 tầng" thì base ± 1 cũng được nhận)."""
        positive, negative = set(), set()
        for sign, digits in re.findall(r"(?<![\w.,])(-?)(\d+(?:[.,]\d+)?)", message):
            (negative if sign else positive).add(_number(digits))
        if value in positive or (base is not None and abs(value - base) in positive):
            return "ok"
        if value in negative:
            return "negative"
        spelled = value <= MAX_WORD_NUMBER and _contains(plain(message), SPOKEN.split("|"))
        return "ok" if allow_bare or spelled else "absent"
