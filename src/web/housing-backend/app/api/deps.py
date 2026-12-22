import logging
import threading
from functools import lru_cache
from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.session import engine, get_session
from app.repositories.listing_repo import ListingRepository
from app.repositories.poi_repo import PoiRepository
from app.services.address import AddressBookLoader
from app.services.openai_client import openai_client
from app.services.prediction.chat import PredictionChat
from app.services.prediction.extractor import FieldExtractor
from app.services.prediction.geocoder import Geocoder
from app.services.prediction.predictor import PricePredictor
from app.services.prediction.remote import RemotePricePredictor
from app.services.prediction.schools import SchoolCounter
from app.services.recommendation.service import RecommendationService
from app.services.valuation import ListingValuer

logger = logging.getLogger(__name__)

SessionDep = Annotated[AsyncSession, Depends(get_session)]


def get_listing_repo(session: SessionDep) -> ListingRepository:
    return ListingRepository(session)


def get_poi_repo(session: SessionDep) -> PoiRepository:
    return PoiRepository(session)


# Dependency đồng bộ chạy trong threadpool: lru_cache KHÔNG khoá khi khởi tạo, nên khởi động nguội
# với nhiều request đồng thời sẽ tạo nhiều đối tượng và state hội thoại nằm rải rác ở các bản sao.
_init_lock = threading.Lock()
_addresses = AddressBookLoader(engine)  # một danh mục địa chỉ cho cả hai chế độ chat


@lru_cache
def _build_recommendation_service(prediction: PredictionChat | None) -> RecommendationService:
    """Dùng chung predictor và geocoder của chatbot dự đoán để so giá tin rao (không nạp model hai
    lần); chưa train model thì valuer None, intent appraise báo chưa bật."""
    valuer = ListingValuer(prediction.predictor, prediction.geocoder) if prediction else None
    return RecommendationService(engine=engine, valuer=valuer, addresses=_addresses)


def get_recommendation_service() -> RecommendationService:
    """Một service cho cả tiến trình: ConversationStore bên trong sống qua nhiều request."""
    prediction = get_prediction_chat()  # lấy khoá riêng, không lồng trong khoá bên dưới
    with _init_lock:
        return _build_recommendation_service(prediction)


@lru_cache
def _build_prediction_chat() -> PredictionChat:
    """Một PredictionChat cho cả tiến trình: nạp model một lần, state hội thoại sống qua request."""
    settings = get_settings()
    goong_key = settings.goong_api_key
    try:
        predictor = PricePredictor.load(school_counter=SchoolCounter(settings.sync_database_url))
    except FileNotFoundError:
        if not settings.prediction_server_url:
            raise
        predictor = None  # chỉ còn Prediction Server, không có model cục bộ dự phòng
    if settings.prediction_server_url:
        key = settings.prediction_server_api_key
        predictor = RemotePricePredictor(
            settings.prediction_server_url, key.get_secret_value() if key else None,
            settings.prediction_server_timeout, local=predictor)
    return PredictionChat(
        extractor=FieldExtractor(openai_client(settings), settings.openai_model),
        predictor=predictor,
        geocoder=Geocoder(goong_key.get_secret_value() if goong_key else None, engine),
        addresses=_addresses,
    )


def get_prediction_chat() -> PredictionChat | None:
    """None nếu chưa train model: chỉ mode prediction báo lỗi, mode recommendation vẫn chạy."""
    try:
        with _init_lock:
            return _build_prediction_chat()
    except FileNotFoundError:
        logger.warning("Chưa có models/price_rf.joblib; chạy scripts/train_price_model.py")
        return None


ListingRepoDep = Annotated[ListingRepository, Depends(get_listing_repo)]
PoiRepoDep = Annotated[PoiRepository, Depends(get_poi_repo)]
RecommendationServiceDep = Annotated[
    RecommendationService, Depends(get_recommendation_service)
]
PredictionChatDep = Annotated[PredictionChat | None, Depends(get_prediction_chat)]
