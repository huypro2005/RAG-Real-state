"""AreaResolver: quy đổi địa giới TP.HCM cũ ↔ mới cho cả hai chatbot.

Dùng dữ liệu wards_new, wards_old, ward_mappings, districts_old trong PostgreSQL:
- PredictionChat: người dùng chỉ nêu phường mới (vd. "Phường An Khánh") hoặc phường cũ
  ("Phường Thảo Điền") vẫn tự suy ra đúng quận cũ để dự đoán & geocode.
- HybridSearch: mở rộng tra cứu phường cũ nếu tên phường không thuộc danh mục phường mới.
"""

import asyncio
import logging
import re
from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.services.prediction.constants import DISTRICT_NAMES
from app.services.prediction.text import plain

logger = logging.getLogger(__name__)

WARD_MENTION = re.compile(r"\b(?:phuong|xa)\s+([a-z0-9]+(?:\s+[a-z0-9]+)*)")
PREFIX_RE = re.compile(r"^(?:phuong|xa|quan|huyen|thanh pho|tp)\s+")


@dataclass(frozen=True)
class WardResolution:
    """Kết quả quy đổi một tên phường/xã sang quận cũ và phường mới tương ứng."""

    kind: str  # "new_ward" | "old_ward"
    ward_name: str
    district_name: str
    district_code: int
    mapped_new_ward: str | None = None


def _ward_key(value: str) -> str:
    return PREFIX_RE.sub("", plain(value))


def _district_code(name: str) -> int | None:
    target = plain(name)
    for code, candidate in enumerate(DISTRICT_NAMES):
        if plain(candidate) == target:
            return code
    return None


class AreaResolver:
    """Nạp bảng đối chiếu phường cũ ↔ mới một lần từ PostgreSQL (cache trong RAM)."""

    def __init__(self, engine: AsyncEngine | None):
        self.engine = engine
        self._lock = asyncio.Lock()
        self._loaded = False
        self._new_wards: dict[str, tuple[int, str, str | None]] = {}
        self._old_wards: dict[str, list[tuple[int, str, str, str | None]]] = {}

    async def _ensure_loaded(self) -> bool:
        if self._loaded:
            return True
        if self.engine is None:
            return False
        async with self._lock:
            if self._loaded:
                return True
            try:
                async with AsyncSession(self.engine) as session:
                    await self._load_from_session(session)
                self._loaded = True
                return True
            except (SQLAlchemyError, OSError):
                logger.debug("Không nạp được bảng địa chỉ cho AreaResolver", exc_info=True)
                return False

    async def _load_from_session(self, session: AsyncSession) -> None:
        dom_rows = (await session.execute(text(
            "SELECT l.new_ward_id, d.name, count(*) AS cnt"
            " FROM listings l JOIN districts_old d ON d.id = l.old_district_id"
            " WHERE l.new_ward_id IS NOT NULL"
            " GROUP BY l.new_ward_id, d.name ORDER BY l.new_ward_id, cnt DESC"
        ))).all()
        dom_district: dict[int, str] = {}
        for ward_id, dist_name, _ in dom_rows:
            dom_district.setdefault(ward_id, dist_name)

        map_rows = (await session.execute(text(
            "SELECT wm.new_ward_id, d.name FROM ward_mappings wm"
            " JOIN wards_old wo ON wo.id = wm.old_ward_id"
            " JOIN districts_old d ON d.id = wo.district_id"
        ))).all()
        for ward_id, dist_name in map_rows:
            dom_district.setdefault(ward_id, dist_name)

        new_rows = (await session.execute(text(
            "SELECT wn.id, concat_ws(' ', nullif(wn.prefix, ''), wn.name) AS full_name, wn.name"
            " FROM wards_new wn JOIN provinces_new pn ON pn.id = wn.province_id"
            " WHERE pn.code = 'SG'"
        ))).all()
        for wid, full_name, name in new_rows:
            self._new_wards[_ward_key(name)] = (wid, full_name, dom_district.get(wid))

        old_rows = (await session.execute(text(
            "SELECT wo.id, concat_ws(' ', nullif(wo.prefix, ''), wo.name) AS full_name,"
            " wo.name, d.name AS district_name,"
            " concat_ws(' ', nullif(wn.prefix, ''), wn.name) AS new_ward_name"
            " FROM wards_old wo JOIN districts_old d ON d.id = wo.district_id"
            " JOIN provinces_old po ON po.id = d.province_id"
            " LEFT JOIN ward_mappings wm ON wm.old_ward_id = wo.id"
            " LEFT JOIN wards_new wn ON wn.id = wm.new_ward_id"
            " WHERE po.code = 'SG'"
        ))).all()
        grouped: dict[str, dict[str, tuple[int, str, str, str | None]]] = {}
        mapped_by_key: dict[str, str] = {}
        for wid, full_name, name, dist_name, new_name in old_rows:
            key = _ward_key(name)
            if new_name:
                mapped_by_key.setdefault(key, new_name)
            bucket = grouped.setdefault(key, {})
            # Trong batdongsan, quận Thủ Đức lặp 34 phường của Q2/Q9: ưu tiên giữ Q2/Q9
            if "thu duc" in bucket and dist_name in ("Quận 2", "Quận 9"):
                bucket.pop("thu duc")
            if plain(dist_name) == "thu duc" and any(k in bucket for k in ("quan 2", "quan 9")):
                continue
            bucket[plain(dist_name)] = (wid, full_name, dist_name, new_name or None)
        self._old_wards = {
            k: [(wid, fn, dn, nn or mapped_by_key.get(k)) for wid, fn, dn, nn in v.values()]
            for k, v in grouped.items()
        }

    async def resolve_ward_for_prediction(self, message: str) -> WardResolution | None:
        """Tìm tên phường/xã (mới hoặc cũ duy nhất) trong câu để suy ra quận cũ cho định giá."""
        text_plain = plain(message)
        if not re.search(r"\b(?:phuong|xa)\b", text_plain):
            return None
        if not await self._ensure_loaded():
            return None
        for match in WARD_MENTION.finditer(text_plain):
            tail = match.group(1).strip()
            new_key = max(
                (k for k in self._new_wards if tail == k or tail.startswith(k + " ")),
                key=len, default=None,
            )
            if new_key:
                _, full_name, dist_name = self._new_wards[new_key]
                code = _district_code(dist_name) if dist_name else None
                if code is not None and dist_name:
                    return WardResolution(
                        kind="new_ward", ward_name=full_name, district_name=dist_name,
                        district_code=code, mapped_new_ward=full_name,
                    )
            old_key = max(
                (k for k in self._old_wards if not k.isdigit()
                 and (tail == k or tail.startswith(k + " "))),
                key=len, default=None,
            )
            if old_key and len(self._old_wards[old_key]) == 1:
                _, full_name, dist_name, new_name = self._old_wards[old_key][0]
                code = _district_code(dist_name)
                if code is not None:
                    return WardResolution(
                        kind="old_ward", ward_name=full_name, district_name=dist_name,
                        district_code=code, mapped_new_ward=new_name,
                    )
        return None
