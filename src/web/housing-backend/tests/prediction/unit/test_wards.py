"""Dự đoán giá theo phường (address-mode.md mục 4.3, P1-P8): phường đổi sang quận cũ."""

import asyncio

import httpx
import pytest
from address_fixture import CENTER, FakeAddressBooks, address_book
from prediction_fakes import FakeExtractor, FakeGeocoder, ext, make_predictor
from sqlalchemy.exc import OperationalError

from app.services.prediction import geocoder as geocoder_module
from app.services.prediction.chat import PredictionChat
from app.services.prediction.geocoder import Geocoder, GoongPlace
from app.services.prediction.text import MessageRules

HOUSE = {"property_type": "nhà riêng", "area_m2": 80}


def make_chat(*extractions, geocoder=None, error=None):
    return PredictionChat(FakeExtractor(list(extractions)), make_predictor(),
                          geocoder or FakeGeocoder(), FakeAddressBooks(error))


def say(chat, message, mode="old"):
    return asyncio.run(chat.turn("c1", message, mode))


@pytest.mark.parametrize("mode", ["old", "new"])
def test_p1_p3_new_ward_is_converted_and_the_answer_says_so(mode):
    chat = make_chat(ext(**HOUSE, ward_name="Bình Trưng"))
    ready = say(chat, "nhà riêng 80m2 phường Bình Trưng", mode)
    assert ready.status == "ready" and ready.fields["district"] == "Quận 2"
    assert ready.fields["ward"] == "Phường Bình Trưng (mới)"
    assert ("Phường Bình Trưng (mới) thuộc Quận 2 cũ nên mình dự đoán theo Quận 2."
            in say(chat, "ok").answer)


def test_p1_old_ward_is_used_directly_and_named_in_the_geocode_query():
    geocoder = FakeGeocoder()
    chat = make_chat(ext(**HOUSE, ward_name="Phường 14", district_name="Quận 10",
                         address_text="Thành Thái"), geocoder=geocoder)
    say(chat, "nhà riêng 80m2 Thành Thái, phường 14 quận 10")
    answer = say(chat, "ok").answer
    assert geocoder.calls == [("Thành Thái, Phường 14", 10)]
    assert "(mới)" not in answer


def test_p1_switch_changes_how_a_bare_name_is_read():
    bare = ext(**HOUSE, district_name="Tân Bình")
    assert say(make_chat(bare), "nhà riêng 80m2 Tân Bình").fields["ward"] is None
    turn = say(make_chat(bare), "nhà riêng 80m2 Tân Bình", "new")
    assert (turn.fields["ward"], turn.fields["district"]) == ("Phường Tân Bình (mới)", "Tân Bình")


def test_step_3_split_ward_is_asked_with_chips_then_answered():
    chat = make_chat(ext(**HOUSE, ward_name="Bình Phú"), ext(district_name="Quận 8"))
    turn = say(chat, "nhà riêng 80m2 phường Bình Phú", "new")
    assert turn.missing == ["district"]
    assert ("Phường Bình Phú gồm một phần Quận 6 và Quận 8 cũ. Nhà bạn thuộc quận nào?"
            in turn.answer)
    assert turn.suggestions == ["Quận 6", "Quận 8", "Không biết"]
    answered = say(chat, "Quận 8", "new")
    assert answered.status == "ready" and answered.fields["district"] == "Quận 8"
    assert "Nhà bạn ở phần Phường Bình Phú (mới) thuộc Quận 8 cũ" in say(chat, "ok").answer


def test_step_3_not_knowing_uses_the_district_with_most_listings_and_says_it_is_assumed():
    chat = make_chat(ext(**HOUSE, ward_name="Bình Phú"))
    say(chat, "nhà riêng 80m2 phường Bình Phú", "new")
    turn = say(chat, "Không biết", "new")
    assert turn.fields["district"] == "Quận 6" and "giả định là Quận 6" in turn.answer
    assert "giả định là Quận 6" in say(chat, "ok").answer


def test_step_2_house_number_settles_a_split_ward_only_with_a_mapped_old_ward():
    house = ext(**HOUSE, ward_name="Bình Phú", address_text="123 Hậu Giang")
    message = "nhà riêng 80m2 123 Hậu Giang, phường Bình Phú"
    geocoder = FakeGeocoder(place=GoongPlace(10.74, 106.63, "Bình Phú", "Phường 11"))
    turn = say(make_chat(house, geocoder=geocoder), message, "new")
    assert turn.fields["district"] == "Quận 6" and turn.status == "ready"
    assert geocoder.ward_calls == [("123 Hậu Giang", "Phường Bình Phú")]
    # phường cũ không có trong mapping của Bình Phú: không tin, hỏi lại
    stranger = FakeGeocoder(place=GoongPlace(10.74, 106.63, "Bình Phú", "Phường Bến Nghé"))
    assert say(make_chat(house, geocoder=stranger), message, "new").missing == ["district"]


def test_step_2_is_skipped_without_a_house_number():
    geocoder = FakeGeocoder(place=GoongPlace(10.74, 106.63, "Bình Phú", "Phường 11"))
    chat = make_chat(ext(**HOUSE, ward_name="Bình Phú", address_text="Hậu Giang"),
                     geocoder=geocoder)
    turn = say(chat, "nhà riêng 80m2 đường Hậu Giang, phường Bình Phú", "new")
    assert turn.missing == ["district"] and geocoder.ward_calls == []


def test_numbered_ward_without_district_asks_and_not_knowing_does_not_guess():
    chat = make_chat(ext(**HOUSE, ward_name="Phường 14"))
    turn = say(chat, "nhà riêng 80m2 phường 14")
    assert "Phường 14 có ở nhiều quận" in turn.answer and "Không biết" not in turn.suggestions
    unsure = say(chat, "không biết")
    assert unsure.missing == ["district"] and "Quận 10" in unsure.suggestions
    assert "Phường 14 có ở nhiều quận" not in unsure.answer  # không lặp nguyên câu
    assert "cần tên quận/huyện mới định giá được" in unsure.answer


def test_bare_number_answers_the_district_question():
    chat = make_chat(ext(**HOUSE, ward_name="Phường 14"), ext(district_name="Quận 10"))
    say(chat, "nhà riêng 80m2 phường 14")
    turn = say(chat, "10")
    assert chat.extractor.calls[1][0] == "Quận 10"
    assert (turn.fields["ward"], turn.fields["district"]) == ("Phường 14", "Quận 10")
    assert turn.fields["area"] == 80 and turn.status == "ready"


def test_assumed_district_still_asks_for_the_street():
    chat = make_chat(ext(property_type="bán đất", area_m2=80, ward_name="Bình Phú"))
    say(chat, "đất 80m2 phường Bình Phú", "new")
    say(chat, "Không biết", "new")          # giả định quận, hỏi mặt tiền
    turn = say(chat, "bỏ qua", "new")
    assert "tên đường" in turn.answer.lower()


def test_correcting_an_assumed_district_still_asks_for_the_street():
    chat = make_chat(ext(property_type="bán đất", area_m2=80, ward_name="Bình Phú"),
                     ext(district_name="Quận 8"))
    say(chat, "đất 80m2 phường Bình Phú", "new")
    say(chat, "Không biết", "new")
    turn = say(chat, "à quận 8", "new")
    assert turn.fields["address"] == "Quận 8" and "tên đường" in turn.answer


@pytest.mark.parametrize("ward_name", ["Tân Sơn Nhì", "Bình Phú"])
def test_p7_street_named_like_the_ward_is_kept(ward_name):
    chat = make_chat(ext(**HOUSE, ward_name=ward_name, address_text=f"12 {ward_name}"))
    turn = say(chat, f"nhà riêng 80m2 12 {ward_name}, phường {ward_name}", "new")
    assert turn.fields["address"] == f"12 {ward_name}"


def test_changed_ward_is_named_once():
    chat = make_chat(ext(**HOUSE, ward_name="Thảo Điền"), ext(ward_name="An Phú"))
    say(chat, "nhà riêng 80m2 phường Thảo Điền, quận 2")
    say(chat, "ok")
    answer = say(chat, "đổi sang phường An Phú quận 2").answer
    assert "Bạn vừa đổi khu vực Phường Thảo Điền → Phường An Phú" in answer


def test_p4_changing_ward_drops_the_old_address_and_predicts_again_in_the_same_district():
    geocoder = FakeGeocoder()
    chat = make_chat(ext(**HOUSE, ward_name="Thảo Điền", address_text="Xuân Thủy"),
                     ext(ward_name="An Phú"), ext(district_name="Quận 7"), geocoder=geocoder)
    say(chat, "nhà riêng 80m2 Xuân Thủy phường Thảo Điền quận 2")
    say(chat, "ok")
    changed = say(chat, "đổi sang phường An Phú quận 2")
    assert changed.status == "predicted" and changed.fields["address"] == "Quận 2"
    assert "khu vực Phường Thảo Điền → Phường An Phú" in changed.answer
    moved = say(chat, "đổi sang quận 7")
    assert moved.fields["ward"] is None and moved.fields["district"] == "Quận 7"
    assert geocoder.calls == [("Xuân Thủy, Phường Thảo Điền", 13), ("Phường An Phú", 13),
                              ("Quận 7", 18)]


def test_address_given_before_the_district_is_kept():
    chat = make_chat(ext(**HOUSE, address_text="Nguyễn Trãi"), ext(district_name="Quận 5"))
    say(chat, "nhà riêng 80m2 Nguyễn Trãi")
    assert say(chat, "quận 5").fields["address"] == "Nguyễn Trãi"


def test_p5_ward_named_like_a_district_is_not_a_second_district():
    question = ext(intent="question", question_topic="why_price", ward_name="Tân Phú",
                   district_name="Quận 7", **HOUSE)
    turn = say(make_chat(question), "nhà riêng 80m2 phường Tân Phú, Quận 7 giá sao?")
    assert turn.fields["district"] == "Quận 7" and "Median giá/m²" not in turn.answer


def test_p6_broken_address_table_still_understands_districts():
    chat = make_chat(ext(**HOUSE, district_name="Quận 7"),
                     error=OperationalError("SELECT", {}, OSError("mất kết nối")))
    assert say(chat, "nhà riêng 80m2 quận 7").status == "ready"


def test_unknown_ward_is_reported():
    chat = make_chat(ext(**HOUSE, ward_name="Phường Xyz"))
    assert "không tìm thấy Phường Xyz" in say(chat, "nhà riêng 80m2 phường Xyz").answer


def test_what_if_with_a_split_ward_asks_for_the_district_and_keeps_the_state():
    chat = make_chat(ext(**HOUSE, district_name="Quận 1"),
                     ext(intent="what_if", ward_name="Bình Phú"))
    say(chat, "nhà riêng 80m2 quận 1")
    say(chat, "ok")
    turn = say(chat, "nếu nhà ở phường Bình Phú thì sao", "new")
    assert "kèm tên quận" in turn.answer and turn.fields["district"] == "Quận 1"


@pytest.mark.parametrize("address, cleaned, numbered", [
    ("123 An Dương Vương, phường 10, quận 6", "123 An Dương Vương", True),
    ("123/4 đường Hậu Giang, phường Bình Phú", "123/4 đường Hậu Giang", True),
    ("12A Ngô Quyền, TP.HCM", "12A Ngô Quyền", True),
    ("123 đường số 5, P. Tân Phú, Q7", "123 đường số 5", True),
    ("123 Tân Sơn Nhì, phường Tân Sơn Nhì", "123 Tân Sơn Nhì", True),
    ("12 Bình Phú, phường Bình Phú", "12 Bình Phú", True),
    ("123/4 Tân Bình, quận 10", "123/4 Tân Bình", True), ("phường 14 Tân Bình", None, False),
    ("hẻm 45/3 Tân Sơn Nhì, phường Tân Sơn Nhì", "hẻm 45/3 Tân Sơn Nhì", False),
    ("45 Bis Bàn Cờ, phường Bàn Cờ", "45 Bis Bàn Cờ", True),
    ("đường số 5", "đường số 5", False), ("hẻm 51 Cao Thắng", "hẻm 51 Cao Thắng", False),
    ("đường 3 tháng 2, Quận 10", "đường 3 tháng 2", False),
    ("đường Đất Thánh", "Đất Thánh", False),
])
def test_p7_house_number_and_verbatim_address(address, cleaned, numbered):
    assert MessageRules.clean_address(address, address_book()) == cleaned
    assert MessageRules.has_house_number(cleaned) is numbered


def test_p8_comparing_wards_compares_their_districts_or_says_it_cannot():
    two = ext(intent="question", question_topic="compare_district",
              compare_districts=["Thảo Điền", "Tân Hưng"])
    turn = say(make_chat(two), "phường Thảo Điền với phường Tân Hưng nơi nào đắt hơn?")
    assert "- Quận 2:" in turn.answer and "- Quận 7:" in turn.answer
    same = ext(intent="question", question_topic="compare_district",
               compare_districts=["Thảo Điền", "An Phú"])
    turn = say(make_chat(same), "phường Thảo Điền với phường An Phú quận 2 nơi nào đắt hơn?")
    assert "cùng thuộc Quận 2 cũ" in turn.answer and "không tách được" in turn.answer


# ---- P2, P6: Geocoder với phản hồi Goong v2 rút gọn ----------------------------------------

def goong_response(commune, old_commune, province="Hồ Chí Minh"):
    return {"results": [{"geometry": {"location": {"lat": 10.7884716, "lng": 106.7711717}},
                         "compound": {"commune": commune, "province": province},
                         "deprecated_compound": {"commune": old_commune}}]}


def ward(name):
    return next(w for w in address_book().wards if w.is_new and w.name == name)


def locate_in(monkeypatch, response, name="Bình Phú", address="Nguyễn Duy Trinh"):
    sent = []

    def answer(request):
        sent.append(request.url.params)
        return httpx.Response(200, json=response) if response else httpx.Response(429)

    client = httpx.AsyncClient
    monkeypatch.setattr(geocoder_module.httpx, "AsyncClient", lambda **_: client(
        transport=httpx.MockTransport(answer)))
    geocoder = Geocoder("khoa-gia", None)

    async def run():
        found = await geocoder.find_in_ward(address, ward(name))
        return found, await geocoder.locate_in_ward(address, ward(name), 17)

    return *asyncio.run(run()), sent


def test_p2_point_is_accepted_when_goong_returns_the_same_new_ward(monkeypatch):
    place, location, sent = locate_in(monkeypatch, goong_response("Bình Phú", "Phường 11"))
    assert location.source == "goong" and location.latitude == 10.7884716
    assert ward("Bình Phú").old_district_of(place.old_commune) == "Quận 6"
    assert len(sent) == 1  # xác định quận và lấy toạ độ dùng chung một lời gọi
    assert sent[0]["address"] == "Nguyễn Duy Trinh, Phường Bình Phú, Hồ Chí Minh"
    assert sent[0]["has_deprecated_administrative_unit"] == "true"


@pytest.mark.parametrize("response", [
    goong_response("Bình Tiên", "Phường 1"), goong_response("Bình Phú", "Phường 11", "Đồng Tháp"),
    None, {"results": []},
])
def test_p2_p6_other_ward_or_goong_failure_uses_the_ward_centre(monkeypatch, response):
    place, location, _ = locate_in(monkeypatch, response)
    assert place is None and location.source == "ward_centroid"
    assert (location.latitude, location.longitude) == pytest.approx(CENTER)
