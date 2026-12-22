"""Bấm từng phương án nới (search-confirm.md S9): số tin tìm được phải đúng số đã hứa."""

import re

import pytest
from fakes import AS_OF, FakeEmbeddingClient, FakeInterpreter, plan
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.places import PlaceResolver
from app.services.recommendation.schemas import PlaceConstraint, SearchConstraints
from app.services.recommendation.search import HybridSearch, relaxed_variants
from app.services.recommendation.service import RecommendationService
from app.services.recommendation.text_rules import MessageRules

UNITS = {"tỷ": 1000, "triệu": 1}


class RelaxInterpreter(FakeInterpreter):
    """LLM đọc đúng câu nới: số tiền và thứ cần bỏ, như prompt yêu cầu."""

    async def interpret(self, message, context):
        if self.plans:
            return await super().interpret(message, context)
        if money := re.search(r"lên ([\d,]+) (tỷ|triệu)", message):
            return plan("relax", price_max=float(money[1].replace(",", ".")) * UNITS[money[2]])
        clear = next((field for phrase, field in {
            "loại nhà": "property_types", "toàn TP": "areas", "trường học": "near_pois.truong_hoc",
            "bệnh viện": "near_pois.benh_vien", "gần chợ": "near_pois.cho",
        }.items() if phrase in message), None)
        return plan("relax", [clear])


@pytest.mark.parametrize("message, fields", [
    ("nhà mặt phố Phú Nhuận dưới 2,399 tỷ", {
        "district_names": ["Phú Nhuận"], "property_kinds": ["nha_mat_pho"], "price_max": 2399}),
    ("kho xưởng Phú Nhuận dưới 9 tỷ", {
        "district_names": ["Phú Nhuận"], "property_kinds": ["kho_xuong"], "price_max": 9000}),
    ("căn hộ Cần Giờ tầm 3 tỷ", {
        "district_names": ["Cần Giờ"], "property_kinds": ["can_ho"], "price_max": 3000,
        "price_approx": True}),
    ("căn hộ Cần Giờ dưới 3 tỷ gần chợ 300m", {
        "district_names": ["Cần Giờ"], "property_kinds": ["can_ho"], "price_max": 3000,
        "near_pois": [{"poi_type": "cho", "max_distance_m": 300}]}),
    ("đất Quận 1 dưới 12 tỷ gần trường học 500m", {
        "district_names": ["Quận 1"], "property_kinds": ["dat"], "price_max": 12000,
        "near_pois": [{"poi_type": "truong_hoc", "max_distance_m": 500}]}),
])
def test_every_relax_message_finds_the_promised_number(run_db, message, fields):
    async def click_each(session):
        def service():
            return RecommendationService(
                interpreter=RelaxInterpreter([plan(**fields)]), engine=session.bind,
                embedding_client=FakeEmbeddingClient(), rerank_enabled=False,
                places=PlaceResolver(None))

        first = await service().chat(None, message, AS_OF)
        assert first.status == "no_results" and first.relax_options, first.answer
        for option in first.relax_options:
            talk = service()
            start = await talk.chat(None, message, AS_OF)
            result = await talk.chat(start.conversation_id, option.message, AS_OF)
            assert result.status == "ok", option.message
            assert len(result.listings) == min(option.result_count, 5), option.message
            async with AsyncSession(session.bind) as fresh:
                found = await HybridSearch(
                    fresh, FakeEmbeddingClient(), check_expiry=talk.check_expiry).count(
                        result.constraints, AS_OF)
            assert found == option.result_count, option.message

    run_db(click_each)


def test_relaxed_values_are_the_ones_shown():
    current = SearchConstraints(
        price_min=1777, price_max=2332, price_min_derived=True,
        near_places=[PlaceConstraint(name="Chợ X", latitude=10.7, longitude=106.7,
                                     max_distance_m=1250)])
    variants = {text: relaxed for _, text, relaxed in relaxed_variants(current)}
    budget = variants["tăng ngân sách lên 2,798 tỷ"]
    assert (budget.price_min, budget.price_max) == (None, 2798)  # cận dưới của "tầm X" đi theo X
    wider = variants["mở rộng bán kính quanh Chợ X lên 1,8 km"]
    assert wider.near_places[0].max_distance_m == 1800


@pytest.mark.parametrize("message", [
    "bỏ điều kiện loại nhà đất, tìm luôn", "loại nhà đất nào cũng được", "loại nào cũng được",
])
def test_the_generic_word_nha_dat_is_not_land(message):
    current = SearchConstraints(property_types=["Nhà riêng"])
    fixed = MessageRules(message).correct(plan("relax"), current).plan
    assert fixed.set_fields.property_kinds == [] and fixed.clear_fields == ["property_types"]


def test_land_is_still_land():
    fixed = MessageRules("mua nhà đất Quận 7").correct(plan(), SearchConstraints()).plan
    assert fixed.set_fields.property_kinds == []
    fixed = MessageRules("mua đất Quận 7").correct(plan(), SearchConstraints()).plan
    assert fixed.set_fields.property_kinds == ["dat"]
