"""Hiểu tên khu vực trong câu người dùng, dùng chung cho hai chế độ chat.

`AreaReader.read` là nơi duy nhất phân loại quận cũ / phường cũ / phường mới: LLM chỉ chép tên,
không biết công tắc "Địa chỉ cũ / Địa chỉ mới" và không thấy ID (docs/tasks/address-mode.md mục 2).
"""

import re
import unicodedata
from collections.abc import Collection, Sequence
from typing import NamedTuple

from app.services.address import (
    DISTRICT_NAMES,
    AddressBook,
    AddressMode,
    Areas,
    Ward,
    WardChoice,
    WardPick,
    bare_name,
    district_label,
    expand_district,
    plain,
)

MAX_WARD_NUMBER = 28
MAX_NAME_WORDS = 4
TOWN = "Thị trấn"

TONES = {"\u0300", "\u0301", "\u0303", "\u0309", "\u0323"}
MONEY_AND_LENGTH = {"tỷ", "tỉ", "triệu", "tr", "m", "m2", "m²", "mét", "km"}
# Chỉ xét ở số đứng sau dấu phẩy: "củ", "tỏi" bỏ dấu trùng "Quận 2 cũ", "Quận 7 tôi có 3 tỷ"
COUNT_UNITS = MONEY_AND_LENGTH | {"củ", "tỏi", "pn", "phòng", "tầng", "lầu", "người"}
SPELLED_NUMBERS = {"mot": 1, "hai": 2, "ba": 3, "bon": 4, "nam": 5, "sau": 6, "bay": 7, "tam": 8,
                   "chin": 9, "muoi": 10}
DISTRICT_MARKERS = {"quận", "q", "huyện", "h", "tp", "district", "dist"}
WARD_MARKERS = {"phường": "Phường", "p": "Phường", "f": "Phường", "ward": "Phường", "xã": "Xã",
                "tt": TOWN}
LINKS = {"thuoc", "cua", "o", "tai", "cu", "moi"}  # "phường 14 thuộc quận 10"
JOINS = {"va", "hoac", "hay", "voi"}               # "phường 12 và 14"
# "xem thêm Quận 10", "tìm cả Quận 10": cộng vào khu vực đang lọc; "cho cả nhà Quận 10" thì không
ADDING_PATTERN = re.compile(r"\b(?:(?:thêm|them)(?: (?:cả|ca))?(?: \S+)?|cả|ca)$")
# Giữa tên địa điểm và quận của nó chỉ có số nhà, tên đường; gặp các từ này là sang ý khác
PLACE_ADDRESS_STOPS = {
    "tim", "mua", "muon", "can", "nha", "dat", "nhung", "ma", "hoac", "hay", "va", "voi", "gan",
    "canh", "cach", "quanh", "trong", "duoi", "tren", "tu", "den", "khoang", "tam", "gia", "co",
    "xem", "ty", "ti", "trieu", "tr", "pn", "phong", "tang", "lau", "m", "m2", "km"}
MAX_PLACE_ADDRESS_WORDS = 7
CITY_NAMES = {"sai gon", "ho chi minh", "hcm", "tphcm"}
# Tên đứng ngay sau các từ này là tên đường, chợ, trường..., không phải khu vực
PLACE_WORDS = ("đường", "chợ", "trường", "viện", "bv", "bay", "thpt", "thcs", "đh")
PLACE_PAIRS = {("dai", "hoc"), ("tieu", "hoc"), ("da", "khoa")}
# "chung cư Bình Tân" có thể là tên chung cư hoặc khu vực: theo LLM
PROJECT_PAIRS = {("chung", "cu"), ("du", "an")}
MODE_PATTERN = re.compile(r"\bdia chi (moi|cu)\b")
TOKEN_PATTERN = re.compile(r"\d+(?:[.,]\d+)+(?=\s*(?:tỷ|tỉ|ty|triệu|trieu|tr|m|km)\b)|[^\W_]+")
HOUSE_NUMBER = re.compile(r"\d+[a-z]?(?:[/-]\d+[a-z]?)*")
NOT_HOUSE_NUMBER_AFTER = {"duong", "pho", "hem", "ngo", "phuong", "quan", "p", "q", "xa", "lo",
                          "tang", "km"}
ALLEY_WORDS = {"hem", "ngo"}
BARE_DISTRICT_NUMBER = re.compile(r"\W*(\d{1,2})\W*(?:(?:nhé|nha|ạ|thôi)\W*)?", re.IGNORECASE)
GLUED_NUMBER = re.compile(r"(quận|quan|q|phường|phuong|p|f)(\d{1,2})")  # "q7", "P14"


def accent_key(word: str) -> str:
    """Từ có dấu, không phụ thuộc chỗ đặt dấu thanh: "hoà" và "hòa" là một."""
    chars = unicodedata.normalize("NFD", word.lower())
    return "".join(c for c in chars if c not in TONES) + "".join(c for c in chars if c in TONES)


def ends_with_house_number(text: str, *, alleys: bool = False) -> bool:
    """Chữ cuối là số nhà ("nhà số 12A", "45 Bis"); số sau "đường", "phường"... thì không.

    `alleys`: tính cả số hẻm ("hẻm 45/3")."""
    words = re.split(r"[\s,.]+", plain(text).strip(" ,."))
    if words[-1] == "bis":
        words.pop()
    last = words.pop() if words else ""
    before = set([word for word in words if word != "so"][-1:])
    excluded = NOT_HOUSE_NUMBER_AFTER - ALLEY_WORDS if alleys else NOT_HOUSE_NUMBER_AFTER
    return bool(HOUSE_NUMBER.fullmatch(last)) and not before & excluded


def complete_district(message: str) -> str:
    """Số trần trả lời câu "Phường 14 ở quận nào?": "10" -> "Quận 10"."""
    number = BARE_DISTRICT_NUMBER.fullmatch(message)
    return f"Quận {int(number[1])}" if number else message


class Token(NamedTuple):
    raw: str
    plain: str
    before: str  # dấu câu giữa từ trước và từ này
    start: int
    end: int

    def is_word(self, word: str) -> bool:
        """Đúng từ có dấu, hoặc gõ không dấu ("phường"/"phuong", không phải "phương")."""
        return self.raw in (word, plain(word))

    def matches(self, word: str) -> bool:
        """Cùng từ; gõ có dấu thì dấu phải đúng ("bạn" không phải "Bàn")."""
        return self.plain == plain(word) and (
            self.raw == self.plain or accent_key(self.raw) == accent_key(word))


class Mention(NamedTuple):
    """Một cụm chỉ khu vực: từ `start` đến trước `end` (vị trí từ trong câu)."""

    start: int
    end: int
    text: str
    district: str | None = None
    wards: tuple[Ward, ...] = ()
    prefix: str = ""       # "Phường"/"Xã"/"Thị trấn" người dùng nói; rỗng là tên trần
    marked: bool = True    # có "quận"/"phường" đứng trước
    in_list: bool = False  # "14" trong "phường 12, 14": dùng chung quận với số trước


def _tokenize(message: str) -> list[Token]:
    """Tách từ của câu đã ở dạng NFC; "q7" tách thành "q" và "7"."""
    tokens, last = [], 0
    for match in TOKEN_PATTERN.finditer(message):
        raw, start, end = match.group().lower(), match.start(), match.end()
        before, last = message[last:start].strip(), end
        if glued := GLUED_NUMBER.fullmatch(raw):
            middle = start + len(glued[1])
            tokens += [Token(glued[1], plain(glued[1]), before, start, middle),
                       Token(glued[2], glued[2], "", middle, end)]
        else:
            tokens.append(Token(raw, plain(raw), before, start, end))
    return tokens


class AreaReader:
    """Đọc khu vực trong câu theo danh mục `book`; không gọi DB hay mạng."""

    def __init__(self, book: AddressBook):
        self.book = book

    def read(
        self, message: str, mode: AddressMode, names: Sequence[str] = (),
        pending: Sequence[WardChoice] = (), nearby: Collection[str] = (),
        places: Sequence[str] = (),
    ) -> Areas:
        """Khu vực trong câu.

        Args:
            names: tên LLM trích làm khu vực; tên không có trong câu thì bỏ.
            pending: phường đang chờ chọn quận, câu này có thể là câu trả lời.
            nearby: quận cũ đang lọc, dùng khi phường trùng tên ở nhiều quận.
            places: tên địa điểm trong câu; quận trong địa chỉ của nó không phải nơi muốn mua,
                trừ khi không còn khu vực nào khác ("nhà gần Etown 2 Tân Bình").
        """
        message = unicodedata.normalize("NFC", message)
        tokens = _tokenize(message)
        said = {m[1] for m in MODE_PATTERN.finditer(" ".join(t.plain for t in tokens))}
        if len(said) == 1:  # "địa chỉ mới" trong câu thắng công tắc
            mode = "new" if said == {"moi"} else "old"
        found = self._mentions(tokens, names)
        addresses = {place: self._place_address(tokens, found, place) for place in places}
        of_places = {m for address in addresses.values() for m in address}
        wanted = [m for m in found if m not in of_places]
        if not wanted and not (nearby and self._follow_names(tokens, of_places, places)):
            wanted = found
        mentions = [m for m in wanted  # tên trần cuối câu vẫn có thể là khu vực duy nhất
                    if m is wanted[-1] or not self._is_street(message, tokens, m, found)]
        wards, unclear, unknown, alone = self._pair(tokens, mentions, mode)

        answered: list[WardPick] = []
        districts: list[str] = []
        for mention, name in alone.items():
            # "Quận 10" trả lời câu "Phường 14 ở quận nào?"
            if hits := [pick for choice in pending for pick in self._options_in(choice, [name])]:
                answered += hits
            elif (not mention.marked and mention.wards  # tên trần trùng tên quận cũ, chế độ mới
                    and self._local_mode(tokens, mention, mode) == "new"):
                wards.append(WardPick(mention.wards[0], mention.wards[0].districts))
            else:
                districts.append(name)

        still_unclear, said_districts = [], tuple(districts)
        for choice in unclear:  # phường trùng tên: dùng quận khác trong câu, rồi quận đang lọc
            options = self._options_in(choice, said_districts or nearby)
            if choice.wrong_district or len(options) != 1:
                still_unclear.append(choice)
                continue
            wards += options  # quận chỉ để xác định phường thì không lọc riêng
            districts = [d for d in districts if not self._options_in(choice, [d])]
        unknown += self._unknown_names(tokens, found, names)
        before = " ".join(t.raw for t in tokens[:mentions[0].start]) if mentions else ""
        return Areas(
            tuple(dict.fromkeys(districts)), tuple(dict.fromkeys([*answered, *wards])),
            tuple(still_unclear), tuple(dict.fromkeys(unknown)),
            bool(ADDING_PATTERN.search(before)),
            tuple((place, self._districts_of(address))
                  for place, address in addresses.items() if address))

    # ------------------------------------------------------------------ địa chỉ của địa điểm
    @staticmethod
    def _name_span(tokens: list[Token], name: str) -> tuple[int, int] | None:
        """Vị trí tên trong câu, không kể cách viết liền hay rời ("etown2" là "Etown 2")."""
        wanted = "".join(t.plain for t in _tokenize(unicodedata.normalize("NFC", name)))
        for start in range(len(tokens)):
            joined = ""
            for end in range(start, len(tokens)):
                joined += tokens[end].plain
                if joined == wanted:
                    return start, end + 1
                if not wanted.startswith(joined):
                    break
        return None

    def _place_address(self, tokens: list[Token], mentions: list[Mention],
                       place: str) -> list[Mention]:
        """Cụm khu vực trong địa chỉ của địa điểm: "Etown 2 đường Cộng Hòa, phường 13, Tân Bình".

        "gần Etown 2, Bình Tân hoặc Gò Vấp" là danh sách nơi muốn mua, không phải địa chỉ."""
        span = self._name_span(tokens, place)
        after = [m for m in mentions if span and m.start >= span[0]]
        if not after:
            return []
        first, rest = after[0], after[1:]
        if first.start >= span[1] and (
                not self._is_address_gap(tokens, span[1], first.start)
                or (rest and self._starts_list(tokens, span[1], first, rest[0]))):
            return []
        if rest and bool(first.district) != bool(rest[0].district):  # "phường 13, Tân Bình"
            ward, district = (rest[0], first) if first.district else (first, rest[0])
            if self._adjacent(tokens, first, rest[0], {"thuoc", "cua"}) and self._contains(
                    ward, district.district):
                return [first, rest[0]]
        return [first]

    @staticmethod
    def _is_address_gap(tokens: list[Token], start: int, end: int) -> bool:
        """Giữa tên và quận chỉ là số nhà, tên đường ("364 Cộng Hòa") hoặc không có gì."""
        gap = tokens[start:end]
        words = [t for t in gap if t.plain not in LINKS]
        return (len(words) <= MAX_PLACE_ADDRESS_WORDS
                and not any(t.plain in PLACE_ADDRESS_STOPS for t in words)
                and not any(set(t.before) & set(".;?!") for t in tokens[start:end + 1])
                # sau dấu phẩy phải là "đường X", "số 12"; "Etown 2, yên tĩnh, Gò Vấp" thì không
                and not (words and "," in gap[0].before and not (
                    words[0].plain in ("duong", "so") or words[0].plain.isdigit())))

    @staticmethod
    def _starts_list(tokens: list[Token], start: int, first: Mention, following: Mention) -> bool:
        """"Bình Tân hoặc Gò Vấp"; "ở Bình Tân, Gò Vấp"."""
        if first.district is None or following.district is None:
            return False
        between = tokens[first.end:following.start]
        if between:
            return all(t.plain in JOINS for t in between)
        return bool(tokens[start].before or tokens[start].plain in LINKS)

    def _follow_names(self, tokens: list[Token], mentions: Collection[Mention],
                      places: Sequence[str]) -> bool:
        """Mọi cụm nằm trong hoặc liền sau tên; "gần Etown 2 ở Bình Tân" thì "ở" là nơi mua."""
        spans = [span for place in places if (span := self._name_span(tokens, place))]
        return bool(mentions) and all(any(
            m.start >= start and all(t.plain not in LINKS and not t.before
                                     for t in tokens[end:max(m.start, end) + 1])
            for start, end in spans) for m in mentions)

    @staticmethod
    def _districts_of(address: list[Mention]) -> tuple[str, ...]:
        """Quận của địa chỉ; chỉ có phường thì suy từ phường, trùng tên ở nhiều quận thì bỏ."""
        if named := tuple(m.district for m in address if m.district):
            return named
        found = {d for m in address for ward in m.wards for d in ward.districts}
        return tuple(found) if len(found) == 1 else ()

    def without_areas(self, address: str, names: Sequence[str] = ()) -> str:
        """Địa chỉ nguyên văn, chỉ bỏ các cụm phường/quận; giữ tên đường trùng tên phường/quận."""
        address = unicodedata.normalize("NFC", address)
        tokens = _tokenize(address)
        mentions = self._mentions(tokens, [*names, *DISTRICT_NAMES])
        for mention in reversed(mentions):
            if self._is_street(address, tokens, mention, mentions, alleys=True):
                continue
            start, end = tokens[mention.start].start, tokens[mention.end - 1].end
            address = f"{address[:start].rstrip(' ,-')}{address[end:]}"
        return address.strip(" ,.-")

    @staticmethod
    def _is_street(
        message: str, tokens: list[Token], mention: Mention, mentions: list[Mention],
        *, alleys: bool = False,
    ) -> bool:
        """Tên trần ngay sau số nhà là tên đường: "12 Bình Phú, phường Bình Phú".

        `alleys`: cả sau số hẻm; khi tìm khu vực thì "hẻm 5 Gò Vấp" vẫn là quận Gò Vấp."""
        start = tokens[mention.start]
        return (not mention.marked and not start.before
                and all(other.end != mention.start for other in mentions)  # "phường 14 Tân Bình"
                and ends_with_house_number(message[:start.start], alleys=alleys))

    def _mentions(self, tokens: list[Token], names: Sequence[str]) -> list[Mention]:
        """Mọi cụm chỉ khu vực theo thứ tự trong câu, chưa chọn cũ/mới."""
        wanted = {tuple(bare_name(name.split(",")[0]).split()) for name in names}
        found, i = [], 0
        while i < len(tokens):
            mention = (self._marked_district(tokens, i) or self._marked_ward(tokens, i)
                       or self._bare(tokens, i, wanted))
            if mention is None:
                i += 1
                continue
            i = mention.end
            if mention.text:  # rỗng: cụm phải bỏ qua, vd. "Tân Phú Trung" LLM không trích
                found.append(mention)
            while mention.prefix and tokens[mention.end - 1].raw.isdigit():  # "phường 12, 14"
                joined = i < len(tokens) and tokens[i].plain in JOINS
                number = self._number(tokens, i + joined, COUNT_UNITS)
                if not number or number > MAX_WARD_NUMBER or not (
                        joined or tokens[i].before in (",", "/")):
                    break
                i += joined
                mention = self._numbered_ward(i, i + 1, number, "Phường")._replace(in_list=True)
                found.append(mention)
                i = mention.end
        return found

    @staticmethod
    def _number(tokens: list[Token], i: int, units: set[str]) -> int | None:
        """Số nguyên ở vị trí i, không phải số lượng ("3 tỷ", "2 phòng")."""
        if i >= len(tokens) or not tokens[i].raw.isdecimal():
            return None
        following = tokens[i + 1] if i + 1 < len(tokens) else None
        if following and not following.before and any(map(following.is_word, units)):
            return None
        return int(tokens[i].raw)

    def _marked_district(self, tokens: list[Token], i: int) -> Mention | None:
        """"Quận 7", "Q.7", "district 7", "quận bảy", "huyện Củ Chi", "TP Thủ Đức"."""
        if any(tokens[i].is_word(word) for word in DISTRICT_MARKERS):
            j = i + 1
        elif [t.plain for t in tokens[i:i + 2]] == ["thanh", "pho"]:
            j = i + 2
        else:
            return None
        number, end = self._number(tokens, j, MONEY_AND_LENGTH), j + 1
        if number is None and j < len(tokens):
            word, after = ([t.plain for t in tokens[j:j + 2]] + [""])[:2]
            number = SPELLED_NUMBERS.get(word)
            if word == "muoi" and after in ("mot", "hai"):
                number, end = 10 + SPELLED_NUMBERS[after], j + 2
            # "quận Ba Đình", "quận Hai Bà Trưng" ở Hà Nội; "quận tầm 3 tỷ"
            if after in ("dinh", "ba") or (word == "tam" and after.isdigit()):
                number = None
        if number is not None:
            name = f"Quận {number}"
            return Mention(i, end, name, name) if name in DISTRICT_NAMES else None
        name = self.book.bare_districts.get(tuple(t.plain for t in tokens[j:j + 2]))
        return Mention(i, j + 2, name, name) if name else None

    def _marked_ward(self, tokens: list[Token], i: int) -> Mention | None:
        """"phường 14", "P14", "p. Bến Thành", "xã Nhà Bè", "thị trấn Nhà Bè"."""
        prefix, j = next((prefix for word, prefix in WARD_MARKERS.items()
                          if tokens[i].is_word(word)), None), i + 1
        if [t.plain for t in tokens[i:i + 2]] == ["thi", "tran"]:
            prefix, j = TOWN, i + 2
        if prefix is None or (tokens[i].raw == "xa" and any(t.raw != t.plain for t in tokens)):
            return None  # câu có dấu thì "xa" là "cách xa", "xa lộ", không phải "xã"
        number = self._number(tokens, j, MONEY_AND_LENGTH)
        if number and number <= MAX_WARD_NUMBER:
            return self._numbered_ward(i, j + 1, number, prefix)
        for size in range(min(MAX_NAME_WORDS, len(tokens) - j), 0, -1):
            if wards := self._wards_named(tokens[j:j + size]):
                return Mention(i, j + size, f"{prefix} {wards[0].name}", wards=wards, prefix=prefix)
        if tuple(t.plain for t in tokens[j:j + 2]) in self.book.bare_districts:
            return Mention(i, j + 2, "")  # có chữ "phường" thì không bao giờ là quận
        return None

    def _numbered_ward(self, start: int, end: int, number: int, prefix: str) -> Mention:
        return Mention(start, end, f"Phường {number}", prefix=prefix,
                       wards=tuple(self.book.by_name.get((str(number),), ())))

    def _wards_named(self, span: list[Token]) -> tuple[Ward, ...]:
        """Phường có đúng tên này: khớp có dấu trước, không có thì khớp không dấu."""
        wards = self.book.by_name.get(tuple(t.plain for t in span), ())
        return tuple(w for w in wards if self._same_accents(w, span)) or tuple(wards)

    @staticmethod
    def _same_accents(ward: Ward, span: list[Token]) -> bool:
        return [accent_key(w) for w in ward.name.split()] == [accent_key(t.raw) for t in span]

    def _bare(self, tokens: list[Token], i: int, wanted: set[tuple[str, ...]]) -> Mention | None:
        """Tên trần: 12 tên quận, hoặc phường khi LLM đã trích làm khu vực."""
        if self._names_a_place(tokens, i) or tokens[i].raw.isdigit():
            return None
        for size in range(min(MAX_NAME_WORDS, len(tokens) - i), 0, -1):
            span = tokens[i:i + size]
            key = tuple(t.plain for t in span)
            if " ".join(key) in CITY_NAMES:  # "Sài Gòn" trần luôn là thành phố
                continue
            wards, district = self._wards_named(span), self.book.bare_districts.get(key)
            if district and not all(
                    t.matches(word) for t, word in zip(span, district.split(), strict=True)):
                district = None  # "nhà bé" không phải "Nhà Bè"
            typed_plain = all(t.raw == t.plain for t in span)
            exact = any(self._same_accents(ward, span) for ward in wards)
            if district and (key in wanted or not self._follows(tokens, i, PROJECT_PAIRS)):
                new = tuple(ward for ward in wards if ward.is_new)
                return Mention(i, i + size, district, district, new, marked=False)
            if not district and key in wanted and wards and (exact or typed_plain):
                return Mention(i, i + size, wards[0].full_name, wards=wards, marked=False)
            if exact and not typed_plain and size > 2:  # "Tân Phú Trung" không phải "Tân Phú"
                return Mention(i, i + size, "")
        return None

    @staticmethod
    def _follows(tokens: list[Token], i: int, pairs: set[tuple[str, str]]) -> bool:
        return i >= 2 and (tokens[i - 2].plain, tokens[i - 1].plain) in pairs

    def _names_a_place(self, tokens: list[Token], i: int) -> bool:
        """Tên ngay sau "đường", "chợ", "trường", "bệnh viện", "sân bay"."""
        if i == 0 or tokens[i].before:
            return False
        previous = tokens[i - 1]
        if previous.raw == "cho":  # "nhà cho ..." khác "gan cho tan binh"
            return i >= 2 and tokens[i - 2].plain in ("gan", "cach", "canh")
        return (any(previous.is_word(word) for word in PLACE_WORDS)
                or self._follows(tokens, i, PLACE_PAIRS))

    # ------------------------------------------------------------------ ghép phường với quận
    def _pair(self, tokens: list[Token], mentions: list[Mention], mode: AddressMode) -> tuple[
            list[WardPick], list[WardChoice], list[str], dict[Mention, str]]:
        """(phường rõ, phường chưa rõ, tên không có, quận đứng riêng)."""
        alone = {m: m.district for m in mentions if m.district}
        partner: dict[int, str] = {}  # vị trí phường -> quận đi kèm
        for i, ward in enumerate(mentions):
            if ward.district:
                continue
            before = mentions[i - 1] if i else None
            after = mentions[i + 1] if i + 1 < len(mentions) else None
            # "phường 14 quận 10"; tên trần ("phường 14 Tân Bình") chỉ ghép khi chứa phường đó
            if after in alone and self._adjacent(tokens, ward, after, LINKS) and (
                    after.marked or self._contains(ward, after.district)):
                partner[i] = alone.pop(after)
            elif before in alone and self._adjacent(tokens, before, ward, set()) and (
                    self._contains(ward, before.district)):  # "Quận 10, phường 14"
                partner[i] = alone.pop(before)
        for i in range(len(mentions) - 2, -1, -1):  # "phường 12, 14 quận 10" dùng chung quận 10
            ward, following = mentions[i], mentions[i + 1]
            if i not in partner and i + 1 in partner and not ward.district and (
                    following.in_list or (self._contains(ward, partner[i + 1])
                                          and self._adjacent(tokens, ward, following, JOINS))):
                partner[i] = partner[i + 1]

        picks, unclear, unknown = [], [], []
        for i, mention in enumerate(mentions):
            if mention.district:
                continue
            local, district = self._local_mode(tokens, mention, mode), partner.get(i)
            if options := self._readings(mention, local, district):
                if len(options) == 1:
                    picks += options
                else:
                    unclear.append(WardChoice(mention.text, options))
            elif options := self._readings(mention, local, None):
                unclear.append(WardChoice(mention.text, options, district))
            else:
                unknown.append(mention.text)
                if district:
                    alone[mention] = district
        return picks, unclear, unknown, alone

    @staticmethod
    def _adjacent(tokens: list[Token], left: Mention, right: Mention, links: set[str]) -> bool:
        """Hai cụm liền nhau, chỉ cách bởi dấu phẩy và các từ nối cho phép."""
        return all(t.plain in links for t in tokens[left.end:right.start]) and not any(
            set(t.before) & set(".;?!") for t in tokens[left.end:right.start + 1])

    @staticmethod
    def _contains(mention: Mention, district: str) -> bool:
        return any(set(ward.districts) & set(expand_district(district)) for ward in mention.wards)

    @staticmethod
    def _local_mode(tokens: list[Token], mention: Mention, mode: AddressMode) -> AddressMode:
        """"Tân Bình (mới)", "Thủ Đức (cũ)" thắng công tắc."""
        if mention.end < len(tokens) and "(" in tokens[mention.end].before:
            return {"moi": "new", "cu": "old"}.get(tokens[mention.end].plain, mode)
        return mode

    @staticmethod
    def _readings(mention: Mention, mode: AddressMode, district: str | None
                  ) -> tuple[WardPick, ...]:
        """Cách hiểu phường trong quận `district`; ưu tiên loại địa chỉ theo chế độ."""
        picks = [WardPick(ward, tuple(d for d in ward.districts
                                      if not district or d in expand_district(district)))
                 for ward in mention.wards]
        picks = [pick for pick in picks if pick.districts]

        def rank(pick: WardPick) -> int:
            """Nhỏ là ưu tiên; "xã Nhà Bè" không phải thị trấn Nhà Bè nên thị trấn xếp cuối."""
            if mention.prefix == TOWN and not pick.ward.is_new:
                return 0 if pick.ward.prefix == TOWN else 1
            if pick.ward.prefix == TOWN:
                return 4
            return 2 if pick.ward.is_new == (mode == "new") else 3

        best = min(map(rank, picks), default=0)
        picks = [pick for pick in picks if rank(pick) == best]
        return tuple([p for p in picks if p.ward.prefix == mention.prefix] or picks)

    @staticmethod
    def _options_in(choice: WardChoice, districts: Collection[str]) -> list[WardPick]:
        allowed = {d for name in districts for d in expand_district(name)}
        return [option for option in choice.options if set(option.districts) & allowed]

    def _unknown_names(self, tokens: list[Token], mentions: list[Mention],
                       names: Sequence[str]) -> list[str]:
        """Tên LLM trích, có trong câu nhưng không phải khu vực nào của TP.HCM ("Quận 13")."""
        taken = {i for m in mentions for i in range(m.start, m.end)}
        markers = [*DISTRICT_MARKERS, *WARD_MARKERS]
        unknown = []
        for name in names:
            size = len(bare_name(name).split())
            words = [t.raw for t in _tokenize(unicodedata.normalize("NFC", name))][-size:]
            if not words or plain(" ".join(words)) in CITY_NAMES:
                continue
            for i in range(len(tokens) - size + 1):
                span = range(i, i + size)
                numbered = words[0].isdigit() and not (
                    i and any(tokens[i - 1].is_word(marker) for marker in markers))
                if (not taken & set(span) and not numbered and not self._names_a_place(tokens, i)
                        and all(tokens[k].matches(w) for k, w in zip(span, words, strict=True))):
                    unknown.append(name)
                    break
        return unknown

    # ------------------------------------------------------------------ hỏi lại
    @classmethod
    def ask(cls, unclear: Sequence[WardChoice]) -> tuple[str, list[str]]:
        """(câu hỏi, chip) cho phường chưa rõ; nhiều phường số chung quận thì hỏi một lần."""
        choice = unclear[0]
        name, options = choice.name, choice.options
        chips = [district_label(option.districts[0]) for option in options]
        if choice.wrong_district:
            wrong = district_label(choice.wrong_district)
            if len(options) == 1:  # chip đủ phường để bấm là chọn được ngay
                chips = [options[0].ward.label]
            where = ", ".join(district_label(d) for o in options for d in o.districts)
            return (f"{name} không thuộc {wrong} mà thuộc {where}. Bạn muốn chọn khu vực nào?",
                    [*chips, wrong])
        if len({option.ward.name for option in options}) > 1:
            chips = [option.ward.label for option in options]
            return (f"Có nhiều phường tên gần giống nhau: {'; '.join(chips)}. "
                    "Bạn chọn phường nào?"), chips
        if choice.splits_one_ward:
            return f"{name} gồm một phần {' và '.join(chips)} cũ. Nhà bạn thuộc quận nào?", chips
        if shared := [district_label(o.districts[0]) for o in options if all(
                cls._options_in(other, o.districts) for other in unclear)]:
            name, chips = " và ".join(dict.fromkeys(c.name for c in unclear)), shared
        return f"{name} có ở nhiều quận: {', '.join(chips)}. Bạn chọn quận nào?", chips
