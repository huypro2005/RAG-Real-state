"""Câu gợi ý trước khi tìm (search-confirm.md S2-S5, S8): hàm thuần, không DB, không OpenAI."""

import pytest

from app.services.recommendation.guide import (
    already_shown_answer,
    collecting_answer,
    missing_hints,
    next_hint,
)
from app.services.recommendation.schemas import PROPERTY_TYPES, PoiConstraint, SearchConstraints
from app.services.recommendation.text_rules import MessageRules, complete_short_answer


@pytest.mark.parametrize("message", [
    "ok", "oke", "Okay!", "ok nhé", "tìm đi", "tìm luôn", "tim ngay", "Tìm ngay", "chốt", "chot",
    "đồng ý", "xong", "đủ rồi", "du roi", "ok tìm luôn đi bạn", "ừ", "tìm giúp mình nhé",
    "dạ ok", "dạ", "oki", "ok bạn ơi", "ok e", "tìm nhà đi", "tim nha di", "ok tìm đi bạn ơi",
    "ok tìm nhà luôn nha",
])
def test_s2_whole_message_confirmations(message):
    assert MessageRules(message).confirms_search()


@pytest.mark.parametrize("message", [
    "Tìm căn hộ Quận 7", "tìm nhà", "ok nhưng thêm 2 phòng ngủ", "chốt căn 2", "không tìm",
    "dưới 3 tỷ", "tìm lại từ đầu", "đừng tìm", "", "nhà", "tìm nhà giúp mình",
    "ok nhà",
])
def test_s2_other_messages_are_not_confirmations(message):
    assert not MessageRules(message).confirms_search()


@pytest.mark.parametrize("message, now", [
    ("căn hộ Quận 7, tìm luôn", True), ("dưới 3 ty tim ngay", True), ("Quận 7 tìm đi", True),
    ("Tìm căn hộ Quận 7", False), ("chưa tìm luôn", False), ("khoan tìm đi", False),
])
def test_s2_conditions_with_search_now(message, now):
    assert MessageRules(message).asks_search_now() is now


@pytest.mark.parametrize("message, skips", [
    ("Bỏ qua", True), ("không biết", True), ("sao cũng được", True), ("không", True),
    ("chưa biết nữa", True), ("không cần căn hộ", False), ("bỏ điều kiện giá", False),
    ("loại nào cũng được", False),
])
def test_s3_skip_phrases_match_the_whole_message(message, skips):
    assert MessageRules(message).skips_question() is skips


def test_s3_hints_come_in_order_and_once():
    constraints, asked = SearchConstraints(), []
    while hint := next_hint(constraints, asked, "old"):
        asked.append(hint.key)
    assert asked == ["area", "budget", "property_kind", "bedrooms", "area_size", "amenities"]


@pytest.mark.parametrize("kind", ["dat", "dat_nen_du_an", "kho_xuong"])
def test_s3_land_and_warehouses_are_not_asked_for_bedrooms(kind):
    keys = [h.key for h in missing_hints(
        SearchConstraints(property_types=PROPERTY_TYPES[kind]), "old")]
    assert "bedrooms" not in keys and "area_size" in keys


def test_s3_known_conditions_are_not_asked():
    full = SearchConstraints(
        new_ward_ids=[1], price_min=1000, property_types=["Nhà riêng"], bedrooms_min=2,
        area_max=100, near_pois=[PoiConstraint(poi_type="cho", max_distance_m=1000)])
    assert missing_hints(full, "new") == []


def test_area_hint_follows_the_address_switch():
    assert "quận/huyện" in next_hint(SearchConstraints(), [], "old").question
    assert "phường/xã" in next_hint(SearchConstraints(), [], "new").question


@pytest.mark.parametrize("asking, message, completed", [
    ("budget", "5", "5 tỷ"), ("budget", "dưới 3", "dưới 3 tỷ"), ("budget", "900", "900 triệu"),
    ("bedrooms", "3", "3 phòng ngủ"), ("bedrooms", "3 thôi", "3 phòng ngủ"),
    ("area_size", "60", "diện tích trên 60 m2"),
    ("area_size", "dưới 80", "diện tích dưới 80 m2"),
    ("area_size", "khoảng 80 thôi", "diện tích khoảng 80 m2"),
    ("area_size", "tầm 80", "diện tích tầm 80 m2"),
    ("area_size", "50-80", "diện tích từ 50 đến 80 m2"),
    ("budget", "từ 3 đến 5", "từ 3 đến 5 tỷ"), ("budget", "3-5", "từ 3 đến 5 tỷ"),
    ("budget", "3 tới 4,5 nhé", "từ 3 đến 4,5 tỷ"), ("budget", "5 thôi", "5 tỷ"),
    ("budget", "500 đến 900", "từ 500 đến 900 triệu"), ("bedrooms", "2-3", "từ 2 phòng ngủ"),
    ("bedrooms", "dưới 3", "dưới 3 phòng ngủ"), ("bedrooms", "tối đa 2", "tối đa 2 phòng ngủ"),
    ("area_size", "bảy mươi", "diện tích trên bảy mươi m2"),
    ("area_size", "tám mươi nhé", "diện tích trên tám mươi m2"),
    ("area_size", "dưới một trăm hai mươi", "diện tích dưới một trăm hai mươi m2"),
    ("budget", "ba mươi", "ba mươi tỷ"), ("budget", "mười hai", "mười hai tỷ"),
    ("budget", "chín trăm", "chín trăm triệu"), ("budget", "tầm mười", "tầm mười tỷ"),
    ("budget", "hai đến ba", "từ hai đến ba tỷ"),
    ("ward_district", "10", "Quận 10"), ("ward_district", "Quận 10", "Quận 10"),
    ("amenities", "chợ", "gần chợ"),
    ("budget", "5 tỷ", "5 tỷ"), ("bedrooms", "căn hộ", "căn hộ"), (None, "5", "5"),
    ("area", "7", "7"), ("amenities", "không có chợ nào gần", "không có chợ nào gần"),
])
def test_s4_short_answers_are_completed_by_the_last_question(asking, message, completed):
    assert complete_short_answer(message, asking) == completed


def test_s5_summary_matches_the_spec_example():
    constraints = SearchConstraints(district_ids=[5])
    hint = next_hint(constraints, [], "old")
    answer, chips = collecting_answer(constraints, ["Quận Gò Vấp"], 1234, hint, [])
    assert answer == (
        "Mình ghi nhận: khu vực Quận Gò Vấp. Hiện có 1.234 tin khớp. Ngân sách của bạn khoảng bao "
        "nhiêu? Bạn có thể trả lời, hoặc nhắn **ok** để mình tìm luôn.")
    assert chips == ["Dưới 3 tỷ", "Từ 3 đến 5 tỷ", "Từ 5 đến 10 tỷ", "Bỏ qua", "Tìm ngay"]


def test_s8_reminder_names_what_can_still_narrow_the_search():
    answer, chips = already_shown_answer(SearchConstraints(district_ids=[5]), "old")
    assert "ngân sách, loại nhà, số phòng ngủ" in answer and "Dưới 3 tỷ" in chips
