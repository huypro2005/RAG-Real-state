"""Kiểm thử 4 gói cải tiến chatbot: lưu DB chat_sessions, phường cũ-mới, lọc pháp lý/tầng,

boost_lexical không dấu phẩy và mở rộng từ đồng nghĩa grounding.
"""

import os
import uuid
from datetime import date

import pytest
from fakes import AS_OF, FakeEmbeddingClient, FakeInterpreter, plan
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.api.deps import get_recommendation_service
from app.main import app
from app.services.recommendation.grounding import detail_answer
from app.services.recommendation.schemas import ConversationState, SearchConstraints
from app.services.recommendation.search import boost_lexical
from app.services.recommendation.service import ConversationStore, RecommendationService
from app.services.recommendation.text_rules import MessageRules

SAMPLE_ROW = {
    "listing_id": "9900001",
    "position": 1,
    "title": "Bán nhà riêng Quận 7 gần công viên",
    "price": 5500,
    "price_per_m2": 91.6,
    "area": 60,
    "property_type": "Nhà riêng",
    "bedrooms": 3,
    "bathrooms": 3,
    "floors": 3,
    "frontage": 4.5,
    "road_width": 5.0,
    "legal": "Sổ hồng riêng",
    "interior": "Đầy đủ",
    "old_address": "Đường Số 1, Tân Phong, Quận 7",
    "new_address": "Phường Tân Hưng, TP.HCM",
    "listing_url": "https://example.com/1",
    "posted_at": date(2026, 9, 20),
    "expired_at": date(2026, 10, 20),
    "nearest_school_name": "THCS Tân Phong",
    "nearest_school_m": 250,
    "nearest_hospital_name": None,
    "nearest_hospital_m": None,
    "nearest_market_name": "Chợ Tân Quy",
    "nearest_market_m": 400,
    "description": "Nhà mới 1 trệt 2 lầu, hxh 5m thông, còn bớt lộc cho khách thiện chí.",
}


def test_conversation_store_lru_bounds_memory():
    store = ConversationStore(max_items=2)
    store.save(ConversationState(conversation_id="a"))
    store.save(ConversationState(conversation_id="b"))
    store.save(ConversationState(conversation_id="c"))
    assert not store.has("a") and store.has("b") and store.has("c")


def test_boost_lexical_handles_missing_commas():
    candidates = [
        {"listing_id": "1", "title": "Nhà khu dân cư đẹp", "body": "Đường rộng thoáng",
         "score": 0.62},
        {"listing_id": "2", "title": "Nhà hẻm xe hơi thoáng mát",
         "body": "Khu dân cư yên tĩnh an ninh", "score": 0.57},
    ]
    ranked = boost_lexical(candidates, "hẻm xe hơi yên tĩnh")
    assert ranked[0]["listing_id"] == "2"


def test_legal_and_floors_rules_respect_intent_and_apartment_floor():
    rules_legal = MessageRules("Nhà riêng sổ hồng riêng từ 3 tầng ở Quận 7 dưới 7 tỷ")
    c = rules_legal.correct(
        plan(property_kinds=["nha_rieng"], district_names=["Quận 7"], price_max=7000),
        SearchConstraints(), [], [], ["Quận 7"],
    )
    assert c.plan.set_fields.legal_groups == ["so_do_so_hong"]
    assert c.plan.set_fields.floors_min == 3

    # "Căn hộ tầng 12" KHÔNG được suy thành số tầng tối thiểu >= 12
    c_apt = MessageRules("Căn hộ tầng 12 Quận 2 dưới 5 tỷ").correct(
        plan(property_kinds=["can_ho"], district_names=["Quận 2"], price_max=5000, floors_min=12),
        SearchConstraints(), [], [], ["Quận 2"],
    )
    assert c_apt.plan.set_fields.floors_min is None

    # Câu out_of_scope ("Thủ tục sang tên sổ đỏ") KHÔNG được gán bộ lọc pháp lý
    c_oos = MessageRules("Thủ tục sang tên sổ đỏ cần giấy tờ gì?").correct(
        plan("out_of_scope"), SearchConstraints(), [], [], [],
    )
    assert c_oos.plan.set_fields.legal_groups == []


def test_grounding_excerpt_expands_common_synonyms():
    ans, _ = detail_answer("Căn 1 chủ nhà có thương lượng không?", [SAMPLE_ROW])
    assert "còn bớt lộc" in ans
    ans_hxh, _ = detail_answer("Căn 1 hẻm xe hơi vào được không?", [SAMPLE_ROW])
    assert "hxh" in ans_hxh.lower()


def test_clear_soft_query_phrase():
    c = MessageRules("bỏ sở thích mềm").correct(
        plan("relax", soft_query="bỏ sở thích mềm"),
        SearchConstraints(price_max=3000, soft_query="yên tĩnh"), [], [], [],
    )
    assert "soft_query" in c.plan.clear_fields
    assert c.plan.set_fields.soft_query is None


def test_db_persistence_and_old_ward_search_end_to_end():
    if not os.environ.get("DATABASE_URL"):
        pytest.skip("chưa đặt DATABASE_URL")
    fake = RecommendationService(
        interpreter=FakeInterpreter([
            plan(price_max=100000, property_kinds=["biet_thu_lien_ke"],
                 legal_groups=["so_do_so_hong"], floors_min=2,
                 new_ward_names=["Phường Thảo Điền"]),
            plan("ask_detail"),
        ]),
        embedding_client=FakeEmbeddingClient(),
        rerank_enabled=False,
    )
    cid = f"test-{uuid.uuid4().hex[:8]}"
    app.dependency_overrides[get_recommendation_service] = lambda: fake
    try:
        with TestClient(app) as client:
            first = client.post("/api/v1/chat", json={
                "mode": "recommendation",
                "conversation_id": cid,
                "message": "Biệt thự phường Thảo Điền có sổ hồng từ 2 tầng dưới 100 tỷ",
                "as_of": AS_OF.isoformat(),
            })
            assert first.status_code == 200
            body1 = first.json()
            assert body1["status"] == "ok" and len(body1["listings"]) >= 1
            assert "An Khánh" in body1["answer"]

            # Xoá cache RAM giả lập server khởi động lại -> backend vẫn khôi phục từ PostgreSQL
            fake.store._states.clear()
            assert not fake.store.has(cid)
            second = client.post("/api/v1/chat", json={
                "mode": "recommendation",
                "conversation_id": cid,
                "message": "Căn 1 diện tích bao nhiêu?",
                "as_of": AS_OF.isoformat(),
            })
            assert second.status_code == 200
            assert "m²" in second.json()["answer"]
            assert second.json()["referenced_ids"] == [body1["listings"][0]["listing_id"]]

            hist = client.get(f"/api/v1/chat/{cid}?mode=recommendation").json()
            assert len(hist["messages"]) == 4  # 2 lượt (user + assistant)

            client.post("/api/v1/reset", json={"conversation_id": cid})
            cleared = client.get(f"/api/v1/chat/{cid}?mode=recommendation").json()
            assert cleared["messages"] == []
    finally:
        app.dependency_overrides.clear()


def test_legal_and_floors_sql_filter(run_db, make_search):
    async def check(session):
        search = make_search(session)
        dids, _, _ = await search.resolve_areas(["Gò Vấp"], [])
        constraints = SearchConstraints(
            price_max=7000, property_types=["Nhà riêng"], district_ids=dids,
            legal_groups=["so_do_so_hong"], floors_min=3,
        )
        hits, _ = await search.search(constraints, AS_OF)
        assert len(hits) >= 1
        rows = (await session.execute(
            text("SELECT listing_id, legal_group, floors FROM listings WHERE listing_id = ANY(:i)"),
            {"i": [h.listing_id for h in hits]},
        )).mappings().all()
        assert all(r["legal_group"] == "so_do_so_hong" and r["floors"] >= 3 for r in rows)

    run_db(check)


def test_ambiguous_ward_prompts_chips_and_scoped_district():
    if not os.environ.get("DATABASE_URL"):
        pytest.skip("chưa đặt DATABASE_URL")
    import asyncio

    async def scenario():
        # 1) Không kèm quận: "Phường Phú Mỹ" trùng mới vs Quận 7 cũ -> hỏi xác nhận + 2 chip
        service = RecommendationService(
            interpreter=FakeInterpreter([
                plan(price_max=9000, property_kinds=["nha_rieng"],
                     legal_groups=["so_do_so_hong"], floors_min=2,
                     new_ward_names=["Phường Phú Mỹ"]),
                plan(price_max=9000, property_kinds=["nha_rieng"],
                     district_names=["Quận 7"], new_ward_names=["Phường Phú Mỹ"]),
                plan(price_max=9000, property_kinds=["nha_rieng"],
                     new_ward_names=["Phường An Khánh"]),
            ]),
            embedding_client=FakeEmbeddingClient(),
            rerank_enabled=False,
        )
        turn1 = await service.chat(
            None, "Tìm nhà riêng phường Phú Mỹ có sổ hồng từ 2 tầng dưới 9 tỷ", AS_OF,
        )
        assert turn1.status == "need_clarification"
        assert turn1.suggestions == [
            "Phường Phú Mỹ (Quận 7 cũ – nay là Phường Tân Mỹ)",
            "Phường Phú Mỹ (mới)",
        ]

        # 2) Bấm chip 1 -> chạy thẳng ra tin nhà riêng ở Quận 7 cũ, giữ nguyên bộ lọc lượt 1
        turn2 = await service.chat(turn1.conversation_id, turn1.suggestions[0], AS_OF)
        assert turn2.status == "ok" and len(turn2.listings) >= 1
        assert "Tân Mỹ" in turn2.answer
        assert turn2.constraints.price_max == 9000

        # 3) Đã kèm Quận 7 ngay từ đầu -> đi thẳng không cần hỏi lại
        turn3 = await service.chat(
            None, "Tìm nhà riêng phường Phú Mỹ Quận 7 dưới 9 tỷ", AS_OF,
        )
        assert turn3.status == "ok" and len(turn3.listings) >= 1
        assert turn3.suggestions == []

        # 4) Phường giữ nguyên tên như "Phường An Khánh" -> không hỏi thừa
        turn4 = await service.chat(
            None, "Tìm nhà riêng phường An Khánh dưới 9 tỷ", AS_OF,
        )
        assert turn4.suggestions == []

    asyncio.run(scenario())
