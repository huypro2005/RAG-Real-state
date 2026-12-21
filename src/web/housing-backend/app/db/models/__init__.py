"""Tất cả model. Import từ đây:  from app.db.models import Listing, WardNew, ...

File này import mọi model để Base.metadata có đủ bảng (Alembic cần).

    admin_units.py -> provinces_old, districts_old, wards_old, streets_old,
                      provinces_new, wards_new, streets_new, ward_mappings
    district.py    -> district_label (nhãn quận cho model dự đoán giá)
    poi.py         -> pois
    price_model_run.py -> price_model_runs (lịch sử retrain mô hình giá)
    listing.py     -> listings, listing_spatial_features, listing_embeddings
"""

from app.db.models.admin_units import (
    DistrictOld,
    ProvinceNew,
    ProvinceOld,
    StreetNew,
    StreetOld,
    WardMapping,
    WardNew,
    WardOld,
)
from app.db.models.chat_session import ChatSession
from app.db.models.district import DistrictLabel
from app.db.models.listing import Listing, ListingEmbedding, ListingSpatialFeatures
from app.db.models.poi import Poi
from app.db.models.price_model_run import PriceModelRun

__all__ = [
    "ChatSession",
    "DistrictLabel",
    "DistrictOld",
    "Listing",
    "ListingEmbedding",
    "ListingSpatialFeatures",
    "Poi",
    "PriceModelRun",
    "ProvinceNew",
    "ProvinceOld",
    "StreetNew",
    "StreetOld",
    "WardMapping",
    "WardNew",
    "WardOld",
]
