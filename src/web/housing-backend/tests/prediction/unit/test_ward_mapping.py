"""Kiểm thử quy đổi phường mới/cũ sang quận cũ cho Chatbot Dự đoán giá (Gói 2)."""

import os

import pytest
from prediction_fakes import FakeExtractor, FakeGeocoder, ext, make_predictor
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from app.services.areas import AreaResolver
from app.services.prediction.chat import PredictionChat


@pytest.mark.asyncio
async def test_area_resolver_maps_new_and_old_wards():
    db_url = os.environ.get("DATABASE_URL")
    if not db_url:
        pytest.skip("chưa đặt DATABASE_URL")
    test_engine = create_async_engine(db_url, poolclass=NullPool)
    try:
        resolver = AreaResolver(test_engine)
        an_khanh = await resolver.resolve_ward_for_prediction("Nhà riêng 60m2 ở Phường An Khánh")
        assert an_khanh is not None
        assert an_khanh.kind == "new_ward" and an_khanh.district_name == "Quận 2"

        thao_dien = await resolver.resolve_ward_for_prediction("Biệt thự tại Phường Thảo Điền")
        assert thao_dien is not None
        assert thao_dien.kind == "old_ward"
        assert thao_dien.district_name == "Quận 2"
        assert thao_dien.mapped_new_ward == "Phường An Khánh"
    finally:
        await test_engine.dispose()


@pytest.mark.asyncio
async def test_prediction_chat_predicts_from_new_ward_without_district_name():
    db_url = os.environ.get("DATABASE_URL")
    if not db_url:
        pytest.skip("chưa đặt DATABASE_URL")
    test_engine = create_async_engine(db_url, poolclass=NullPool)
    try:
        chat = PredictionChat(
            extractor=FakeExtractor([ext(property_type="nhà riêng", area_m2=60)]),
            predictor=make_predictor(),
            geocoder=FakeGeocoder(),
            area_resolver=AreaResolver(test_engine),
        )
        turn1 = await chat.turn(None, "Nhà riêng 60m2 ở Phường An Khánh")
        assert turn1.status == "ready"
        assert turn1.fields["district"] == "Quận 2"
        assert "Phường An Khánh" in (turn1.fields["address"] or "")
        assert "Đã quy đổi địa chỉ mới" in turn1.answer

        turn2 = await chat.turn(turn1.conversation_id, "ok")
        assert turn2.status == "predicted"
        assert turn2.prediction is not None
    finally:
        await test_engine.dispose()
