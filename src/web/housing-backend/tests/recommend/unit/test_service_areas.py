"""Khu vực trong luồng gợi ý (address-mode.md G1-G7) và số tin khớp khi chưa tìm (search-confirm.md
S5): DB thật, LLM giả."""

import json

from address_fixture import address_book
from fakes import AS_OF, FakeEmbeddingClient, FakeInterpreter, plan
from sqlalchemy import text
from test_places import FakeGoongResolver, request

from app.services.area_text import AreaReader
from app.services.recommendation.schemas import SearchConstraints
from app.services.recommendation.search import relaxed_variants
from app.services.recommendation.service import RecommendationService, merge_constraints
from app.services.recommendation.text_rules import MessageRules


class RecordingResolver(FakeGoongResolver):
    """Ghi lại quận được dùng để chọn địa điểm trùng tên."""

    def __init__(self):
        super().__init__()
        self.areas = []

    async def resolve(self, session, request, areas):
        self.areas.append(areas)
        return await super().resolve(session, request, areas)


class NoEmbedding(FakeEmbeddingClient):
    async def embed(self, query):
        raise AssertionError("chưa tìm thì không được gọi embedding")


def talk(run_db, turns, client=None, resolver=None):
    """turns: (câu, TurnPlan hoặc None, chế độ địa chỉ). Trả (kết quả, interpreter, service)."""
    interpreter = FakeInterpreter([p for _, p, _ in turns if p])

    async def run(session):
        service = RecommendationService(
            interpreter=interpreter, embedding_client=client or FakeEmbeddingClient(),
            engine=session.bind, rerank_enabled=False, places=resolver or FakeGoongResolver())
        results = []
        for message, _, mode in turns:
            conversation_id = results[-1].conversation_id if results else None
            results.append(await service.chat(conversation_id, message, AS_OF, mode))
        return results, interpreter, service

    return run_db(run)


def test_s5_count_matches_independent_sql_without_embedding(run_db):
    (result,), _, _ = talk(run_db, [
        ("nhà phường 14 quận 10 hoặc quận 3", plan(
            ward_names=["Phường 14"], district_names=["Quận 10", "Quận 3"]), "old"),
    ], client=NoEmbedding())
    rows = run_db(lambda s: s.execute(text(
        "SELECT count(*) FROM (SELECT DISTINCT ON (l.property_type, l.price, l.area, l.bedrooms,"
        " round(l.latitude::numeric, 4), round(l.longitude::numeric, 4)) l.id FROM listings l"
        " JOIN districts_old d ON d.id = l.old_district_id"
        " LEFT JOIN wards_old w ON w.id = l.old_ward_id"
        " WHERE (d.name = 'Quận 3' OR (d.name = 'Quận 10' AND w.name = '14'))"
        " AND l.posted_at <= :as_of) x"), {"as_of": AS_OF})).scalar_one()
    shown = int(result.answer.split("Hiện có ")[1].split(" tin")[0].replace(".", ""))
    assert 0 < shown and abs(shown - rows) <= 0.03 * rows  # SQL làm tròn toạ độ thay vì đo 30 m


def test_g1_g5_switch_is_saved_and_the_llm_never_sees_ids(run_db):
    results, interpreter, service = talk(run_db, [
        ("nhà phường Tân Hưng gần trường Nguyễn Du quận 10 dưới 9 tỷ", plan(
            ward_names=["Tân Hưng"], price_max=9000), "new"),
        ("cảm ơn", plan("chitchat"), "old"),
    ])
    assert service.store.get(results[0].conversation_id).address_mode == "old"  # lượt sau cùng
    context = json.dumps(interpreter.calls[1][1], ensure_ascii=False)
    assert "Phường Tân Hưng" in context
    assert "ward_ids" not in context and "district_ids" not in context
    assert "poi_id" not in context and "address_mode" not in context


def test_g4_place_is_resolved_after_the_ward_is_known(run_db):
    resolver = RecordingResolver()
    (asked, done), _, _ = talk(run_db, [
        ("nhà phường 14 gần trường Nguyễn Du", plan(
            ward_names=["Phường 14"], near_places=[request("Nguyễn Du", "truong_hoc")]), "old"),
        ("Quận 10", plan("answer_clarification", district_names=["Quận 10"]), "old"),
    ], resolver=resolver)
    assert "Phường 14 có ở nhiều quận" in asked.answer and asked.constraints.near_places == []
    assert resolver.areas == [["Quận 10"]]  # G7: quận suy từ phường của lượt này
    assert [p.name for p in done.constraints.near_places] == ["THPT Nguyễn Du"]


def test_g7_place_uses_the_area_of_this_turn_before_the_old_one(run_db):
    resolver = RecordingResolver()
    talk(run_db, [
        ("nhà Quận 7 dưới 9 tỷ", plan(district_names=["Quận 7"], price_max=9000), "old"),
        ("phường Hòa Hưng gần trường Nguyễn Du", plan(
            "refine", ward_names=["Hòa Hưng"],
            near_places=[request("Nguyễn Du", "truong_hoc")]), "new"),
        ("gần trường Nguyễn Du", plan(
            "refine", near_places=[request("trường Nguyễn Du", "truong_hoc")]), "new"),
    ], resolver=resolver)
    assert resolver.areas[0] == ["Quận 10"] and resolver.areas[-1] == ["Quận 10"]


def test_g5_clearing_and_relaxing_the_area_include_old_wards():
    book = address_book()
    current = SearchConstraints(price_max=5000, old_ward_ids=book.ids(
        AreaReader(book).read("phường 14 quận 10", "old")).old_wards)
    assert current.searchable and book.labels(current.area_ids) == ["Phường 14, Quận 10"]
    cleared = merge_constraints(current, plan("relax", clear=["areas"]))
    location = [variant for field, _, variant in relaxed_variants(current) if field == "location"]
    assert cleared.area_ids == location[0].area_ids == ([], [], [])


def test_g2_code_replaces_the_llm_area_names_with_confirmed_ones():
    fixed = MessageRules("căn hộ P14 Q10").correct(
        plan(ward_names=["Phường 14"], district_names=["Quận 10", "Quận 3"]), SearchConstraints(),
        address_book())
    assert fixed.plan.set_fields.ward_names == ["Phường 14"]
    assert fixed.plan.set_fields.district_names == []  # quận đi kèm phường không lọc riêng
