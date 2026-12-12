"""只读工具：主张、检查项、证据与时效。"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from typing import Any

TOOL_VERSION = "1.0"
TOOL_STEP_LIMIT = 5


class ToolError(ValueError):
    """工具名、参数或选择不合法。"""


class ToolNotFoundError(ToolError):
    """工具未注册。"""


class ToolArgumentError(ToolError):
    """参数不符合工具契约。"""


def _sha(value: Any) -> str:
    payload = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _require_str(args: dict[str, Any], key: str) -> str:
    if key not in args:
        raise ToolArgumentError(f"missing argument: {key}")
    value = args[key]
    if not isinstance(value, str) or not value.strip():
        raise ToolArgumentError(f"argument {key} must be a non-empty string")
    return value.strip()


def _require_one(args: dict[str, Any], keys: tuple[str, ...]) -> None:
    extra = [key for key in args if key not in keys]
    if extra:
        raise ToolArgumentError(f"unexpected arguments: {sorted(extra)}")


class ToolRegistry:
    def __init__(self, draft: dict[str, Any], case: dict[str, Any]) -> None:
        self.draft = draft
        self.case = case
        self.facts = draft["hard_facts"]
        self._tools: dict[str, tuple[str, Callable[[dict[str, Any]], dict[str, Any]]]] = {
            "labor_profile": (
                "案件与自查概况：劳动者、日期、主张数、检查项覆盖、风险分与阻断条目",
                self._labor_profile,
            ),
            "claim_detail": (
                "按 C 编号读取主张：类型、金额、期间、说明与主张金额/程序金额对照",
                self._claim_detail,
            ),
            "check_detail": (
                "按 G 编号读取检查项：分组、要求、状态、阻断、关联主张与证据单元",
                self._check_detail,
            ),
            "finding_detail": (
                "按 F-G 编号读取待补条目：等级、优先级、阻断、关联主张、缺失证据标签",
                self._finding_detail,
            ),
            "limit_detail": (
                "按 C 编号读取时效：类型、状态、截止日、剩余天数与中断事由",
                self._limit_detail,
            ),
            "evidence_lookup": (
                "按 E 编号读取证据：名称、种类、证明事项、关联主张与是否取得/原件/有日期",
                self._evidence_lookup,
            ),
            "source_lookup": (
                "按 S 序号读取口径来源名称、版本与生效日",
                self._source_lookup,
            ),
        }

    @property
    def names(self) -> list[str]:
        return sorted(self._tools)

    def describe(self) -> list[dict[str, Any]]:
        return [
            {"name": name, "description": desc}
            for name, (desc, _) in sorted(self._tools.items())
        ]

    def call(self, name: Any, args: Any) -> dict[str, Any]:
        if not isinstance(name, str) or name not in self._tools:
            raise ToolNotFoundError(f"unknown tool: {name!r}")
        if not isinstance(args, dict):
            raise ToolArgumentError("arguments must be an object")
        _, handler = self._tools[name]
        observation = handler(args)
        return {
            "tool": name,
            "args": args,
            "observation": observation,
            "observation_sha256": _sha(observation),
        }

    def _labor_profile(self, args: dict[str, Any]) -> dict[str, Any]:
        _require_one(args, ())
        facts = self.facts
        return {
            "case_id": self.draft["case_id"],
            "title": facts["title"],
            "assessment_date": facts["assessment_date"],
            "worker": facts["worker"],
            "claims_total": len(facts["claims"]),
            "limits_total": len(facts["limits"]),
            "coverage": facts["coverage"],
            "counts": facts["counts"],
            "risk": facts["risk"],
            "blocking_finding_ids": facts["blocking_finding_ids"],
        }

    def _claim_detail(self, args: dict[str, Any]) -> dict[str, Any]:
        claim_id = _require_str(args, "claim_id")
        _require_one(args, ("claim_id",))
        for claim in self.facts["claims"]:
            if claim["claim_id"] == claim_id:
                return dict(claim)
        raise ToolArgumentError(f"unknown claim: {claim_id}")

    def _check_detail(self, args: dict[str, Any]) -> dict[str, Any]:
        check_id = _require_str(args, "check_id")
        _require_one(args, ("check_id",))
        for check in self.facts["checks"]:
            if check["check_id"] == check_id:
                return {
                    "check_id": check["check_id"],
                    "group": check["group"],
                    "group_name": check["group_name"],
                    "title": check["title"],
                    "requirement": check["requirement"],
                    "blocking": check["blocking"],
                    "claim_ids": check["claim_ids"],
                    "status": check["status"],
                    "units": check["units"],
                }
        raise ToolArgumentError(f"unknown check: {check_id}")

    def _finding_detail(self, args: dict[str, Any]) -> dict[str, Any]:
        finding_id = _require_str(args, "finding_id")
        _require_one(args, ("finding_id",))
        for item in self.facts["findings"]:
            if item["finding_id"] == finding_id:
                return {
                    "finding_id": item["finding_id"],
                    "check_id": item["check_id"],
                    "title": item["title"],
                    "status": item["status"],
                    "severity": item["severity"],
                    "tier": item["tier"],
                    "blocking": item["blocking"],
                    "claim_ids": item["claim_ids"],
                    "unit_ids": item["unit_ids"],
                    "missing_tags": item["missing_tags"],
                }
        raise ToolArgumentError(f"unknown finding: {finding_id}")

    def _limit_detail(self, args: dict[str, Any]) -> dict[str, Any]:
        claim_id = _require_str(args, "claim_id")
        _require_one(args, ("claim_id",))
        for limit in self.facts["limits"]:
            if limit["claim_id"] == claim_id:
                return dict(limit)
        raise ToolArgumentError(f"unknown limit: {claim_id}")

    def _evidence_lookup(self, args: dict[str, Any]) -> dict[str, Any]:
        evidence_id = _require_str(args, "evidence_id")
        _require_one(args, ("evidence_id",))
        for item in self.draft["evidence"]:
            if item["evidence_id"] == evidence_id:
                return dict(item)
        raise ToolArgumentError(f"unknown evidence id: {evidence_id}")

    def _source_lookup(self, args: dict[str, Any]) -> dict[str, Any]:
        index = _require_str(args, "source_id")
        _require_one(args, ("source_id",))
        if not index.startswith("S") or not index[1:].isdigit():
            raise ToolArgumentError("source_id must look like S1")
        position = int(index[1:]) - 1
        sources = self.draft["source_refs"]
        if position < 0 or position >= len(sources):
            raise ToolArgumentError(f"unknown source: {index}")
        source = sources[position]
        return {"source_id": index, **source}
