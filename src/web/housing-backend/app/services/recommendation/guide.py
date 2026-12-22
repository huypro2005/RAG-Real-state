"""Gợi ý điều kiện nên bổ sung trước khi tìm (docs/tasks/search-confirm.md S3, S5, S8).

Hàm thuần: nhận điều kiện đang có, trả câu hỏi kế tiếp và chip; không đọc DB, không giữ state.
"""

from collections.abc import Callable, Collection
from typing import NamedTuple

from app.services.address import AddressMode
from app.services.recommendation.schemas import PROPERTY_TYPES, SearchConstraints
from app.services.recommendation.writer import ask_budget_or_area, describe_constraints

SEARCH_CHIP = "Tìm ngay"
SKIP_CHIP = "Bỏ qua"
INVITE = "Bạn có thể trả lời, hoặc nhắn **ok** để mình tìm luôn."
READY = "Bạn nhắn **ok** để mình tìm, hoặc nói thêm điều kiện nếu muốn."
NO_BEDROOMS = {t for kind in ("dat", "dat_nen_du_an", "kho_xuong") for t in PROPERTY_TYPES[kind]}
MAX_NARROW_HINTS = 3


class Hint(NamedTuple):
    """Một điều kiện nên hỏi; `known` đúng khi đã có hoặc không áp dụng."""

    key: str
    label: str
    known: Callable[[SearchConstraints], bool]
    question: str
    chips: tuple[str, ...]


AREA_HINTS: dict[AddressMode, Hint] = {
    mode: Hint("area", "khu vực", lambda c: bool(any(c.area_ids) or c.near_places),
               question, chips)
    for mode, question, chips in (
        ("old", "Bạn muốn mua ở quận/huyện nào?",
         ("Quận 7", "Quận Bình Thạnh", "Quận Gò Vấp", "Thành phố Thủ Đức")),
        ("new", "Bạn muốn mua ở phường/xã nào (theo địa chỉ mới)?",
         ("Phường Tân Hưng", "Phường Bình Thạnh", "Phường Gò Vấp", "Phường An Khánh")),
    )
}
OTHER_HINTS = (
    Hint("budget", "ngân sách", lambda c: c.price_min is not None or c.price_max is not None,
         "Ngân sách của bạn khoảng bao nhiêu?",
         ("Dưới 3 tỷ", "Từ 3 đến 5 tỷ", "Từ 5 đến 10 tỷ")),
    Hint("property_kind", "loại nhà", lambda c: bool(c.property_types),
         "Bạn muốn mua loại nào: căn hộ, nhà riêng, nhà mặt phố hay đất?",
         ("Căn hộ", "Nhà riêng", "Nhà mặt phố", "Đất")),
    Hint("bedrooms", "số phòng ngủ", lambda c: c.bedrooms_min is not None or (
            bool(c.property_types) and set(c.property_types) <= NO_BEDROOMS),
         "Bạn cần ít nhất mấy phòng ngủ?",
         ("Từ 1 phòng ngủ", "Từ 2 phòng ngủ", "Từ 3 phòng ngủ")),
    Hint("area_size", "diện tích", lambda c: c.area_min is not None or c.area_max is not None,
         "Bạn cần diện tích ít nhất bao nhiêu m²?", ("Trên 50 m2", "Trên 80 m2", "Trên 100 m2")),
    Hint("amenities", "tiện ích gần nhà", lambda c: bool(c.near_pois or c.near_places),
         "Bạn có muốn gần trường học, bệnh viện hay chợ không?",
         ("Gần trường học", "Gần bệnh viện", "Gần chợ")),
)


def missing_hints(constraints: SearchConstraints, mode: AddressMode) -> list[Hint]:
    """Các điều kiện chưa có, theo thứ tự nên hỏi."""
    return [hint for hint in (AREA_HINTS[mode], *OTHER_HINTS) if not hint.known(constraints)]


def next_hint(
    constraints: SearchConstraints, asked: Collection[str], mode: AddressMode
) -> Hint | None:
    """Điều kiện kế tiếp cần gợi ý; mỗi điều kiện chỉ hỏi một lần."""
    return next((h for h in missing_hints(constraints, mode) if h.key not in asked), None)


def collecting_answer(
    constraints: SearchConstraints, areas: list[str], count: int, hint: Hint | None,
    changes: list[str],
) -> tuple[str, list[str]]:
    """(tóm tắt điều kiện + số tin khớp + một câu hỏi, chip)."""
    parts = list(changes)
    if constraints != SearchConstraints():
        noted = describe_constraints(constraints, areas)
        if constraints.soft_query:
            noted += f"; ưu tiên {constraints.soft_query}"
        shown = f"{count:,}".replace(",", ".")  # 1234 -> "1.234"
        parts.append(f"Mình ghi nhận: {noted}. Hiện có {shown} tin khớp.")
    search_chip = [SEARCH_CHIP] if constraints.searchable else []
    if hint is None:
        parts.append(READY if search_chip else ask_budget_or_area(repeated=True))
        return " ".join(parts), search_chip
    parts.append(hint.question)
    if search_chip:
        parts.append(INVITE)
    return " ".join(parts), [*hint.chips, SKIP_CHIP, *search_chip]


def already_shown_answer(
    constraints: SearchConstraints, mode: AddressMode
) -> tuple[str, list[str]]:
    """"ok" lặp lại khi điều kiện không đổi: không tìm lại, gợi ý cách thu hẹp (S8)."""
    hints = missing_hints(constraints, mode)[:MAX_NARROW_HINTS]
    if not hints:
        return ("Kết quả đang hiển thị là cho đúng các điều kiện này. Bạn có thể đổi ngân sách, "
                "khu vực hoặc diện tích để xem tin khác."), []
    labels = ", ".join(hint.label for hint in hints)
    return ("Kết quả đang hiển thị là cho đúng các điều kiện này. Để thu hẹp, bạn có thể thêm: "
            f"{labels}."), list(hints[0].chips)
