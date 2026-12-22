"""Danh mục quận/huyện, phường/xã cũ và mới, dùng chung cho hai chế độ chat.

Module này chỉ giữ dữ liệu và đổi qua lại ID <-> tên; hiểu tên khu vực trong câu là việc của
area_text.py.
"""

import logging
import re
import unicodedata
from collections import defaultdict
from collections.abc import Iterable, Sequence
from typing import Literal, NamedTuple

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

logger = logging.getLogger(__name__)

AddressMode = Literal["old", "new"]

# Mã quận/huyện 0-23 theo bảng trong retrain.py; tên khớp cột listings.district_old
DISTRICT_NAMES = [
    "Bình Chánh", "Bình Tân", "Bình Thạnh", "Cần Giờ", "Củ Chi", "Gò Vấp", "Hóc Môn",
    "Nhà Bè", "Phú Nhuận", "Quận 1", "Quận 10", "Quận 11", "Quận 12", "Quận 2", "Quận 3",
    "Quận 4", "Quận 5", "Quận 6", "Quận 7", "Quận 8", "Quận 9", "Thủ Đức", "Tân Bình",
    "Tân Phú",
]
THU_DUC = "Thủ Đức"
# Người dùng nói "Thủ Đức" là TP Thủ Đức = 3 quận của batdongsan; nói "Quận 2" thì chỉ Quận 2
THU_DUC_CITY = ("Quận 2", "Quận 9", THU_DUC)
RURAL_DISTRICTS = {"Bình Chánh", "Cần Giờ", "Củ Chi", "Hóc Môn", "Nhà Bè"}


def plain(value: str) -> str:
    """Chữ thường, bỏ dấu (kể cả đ), gộp khoảng trắng."""
    value = unicodedata.normalize("NFD", value.lower().replace("đ", "d"))
    value = "".join(ch for ch in value if unicodedata.category(ch) != "Mn")
    return " ".join(value.split())


def district_label(name: str) -> str:
    """Tên đầy đủ: "Bình Tân" -> "Quận Bình Tân", "Củ Chi" -> "Huyện Củ Chi"."""
    if name == THU_DUC:
        return f"Thành phố {name}"
    if name.startswith("Quận"):
        return name
    return f"{'Huyện' if name in RURAL_DISTRICTS else 'Quận'} {name}"


def expand_district(name: str) -> tuple[str, ...]:
    """Quận người dùng nói -> các quận của batdongsan (chỉ "Thủ Đức" là nhiều hơn một)."""
    return THU_DUC_CITY if name == THU_DUC else (name,)


class Ward(NamedTuple):
    """Một phường/xã. Phường cũ luôn thuộc một quận; phường mới có thể gồm phần của nhiều quận."""

    ids: tuple[int, ...]  # phường cũ ở Quận 2/9 còn một bản sao dưới "Thủ Đức"
    prefix: str
    name: str
    is_new: bool
    districts: tuple[str, ...]  # phường mới: quận nhiều tin đăng nhất đứng trước
    center: tuple[float, float] | None = None  # tâm các tin đăng trong phường mới
    members: tuple[tuple[str, str], ...] = ()  # phường mới: (phường cũ, quận cũ)

    @property
    def full_name(self) -> str:
        return f"{self.prefix} {self.name}"

    @property
    def label(self) -> str:
        """Tên hiển thị; phường cũ kèm quận vì nhiều quận cùng có "Phường 14"."""
        return self.full_name if self.is_new else (
            f"{self.full_name}, {district_label(self.districts[0])}")

    def old_district_of(self, old_ward: str) -> str | None:
        """Quận cũ của phường cũ nằm trong phường mới này; cặp không có trong mapping thì None."""
        key = bare_name(old_ward)
        found = {district for name, district in self.members if plain(name) == key}
        return found.pop() if len(found) == 1 else None


class WardPick(NamedTuple):
    """Phường đã hiểu + các quận cũ còn khả dĩ (đã thu hẹp theo quận người dùng nói kèm)."""

    ward: Ward
    districts: tuple[str, ...]


class WardChoice(NamedTuple):
    """Phường chưa đủ rõ, chờ người dùng chọn một trong `options`."""

    name: str
    options: tuple[WardPick, ...]
    wrong_district: str | None = None  # quận người dùng nói nhưng không chứa phường này

    @property
    def splits_one_ward(self) -> bool:
        """Cùng một phường mới nằm trên nhiều quận cũ, chỉ chưa rõ phần nào."""
        return len(self.options) > 1 and len({o.ward.ids for o in self.options}) == 1


class Areas(NamedTuple):
    """Khu vực của một câu. `districts` là quận lọc riêng, không gồm quận đi kèm phường."""

    districts: tuple[str, ...] = ()
    wards: tuple[WardPick, ...] = ()
    unclear: tuple[WardChoice, ...] = ()
    unknown: tuple[str, ...] = ()
    adds: bool = False  # "xem thêm cả Quận 10"
    # Quận của địa điểm có tên, không phải nơi muốn mua: "gần Etown 2 Tân Bình"
    place_districts: tuple[tuple[str, tuple[str, ...]], ...] = ()

    @property
    def old_districts(self) -> list[str]:
        """Mọi quận cũ liên quan, kể cả suy từ phường."""
        return list(dict.fromkeys(
            [*(d for pick in self.wards for d in pick.districts), *self.districts]))


class AreaIds(NamedTuple):
    districts: list[int]
    old_wards: list[int]
    new_wards: list[int]


def bare_name(name: str) -> str:
    """Tên không dấu, bỏ tiền tố: "Phường 11" -> "11", "Hiệp Phú" -> "hiep phu"."""
    return re.sub(r"^(?:quan|huyen|thanh pho|tp|phuong|xa|thi tran|q|p)\.? (?=\S)", "", plain(name))


class AddressBook:
    """Dữ liệu bất biến nạp một lần; mọi phương thức thuần, không gọi DB hay mạng.

    `by_name` và `bare_districts` tra theo các từ không dấu của tên, cho area_text.py."""

    def __init__(self, district_ids: dict[str, int], wards: Iterable[Ward] = ()):
        self.district_ids = district_ids
        self.wards = tuple(wards)
        self.bare_districts = {tuple(plain(name).split()): name for name in DISTRICT_NAMES
                               if not name.startswith("Quận")}
        self.by_name: dict[tuple[str, ...], list[Ward]] = defaultdict(list)
        for ward in self.wards:
            self.by_name[tuple(plain(ward.name).split())].append(ward)

    @classmethod
    def build(
        cls, districts: Iterable[tuple[int, str]], old_wards: Sequence[tuple[int, str, str, str]],
        mappings: Iterable[tuple[int, str, str, int]],
        stats: Iterable[tuple[int, str, int, float, float]],
    ) -> "AddressBook":
        """Dựng danh mục từ các dòng DB.

        Args:
            districts: (id, tên).
            old_wards: (id, tiền tố, tên, tên quận).
            mappings: (id phường mới, tiền tố, tên, id phường cũ).
            stats: (id phường mới, quận cũ, số tin, vĩ độ trung bình, kinh độ trung bình).
        """
        home = {plain(name): district for _, _, name, district in old_wards
                if district in THU_DUC_CITY[:2]}
        grouped: dict[tuple[str, str], list[tuple[int, str, str]]] = defaultdict(list)
        old_by_id = {}
        for ward_id, prefix, name, district in old_wards:
            if district == THU_DUC:  # bản sao của phường Quận 2/9: gộp về quận gốc
                district = home.get(plain(name), district)
            grouped[plain(name), district].append((ward_id, prefix, name))
            old_by_id[ward_id] = (name, district)
        wards = [Ward(tuple(sorted(row[0] for row in rows)), *rows[0][1:], False, (district,))
                 for (_, district), rows in grouped.items()]

        members: dict[tuple[int, str, str], list[tuple[str, str]]] = defaultdict(list)
        for ward_id, prefix, name, old_id in mappings:
            members[ward_id, prefix, name].append(old_by_id[old_id])
        points: dict[int, list[tuple[str, int, float, float]]] = defaultdict(list)
        for ward_id, *point in stats:
            points[ward_id].append(tuple(point))
        for (ward_id, prefix, name), parts in members.items():
            listings = points[ward_id]
            counts = {district: count for district, count, _, _ in listings}
            found = sorted({d for _, d in parts}, key=lambda d, n=counts: (-n.get(d, 0), d))
            total = sum(counts.values())
            center = (sum(n * lat for _, n, lat, _ in listings) / total,
                      sum(n * lon for _, n, _, lon in listings) / total) if total else None
            wards.append(Ward((ward_id,), prefix, name, True, tuple(found), center, tuple(parts)))
        if not any(len(ward.districts) > 1 for ward in wards):
            logger.warning("Không phường mới nào thuộc nhiều quận: chưa chạy lại seed_address.py")
        return cls({name: district_id for district_id, name in districts}, wards)

    # ------------------------------------------------------------------ ID <-> tên
    def ids(self, areas: Areas) -> AreaIds:
        """ID để lọc listings; "Thủ Đức" mở rộng thành 3 quận."""
        return AreaIds(
            sorted({self.district_ids[d] for name in areas.districts
                    for d in expand_district(name)}),
            sorted(i for pick in areas.wards if not pick.ward.is_new for i in pick.ward.ids),
            sorted(i for pick in areas.wards if pick.ward.is_new for i in pick.ward.ids))

    def labels(self, ids: AreaIds) -> list[str]:
        """Tên hiển thị của các ID đang lọc."""
        return [*map(district_label, self._district_names(ids)),
                *(ward.label for ward in self._wards_of(ids))]

    def old_districts(self, ids: AreaIds) -> list[str]:
        """Quận cũ của mọi khu vực đang lọc, kể cả suy từ phường."""
        return list(dict.fromkeys([*self._district_names(ids), *(
            district for ward in self._wards_of(ids) for district in ward.districts)]))

    def _district_names(self, ids: AreaIds) -> list[str]:
        return [name for name, i in self.district_ids.items() if i in ids.districts]

    def _wards_of(self, ids: AreaIds) -> list[Ward]:
        return [ward for ward in self.wards
                if set(ward.ids) & set(ids.new_wards if ward.is_new else ids.old_wards)]

# Chỉ 24 quận: dùng khi DB lỗi và cho các phép kiểm không cần phường
DISTRICTS_ONLY = AddressBook(dict.fromkeys(DISTRICT_NAMES, 0))


class AddressBookLoader:
    """Nạp AddressBook từ DB ở lần dùng đầu; DB lỗi thì ném ra và lượt sau thử lại."""

    DISTRICTS = text("SELECT id, name FROM districts_old ORDER BY id")
    OLD_WARDS = text("SELECT w.id, w.prefix, w.name, d.name FROM wards_old w"
                     " JOIN districts_old d ON d.id = w.district_id ORDER BY w.id")
    MAPPINGS = text("SELECT n.id, n.prefix, n.name, m.old_ward_id FROM ward_mappings m"
                    " JOIN wards_new n ON n.id = m.new_ward_id ORDER BY m.id")
    STATS = text(
        "SELECT new_ward_id, district_old, count(*), avg(latitude), avg(longitude) FROM listings"
        " WHERE new_ward_id IS NOT NULL AND latitude IS NOT NULL AND longitude IS NOT NULL"
        " AND NOT ('coords_outside_hcm' = ANY(quality_flags)) GROUP BY new_ward_id, district_old")

    def __init__(self, engine: AsyncEngine):
        self.engine = engine
        self._book: AddressBook | None = None

    async def get(self) -> AddressBook:
        if self._book is None:
            async with self.engine.connect() as connection:
                rows = [(await connection.execute(query)).all() for query in (
                    self.DISTRICTS, self.OLD_WARDS, self.MAPPINGS, self.STATS)]
            self._book = AddressBook.build(*rows)
        return self._book
