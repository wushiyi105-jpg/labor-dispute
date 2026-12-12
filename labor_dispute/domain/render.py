"""主张证据矩阵的 Markdown 渲染（十节，固定顺序）。"""

from __future__ import annotations

from typing import Any


def _money(value: Any) -> str:
    if value is None:
        return "非金额请求"
    return f"{float(value):,.2f} 元"


def _row(cells: list[str]) -> str:
    return "| " + " | ".join(str(cell) for cell in cells) + " |"


def render_markdown(record: dict[str, Any]) -> str:
    facts = record["hard_facts"]
    review = record["review"]
    lines: list[str] = []
    lines.append(f"# {facts['title']}｜主张证据矩阵")
    lines.append("")
    lines.append(f"- 案件编号：`{record['case_id']}`")
    lines.append(f"- 拟申请日：{facts['assessment_date']}")
    lines.append(f"- 工具版本：{record['version']}")
    lines.append(
        f"- 结论：**{facts['conclusion']}**"
        f"（风险得分 {facts['risk']['score']}，{facts['risk']['band']}）"
    )
    lines.append("")

    lines.append("## 一、结论摘要")
    lines.append("")
    lines.append(review["summary"])
    lines.append("")

    lines.append("## 二、当事人与主张概览")
    lines.append("")
    worker = facts["worker"]
    lines.append(f"- 地区：{worker['region']}｜岗位：{worker['position']}")
    lines.append(
        f"- 用工期间：{worker['employment_start']} 至 {worker['employment_end'] or '在职'}"
    )
    lines.append(
        f"- 月工资：{_money(worker['monthly_wage'])}｜离职前十二个月月均："
        f"{_money(worker['avg_wage_12m'])}｜解除方式：{worker['termination_type']}"
    )
    lines.append(
        f"- 主张 {len(facts['claims'])} 项｜适用检查项 {facts['coverage']['applicable']} 项"
        f"｜已具备 {facts['coverage']['satisfied']} 项"
        f"（覆盖 {facts['coverage']['ratio'] * 100:.1f}%）"
    )
    lines.append("")

    lines.append("## 三、主张测算（程序算定）")
    lines.append("")
    lines.append(_row(["主张", "类型", "请求金额", "程序测算", "差额", "测算依据"]))
    lines.append(_row(["---", "---", "---", "---", "---", "---"]))
    for row in facts["claims"]:
        lines.append(
            _row(
                [
                    row["claim_id"],
                    row["type"],
                    _money(row["amount_claimed"]),
                    _money(row["program_amount"]),
                    _money(row["delta"]),
                    row["basis"],
                ]
            )
        )
    over = [row["claim_id"] for row in facts["claims"] if row["over_claim"]]
    if over:
        lines.append("")
        lines.append(f"提示：{', '.join(over)} 的请求金额高于程序测算 5% 以上，需核对期间与基数。")
    lines.append("")

    lines.append("## 四、时效核对（程序算定）")
    lines.append("")
    lines.append(_row(["主张", "类型", "状态", "到期日", "剩余天数", "说明"]))
    lines.append(_row(["---", "---", "---", "---", "---", "---"]))
    for row in facts["limits"]:
        lines.append(
            _row(
                [
                    row["claim_id"],
                    row["type"],
                    row["status"],
                    row["deadline"] or "-",
                    "-" if row["days_left"] is None else row["days_left"],
                    row["note"],
                ]
            )
        )
    lines.append("")

    lines.append("## 五、证据矩阵")
    lines.append("")
    lines.append(_row(["检查项", "组", "状态", "等级", "优先级", "涉及主张", "缺口"]))
    lines.append(_row(["---", "---", "---", "---", "---", "---", "---"]))
    by_check = {row["check_id"]: row for row in facts["findings"]}
    for check in facts["checks"]:
        finding = by_check.get(check["check_id"], {})
        lines.append(
            _row(
                [
                    f"{check['check_id']} {check['title']}",
                    check["group_name"],
                    check["status"],
                    finding.get("severity", "-"),
                    finding.get("tier", "-"),
                    "、".join(check["claim_ids"]),
                    "、".join(finding.get("missing_tags", [])) or "-",
                ]
            )
        )
    lines.append("")

    lines.append("## 六、补证行动（按顺序执行）")
    lines.append("")
    for action in review["actions"]:
        lines.append(
            f"{action['step_no']}. **{action['title']}**（{action['check_id']}，"
            f"责任：{action['owner']}，{action['due_days']} 天内）"
        )
        lines.append(f"   {action['detail']}")
        lines.append(f"   关联条目：{', '.join(action['finding_ids'])}")
    lines.append("")

    lines.append("## 七、风险批注")
    lines.append("")
    for note in review["risk_notes"]:
        lines.append(f"- **{note['finding_id']}（{note['severity']}）**")
        lines.append(f"  - 缺口：{note['risk_point']}")
        lines.append(f"  - 影响：{note['exposure']}")
    lines.append("")

    lines.append("## 八、沟通话术")
    lines.append("")
    for wording in review["wordings"]:
        lines.append(f"- **{wording['channel']}**（{wording['finding_id']}）：{wording['text']}")
    lines.append("")

    lines.append("## 九、程序与模型分工")
    lines.append("")
    lines.append(
        "- 程序：主张适用判定、证据要件核对、金额测算、时效推算、"
        "优先级与依赖顺序、门禁校验。"
    )
    lines.append(
        f"- 模型：缺口说明、补证行动、话术；调用状态 {record['model_run']['status']}，"
        f"决策 {record['model_run'].get('decisions', '-')} 步。"
    )
    lines.append(f"- 输入摘要：`{record['input_sha256']}`")
    lines.append(f"- 硬事实摘要：`{record['hard_facts_sha256']}`")
    lines.append(f"- 模型原始输出摘要：`{record['model_output_sha256']}`")
    lines.append(f"- 确认版输出摘要：`{record['final_output_sha256']}`")
    if record.get("edited"):
        lines.append(f"- 行动改写：{len(record.get('edit_log') or [])} 处（已重跑门禁）")
    lines.append("")

    lines.append("## 十、边界")
    lines.append("")
    lines.append(
        "本矩阵基于当事人提供的合成或授权材料生成，用于举证准备，不构成法律意见；"
        "金额与时效结果为程序按输入事实推定，最终以仲裁机构认定为准。"
    )
    lines.append("")
    return "\n".join(lines)


__all__ = ["render_markdown"]

