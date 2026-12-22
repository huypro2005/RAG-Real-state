"""Cách hiểu tên khu vực (address-mode.md mục 2, T1-T2): không DB, không OpenAI, không Goong."""

import pytest
from address_fixture import address_book

from app.services.address import AreaIds
from app.services.area_text import AreaReader

BOTH = ("old", "new")


def read(message, mode="old", names=(), **kwargs):
    """(quận lọc riêng, tên phường đã hiểu)."""
    areas = AreaReader(address_book()).read(message, mode, names, **kwargs)
    return list(areas.districts), [pick.ward.label for pick in areas.wards]


# ---- bảng mục 2 ----------------------------------------------------------------------------

@pytest.mark.parametrize("mode", BOTH)
@pytest.mark.parametrize("message, district", [
    ("nhà Quận Tân Bình", "Tân Bình"), ("căn hộ Q7", "Quận 7"), ("TP Thủ Đức", "Thủ Đức"),
    ("quan binh thanh", "Bình Thạnh"), ("huyện Nhà Bè", "Nhà Bè"), ("quận 10", "Quận 10"),
])
def test_named_district_is_an_old_district_in_both_modes(message, district, mode):
    assert read(message, mode) == ([district], [])


@pytest.mark.parametrize("name", ["Tân Bình", "Bình Thạnh", "Gò Vấp", "Phú Nhuận", "Thủ Đức"])
def test_bare_district_name_follows_the_switch(name):
    assert read(f"nhà {name} dưới 5 tỷ", "old") == ([name], [])
    assert read(f"nhà {name} dưới 5 tỷ", "new") == ([], [f"Phường {name}"])


@pytest.mark.parametrize("message, old, new", [
    ("phường Bình Trưng", "Phường Bình Trưng", "Phường Bình Trưng"),  # không có phường cũ
    ("p. Bến Thành", "Phường Bến Thành, Quận 1", "Phường Bến Thành"),
    ("phường An Khánh", "Phường An Khánh, Quận 2", "Phường An Khánh"),
    ("phường Đa Kao", "Phường Đa Kao, Quận 1", "Phường Đa Kao, Quận 1"),  # không có phường mới
    ("xã Nhà Bè", "Xã Nhà Bè", "Xã Nhà Bè"),
])
def test_named_ward_prefers_the_kind_of_the_switch(message, old, new):
    assert read(message, "old") == ([], [old])
    assert read(message, "new") == ([], [new])


@pytest.mark.parametrize("mode", BOTH)
@pytest.mark.parametrize("message, ward", [
    ("P14 Q10", "Phường 14, Quận 10"), ("phường 14 quận 10", "Phường 14, Quận 10"),
    ("thị trấn Nhà Bè", "Thị trấn Nhà Bè, Huyện Nhà Bè"),
])
def test_numbered_wards_and_towns_are_old_wards_in_both_modes(message, ward, mode):
    assert read(message, mode) == ([], [ward])


# ---- R1-R7 ---------------------------------------------------------------------------------

@pytest.mark.parametrize("message, mode, expected", [
    ("Tân Bình (mới)", "old", ([], ["Phường Tân Bình"])),
    ("Tân Bình (cũ)", "new", (["Tân Bình"], [])),
    ("theo địa chỉ mới, nhà Tân Bình", "old", ([], ["Phường Tân Bình"])),
    ("địa chỉ cũ phường Bến Thành", "new", ([], ["Phường Bến Thành, Quận 1"])),
])
def test_r1_words_in_the_message_beat_the_switch(message, mode, expected):
    assert read(message, mode) == expected


def test_r2_ward_with_a_district_takes_the_reading_inside_that_district():
    # phường mới Tân Phú nằm ở quận Tân Phú, nên "Quận 7" chỉ khớp phường cũ dù đang ở chế độ mới
    assert read("phường Tân Phú, Quận 7", "new") == ([], ["Phường Tân Phú, Quận 7"])
    # "Thủ Đức" đi kèm phường là Quận 2 + Quận 9 + Thủ Đức
    assert read("phường Thảo Điền, Thủ Đức") == ([], ["Phường Thảo Điền, Quận 2"])
    book = address_book()
    wrong = AreaReader(book).read("phường Thảo Điền quận 7", "old").unclear
    question, chips = AreaReader.ask(wrong)
    assert question == ("Phường Thảo Điền không thuộc Quận 7 mà thuộc Quận 2. Bạn muốn chọn khu "
                        "vực nào?")
    assert chips == ["Phường Thảo Điền, Quận 2", "Quận 7"]


def test_r3_ward_binds_the_next_district_and_a_number_list_shares_it():
    assert read("phường 12, 14 quận 10") == (
        [], ["Phường 12, Quận 10", "Phường 14, Quận 10"])
    assert read("phường 14 quận 10 hoặc quận 3") == (["Quận 3"], ["Phường 14, Quận 10"])
    assert read("phường 14, 3 tỷ", nearby=["Quận 10"]) == ([], ["Phường 14, Quận 10"])


@pytest.mark.parametrize("message", [
    "bạn có căn nào không", "nhà gần chợ Tân Bình", "đường Phú Nhuận", "gần sân bay Tân Bình",
    "gần bệnh viện Bình Thạnh", "trường Gò Vấp",
])
def test_r4_code_never_invents_a_bare_ward(message):
    assert read(message, "new") == ([], [])


def test_r4_bare_ward_needs_the_llm_and_the_message():
    assert read("nhà Thảo Điền") == ([], [])
    assert read("nhà Thảo Điền", names=["Thảo Điền"]) == ([], ["Phường Thảo Điền, Quận 2"])
    assert read("nhà đẹp", names=["Thảo Điền"]) == ([], [])  # R7: câu không nói


@pytest.mark.parametrize("mode", BOTH)
def test_r5_sai_gon_is_the_city_unless_called_a_ward(mode):
    assert read("nhà ở Sài Gòn", mode, ["Sài Gòn"]) == ([], [])
    assert read("phường Sài Gòn", mode) == ([], ["Phường Sài Gòn"])


def test_r6_accents_first_and_an_unaccented_clash_is_asked():
    assert read("phường Tân Quý") == ([], ["Phường Tân Quý, Quận Tân Phú"])
    assert read("phường Tân Quy") == ([], ["Phường Tân Quy, Quận 7"])
    unclear = AreaReader(address_book()).read("phuong tan quy", "old").unclear
    assert len(unclear) == 1 and len(unclear[0].options) == 2


@pytest.mark.parametrize("message", ["nhà bé thôi cũng được", "tân bính", "nhà cũ chỉ cần gò vạp"])
def test_r6_a_bare_district_typed_with_accents_must_have_the_right_ones(message):
    assert read(message) == ([], [])


@pytest.mark.parametrize("message", [
    "Quận 2 tối đa 5 tỷ", "Quận 2 cũ", "quan 2 cu", "Quận 2 tôi có 3 tỷ", "quan 2 toi da 5 ty",
])
def test_district_number_is_not_money_slang(message):
    assert read(message) == (["Quận 2"], [])


@pytest.mark.parametrize("message, wards", [
    ("phường 12, 14 tối đa 5 tỷ quận 10", ["Phường 12, Quận 10", "Phường 14, Quận 10"]),
    ("phường 12, 14 căn hộ quận 10", ["Phường 12, Quận 10", "Phường 14, Quận 10"]),
    ("phường 12, 3 tỏi quận 10", ["Phường 12, Quận 10"]),
])
def test_number_after_a_ward_is_a_ward_unless_it_counts_something(message, wards):
    assert read(message) == ([], wards)


def test_r6_unaccented_and_marked_districts_are_still_understood():
    assert read("nha be") == (["Nhà Bè"], [])
    assert read("quận bình thanh") == (["Bình Thạnh"], [])  # có chữ "quận" thì gõ sai dấu vẫn rõ


@pytest.mark.parametrize("message, adds", [
    ("đổi sang tìm cho cả nhà Quận 10", False), ("Quận 10", False),
    ("xem thêm cả Quận 10", True), ("thêm cả nhà Quận 10", True), ("xem thêm Quận 10", True),
    ("tìm cả Quận 10", True), ("xem thêm ở Quận 10", True),
])
def test_adding_an_area_needs_the_word_next_to_its_name(message, adds):
    assert AreaReader(address_book()).read(message, "old").adds is adds


def test_r3_bare_name_after_a_house_number_is_the_street():
    names = ["Tân Bình", "Phường 14"]
    assert read("12 Tân Bình, phường 14, quận 10", names=names) == ([], ["Phường 14, Quận 10"])
    street = AreaReader(address_book()).read("12 Bình Phú, phường Bình Phú", "new", ["Bình Phú"])
    assert len(street.wards) == 1 and street.unknown == ()  # không báo "không tìm thấy"
    assert read("12 Tân Bình", names=names) == (["Tân Bình"], [])  # không còn khu vực nào khác
    assert read("hẻm 5 Gò Vấp hoặc quận 10")[0] == ["Gò Vấp", "Quận 10"]  # số hẻm: vẫn là quận
    assert read("phường 14 Tân Bình") == ([], ["Phường 14, Quận Tân Bình"])
    assert read("phường 12, 14 Tân Bình") == (
        [], ["Phường 12, Quận Tân Bình", "Phường 14, Quận Tân Bình"])


def test_r7_labels_come_from_ids_not_from_the_current_switch():
    book = address_book()
    ids = book.ids(AreaReader(book).read("Tân Bình", "old"))
    assert book.labels(ids) == ["Quận Tân Bình"]
    ward_ids = book.ids(AreaReader(book).read("Tân Bình", "new"))
    assert ward_ids.districts == [] and book.labels(ward_ids) == ["Phường Tân Bình"]
    assert book.old_districts(ward_ids) == ["Tân Bình"]


def test_unknown_names_are_reported_only_when_said():
    book = address_book()
    assert AreaReader(book).read("Quận 13", "old", ["Quận 13"]).unknown == ("Quận 13",)
    assert AreaReader(book).read("nhà đẹp", "old", ["Quận 13"]).unknown == ()


def test_pending_ward_is_answered_by_a_district_and_dropped_by_an_unrelated_one():
    book = address_book()
    unclear = AreaReader(book).read("phường 14", "old").unclear
    _, chips = AreaReader.ask(unclear)
    assert "Quận 10" in chips and len(chips) > 2
    assert read("Quận 10", pending=unclear) == ([], ["Phường 14, Quận 10"])
    assert read("Quận 7", pending=unclear) == (["Quận 7"], [])


# ---- T2 ------------------------------------------------------------------------------------

def test_t2_every_new_ward_maps_to_old_districts_and_exactly_seven_to_several():
    wards = [ward for ward in address_book().wards if ward.is_new]
    assert len(wards) == 102 and all(ward.districts for ward in wards)
    several = {ward.name for ward in wards if len(ward.districts) > 1}
    assert several == {"Bình Hưng Hòa", "Bình Phú", "Bình Đông", "Bình Hưng", "Tân Nhựt",
                       "Tân Tạo", "Tân Vĩnh Lộc"}


def test_t2_wards_of_district_2_and_9_are_never_thu_duc():
    wards = address_book().wards
    by_name = {ward.name: ward.districts for ward in wards if ward.is_new}
    assert by_name["Bình Trưng"] == ("Quận 2",) and by_name["Tăng Nhơn Phú"] == ("Quận 9",)
    assert by_name["Thủ Đức"] == ("Thủ Đức",)
    # phường cũ của Quận 2 chép lại dưới Thủ Đức là một phường, gộp cả hai ID
    thao_dien = [ward for ward in wards if ward.name == "Thảo Điền" and not ward.is_new]
    assert len(thao_dien) == 1 and len(thao_dien[0].ids) == 2


def test_empty_area_ids_have_no_labels():
    assert address_book().labels(AreaIds([], [], [])) == []
