"""模型输出门禁：等级、主张集合、顺序、覆盖、数字与措辞。"""

from __future__ import annotations

import copy
import json

import pytest
from fixture_model import good_output, load_sample

from labor_dispute.domain.analysis import CaseValidationError
from labor_dispute.domain.facts import build_draft
from labor_dispute.domain.model import (
    ModelOutputError,
    validate_action_edits,
    validate_model_output,
)


def draft() -> dict:
    return build_draft(load_sample())


def output() -> dict:
    return copy.deepcopy(good_output(draft()["model_input"]))


def renumber(actions: list[dict]) -> list[dict]:
    for index, action in enumerate(actions, start=1):
        action["step_no"] = index
    return actions


def test_good_output_passes_all_gates() -> None:
    checked = validate_model_output(output(), draft())
    assert checked["summary"]
    assert len(checked["risk_notes"]) == len(draft()["hard_facts"]["findings"])
    assert 5 <= len(checked["actions"]) <= 12
    assert 3 <= len(checked["wordings"]) <= 6


def test_severity_must_equal_program_baseline() -> None:
    payload = output()
    target = next(row for row in payload["risk_notes"] if row["severity"] == "高")
    target["severity"] = "低"
    with pytest.raises(ModelOutputError) as exc:
        validate_model_output(payload, draft())
    assert "程序基线" in str(exc.value)


def test_claim_ids_must_match_finding_scope() -> None:
    payload = output()
    note = next(
        row for row in payload["risk_notes"] if row["finding_id"] == "F-C02"
    )
    note["claim_ids"] = ["CL-01"]
    with pytest.raises(ModelOutputError) as exc:
        validate_model_output(payload, draft())
    assert "主张集合" in str(exc.value)


def test_every_finding_needs_a_note() -> None:
    payload = output()
    payload["risk_notes"].pop()
    with pytest.raises(ModelOutputError) as exc:
        validate_model_output(payload, draft())
    assert "risk_notes" in str(exc.value)


def test_tier_order_is_enforced() -> None:
    payload = output()
    actions = payload["actions"]
    actions[0], actions[-1] = actions[-1], actions[0]
    payload["actions"] = renumber(actions)
    with pytest.raises(ModelOutputError) as exc:
        validate_model_output(payload, draft())
    assert "优先级顺序" in str(exc.value)


def _step_of(actions: list[dict], finding_id: str) -> int:
    for index, action in enumerate(actions):
        if finding_id in action["finding_ids"]:
            return index
    raise AssertionError(f"{finding_id} 没有被任何行动覆盖")


def test_dependency_order_is_enforced() -> None:
    payload = output()
    actions = payload["actions"]
    before = _step_of(actions, "F-B03")
    after = _step_of(actions, "F-F01")
    assert before < after
    actions[before], actions[after] = actions[after], actions[before]
    payload["actions"] = renumber(actions)
    with pytest.raises(ModelOutputError) as exc:
        validate_model_output(payload, draft())
    assert "依赖" in str(exc.value)


def test_blocking_and_missing_findings_must_be_covered() -> None:
    payload = output()
    target = draft()["hard_facts"]["blocking_finding_ids"][0]
    payload["actions"] = renumber(
        [action for action in payload["actions"] if target not in action["finding_ids"]]
    )
    with pytest.raises(ModelOutputError) as exc:
        validate_model_output(payload, draft())
    assert "未被行动覆盖" in str(exc.value)


def test_banned_wording_is_rejected() -> None:
    payload = output()
    payload["wordings"][0]["text"] = (
        "本项补齐后即可保证胜诉，不需要再保留任何原始载体，也不必理会对方否认。" * 2
    )
    with pytest.raises(ModelOutputError) as exc:
        validate_model_output(payload, draft())
    assert "保证胜诉" in str(exc.value)


def test_numbers_must_come_from_facts() -> None:
    payload = output()
    payload["summary"] = payload["summary"][:60] + "涉及 9999 元。" + payload["summary"][60:]
    with pytest.raises(ModelOutputError) as exc:
        validate_model_output(payload, draft())
    assert "9999" in str(exc.value)


def test_action_edit_is_revalidated() -> None:
    base = draft()
    checked = validate_model_output(output(), base)
    detail = "由代理律师牵头补强加班考勤与调证申请材料，核对原始载体后按证据目录编号归档。"
    edited = validate_action_edits({"1": detail}, checked, base)
    assert edited["actions"][0]["detail"].startswith("由代理律师")
    with pytest.raises((ModelOutputError, CaseValidationError)):
        validate_action_edits({"1": "太短"}, checked, base)
    with pytest.raises(CaseValidationError):
        unknown = "不存在的步骤改写内容需要足够长才能通过长度门禁校验。"
        validate_action_edits({"99": unknown}, checked, base)


def test_output_must_be_json_object() -> None:
    with pytest.raises(ModelOutputError):
        validate_model_output(json.loads("[]"), draft())
