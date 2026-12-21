import logging
from datetime import date
from typing import Literal

from fastapi import APIRouter, HTTPException, Query
from openai import OpenAIError
from pydantic import BaseModel, Field

from app.api.deps import (
    ListingRepoDep,
    PoiRepoDep,
    PredictionChatDep,
    RecommendationServiceDep,
    SessionDep,
)
from app.schemas.listing import ListingOut
from app.schemas.poi import NearbyPoiOut, PoiType
from app.services.chat_sessions import ChatSessionStore
from app.services.map import ChatSupport
from app.services.prediction.schemas import PredictionState
from app.services.recommendation.schemas import (
    POI_NAMES,
    ChatRequest,
    ChatTurnResult,
    ConversationState,
)
from app.services.recommendation.service import RecommendationService

logger = logging.getLogger(__name__)

router = APIRouter()

MAX_MAP_LISTINGS = 10
ASSISTANT_DOWN = "Trợ lý tạm thời không phản hồi, bạn thử lại sau nhé."


def _assistant_unavailable(log_message: str) -> HTTPException:
    """503 khi gọi OpenAI lỗi; chi tiết chỉ ghi log. Gọi bên trong khối `except`."""
    logger.exception(log_message)
    return HTTPException(status_code=503, detail=ASSISTANT_DOWN)


class ResetRequest(BaseModel):
    conversation_id: str


class ModeChatRequest(BaseModel):
    """Body của POST /chat: client chọn mode, backend không đoán."""

    mode: Literal["recommendation", "prediction"]
    conversation_id: str | None = Field(default=None, max_length=100)
    message: str = Field(min_length=1, max_length=20_000)
    as_of: date | None = None  # chỉ mode recommendation dùng (cố định "hôm nay" khi test)


@router.get("/listings/{listing_id}", response_model=ListingOut, tags=["listings"])
async def get_listing(listing_id: str, repo: ListingRepoDep):
    listing = await repo.get(listing_id)
    if listing is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy tin")
    return listing


@router.get("/pois/nearby", response_model=list[NearbyPoiOut], tags=["pois"])
async def get_nearby_pois(
    repo: PoiRepoDep,
    lat: float = Query(ge=-90, le=90),
    lon: float = Query(ge=-180, le=180),
    radius_m: float = Query(1000, gt=0, le=10_000),
    poi_type: PoiType | None = None,
    limit: int = Query(50, ge=1, le=200),
):
    return await repo.nearby(lon, lat, radius_m, poi_type, limit)


async def _recommendation_turn(
    service: RecommendationService, conversation_id: str | None, message: str,
    as_of: date | None,
) -> ChatTurnResult:
    """Một lượt chat gợi ý; khôi phục/lưu state DB nếu bật engine, lỗi OpenAI thành 503."""
    store = ChatSessionStore(getattr(service, "engine", None))
    if (
        store.engine is not None
        and conversation_id
        and hasattr(service.store, "has")
        and not service.store.has(conversation_id)
        and (saved := await store.load_state("recommendation", conversation_id))
    ):
        service.store.save(ConversationState.model_validate(saved))
    try:
        result = await service.chat(conversation_id, message, as_of)
    except OpenAIError as error:
        raise _assistant_unavailable("TurnInterpreter gọi OpenAI lỗi") from error
    if store.engine is not None:
        state_json = service.store.get(result.conversation_id).model_dump(mode="json")
        ui_entry = {
            "role": "assistant",
            "text": result.summary or result.answer,
            "result": result.model_dump(mode="json"),
        }
        await store.save_turn("recommendation", result.conversation_id, state_json, message,
                              ui_entry)
    return result


@router.post("/chat", tags=["chat"])
async def chat(
    request: ModeChatRequest,
    recommendation: RecommendationServiceDep,
    prediction: PredictionChatDep,
):
    """Một lượt hội thoại, điều phối theo `mode`: recommendation (gợi ý nhà) hoặc prediction."""
    if request.mode == "recommendation":
        result = await _recommendation_turn(recommendation, request.conversation_id,
                                            request.message, request.as_of)
        return {**result.model_dump(mode="json"), "mode": "recommendation"}
    if prediction is None:
        raise HTTPException(503, "Mô hình định giá chưa được huấn luyện")
    pred_engine = getattr(getattr(prediction, "geocoder", None), "engine", None)
    store = ChatSessionStore(pred_engine)
    if (
        store.engine is not None
        and request.conversation_id
        and hasattr(prediction, "has_state")
        and not prediction.has_state(request.conversation_id)
        and (saved := await store.load_state("prediction", request.conversation_id))
    ):
        prediction.restore_state(PredictionState.model_validate(saved))
    try:
        turn_result = await prediction.turn(request.conversation_id, request.message)
    except OpenAIError as error:
        raise _assistant_unavailable("FieldExtractor gọi OpenAI lỗi") from error
    if store.engine is not None and hasattr(prediction, "export_state"):
        state_json = prediction.export_state(turn_result.conversation_id)
        ui_entry = {
            "role": "assistant",
            "text": turn_result.answer,
            "prediction": turn_result.model_dump(mode="json"),
        }
        await store.save_turn("prediction", turn_result.conversation_id, state_json,
                              request.message, ui_entry)
    return turn_result


@router.get("/chat/{conversation_id}", tags=["chat"])
async def get_chat_history(
    conversation_id: str,
    recommendation: RecommendationServiceDep,
    mode: Literal["recommendation", "prediction"] = Query("recommendation"),
):
    """Lấy lại lịch sử tin nhắn đã lưu trong DB để khôi phục khung chat sau khi tải lại trang."""
    store = ChatSessionStore(getattr(recommendation, "engine", None))
    messages = await store.load_messages(mode, conversation_id)
    return {"conversation_id": conversation_id, "mode": mode, "messages": messages}


@router.post("/reset", tags=["chat"])
async def reset(
    request: ResetRequest, recommendation: RecommendationServiceDep, prediction: PredictionChatDep
):
    """Xoá hội thoại ở cả hai mode ("Làm lại từ đầu")."""
    if prediction is not None:
        prediction.reset(request.conversation_id)
        pred_engine = getattr(getattr(prediction, "geocoder", None), "engine", None)
        await ChatSessionStore(pred_engine).clear(request.conversation_id, "prediction")
    await ChatSessionStore(getattr(recommendation, "engine", None)).clear(
        request.conversation_id, "recommendation"
    )
    return ChatSupport(store=recommendation.store).reset(request.conversation_id)


@router.post("/recommend/chat", response_model=ChatTurnResult, tags=["recommend"])
async def recommend_chat(request: ChatRequest, service: RecommendationServiceDep):
    """Một lượt hội thoại gợi ý nhà; không gửi conversation_id thì tạo hội thoại mới."""
    return await _recommendation_turn(
        service, request.conversation_id, request.message, request.as_of
    )


@router.post("/recommend/reset", tags=["recommend"])
async def recommend_reset(request: ResetRequest, service: RecommendationServiceDep):
    """Xoá state hội thoại ("Tìm lại từ đầu" trên giao diện)."""
    await ChatSessionStore(getattr(service, "engine", None)).clear(
        request.conversation_id, "recommendation"
    )
    return ChatSupport(store=service.store).reset(request.conversation_id)


@router.get("/recommend/map", tags=["recommend"])
async def recommend_map(
    session: SessionDep,
    service: RecommendationServiceDep,
    ids: str = Query(min_length=1, description="listing_id cách nhau bởi dấu phẩy, theo thứ tự"),
    radius_m: float = Query(2000, gt=0, le=10_000),
    poi_types: str = "truong_hoc,benh_vien,cho",
    conversation_id: str | None = Query(default=None, max_length=100),
):
    """GeoJSON: tin đã gợi ý (đánh số theo thứ tự `ids`), POI quanh chúng và địa điểm có tên
    đang lọc của hội thoại `conversation_id` (nếu có)."""
    listing_ids = list(dict.fromkeys(i.strip() for i in ids.split(",") if i.strip()))
    types = [t.strip() for t in poi_types.split(",") if t.strip()]
    if not listing_ids or len(listing_ids) > MAX_MAP_LISTINGS:
        raise HTTPException(422, f"ids cần từ 1 đến {MAX_MAP_LISTINGS} mã tin")
    if invalid := [t for t in types if t not in POI_NAMES]:
        raise HTTPException(422, f"poi_types không hợp lệ: {', '.join(invalid)}")
    if conversation_id and not service.store.has(conversation_id):
        store = ChatSessionStore(getattr(service, "engine", None))
        if saved := await store.load_state("recommendation", conversation_id):
            service.store.save(ConversationState.model_validate(saved))
    places = service.store.get(conversation_id).constraints.near_places if conversation_id else []
    return await ChatSupport(session=session).geojson(listing_ids, radius_m, types, places)
