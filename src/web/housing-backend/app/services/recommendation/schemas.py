"""Hợp đồng dữ liệu hội thoại gợi ý (spec mục 2); đơn vị như bảng listings: triệu VND, m², mét."""

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

from app.services.address import AddressMode, AreaIds, WardChoice

PoiType = Literal["truong_hoc", "benh_vien", "cho"]
POI_NAMES = {"truong_hoc": "trường học", "benh_vien": "bệnh viện", "cho": "chợ"}

# Nhóm loại BĐS mà TurnInterpreter được phép trả; code map sang giá trị thật của
# listings.property_type bằng PROPERTY_TYPES (LLM không tự viết giá trị DB).
PropertyKind = Literal[
    "can_ho", "nha_rieng", "nha_mat_pho", "biet_thu_lien_ke", "shophouse",
    "dat", "dat_nen_du_an", "kho_xuong",
]
PROPERTY_TYPES: dict[str, list[str]] = {
    "can_ho": ["Căn hộ chung cư"],
    "nha_rieng": ["Nhà riêng"],
    "nha_mat_pho": ["Nhà mặt phố"],
    "biet_thu_lien_ke": ["Nhà biệt thự, liền kề"],
    "shophouse": ["Shophouse, nhà phố thương mại"],
    "dat": ["Bán đất"],
    "dat_nen_du_an": ["Đất nền dự án"],
    "kho_xuong": ["Kho, nhà xưởng"],
}

# Ba trường khu vực của SearchConstraints, cùng thứ tự với AreaIds; "areas" là bỏ cả ba
AREA_FIELDS = ("district_ids", "old_ward_ids", "new_ward_ids")
# Trường được phép bỏ. near_pois.<loại> chỉ bỏ điều kiện POI của loại đó.
ClearableField = Literal[
    "price_min", "price_max", "property_types", "areas",
    "area_min", "area_max", "bedrooms_min", "near_pois",
    "near_pois.truong_hoc", "near_pois.benh_vien", "near_pois.cho", "soft_query", "near_places",
]

Intent = Literal[
    "search", "refine", "relax", "answer_clarification", "ask_detail", "compare", "reset",
    "out_of_scope", "chitchat", "other_mode", "appraise",
]
# collecting: đang hỏi thêm điều kiện; ready: đã hỏi hết, chờ "ok" (search-confirm.md)
TurnStatus = Literal["ok", "need_clarification", "out_of_scope", "no_results", "answered",
                     "collecting", "ready"]


class PoiConstraint(BaseModel):
    poi_type: PoiType
    max_distance_m: int  # "dưới 2 km" -> 2000


class PoiRequest(BaseModel):
    """POI trong câu người dùng; không nói khoảng cách thì null, code dùng mặc định 2 km."""

    poi_type: PoiType
    max_distance_m: int | None


class PlaceRequest(BaseModel):
    """Địa điểm có tên trong câu ("gần ĐH CNTT"), tên chép nguyên văn."""
    name: str
    kind: Literal["truong_hoc", "benh_vien", "cho", "khac"] | None
    max_distance_m: int | None


class PlaceConstraint(BaseModel):
    """Địa điểm đã có toạ độ; tin phải nằm trong max_distance_m quanh điểm này."""
    name: str
    address: str | None = None
    latitude: float
    longitude: float
    max_distance_m: int = 5000
    poi_id: int | None = None
    district: str | None = None  # quận tin đăng gần nhất, chỉ để phân biệt ứng viên


class SearchConstraints(BaseModel):
    """Điều kiện cứng + sở thích mềm, cộng dồn qua các lượt."""

    price_min: float | None = None
    price_max: float | None = None
    # price_min do "tầm X" sinh ra, đổi giá thì bỏ (spec 9 #16). Cờ nội bộ của state: không
    # ra API/ngữ cảnh LLM.
    price_min_derived: bool = Field(default=False, exclude=True)
    property_types: list[str] = []  # giá trị nguyên văn của listings.property_type
    district_ids: list[int] = []    # districts_old.id
    old_ward_ids: list[int] = []    # wards_old.id; hoặc với district_ids
    new_ward_ids: list[int] = []    # wards_new.id; và với hai trường trên
    area_min: float | None = None
    area_max: float | None = None
    bedrooms_min: int | None = None
    near_pois: list[PoiConstraint] = []
    near_places: list[PlaceConstraint] = []
    soft_query: str | None = None   # chỉ dùng để sắp xếp bằng vector, không lọc

    @property
    def area_ids(self) -> AreaIds:
        return AreaIds(*(getattr(self, field) for field in AREA_FIELDS))

    @property
    def searchable(self) -> bool:
        """Đủ để tìm: có khu vực, ngân sách hoặc địa điểm."""
        return bool(any(self.area_ids) or self.near_places
                    or self.price_min is not None or self.price_max is not None)


class ConstraintDelta(BaseModel):
    """Thay đổi điều kiện trong một câu (khu vực là TÊN); price_max đứng trước price_min để LLM
    điền "3 tỷ"/"tầm 3 tỷ" vào đúng price_max."""

    price_max: float | None = None
    price_min: float | None = None
    price_approx: bool = False  # "tầm/khoảng X": price_max = X gốc, code tính khoảng giá
    cheaper: bool = False  # "rẻ hơn chút": code giảm giá theo CHEAPER_FACTOR
    property_kinds: list[PropertyKind] = []
    district_names: list[str] = []
    ward_names: list[str] = []  # phường/xã như trong câu; code phân biệt phường cũ và mới
    area_min: float | None = None
    area_max: float | None = None
    bedrooms_min: int | None = None
    near_pois: list[PoiRequest] = []
    near_places: list[PlaceRequest] = []
    soft_query: str | None = None


class TurnPlan(BaseModel):
    """Đầu ra của TurnInterpreter; set_fields đặt CUỐI vì đứng trước thì gpt-4o-mini hay sinh
    khoảng trắng vô hạn (đo 7/8 lần)."""

    intent: Intent
    clear_fields: list[ClearableField] = []
    set_fields: ConstraintDelta


class ListingHit(BaseModel):
    listing_id: str
    title: str
    price: float
    area: float
    property_type: str | None
    bedrooms: int | None
    district_old: str | None
    old_address: str | None
    new_address: str | None
    listing_url: str
    posted_at: date | None
    expired_at: date | None
    poi_distances: dict[str, float]  # poi_type -> mét tới POI gần nhất loại đó
    place_distances: dict[str, float] = {}  # tên địa điểm (near_places) -> mét
    score: float | None              # 1 - cosine distance; None khi sắp theo ngày đăng
    similar_ids: list[str] = []      # tin đăng lại gần như y hệt đã gộp vào tin này
    latitude: float | None = None
    longitude: float | None = None
    coords_reliable: bool = True     # False: thiếu tọa độ hoặc cờ coords_outside_hcm
    position: int = 0                # 1..5, khớp "căn thứ N" và số trên bản đồ
    days_left: int | None = None     # expired_at - as_of (âm: tin đã hết hạn)


class RelaxOption(BaseModel):
    field: Literal["near_pois", "near_places", "price_max", "property_types", "location"]
    description: str     # "bỏ điều kiện gần bệnh viện", "tăng ngân sách lên 3,6 tỷ"
    result_count: int    # số tin người dùng sẽ thấy (đã gộp tin đăng lại) nếu chỉ nới điều này
    message: str         # câu gửi lại nguyên văn để áp phương án này và tìm ngay


class ChatTurnResult(BaseModel):
    conversation_id: str
    status: TurnStatus
    constraints: SearchConstraints  # trạng thái SAU lượt này
    listings: list[ListingHit] = []
    referenced_ids: list[str] = []
    relax_options: list[RelaxOption] = []
    degraded: bool = False          # embed/rerank lỗi, đã dùng phương án dự phòng
    answer: str
    summary: str = ""               # answer bỏ khối từng tin (UI vẽ tin bằng thẻ)
    suggestions: list[str] = []     # chip trả lời nhanh (vd. ứng viên địa điểm trùng tên)


class ChatRequest(BaseModel):
    mode: Literal["recommendation"]  # client chọn mode, backend không đoán (đề cương 5.10)
    conversation_id: str | None = Field(default=None, max_length=100)
    # Không giới hạn 1.000 ở đây: câu dài hơn được cắt và báo lại (spec mục 2), không trả 422.
    message: str = Field(min_length=1, max_length=20_000)
    as_of: date | None = None
    address_mode: AddressMode = "old"  # công tắc "Địa chỉ cũ / Địa chỉ mới"


class ConversationState(BaseModel):
    conversation_id: str
    address_mode: AddressMode = "old"
    constraints: SearchConstraints = SearchConstraints()
    last_results: list[str] = []          # tối đa 5 listing_id theo thứ tự đã trả
    pending_question: str | None = None   # câu hỏi bổ sung đang chờ người dùng trả lời
    pending_value: float | None = None    # giá tối đa đang chờ xác nhận ("ừ" thì áp, spec 9 #29d)
    pending_places: list[PlaceConstraint] = []  # ứng viên địa điểm đang chờ người dùng chọn
    pending_wards: list[WardChoice] = []  # phường đang chờ chọn quận ("Phường 14" có ở 11 quận)
    pending_wards_add: bool = False       # câu đó còn khu vực khác: cộng thêm chứ không thay
    postponed_places: list[PlaceRequest] = []  # địa điểm tra sau, khi đã rõ phường
    postponed_text: str = ""                   # câu đã nêu các địa điểm đó
    asked: list[str] = []                 # điều kiện đã gợi ý, mỗi điều kiện hỏi một lần
    searched: SearchConstraints | None = None  # điều kiện của lần tìm gần nhất
    last_status: TurnStatus | None = None  # ok/no_results của lượt tìm gần nhất
    history: list[dict[str, str]] = []    # 6 lượt gần nhất: {"role", "content"}
