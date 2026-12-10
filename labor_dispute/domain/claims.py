"""证据要件核对、金额测算与时效推算：程序先算，模型只能在此基础上写缺口与行动。"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from labor_dispute.domain.analysis import (
    CHECKS,
    CLAIM_TYPES,
    DOUBLE_WAGE_MAX_MONTHS,
    EVIDENCE_KINDS,
    GENERAL_LIMITATION_DAYS,
    GROUPS,
    HOURLY_DAYS_PER_MONTH,
    HOURLY_HOURS_PER_DAY,
    ORDER_EDGES,
    REMEDIATION_WINDOWS,
    TAGS,
    TIERS,
    TIME_EXEMPT_CLAIM_TYPES,
    WAGE_SPECIAL_CLAIM_TYPES,
    CaseValidationError,
    money,
    months_between,
    parse_date,
    sha256_value,
)

SEVERITY_WEIGHT = {"高": 7, "中": 4, "低": 2}
BLOCKING_EXTRA = 6


def _text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise CaseValidationError(f"{field} 必须是非空字符串")
    return value.strip()


def _bool(value: Any, field: str) -> bool:
    if not isinstance(value, bool):
        raise CaseValidationError(f"{field} 必须是布尔值")
    return value


def _number(value: Any, field: str, minimum: float = 0.0) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise CaseValidationError(f"{field} 必须是数字")
    if float(value) < minimum:
        raise CaseValidationError(f"{field} 不能小于 {minimum}")
    return float(value)


def _count(value: Any, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise CaseValidationError(f"{field} 必须是整数")
    if value < 0:
        raise CaseValidationError(f"{field} 不能为负")
    return value


def validate_case(case: dict[str, Any]) -> dict[str, Any]:
    """校验并归一化输入，返回 worker 的日期化副本。"""
    if not isinstance(case, dict):
        raise CaseValidationError("案件根节点必须是 JSON 对象")
    for field in ("case_id", "title", "assessment_date", "context", "worker", "claims"):
        if field not in case:
            raise CaseValidationError(f"缺少字段：{field}")
    _text(case["case_id"], "case_id")
    _text(case["title"], "title")
    _text(case["context"], "context")
    assessment_date = parse_date(case["assessment_date"], "assessment_date")
    if case.get("synthetic") is not True:
        raise CaseValidationError("synthetic 必须为 true，样例不得冒充真实案件")

    worker = case["worker"]
    if not isinstance(worker, dict):
        raise CaseValidationError("worker 必须是对象")
    start = parse_date(worker.get("employment_start"), "worker.employment_start")
    end_raw = worker.get("employment_end")
    end = parse_date(end_raw, "worker.employment_end") if end_raw else None
    if end and end < start:
        raise CaseValidationError("worker.employment_end 不能早于 employment_start")
    if end and end > assessment_date:
        raise CaseValidationError("worker.employment_end 不能晚于 assessment_date")
    contract_signed = _bool(worker.get("contract_signed"), "worker.contract_signed")
    contract_start_raw = worker.get("contract_start")
    contract_start = (
        parse_date(contract_start_raw, "worker.contract_start") if contract_start_raw else None
    )
    monthly_wage = _number(worker.get("monthly_wage"), "worker.monthly_wage", 1.0)
    avg_wage = _number(
        worker.get("avg_wage_12m", monthly_wage), "worker.avg_wage_12m", 1.0
    )
    termination_type = _text(worker.get("termination_type"), "worker.termination_type")
    if termination_type not in ("resign", "employer_terminate", "mutual", "expire", "ongoing"):
        raise CaseValidationError(f"未知解除方式：{termination_type}")

    claims = case["claims"]
    if not isinstance(claims, list) or not claims:
        raise CaseValidationError("claims 必须是非空数组")
    seen: set[str] = set()
    for index, claim in enumerate(claims):
        if not isinstance(claim, dict):
            raise CaseValidationError(f"claims[{index}] 必须是对象")
        claim_id = _text(claim.get("claim_id"), f"claims[{index}].claim_id")
        if claim_id in seen:
            raise CaseValidationError(f"claim_id 重复：{claim_id}")
        seen.add(claim_id)
        claim_type = _text(claim.get("type"), f"claims[{index}].type")
        if claim_type not in CLAIM_TYPES:
            raise CaseValidationError(f"未知主张类型：{claim_type}")
        _number(claim.get("amount_claimed", 0), f"claims[{index}].amount_claimed")
        _text(claim.get("description"), f"claims[{index}].description")
        for key in ("period_start", "period_end"):
            if claim.get(key):
                parse_date(claim[key], f"claims[{index}].{key}")

    evidence = case.get("evidence", [])
    if not isinstance(evidence, list):
        raise CaseValidationError("evidence 必须是数组")
    for index, item in enumerate(evidence):
        if not isinstance(item, dict):
            raise CaseValidationError(f"evidence[{index}] 必须是对象")
        _text(item.get("evidence_id"), f"evidence[{index}].evidence_id")
        _text(item.get("name"), f"evidence[{index}].name")
        kind = _text(item.get("kind"), f"evidence[{index}].kind")
        if kind not in EVIDENCE_KINDS:
            raise CaseValidationError(f"未知证据类型：{kind}")
        proves = item.get("proves", [])
        if not isinstance(proves, list):
            raise CaseValidationError(f"evidence[{index}].proves 必须是数组")
        for tag in proves:
            if tag not in TAGS:
                raise CaseValidationError(f"未知证据标签：{tag}")

    events = case.get("events", [])
    if not isinstance(events, list):
        raise CaseValidationError("events 必须是数组")
    for index, item in enumerate(events):
        if not isinstance(item, dict):
            raise CaseValidationError(f"events[{index}] 必须是对象")
        _text(item.get("event_id"), f"events[{index}].event_id")
        _text(item.get("name"), f"events[{index}].name")
        parse_date(item.get("date"), f"events[{index}].date")

    sources = case.get("sources")
    if not isinstance(sources, list) or not sources:
        raise CaseValidationError("sources 必须是非空数组")
    for index, source in enumerate(sources):
        if not isinstance(source, dict):
            raise CaseValidationError(f"sources[{index}] 必须是对象")
        _text(source.get("name"), f"sources[{index}].name")
        _text(source.get("version"), f"sources[{index}].version")

    return {
        "assessment_date": assessment_date,
        "start": start,
        "end": end,
        "contract_signed": contract_signed,
        "contract_start": contract_start,
        "monthly_wage": monthly_wage,
        "avg_wage": avg_wage,
        "termination_type": termination_type,
        "claims": claims,
        "evidence": evidence,
        "events": events,
    }


def tenure_years(start: date, end: date) -> tuple[int, float, str]:
    days = max((end - start).days, 0)
    full = days // 365
    rest = days - full * 365
    if rest <= 0:
        return full, float(full), f"满 {full} 年"
    if rest >= 183:
        return full, float(full + 1), f"{full} 年余 {rest} 天，按满 1 年计"
    return full, full + 0.5, f"{full} 年余 {rest} 天，按半年计"


def double_wage_months(
    start: date,
    end: date,
    contract_signed: bool,
    contract_start: date | None,
) -> tuple[int, str]:
    if contract_signed and (contract_start is None or contract_start <= start + timedelta(days=30)):
        return 0, "已在一个月内签订书面合同，不产生二倍工资"
    window_end = min(end, date(start.year + 1, start.month, start.day))
    anchor = contract_start if (contract_signed and contract_start) else start
    months = months_between(anchor, window_end)
    months = max(0, min(months, DOUBLE_WAGE_MAX_MONTHS))
    if months == 0:
        return 0, "未签期间不足一个整月，二倍工资不成立"
    return months, f"未签书面合同期间约 {months} 个月，上限 {DOUBLE_WAGE_MAX_MONTHS} 个月"


def _overtime_amount(worker: dict[str, Any], avg_wage: float) -> tuple[float, str]:
    hourly = avg_wage / HOURLY_DAYS_PER_MONTH / HOURLY_HOURS_PER_DAY
    weekday = _number(worker.get("overtime_weekday_hours", 0), "worker.overtime_weekday_hours")
    weekend = _number(worker.get("overtime_weekend_hours", 0), "worker.overtime_weekend_hours")
    holiday = _number(worker.get("overtime_holiday_hours", 0), "worker.overtime_holiday_hours")
    amount = hourly * (weekday * 1.5 + weekend * 2.0 + holiday * 3.0)
    detail = (
        f"折算时薪 {money(hourly)} 元；工作日 {weekday:.0f} 小时×1.5、"
        f"休息日 {weekend:.0f} 小时×2、法定节假日 {holiday:.0f} 小时×3"
    )
    return money(amount), detail


def compute_claims(case: dict[str, Any], ctx: dict[str, Any]) -> list[dict[str, Any]]:
    worker = case["worker"]
    start, end = ctx["start"], ctx["end"]
    tenure_end = end or ctx["assessment_date"]
    full, units, tenure_note = tenure_years(start, end=tenure_end)
    avg = ctx["avg_wage"]
    results: list[dict[str, Any]] = []
    for claim in ctx["claims"]:
        claim_type = claim["type"]
        claimed = money(float(claim.get("amount_claimed", 0)))
        amount: float | None = None
        basis = ""
        if claim_type == "工资":
            months = _count(worker.get("wage_arrears_months", 0), "worker.wage_arrears_months")
            amount = money(months * ctx["monthly_wage"])
            basis = f"欠付 {months} 个月 × 月工资 {money(ctx['monthly_wage'])} 元"
        elif claim_type == "加班费":
            amount, basis = _overtime_amount(worker, avg)
            if bool(worker.get("overtime_paid", True)):
                basis += "；已支付部分需从请求额中扣除"
        elif claim_type == "二倍工资":
            months, note = double_wage_months(
                start, tenure_end, ctx["contract_signed"], ctx["contract_start"]
            )
            amount = money(months * ctx["monthly_wage"])
            basis = f"{note}，按 {months} 个月 × {money(ctx['monthly_wage'])} 元测算"
        elif claim_type == "经济补偿":
            amount = money(units * avg)
            basis = f"工作年限折算 {units} 个月（{tenure_note}）× 月均工资 {money(avg)} 元"
        elif claim_type == "赔偿金":
            amount = money(2 * units * avg)
            basis = f"违法解除按二倍补偿：{units} 个月 × {money(avg)} 元 × 2"
        elif claim_type == "年休假":
            total = _count(worker.get("annual_leave_total_days", 0), "annual_leave_total_days")
            used = _count(worker.get("annual_leave_used_days", 0), "annual_leave_used_days")
            unused = max(total - used, 0)
            daily = avg / HOURLY_DAYS_PER_MONTH
            amount = money(unused * daily * 2)
            basis = f"未休 {unused} 天 × 日工资 {money(daily)} 元 × 200%（正常工资已发）"
        elif claim_type in TIME_EXEMPT_CLAIM_TYPES:
            amount = None
            basis = "非金额请求，需走社保稽核或工伤认定程序"
        delta = None if amount is None else money(abs(claimed - amount))
        over = bool(amount is not None and amount > 0 and claimed > amount * 1.05)
        results.append(
            {
                "claim_id": claim["claim_id"],
                "type": claim_type,
                "amount_claimed": claimed,
                "program_amount": amount,
                "delta": delta,
                "over_claim": over,
                "basis": basis,
                "description": claim["description"],
            }
        )
    return results


def _deadline(anchor: date) -> date:
    return anchor + timedelta(days=GENERAL_LIMITATION_DAYS)


def limitation_rows(
    case: dict[str, Any], ctx: dict[str, Any], claims: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    assessment = ctx["assessment_date"]
    start, end = ctx["start"], ctx["end"]
    tenure_end = end or assessment
    interruptions = [
        item
        for item in ctx["events"]
        if item.get("kind") == "主张" and item.get("documented") is True
    ]
    rows: list[dict[str, Any]] = []
    for claim in claims:
        claim_type = claim["type"]
        if claim_type in TIME_EXEMPT_CLAIM_TYPES:
            rows.append(
                {
                    "claim_id": claim["claim_id"],
                    "type": claim_type,
                    "status": "不适用",
                    "deadline": None,
                    "days_left": None,
                    "note": "不适用仲裁时效，需走社保稽核或工伤认定路径",
                    "interrupted_by": None,
                }
            )
            continue
        if claim_type in WAGE_SPECIAL_CLAIM_TYPES and end is None:
            rows.append(
                {
                    "claim_id": claim["claim_id"],
                    "type": claim_type,
                    "status": "存续期间不受限制",
                    "deadline": None,
                    "days_left": None,
                    "note": "劳动关系存续期间劳动报酬争议不受一年时效限制",
                    "interrupted_by": None,
                }
            )
            continue
        if claim_type == "二倍工资":
            latest = _deadline(min(tenure_end, date(start.year + 1, start.month, start.day)))
            earliest = _deadline(start + timedelta(days=30))
            anchor = latest
            note = (
                f"逐月起算：最早一笔约 {earliest.isoformat()} 到期，"
                f"最迟一笔 {latest.isoformat()} 到期"
            )
        else:
            anchor = end or assessment
            latest = _deadline(anchor)
            note = f"自 {anchor.isoformat()} 起一年内提出"
        interrupted_by = None
        for event in interruptions:
            event_date = parse_date(event["date"], f"events[{event['event_id']}].date")
            window_start = latest - timedelta(days=GENERAL_LIMITATION_DAYS)
            if window_start < event_date <= latest:
                candidate = _deadline(event_date)
                if candidate > latest:
                    latest = candidate
                    interrupted_by = event["event_id"]
                    suffix = (
                        f"；因 {event_date.isoformat()} 主张权利中断，"
                        f"顺延至 {latest.isoformat()}"
                    )
                    note += suffix
        days_left = (latest - assessment).days
        if days_left < 0:
            status = "已过期"
        elif days_left < 60:
            status = "临界"
        else:
            status = "正常"
        rows.append(
            {
                "claim_id": claim["claim_id"],
                "type": claim_type,
                "status": status,
                "deadline": latest.isoformat(),
                "days_left": days_left,
                "note": note,
                "interrupted_by": interrupted_by,
            }
        )
    return rows


def _tag_hits(evidence: list[dict[str, Any]], tag: str, claim_id: str | None) -> list[str]:
    hits = []
    for item in evidence:
        if tag not in (item.get("proves") or []):
            continue
        scope = item.get("claim_ids") or []
        if claim_id and scope and claim_id not in scope:
            continue
        if item.get("obtained") is False:
            continue
        hits.append(item["evidence_id"])
    return hits


def _unit_status(
    tags: tuple[str, ...],
    evidence: list[dict[str, Any]],
    claim_id: str | None,
) -> tuple[str, list[str], list[str], list[str]]:
    present: list[str] = []
    missing: list[str] = []
    evidence_ids: list[str] = []
    for tag in tags:
        hits = _tag_hits(evidence, tag, claim_id)
        if hits:
            present.append(tag)
            evidence_ids.extend(hits)
        else:
            missing.append(tag)
    if not tags:
        return "已具备", present, missing, sorted(set(evidence_ids))
    if not missing:
        status = "已具备"
    elif present:
        status = "部分"
    else:
        status = "缺失"
    return status, present, missing, sorted(set(evidence_ids))


def evaluate(
    case: dict[str, Any], ctx: dict[str, Any], claims: list[dict[str, Any]]
) -> dict[str, Any]:
    limitations = limitation_rows(case, ctx, claims)
    expiry = {row["claim_id"]: row for row in limitations}
    claim_ids_by_type: dict[str, list[str]] = {}
    for claim in claims:
        claim_ids_by_type.setdefault(claim["type"], []).append(claim["claim_id"])
    all_claim_ids = [claim["claim_id"] for claim in claims]
    evidence = ctx["evidence"]

    applicable: list[dict[str, Any]] = []
    findings: list[dict[str, Any]] = []
    units: list[dict[str, Any]] = []
    for check in CHECKS:
        if "ALL" in check["claim_types"]:
            scoped = [None]
            claim_scope = list(all_claim_ids)
        else:
            scoped = [
                claim_id
                for claim_type in check["claim_types"]
                for claim_id in claim_ids_by_type.get(claim_type, [])
            ]
            claim_scope = list(scoped)
        if not scoped:
            continue
        check_row = {
            "check_id": check["check_id"],
            "group": check["group"],
            "group_name": GROUPS[check["group"]],
            "title": check["title"],
            "requirement": check["requirement"],
            "blocking": check["blocking"],
            "claim_ids": claim_scope,
            "status": "已具备",
            "units": [],
        }
        statuses: list[str] = []
        for claim_id in scoped:
            unit_id = f"U-{check['check_id']}" + (f"-{claim_id}" if claim_id else "")
            status, present, missing, evidence_ids = _unit_status(
                check["tags"], evidence, claim_id
            )
            if check["check_id"] == "A03" and ctx["contract_signed"]:
                if status == "缺失":
                    status = "部分"
                    missing = [*missing, "合同原件"]
            if check["check_id"] == "F02":
                status = "部分"
                missing = missing or ["管辖确认"]
            if check["check_id"].startswith("B") and claim_id:
                limit = expiry[claim_id]["status"]
                if limit == "已过期":
                    status = "缺失"
                    missing = [*missing, "时效已过"]
                elif limit == "临界":
                    status = "部分" if status == "已具备" else status
            unit = {
                "unit_id": unit_id,
                "check_id": check["check_id"],
                "claim_id": claim_id,
                "required_tags": list(check["tags"]),
                "present_tags": present,
                "missing_tags": missing,
                "evidence_ids": evidence_ids,
                "status": status,
            }
            check_row["units"].append(unit)
            units.append(unit)
            statuses.append(status)
        if "缺失" in statuses:
            check_row["status"] = "缺失"
        elif "部分" in statuses:
            check_row["status"] = "部分"
        applicable.append(check_row)

        if check_row["status"] == "已具备":
            continue
        if check_row["status"] == "缺失":
            severity = "高" if check["blocking"] else "中"
        else:
            severity = "中" if check["blocking"] else "低"
        if check["blocking"] or severity == "高":
            tier = "P1"
        elif severity == "中":
            tier = "P2"
        else:
            tier = "P3"
        finding_id = f"F-{check['check_id']}"
        findings.append(
            {
                "finding_id": finding_id,
                "check_id": check["check_id"],
                "title": check["title"],
                "status": check_row["status"],
                "severity": severity,
                "tier": tier,
                "blocking": check["blocking"],
                "claim_ids": claim_scope,
                "unit_ids": [unit["unit_id"] for unit in check_row["units"]],
                "missing_tags": sorted(
                    {tag for unit in check_row["units"] for tag in unit["missing_tags"]}
                ),
            }
        )

    rank = {tier: index for index, tier in enumerate(TIERS, start=1)}
    by_check = {row["check_id"]: row for row in findings}
    changed = True
    while changed:
        changed = False
        for before, after in ORDER_EDGES:
            if before not in by_check or after not in by_check:
                continue
            if rank[by_check[before]["tier"]] < rank[by_check[after]["tier"]]:
                by_check[before]["tier"] = by_check[after]["tier"]
                changed = True
    order_constraints = [
        {"before": before, "after": after}
        for before, after in ORDER_EDGES
        if before in by_check and after in by_check
    ]

    counts = {
        "applicable_count": len(applicable),
        "satisfied_count": sum(1 for row in applicable if row["status"] == "已具备"),
        "partial_count": sum(1 for row in applicable if row["status"] == "部分"),
        "missing_count": sum(1 for row in applicable if row["status"] == "缺失"),
        "findings_total": len(findings),
        "high": sum(1 for row in findings if row["severity"] == "高"),
        "medium": sum(1 for row in findings if row["severity"] == "中"),
        "low": sum(1 for row in findings if row["severity"] == "低"),
        "blocking": sum(1 for row in findings if row["blocking"]),
    }
    deduction = 0
    for row in findings:
        deduction += SEVERITY_WEIGHT[row["severity"]]
        if row["blocking"]:
            deduction += BLOCKING_EXTRA
    score = max(0, 100 - deduction)
    band = "低风险" if score >= 80 else ("中风险" if score >= 55 else "高风险")
    if counts["blocking"] >= 2 or counts["high"] >= 3:
        conclusion = "证据不足，建议先补证再申请"
    elif score < 80 or counts["high"] >= 1 or counts["blocking"] >= 1:
        conclusion = "需补证后申请"
    else:
        conclusion = "可直接申请仲裁"
    coverage = (
        round(counts["satisfied_count"] / counts["applicable_count"], 4)
        if counts["applicable_count"]
        else 0.0
    )
    return {
        "checks": applicable,
        "findings": findings,
        "evidence_units": units,
        "limitation": limitations,
        "order_constraints": order_constraints,
        "counts": counts,
        "coverage": {
            "satisfied": counts["satisfied_count"],
            "applicable": counts["applicable_count"],
            "ratio": coverage,
        },
        "risk": {"score": score, "band": band, "deduction": deduction},
        "conclusion": conclusion,
        "remediation_windows_days": list(REMEDIATION_WINDOWS),
        "blocking_finding_ids": [row["finding_id"] for row in findings if row["blocking"]],
        "claims": claims,
        "evidence_sha256": sha256_value(evidence),
    }


