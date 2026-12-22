"""AddressBook dựng từ các file nguồn trong data/address_data, không cần DB (ID là wardId nguồn)."""

import csv
import json
from functools import lru_cache
from pathlib import Path

from app.services.address import AddressBook

DATA_DIR = Path(__file__).resolve().parents[4] / "data" / "address_data"
# Số tin đăng của 7 phường mới nằm trên nhiều quận cũ, để biết quận nào đứng trước
LISTINGS = {
    "Bình Hưng Hòa": {"Bình Tân": 271}, "Bình Phú": {"Quận 6": 113, "Quận 8": 10},
    "Bình Đông": {"Quận 8": 170, "Bình Chánh": 8}, "Bình Hưng": {"Bình Chánh": 262},
    "Tân Nhựt": {"Bình Chánh": 88}, "Tân Tạo": {"Bình Tân": 81}, "Tân Vĩnh Lộc": {"Bình Chánh": 37},
}
CENTER = (10.75, 106.65)  # tâm giả của mọi phường có trong LISTINGS


def _read(name: str):
    return json.loads((DATA_DIR / name).read_text(encoding="utf-8"))


@lru_cache
def address_book() -> AddressBook:
    districts = [(d["districtId"], d["districtName"]) for d in _read("sg_old.json")]
    old = [(w["wardId"], w["wardPrefix"], w["wardName"], w["districtName"], w["districtPrefix"])
           for wards in _read("sg_old_wards.json").values() for w in wards]
    new = {f"{w['wardPrefix']} {w['wardName']}": (w["wardId"], w["wardPrefix"], w["wardName"])
           for w in _read("sg_new_wards.json")}
    old_ids = {(f"{prefix} {name}", f"{district_prefix} {district}".strip()): ward_id
               for ward_id, prefix, name, district, district_prefix in old}
    with open(DATA_DIR / "ward_mappings.csv", encoding="utf-8", newline="") as file:
        mappings = [(*new[row["new_ward"]], old_ids[row["old_ward"], row["old_district"]])
                    for row in csv.DictReader(file)]
    stats = [(new_id, district, count, *CENTER) for new_id, _, name in new.values()
             for district, count in LISTINGS.get(name, {}).items()]
    return AddressBook.build(districts, [row[:4] for row in old], mappings, stats)


class FakeAddressBooks:
    """Thay AddressBookLoader: danh mục dựng sẵn, hoặc ném lỗi để thử khi DB hỏng."""

    def __init__(self, error: Exception | None = None):
        self.error = error

    async def get(self) -> AddressBook:
        if self.error:
            raise self.error
        return address_book()
