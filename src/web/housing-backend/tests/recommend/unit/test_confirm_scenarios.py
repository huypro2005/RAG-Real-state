"""Chạy confirm_scenarios.json (search-confirm.md K2) qua RecommendationService với LLM giả.

Mỗi lượt ghi `plan` mà LLM sẽ trả (null: lượt này code tự xử lý, không được gọi LLM) và kỳ vọng:
`status`, `areas` (tên khu vực đang lọc), `constraints`, `answer`/`no_answer`, `chips`/`no_chips`,
`llm` (câu gửi LLM sau khi viết đủ ý), `refs` (số tin được nhắc), `first_address`, `relax`, `mode`,
`from_relax` (câu gửi là `message` của một phương án nới lượt trước).
"""

import json
import re
from collections import Counter
from pathlib import Path

import pytest
from fakes import AS_OF, FakeEmbeddingClient, FakeInterpreter, plan

from app.services.places import PlaceResolver
from app.services.recommendation.service import RecommendationService

SCENARIOS = json.loads(
    (Path(__file__).resolve().parents[1] / "confirm_scenarios.json").read_text(encoding="utf-8"))


def check_turn(turn, result, areas, llm_calls):
    """Kỳ vọng của một lượt, cộng các quy tắc đúng với mọi lượt (S1, S5, S11)."""
    assert result.status == turn["status"], result.answer
    assert bool(result.listings) == (result.status == "ok")  # S1, S11: chỉ lượt tìm mới có tin
    assert len(llm_calls) == (turn["plan"] is not None)
    if result.status in ("collecting", "ready"):
        assert result.suggestions
        assert ("Tìm ngay" in result.suggestions) == result.constraints.searchable
    if counted := re.search(r"Hiện có ([\d.]+) tin khớp", result.answer):
        assert int(counted[1].replace(".", "")) > 0
    if "llm" in turn:
        assert llm_calls[0][0] == turn["llm"]
    if "areas" in turn:
        assert areas == turn["areas"]
    for field, value in turn.get("constraints", {}).items():
        assert getattr(result.constraints, field) == value, field
    for text in turn.get("answer", []):
        assert text in result.answer
    for text in turn.get("no_answer", []):
        assert text not in result.answer
    assert set(turn.get("chips", [])) <= set(result.suggestions)
    assert not set(turn.get("no_chips", [])) & set(result.suggestions)
    if "refs" in turn:
        assert len(result.referenced_ids) == turn["refs"]
    if "first_address" in turn:  # G6: địa chỉ của chế độ lúc gửi đứng trước, vẫn có cả hai
        other = {"mới": "địa chỉ cũ", "cũ": "địa chỉ mới"}[turn["first_address"]]
        assert f"({other}: " in result.answer
    if "relax" in turn:
        assert result.relax_options
        assert all(o.message.endswith(", tìm luôn") for o in result.relax_options)


@pytest.mark.parametrize("scenario", SCENARIOS, ids=lambda s: s["id"])
def test_scenario(run_db, scenario):
    async def conversation(session):
        interpreter = FakeInterpreter([])
        service = RecommendationService(
            interpreter=interpreter, embedding_client=FakeEmbeddingClient(), engine=session.bind,
            rerank_enabled=False, places=PlaceResolver(None))
        conversation_id, offered = None, []
        for number, turn in enumerate(scenario["turns"], 1):
            interpreter.calls = []
            assert "from_relax" not in turn or turn["user"] in offered  # S9
            if turn["plan"]:
                interpreter.plans = [plan(**turn["plan"])]
            result = await service.chat(conversation_id, turn["user"], AS_OF,
                                        turn.get("mode", scenario["address_mode"]))
            conversation_id = result.conversation_id
            offered = [option.message for option in result.relax_options]
            areas = (await service.addresses.get()).labels(result.constraints.area_ids)
            try:
                check_turn(turn, result, areas, interpreter.calls)
            except AssertionError as error:
                raise AssertionError(
                    f"lượt {number} ({turn['user']}): {error}\n{result.answer}") from error

    run_db(conversation)


def test_scenarios_cover_every_rule_and_both_address_modes():
    assert len(SCENARIOS) >= 30
    covered = Counter(code for scenario in SCENARIOS for code in scenario["covers"])
    assert {f"S{i}" for i in range(1, 12)} <= set(covered)
    assert {scenario["address_mode"] for scenario in SCENARIOS} == {"old", "new"}
