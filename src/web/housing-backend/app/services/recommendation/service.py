"""RecommendationService: điều phối một lượt hội thoại (docs/tasks/hybrid-search.md mục 1).

Câu nêu điều kiện chỉ được ghi lại và tóm tắt; chỉ tìm khi người dùng xác nhận
(docs/tasks/search-confirm.md).

LLM chỉ dùng ở TurnInterpreter; chọn nhánh, merge, kiểm tra và viết câu trả lời là code tất định.
"""

import uuid
from collections.abc import Sequence
from datetime import date, datetime, timedelta, timezone
from typing import NamedTuple

from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from app.services.address import AddressBook, AddressBookLoader, AddressMode, AreaIds, Areas
from app.services.area_text import AreaReader
from app.services.assistant_text import assistant_reply
from app.services.embedding import EmbeddingClient
from app.services.formatting import format_price
from app.services.openai_client import openai_client
from app.services.places import PlaceOutcome, PlaceResolver
from app.services.recommendation.grounding import is_vague_question
from app.services.recommendation.guide import (
    already_shown_answer,
    collecting_answer,
    next_hint,
)
from app.services.recommendation.interpreter import TurnInterpreter
from app.services.recommendation.schemas import (
    AREA_FIELDS,
    PROPERTY_TYPES,
    ChatTurnResult,
    ConstraintDelta,
    ConversationState,
    PoiConstraint,
    PoiRequest,
    SearchConstraints,
    TurnPlan,
)
from app.services.recommendation.search import TOP_K, HybridSearch
from app.services.recommendation.text_rules import (
    Correction,
    MessageRules,
    complete_short_answer,
    phrases,
)
from app.services.recommendation.writer import (
    OUT_OF_SCOPE_ANSWER,
    ask_budget_or_area,
    ask_confirm_budget,
    ask_which_listing,
    describe_changes,
    describe_constraints,
    details_answer,
    no_results_answer,
    refs_not_found,
    results_answer,
)
from app.services.valuation import NO_LISTINGS, NO_VALUER, ListingValuer

MAX_MESSAGE_CHARS = 1000
HISTORY_MESSAGES = 12        # 6 lượt gần nhất (người dùng + trợ lý)
CHEAPER_FACTOR = 0.9         # "rẻ hơn chút" = hạ giá 10% (cả hai biên nếu có khoảng)
PRICE_RANGE = (100, 500_000)       # triệu VND: 100 triệu - 500 tỷ
AREA_RANGE = (10, 10_000)          # m²
POI_DISTANCE_RANGE = (100, 20_000)  # mét
DEFAULT_POI_DISTANCE_M = 2000      # "gần bệnh viện" không nói khoảng cách (spec 9.11)
KEEP_BUDGET_ANSWER = "Mình giữ nguyên ngân sách hiện tại. Bạn cần điều chỉnh gì cứ nói nhé."
LAND_KINDS = {"dat", "dat_nen_du_an"}
RESET_NOTE = "Mình đã xoá điều kiện cũ và tìm lại từ đầu. "
NO_AREAS = AreaIds([], [], [])
VIETNAM_TZ = timezone(timedelta(hours=7))  # "hôm nay" theo giờ Việt Nam, không theo giờ máy chủ


class ConversationStore:
    """Trạng thái hội thoại trong bộ nhớ (GĐ8: bảng chat_sessions); luôn trả/lưu bản sao."""

    def __init__(self):
        self._states: dict[str, ConversationState] = {}

    def get(self, conversation_id: str) -> ConversationState:
        """Bản sao state của hội thoại (state trống nếu chưa có)."""
        state = self._states.get(conversation_id)
        return (state or ConversationState(conversation_id=conversation_id)).model_copy(deep=True)

    def save(self, state: ConversationState) -> None:
        """Lưu bản sao của state."""
        self._states[state.conversation_id] = state.model_copy(deep=True)

    def reset(self, conversation_id: str) -> None:
        """Xoá điều kiện, kết quả và lịch sử của hội thoại."""
        self._states.pop(conversation_id, None)


def merge_constraints(
    current: SearchConstraints, plan: TurnPlan, areas: AreaIds = NO_AREAS, adds: bool = False
) -> SearchConstraints:
    """Áp TurnPlan lên điều kiện hiện tại: bỏ trước (clear_fields), đặt/ghi đè sau (set_fields).

    Khu vực mới (`areas`) thay hẳn khu vực cũ; `adds` ("xem thêm Quận 10") thì cộng vào.
    """
    merged = SearchConstraints() if plan.intent == "reset" else current.model_copy(deep=True)
    delta = plan.set_fields
    _clear_fields(merged, plan.clear_fields)
    for field in ("area_min", "area_max", "bedrooms_min"):
        if getattr(delta, field) is not None:
            setattr(merged, field, getattr(delta, field))
    _merge_price(merged, delta)
    if delta.property_kinds:
        merged.property_types = list(
            dict.fromkeys(t for kind in delta.property_kinds for t in PROPERTY_TYPES[kind])
        )
        if set(delta.property_kinds) <= LAND_KINDS and delta.bedrooms_min is None:
            merged.bedrooms_min = None  # đất không có phòng ngủ: điều kiện cũ không còn nghĩa
    if any(areas):
        # Địa chỉ cũ và phường mới lọc kiểu "và", cộng lẫn hai loại thì ra ít tin hơn: thay luôn
        adds = adds and bool(areas.new_wards) == bool(merged.new_ward_ids)
        for field, ids in zip(AREA_FIELDS, areas, strict=True):
            setattr(merged, field, sorted({*(getattr(merged, field) if adds else ()), *ids}))
    _merge_near_pois(merged, delta.near_pois)
    if delta.soft_query:  # sở thích mềm cộng dồn theo cụm; LLM hay chép lại cụm cũ
        both = phrases(merged.soft_query) + phrases(delta.soft_query)
        merged.soft_query = ", ".join(dict.fromkeys(p.lower() for p in both))
    return merged


def _clear_fields(merged: SearchConstraints, fields: list[str]) -> None:
    """Đưa các trường bị bỏ về mặc định; "near_pois.<loại>" chỉ bỏ POI của loại đó."""
    for field in fields:
        if field == "price_min":
            merged.price_min_derived = False
        if field.startswith("near_pois."):
            poi_type = field.removeprefix("near_pois.")
            merged.near_pois = [p for p in merged.near_pois if p.poi_type != poi_type]
            continue
        for name in AREA_FIELDS if field == "areas" else (field,):
            setattr(merged, name, getattr(SearchConstraints(), name))


def _merge_near_pois(merged: SearchConstraints, requests: list[PoiRequest]) -> None:
    """Cùng loại POI thì điều kiện mới thay điều kiện cũ; không nói khoảng cách thì mặc định."""
    for request in requests:
        distance = request.max_distance_m
        poi = PoiConstraint(
            poi_type=request.poi_type,
            max_distance_m=DEFAULT_POI_DISTANCE_M if distance is None else distance,
        )
        merged.near_pois = [p for p in merged.near_pois if p.poi_type != poi.poi_type] + [poi]


def _merge_price(merged: SearchConstraints, delta: ConstraintDelta) -> None:
    """Giá: khoảng xấp xỉ, đổi giá sau khoảng xấp xỉ, "rẻ hơn" (spec 9 #15, #16)."""
    if delta.price_approx:  # price_min do xấp xỉ sinh ra, không được vượt khoảng hợp lệ
        merged.price_min = max(delta.price_min, PRICE_RANGE[0])
        merged.price_max, merged.price_min_derived = delta.price_max, True
    else:
        if delta.price_min is not None:
            merged.price_min, merged.price_min_derived = delta.price_min, False
        if delta.price_max is not None:
            merged.price_max = delta.price_max
            if delta.price_min is None and merged.price_min_derived:  # khoảng cũ dựng quanh giá cũ
                merged.price_min, merged.price_min_derived = None, False
    if delta.cheaper and merged.price_max is not None:
        merged.price_max = round(merged.price_max * CHEAPER_FACTOR, 2)
        if merged.price_min is not None:
            merged.price_min = round(merged.price_min * CHEAPER_FACTOR, 2)


def validate_constraints(constraints: SearchConstraints) -> list[str]:
    """Lỗi của điều kiện SAU merge (không tự sửa: service hỏi lại người dùng)."""
    problems = []
    for field, label, (low, high), unit in (
        ("price_min", "giá tối thiểu", PRICE_RANGE, "triệu"),
        ("price_max", "giá tối đa", PRICE_RANGE, "triệu"),
        ("area_min", "diện tích tối thiểu", AREA_RANGE, "m²"),
        ("area_max", "diện tích tối đa", AREA_RANGE, "m²"),
    ):
        value = getattr(constraints, field)
        if value is not None and not low <= value <= high:
            problems.append(f"{label} {value:g} {unit} nằm ngoài khoảng {low:g}-{high:g} {unit}")
    pairs = (("price_min", "price_max", "giá"), ("area_min", "area_max", "diện tích"))
    for low_field, high_field, label in pairs:
        low, high = getattr(constraints, low_field), getattr(constraints, high_field)
        if low is not None and high is not None and low > high:
            problems.append(f"{label} tối thiểu lớn hơn {label} tối đa")
    low, high = POI_DISTANCE_RANGE
    problems += [f"khoảng cách {poi.max_distance_m} m phải trong {low}-{high} m"
                 for poi in constraints.near_pois + constraints.near_places
                 if not low <= poi.max_distance_m <= high]
    return problems


class Turn(NamedTuple):
    """Những thứ mọi bước trong một lượt cùng cần."""

    state: ConversationState
    rules: MessageRules
    book: AddressBook
    search: HybridSearch
    as_of: date

    @property
    def areas(self) -> list[str]:
        """Tên các khu vực đang lọc."""
        return self.book.labels(self.state.constraints.area_ids)


def _context(state: ConversationState, areas: list[str]) -> dict:
    """Ngữ cảnh cho TurnInterpreter: khu vực dạng tên (LLM không thấy ID)."""
    constraints = state.constraints.model_dump(
        exclude={**dict.fromkeys(AREA_FIELDS, True), "near_places": {"__all__": {"poi_id"}}})
    constraints["areas"] = areas
    return {
        "current_constraints": constraints,
        "last_results": [
            {"position": i, "listing_id": listing_id}
            for i, listing_id in enumerate(state.last_results, start=1)
        ],
        "pending_question": state.pending_question,
        "history": state.history,
    }


def _result(state: ConversationState, status: str, answer: str, **fields) -> ChatTurnResult:
    """Kết quả một lượt, mang điều kiện của state SAU lượt này."""
    return ChatTurnResult(
        conversation_id=state.conversation_id, status=status,
        constraints=state.constraints, answer=answer, **fields,
    )


def _clarify(
    state: ConversationState, pending: str, answer: str, chips: Sequence[str] = ()
) -> ChatTurnResult:
    """Hỏi lại người dùng; pending_question cho lượt sau biết câu đó là trả lời."""
    state.pending_question = pending
    return _result(state, "need_clarification", answer, suggestions=list(chips))


def _refine(**fields) -> Correction:
    """Lượt do code tự hiểu (không gọi LLM): chỉ đặt `fields`."""
    return Correction(
        TurnPlan(intent="refine", set_fields=ConstraintDelta(**fields)), [], None)


class RecommendationService:
    """Một lượt: đọc state -> hiểu câu -> chọn nhánh -> tìm/trả lời -> lưu state."""

    def __init__(
        self, store: ConversationStore | None = None,
        interpreter: TurnInterpreter | None = None,
        embedding_client: EmbeddingClient | None = None, engine: AsyncEngine | None = None,
        rerank_enabled: bool | None = None, valuer: ListingValuer | None = None,
        places: PlaceResolver | None = None, addresses: AddressBookLoader | None = None,
    ):
        settings = get_settings()
        self.interpreter = interpreter or TurnInterpreter(
            openai_client(settings), settings.openai_model
        )
        self.store = store or ConversationStore()
        self.valuer = valuer  # None: chưa có mô hình định giá, intent appraise báo chưa bật
        self.places = places or PlaceResolver(settings.goong_api_key)  # key Goong của Geocoder
        self.embedding_client = embedding_client or EmbeddingClient(settings)
        # Tự dựng engine thì không giữ pool: người gọi (script, harness) có thể chạy mỗi lượt
        # bằng một asyncio.run riêng, kết nối pool gắn với event loop cũ sẽ hỏng.
        self.engine = engine or create_async_engine(settings.database_url, poolclass=NullPool)
        self.addresses = addresses or AddressBookLoader(self.engine)
        self.rerank_enabled = (
            settings.rerank_enabled if rerank_enabled is None else rerank_enabled
        )
        self.check_expiry = settings.listing_expiry_enabled

    async def chat(
        self, conversation_id: str | None, message: str, as_of: date | None = None,
        address_mode: AddressMode = "old",
    ) -> ChatTurnResult:
        """Xử lý một tin nhắn.

        Args:
            as_of: "hôm nay" (mặc định theo giờ Việt Nam).
            address_mode: công tắc địa chỉ lúc gửi; chỉ đổi cách hiểu tên trong câu này.
        """
        state = self.store.get(conversation_id or uuid.uuid4().hex)
        state.address_mode = address_mode
        prefix = ""
        if len(message) > MAX_MESSAGE_CHARS:  # không gửi nguyên văn câu quá dài vào LLM
            message = message[:MAX_MESSAGE_CHARS]
            prefix = f"(Tin nhắn dài hơn {MAX_MESSAGE_CHARS} ký tự nên mình chỉ đọc phần đầu.) "

        book = await self.addresses.get()
        async with AsyncSession(self.engine) as session:
            search = HybridSearch(session, self.embedding_client, self.rerank_enabled,
                                  self.check_expiry)
            result = await self._route(Turn(
                state, MessageRules(message), book, search,
                as_of or datetime.now(VIETNAM_TZ).date()))

        result.summary = prefix + (result.summary or result.answer)
        result.answer = prefix + result.answer
        state.history = (state.history + [
            {"role": "user", "content": message},
            {"role": "assistant", "content": result.answer},
        ])[-HISTORY_MESSAGES:]
        self.store.save(state)
        return result

    async def _route(self, turn: Turn) -> ChatTurnResult:
        """Câu trả lời cho điều đang chờ xử lý bằng code; còn lại để LLM hiểu rồi chọn nhánh."""
        if answered := await self._answer_pending(turn):
            return answered
        state = turn.state
        rules = MessageRules(complete_short_answer(turn.rules.message, state.pending_question))
        turn = turn._replace(rules=rules)

        plan = await self.interpreter.interpret(rules.message, _context(state, turn.areas))
        fixed = rules.correct(
            plan, state.constraints, turn.book, state.address_mode, state.pending_wards)
        intent = fixed.plan.intent
        if intent == "out_of_scope":  # giữ nguyên điều kiện và kết quả cũ
            return _result(state, "out_of_scope", OUT_OF_SCOPE_ANSWER)
        if intent in ("chitchat", "other_mode"):  # giữ nguyên điều kiện và kết quả cũ
            return _result(state, "answered", assistant_reply(
                intent, "recommendation", bool(state.last_results)))
        if intent in ("ask_detail", "compare", "appraise"):
            return await self._answer_about_results(turn, intent)
        return await self._update(turn, fixed)

    async def _answer_pending(self, turn: Turn) -> ChatTurnResult | None:
        """Câu chọn địa điểm, "ừ", "ok", "bỏ qua": code tự xử lý; None thì câu cần LLM đọc."""
        state, rules = turn.state, turn.rules
        pending_places, state.pending_places = state.pending_places, []  # câu khác: bỏ chờ
        picked = self.places.choose(state.constraints, pending_places, rules.message,
                                    rules.confirmation() == "yes")
        if picked == "retry":  # chưa hiểu chọn ai: hỏi lại, giữ danh sách
            state.pending_places = pending_places
            question, chips = self.places.ask("", pending_places, True, retry=True)
            return _result(state, "need_clarification", question, suggestions=chips)
        if picked:
            return await self._update(turn, _refine())
        pending, state.pending_value = state.pending_value, None  # câu khác: bỏ giá trị chờ
        confirmed = rules.confirmation() if pending is not None else None
        if confirmed:
            state.pending_question = None
        if confirmed == "yes":  # B4: "ừ" áp giá đang chờ xác nhận
            return await self._update(turn, _refine(price_max=pending))
        if confirmed == "no":
            return _result(state, "answered", KEEP_BUDGET_ANSWER)
        if rules.confirms_search():
            if state.pending_wards:  # "ok" chưa nói quận nào
                return _clarify(state, "ward_district", *AreaReader.ask(state.pending_wards))
            return await self._confirm(turn, [])
        if not rules.skips_question():
            return None
        if state.pending_wards:  # "không biết" phường đó ở quận nào
            skipped = ", ".join(choice.name for choice in state.pending_wards)
            state.pending_wards = []
            return await self._update(turn, _refine(), [f"Mình chưa lọc theo {skipped}."])
        return self._already_shown(state) or await self._summarize(turn, [])

    @staticmethod
    def _already_shown(state: ConversationState) -> ChatTurnResult | None:
        """Câu nhắc khi điều kiện không đổi từ lần tìm có kết quả đang hiển thị (S8)."""
        if state.constraints != state.searched or not state.last_results:
            return None
        answer, chips = already_shown_answer(state.constraints, state.address_mode)
        return _result(state, "answered", answer, suggestions=chips)

    async def _update(
        self, turn: Turn, fixed: Correction, notes: Sequence[str] = ()
    ) -> ChatTurnResult:
        """search/refine/relax/answer_clarification/reset: ghi điều kiện rồi tóm tắt, hỏi tiếp.

        Chưa rõ hoặc mâu thuẫn thì hỏi lại; chỉ tìm khi câu có "tìm luôn"."""
        state, rules, book = turn.state, turn.rules, turn.book
        plan, areas, note = fixed.plan, fixed.areas, ""
        delta = plan.set_fields
        if plan.intent == "reset":  # spec 9.1, #21: xóa ngay, kể cả khi điều kiện mới bị hỏi lại
            state.constraints, state.last_results = SearchConstraints(), []
            state.pending_wards, state.postponed_places = [], []
            state.asked, state.searched = [], None
            note = RESET_NOTE
        elif "areas" in plan.clear_fields:  # "quận nào cũng được": đừng hỏi lại khu vực
            state.asked.append("area")
        if areas.unknown:
            return _clarify(state, "area", note + (
                f"Mình không tìm thấy khu vực {', '.join(areas.unknown)} ở TP.HCM. Bạn kiểm tra "
                "lại tên quận/huyện hoặc phường/xã giúp mình nhé."))
        adds = self._track_wards(state, areas, "areas" in plan.clear_fields)
        wanted = [*state.postponed_places, *delta.near_places]
        text = f"{state.postponed_text} {rules.text}".strip()
        state.postponed_places, state.postponed_text = [], ""
        if state.pending_wards:  # mỗi lượt một câu hỏi: rõ phường rồi mới tra địa điểm
            state.postponed_places, state.postponed_text, wanted = wanted, text, []

        old, old_areas = state.constraints, turn.areas
        found = await self.places.resolve_all(
            turn.search.session, wanted, text,
            areas.old_districts or book.old_districts(old.area_ids), old.near_places,
            dict(areas.place_districts))
        merged = self._merge_or_ask(turn, fixed, note, found, adds)
        if isinstance(merged, ChatTurnResult):
            return merged
        state.constraints = merged
        if state.pending_wards:  # điều kiện khác đã áp
            question, chips = AreaReader.ask(state.pending_wards)
            return _clarify(state, "ward_district", note + question, chips)
        if found.question:  # trùng tên / điểm Goong: điều kiện khác đã áp, hỏi rồi mới tìm
            state.pending_places = found.pending
            return _clarify(state, "place", note + found.question, found.suggestions)

        state.pending_question = None
        changes = [note.strip()] if note else describe_changes(  # sau reset không so với state cũ
            old, merged, old_areas, turn.areas, cheaper=delta.cheaper,
        )
        changes += [*notes, *found.notes] + PlaceResolver.shrink_notes(
            old.near_places, merged.near_places, text)
        if fixed.ignored:  # spec 9 #32d: nói rõ điều kiện chưa hiểu, không bỏ im
            unknown = ", ".join(fixed.ignored)
            changes.append(f"Mình chưa hiểu rõ điều kiện {unknown} nên chưa áp dụng.")
        if rules.asks_search_now():
            return await self._confirm(turn, changes)
        return await self._summarize(turn, changes)

    @staticmethod
    def _track_wards(state: ConversationState, areas: Areas, clears: bool) -> bool:
        """Cập nhật phường đang chờ chọn quận theo khu vực câu này; trả về có cộng vào khu vực
        đang lọc không. Câu không nói khu vực thì giữ nguyên câu hỏi đang chờ."""
        if not (any(areas[:3]) or clears):
            return areas.adds
        answers = any(pick in choice.options
                      for choice in state.pending_wards for pick in areas.wards)
        adds = areas.adds or (state.pending_wards_add and answers)
        state.pending_wards = list(areas.unclear)
        state.pending_wards_add = adds or any(areas[:2])
        return adds

    def _merge_or_ask(
        self, turn: Turn, fixed: Correction, note: str, found: PlaceOutcome, adds: bool,
    ) -> SearchConstraints | ChatTurnResult:
        """Điều kiện sau merge, hoặc câu hỏi lại khi thiếu/sai/mâu thuẫn (không áp delta)."""
        state, plan = turn.state, fixed.plan
        old, delta = state.constraints, plan.set_fields
        if delta.cheaper and old.price_max is None and delta.price_max is None:
            return _clarify(state, "price_max", note
                            + "Bạn cho mình biết ngân sách tối đa để mình giảm bớt nhé.")
        if not delta.price_approx and turn.rules.reverses_budget(delta.price_max, old.price_max):
            state.pending_value = delta.price_max
            return _clarify(state, "confirm_budget", note
                            + ask_confirm_budget(delta.price_max, old.price_max))

        merged = merge_constraints(old, plan, turn.book.ids(fixed.areas), adds)
        merged.near_places = PlaceResolver.merge(merged.near_places, found.places)
        merged.soft_query = ", ".join([*phrases(merged.soft_query), *found.soft_names]) or None
        if problems := validate_constraints(merged):  # spec 9.3: không áp delta
            if fixed.typed_price and any("giá" in p and "ngoài khoảng" in p for p in problems):
                low, high = (format_price(limit) for limit in PRICE_RANGE)
                typed = format_price(fixed.typed_price)
                problems = [f"mức giá {typed} nằm ngoài khoảng {low}-{high}",
                            *(p for p in problems if "giá" not in p)]  # báo số khách gõ ("3tr8")
            return _clarify(state, "fix_constraints", note + (
                f"Mình chưa dùng được điều kiện này: {'; '.join(problems)}. "
                "Bạn nói lại giúp mình nhé."))
        return merged

    async def _summarize(self, turn: Turn, changes: list[str]) -> ChatTurnResult:
        """Điều kiện đang có + số tin khớp + một câu gợi ý; 0 tin thì đưa phương án nới ngay."""
        state, constraints = turn.state, turn.state.constraints
        state.pending_question = None
        count = await turn.search.count(constraints, turn.as_of)
        if not count:
            return await self._no_results(turn, changes)
        hint = next_hint(constraints, state.asked, state.address_mode)
        if hint:
            state.asked.append(hint.key)
            state.pending_question = hint.key
        answer, chips = collecting_answer(constraints, turn.areas, count, hint, changes)
        status = ("collecting" if hint else "ready" if constraints.searchable
                  else "need_clarification")
        return _result(state, status, answer, suggestions=chips)

    async def _confirm(self, turn: Turn, changes: list[str]) -> ChatTurnResult:
        """Người dùng đồng ý tìm: tìm khi đủ điều kiện và điều kiện đã đổi từ lần tìm trước."""
        state, constraints = turn.state, turn.state.constraints
        if not constraints.searchable:
            known = ", ".join(constraints.property_types)
            repeated = state.pending_question == "budget_or_area"
            return _clarify(state, "budget_or_area", ask_budget_or_area(
                "".join(f"{change} " for change in changes), repeated, known))
        return self._already_shown(state) or await self._search(turn, changes)

    async def _search(self, turn: Turn, changes: list[str]) -> ChatTurnResult:
        """Tìm theo điều kiện của state rồi trả danh sách tin, hoặc phương án nới khi 0 tin."""
        state, constraints = turn.state, turn.state.constraints
        state.pending_question, state.searched = None, constraints.model_copy(deep=True)
        hits, degraded = await turn.search.search(constraints, turn.as_of, turn.areas)
        state.last_results = [hit.listing_id for hit in hits]
        state.last_status = "ok" if hits else "no_results"
        if not hits:
            return await self._no_results(turn, changes, degraded)
        # Ít hơn TOP_K tin: tìm thêm phương án nới để gợi ý (spec 9 #27d)
        relax = (await turn.search.relax_options(constraints, turn.as_of)
                 if len(hits) < TOP_K else [])
        args = (hits, constraints, turn.areas, changes, degraded, relax)
        return _result(
            state, "ok", results_answer(*args, mode=state.address_mode), listings=hits,
            degraded=degraded, summary=results_answer(*args, with_listings=False))

    async def _no_results(
        self, turn: Turn, changes: list[str], degraded: bool = False
    ) -> ChatTurnResult:
        """Phương án nới khi 0 tin; chưa tìm (mới tóm tắt) thì tin của lần trước vẫn hỏi được."""
        constraints = turn.state.constraints
        relax_options = await turn.search.relax_options(constraints, turn.as_of)
        answer = no_results_answer(
            relax_options, changes, describe_constraints(constraints, turn.areas))
        return _result(turn.state, "no_results", answer, relax_options=relax_options,
                       degraded=degraded)

    async def _answer_about_results(self, turn: Turn, intent: str) -> ChatTurnResult:
        """ask_detail/compare/appraise: chỉ dùng tin trong last_results; tham chiếu sai thì báo."""
        state, rules = turn.state, turn.rules
        total = len(state.last_results)
        if intent == "appraise" and (total == 0 or self.valuer is None):
            return _result(state, "answered", NO_LISTINGS if total == 0 else NO_VALUER)
        ids, missing = rules.references(state.last_results)
        not_found = refs_not_found(missing, total, state.last_status == "no_results")
        if not ids:
            return _result(state, "answered", not_found)
        if (intent == "ask_detail" and total > 1 and not rules.names_listing(total)
                and is_vague_question(rules.message)):  # không chỉ căn nào, cũng không hỏi cả loạt
            return _result(state, "answered", ask_which_listing(total))
        notes = [not_found] if missing else []
        details = await turn.search.fetch_details(ids)
        for row in details:  # "Căn N" trong câu trả lời khớp đúng thứ tự đã gợi ý
            row["position"] = state.last_results.index(row["listing_id"]) + 1
        if intent == "appraise":  # so giá rao với ước tính của mô hình, không qua grounding
            answer = self.valuer.answer(await self.valuer.appraise(details), notes)
            return _result(state, "answered", answer, referenced_ids=ids)
        answer, winners = details_answer(details, rules.message, notes, state.address_mode)
        return _result(state, "answered", answer, referenced_ids=winners or ids)
