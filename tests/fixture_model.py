"""合成模型输出的公共构造器：测试与本地冒烟共用，不依赖 pytest。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SAMPLE_PATH = ROOT / "examples" / "labor-dispute-case.json"
PROMPT_PREFIX = "以下是程序算定的案件事实，请按系统要求输出 JSON：\n"

RISK_POINT = (
    "该项证据要件尚未齐备，现有材料无法完整证明对应事实，一旦对方否认将难以完成举证。"
)
EXPOSURE = (
    "举证不能时该部分请求可能不被支持，直接影响可获赔金额与请求完整度。"
)
DETAIL = (
    "由{owner}牵头，围绕{title}补齐缺失材料，注明来源与形成时间，"
    "完成后按证据目录编号归档并复核。"
)
WORDING = (
    "我们将补充提交该项证据材料，说明形成时间与保管情况，"
    "并按仲裁委要求提供原件或原始载体，配合核对。"
)
CHANNEL_CYCLE = ("仲裁申请书", "证据目录", "单位沟通", "调解方案")
OWNER_CYCLE = ("当事人", "代理律师", "法律援助", "工会", "调解组织")


def load_sample() -> dict[str, Any]:
    return json.loads(SAMPLE_PATH.read_text(encoding="utf-8"))


def ordered_findings(model_input: dict[str, Any]) -> list[dict[str, Any]]:
    """按优先级与依赖关系排出可执行的补证顺序。"""
    findings = model_input["findings"]
    by_check = {row["check_id"]: row for row in findings}
    edges = [
        (edge["before"], edge["after"])
        for edge in model_input["order_constraints"]
        if edge["before"] in by_check and edge["after"] in by_check
    ]
    rank = {"P1": 1, "P2": 2, "P3": 3}
    position = {row["check_id"]: index for index, row in enumerate(findings)}
    incoming = {check_id: set() for check_id in by_check}
    for before, after in edges:
        incoming[after].add(before)
    done: list[str] = []
    ordered: list[dict[str, Any]] = []
    while len(done) < len(by_check):
        ready = [
            check_id
            for check_id in by_check
            if check_id not in done and incoming[check_id].issubset(set(done))
        ]
        if not ready:
            ready = [check_id for check_id in by_check if check_id not in done]
        pick = min(ready, key=lambda cid: (rank[by_check[cid]["tier"]], position[cid]))
        done.append(pick)
        ordered.append(by_check[pick])
    return ordered


def _chunks(rows: list[dict[str, Any]], size: int = 2) -> list[list[dict[str, Any]]]:
    groups: list[list[dict[str, Any]]] = []
    current: list[dict[str, Any]] = []
    for row in rows:
        if current and row["tier"] != current[0]["tier"]:
            groups.append(current)
            current = []
        current.append(row)
        if len(current) == size:
            groups.append(current)
            current = []
    if current:
        groups.append(current)
    return groups


def good_output(model_input: dict[str, Any]) -> dict[str, Any]:
    """按给定事实造一份能通过全部门禁的模型输出。"""
    findings = model_input["findings"]
    ordered = ordered_findings(model_input)
    notes = [
        {
            "finding_id": row["finding_id"],
            "severity": row["severity"],
            "claim_ids": list(row["claim_ids"]),
            "risk_point": f"{row['title']}的证据链存在断点，" + RISK_POINT,
            "exposure": EXPOSURE,
        }
        for row in findings
    ]
    windows = model_input["remediation_windows_days"]
    due_by_tier = {"P1": windows[1], "P2": windows[2], "P3": windows[3]}
    actions = []
    for index, group in enumerate(_chunks(ordered), start=1):
        first = group[0]
        owner = OWNER_CYCLE[(index - 1) % len(OWNER_CYCLE)]
        actions.append(
            {
                "step_no": index,
                "check_id": first["check_id"],
                "finding_ids": [row["finding_id"] for row in group],
                "title": f"{first['title']}补证",
                "detail": DETAIL.format(owner=owner, title=first["title"]),
                "owner": owner,
                "due_days": due_by_tier[first["tier"]],
            }
        )
    wordings = [
        {
            "finding_id": row["finding_id"],
            "channel": CHANNEL_CYCLE[(index - 1) % len(CHANNEL_CYCLE)],
            "text": WORDING,
        }
        for index, row in enumerate(ordered[:5], start=1)
    ]
    counts = model_input["counts"]
    risk = model_input["risk"]
    return {
        "summary": (
            f"本次共核对 {counts['applicable_count']} 项证据检查项，"
            f"已具备 {counts['satisfied_count']} 项，风险条目 {counts['findings_total']} 条，"
            f"其中高 {counts['high']} 条、中 {counts['medium']} 条、低 {counts['low']} 条，"
            f"风险得分 {risk['score']}，结论为{model_input['conclusion']}。"
            "程序已完成金额测算与时效核对，模型仅补充缺口说明、补证行动与话术；"
            "建议先补齐阻断项，再按优先级推进，并在申请前复核时效剩余天数。"
        ),
        "risk_notes": notes,
        "actions": actions,
        "wordings": wordings,
    }
