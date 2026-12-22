from fastapi import APIRouter

from app.api.v1.catalog import router as catalog_router
from app.api.v1.chat import router as chat_router
from app.api.v1.dashboard import router as dashboard_router
from app.api.v1.price import router as price_router

router = APIRouter()
router.include_router(catalog_router)
router.include_router(chat_router)
router.include_router(dashboard_router)
router.include_router(price_router)
