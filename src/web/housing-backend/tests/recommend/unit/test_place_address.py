"""Quận của địa điểm khác quận muốn mua: "mua ở Bình Tân, gần Etown 2 Tân Bình"."""

import asyncio

import pytest
from address_fixture import address_book
from fakes import plan
from pydantic import SecretStr
from test_named_round2 import Client, goong_result
from test_places import FakeGoongResolver, request, run_chat

from app.services.area_text import AreaReader
from app.services.places import PlaceResolver
from app.services.recommendation.schemas import PlaceConstraint, SearchConstraints
from app.services.recommendation.text_rules import MessageRules

ETOWN = PlaceConstraint(name="E.Town 2", address="E.Town 2, Đường Cộng Hòa, Tân Bình, Hồ Chí Minh",
                        latitude=10.8019, longitude=106.6397)


def read(message, place, nearby=()):
    areas = AreaReader(address_book()).read(message, "old", (), (), nearby, [place])
    return list(areas.districts), list(dict(areas.place_districts).get(place, ()))


@pytest.mark.parametrize("message, place, buying, address", [
    ("muốn mua nhà ở bình tân gần với vị trí etown2 tân bình", "etown2", ["Bình Tân"],
     ["Tân Bình"]),
    ("nhà ở Bình Tân hoặc Gò Vấp gần Etown 2 đường Cộng Hòa Tân Bình", "Etown 2",
     ["Bình Tân", "Gò Vấp"], ["Tân Bình"]),
    ("nhà ở Bình Tân hoặc Gò Vấp gần Etown 2 đường Cộng Hòa Tân Bình",
     "Etown 2 đường Cộng Hòa Tân Bình", ["Bình Tân", "Gò Vấp"], ["Tân Bình"]),
    ("mình làm ở Etown 2, 364 Cộng Hòa, quận Tân Bình, muốn tìm nhà ở Gò Vấp", "Etown 2",
     ["Gò Vấp"], ["Tân Bình"]),
    ("gần etown 2 tân bình, bình tân hoặc gò vấp", "etown 2", ["Bình Tân", "Gò Vấp"],
     ["Tân Bình"]),
    ("gần etown2 tân bình nhưng mua ở bình tân", "Etown 2", ["Bình Tân"], ["Tân Bình"]),
    ("nhà Gò Vấp gần Etown 2 phường 13 quận Tân Bình", "Etown 2", ["Gò Vấp"], ["Tân Bình"]),
    ("nhà Gò Vấp gần Aeon Tân Phú", "Aeon Tân Phú", ["Gò Vấp"], ["Tân Phú"]),
    # không phải địa chỉ của địa điểm
    ("gần Etown 2, Bình Tân hoặc Gò Vấp", "Etown 2", ["Bình Tân", "Gò Vấp"], []),
    ("tìm nhà gần Etown 2 ở Bình Tân, Gò Vấp", "Etown 2", ["Bình Tân", "Gò Vấp"], []),
    ("gần Etown 2, tìm nhà ở Bình Tân", "Etown 2", ["Bình Tân"], []),
    ("gần Etown 2 dưới 5 tỷ Bình Tân", "Etown 2", ["Bình Tân"], []),
    # chỉ có một quận: vừa là địa chỉ, vừa là nơi tìm
    ("nhà gần Etown 2 Tân Bình", "Etown 2", ["Tân Bình"], ["Tân Bình"]),
])
def test_address_of_the_place_is_not_where_to_buy(message, place, buying, address):
    assert read(message, place) == (buying, address)


@pytest.mark.parametrize("message, buying", [
    ("gần Etown 2 Tân Bình", []),         # đang tìm ở Bình Tân: giữ nguyên
    ("gần Etown 2 ở Gò Vấp", ["Gò Vấp"]),  # "ở" là đổi nơi mua
])
def test_the_area_of_the_previous_turns_is_kept(message, buying):
    assert read(message, "Etown 2", ["Bình Tân"])[0] == buying


def test_listings_are_only_in_the_district_to_buy_in(run_db):
    resolver = FakeGoongResolver({"etown2": ETOWN})
    (asked, summary, done), _ = run_chat(run_db, [plan(
        district_names=["Bình Tân", "Tân Bình"], near_places=[request("etown2", "khac")])],
        ["muốn mua nhà ở bình tân gần với vị trí etown2 tân bình", "đúng", "ok"], resolver)
    assert "E.Town 2" in asked.answer
    assert "Quận Bình Tân" in summary.answer and "Quận Tân Bình" not in summary.answer
    assert done.listings and {hit.district_old for hit in done.listings} == {"Bình Tân"}


@pytest.mark.parametrize("message, proposed, names", [
    ("nhà bình tân gần etown2 tân bình", "etow2", ["etown2"]),
    ("nhà bình tân gần etown2 tân bình", "Etown 2", ["etown2"]),
    ("nhà gần E.Town 2", "Etown 2", ["e town 2"]),
    ("nhà gần etown 3", "Etown 2", ["Etown 2"]),   # khác số: giữ nguyên, bước tra sẽ bác
    ("nhà gần Landmark 81", "Landmark 81", ["Landmark 81"]),
    ("mình làm ở Quận 1, tìm nhà Bình Thạnh", "Quận 1", []),
])
def test_place_name_is_taken_from_the_message(message, proposed, names):
    fixed = MessageRules(message).correct(
        plan(near_places=[request(proposed, "khac")]), SearchConstraints())
    assert [p.name for p in fixed.plan.set_fields.near_places] == names


class RecordingGoong(PlaceResolver):
    def __init__(self, found_in):
        super().__init__(None)
        self.found_in, self.areas = found_in, []

    async def _goong(self, name, areas):
        self.areas.append(areas)
        return ETOWN if areas == self.found_in else None


def test_goong_gets_the_address_of_the_place(run_db):
    resolver = RecordingGoong(["Tân Bình"])
    run_chat(run_db, [plan(near_places=[request("etown2", "khac")])],
             ["nhà ở bình tân gần etown2 tân bình"], resolver)
    assert resolver.areas == [["Tân Bình"]]


def test_goong_is_asked_again_without_the_district_to_buy_in(run_db):
    resolver = RecordingGoong([])
    (asked,), _ = run_chat(run_db, [plan(near_places=[request("etown2", "khac")])],
                           ["nhà ở bình tân gần etown2"], resolver)
    assert resolver.areas == [["Bình Tân"], []] and "E.Town 2" in asked.answer


def test_goong_name_matches_however_it_is_spaced(monkeypatch):
    monkeypatch.setattr(Client, "answer", goong_result(
        "E.Town 2", ETOWN.address, ETOWN.latitude, ETOWN.longitude))
    monkeypatch.setattr("app.services.places.httpx.AsyncClient", Client)
    found = asyncio.run(PlaceResolver(SecretStr("k"))._goong("etown2", []))
    assert found and found.name == "E.Town 2"
