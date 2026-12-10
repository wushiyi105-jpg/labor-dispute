"""案件输入 → 硬事实（主张测算、证据单元、时效、结论）。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from labor_dispute.domain.analysis import (
    ARTIFACT_KIND,
    MODEL_TASK,
    REMEDIATION_WINDOWS,
    CaseValidationError,
    sha256_value,
)
from labor_dispute.domain.claims import compute_claims, evaluate, validate_case


def load_case(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise CaseValidationError(f"案件文件不是合法 JSON：{exc}") from exc
    if not isinstance(data, dict):
        raise CaseValidationError("案件根节点必须是 JSON 对象")
    return data


def _claim_rows(claims: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "claim_id": row["claim_id"],
            "type": row["type"],
            "amount_claimed": row["amount_claimed"],
            "program_amount": row["program_amount"],
            "delta": row["delta"],
            "over_claim": row["over_claim"],
            "basis": row["basis"],
        }
        for row in claims
    ]


def _evidence_rows(evidence: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "evidence_id": item["evidence_id"],
            "name": item["name"],
            "kind": item["kind"],
            "proves": list(item.get("proves") or []),
            "claim_ids": list(item.get("claim_ids") or []),
            "obtained": bool(item.get("obtained", True)),
            "original": bool(item.get("original", False)),
            "dated": bool(item.get("dated", False)),
        }
        for item in evidence
    ]


def build_draft(case: dict[str, Any]) -> dict[str, Any]:
    ctx = validate_case(case)
    claims = compute_claims(case, ctx)
    facts = evaluate(case, ctx, claims)
    worker = case["worker"]
    start, end = ctx["start"], ctx["end"]

    hard_facts = {
        "title": case["title"].strip(),
        "assessment_date": ctx["assessment_date"].isoformat(),
        "worker": {
            "region": worker.get("region", ""),
            "position": worker.get("position", ""),
            "employment_start": start.isoformat(),
            "employment_end": end.isoformat() if end else None,
            "status": end.isoformat() if end else "在职",
            "contract_signed": ctx["contract_signed"],
            "probation_months": worker.get("probation_months", 0),
            "monthly_wage": ctx["monthly_wage"],
            "avg_wage_12m": ctx["avg_wage"],
            "termination_type": ctx["termination_type"],
        },
        "claims": _claim_rows(claims),
        "limits": facts["limitation"],
        "checks": facts["checks"],
        "findings": facts["findings"],
        "evidence_units": facts["evidence_units"],
        "order_constraints": facts["order_constraints"],
        "counts": facts["counts"],
        "coverage": facts["coverage"],
        "risk": facts["risk"],
        "conclusion": facts["conclusion"],
        "blocking_finding_ids": facts["blocking_finding_ids"],
        "remediation_windows_days": list(REMEDIATION_WINDOWS),
        "evidence_sha256": facts["evidence_sha256"],
        "rules": {
            "limitation_days": 365,
            "double_wage_max_months": 11,
            "hourly_days_per_month": 21.75,
            "note": (
                "时效起算、可请求月数与金额均由程序按输入事实算定；"
                "模型只能指出缺口、排序与措辞，不得改写数字与等级。"
            ),
        },
    }
    hard_facts_sha256 = sha256_value(hard_facts)

    model_input = {
        "title": hard_facts["title"],
        "assessment_date": hard_facts["assessment_date"],
        "conclusion": facts["conclusion"],
        "risk": facts["risk"],
        "counts": facts["counts"],
        "coverage": facts["coverage"],
        "claims": _claim_rows(claims),
        "limits": facts["limitation"],
        "findings": [
            {
                "finding_id": row["finding_id"],
                "check_id": row["check_id"],
                "title": row["title"],
                "status": row["status"],
                "severity": row["severity"],
                "tier": row["tier"],
                "claim_ids": row["claim_ids"],
                "missing_tags": row["missing_tags"],
            }
            for row in facts["findings"]
        ],
        "order_constraints": facts["order_constraints"],
        "remediation_windows_days": list(REMEDIATION_WINDOWS),
        "evidence": _evidence_rows(ctx["evidence"]),
    }

    return {
        "schema_version": "0.2",
        "case_id": case["case_id"].strip(),
        "status": "facts_ready",
        "artifact_kind": ARTIFACT_KIND,
        "model_task": MODEL_TASK,
        "input_sha256": sha256_value(case),
        "hard_facts_sha256": hard_facts_sha256,
        "hard_facts": hard_facts,
        "findings": facts["findings"],
        "evidence": facts["evidence_units"],
        "claims": _claim_rows(claims),
        "model_input": model_input,
        "source_refs": [
            {"name": item["name"].strip(), "version": item["version"].strip()}
            for item in case["sources"]
        ],
        "notice": (
            "本矩阵为举证准备材料：金额、可请求月数与时效均由程序按输入事实算定，"
            "模型负责指出证据缺口与行动顺序；结果不构成法律意见，最终以仲裁机构认定为准。"
        ),
    }


__all__ = ["build_draft", "load_case"]
