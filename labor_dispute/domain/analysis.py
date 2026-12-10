"""主张、证据要件与时效规则的书目：全部由程序算定，模型不得改写。"""

from __future__ import annotations

import hashlib
import json
from datetime import date
from typing import Any

ARTIFACT_KIND = "主张证据矩阵"
MODEL_TASK = "把用户事实整理为主张与证据链，指出缺口与需核实的时效事项"

GROUPS = {
    "A": "主体与劳动关系",
    "B": "仲裁时效",
    "C": "工资类主张",
    "D": "解除类主张",
    "E": "社保与福利",
    "F": "程序准备",
    "G": "证据能力",
}

CLAIM_TYPES = (
    "工资",
    "加班费",
    "二倍工资",
    "经济补偿",
    "赔偿金",
    "年休假",
    "社保补缴",
    "工伤",
)

EVIDENCE_KINDS = (
    "书证",
    "电子数据",
    "证人证言",
    "当事人陈述",
    "鉴定意见",
    "银行流水",
    "社保记录",
    "考勤记录",
)

TAGS = (
    "劳动关系",
    "单位主体",
    "合同签订",
    "时效中断",
    "工资标准",
    "欠付明细",
    "考勤记录",
    "银行流水",
    "解除通知",
    "送达凭证",
    "规章制度",
    "违纪证据",
    "社保记录",
    "年假记录",
    "工伤认定",
    "请求明细",
    "原件",
    "电子数据",
    "证人证言",
    "调证申请",
)

SEVERITIES = ("高", "中", "低")
TIERS = ("P1", "P2", "P3")
CHANNELS = ("仲裁申请书", "证据目录", "单位沟通", "调解方案")
OWNERS = ("当事人", "代理律师", "法律援助", "工会", "调解组织")

REMEDIATION_WINDOWS = (7, 15, 30, 60, 90)

# 员工侧可用性判定：每条检查项声明适用于哪些主张，ALL 表示全部主张。
CHECKS: tuple[dict[str, Any], ...] = (
    {
        "check_id": "A01",
        "group": "A",
        "title": "劳动关系建立证据",
        "requirement": "证明用工事实与起止时间，是全部请求的前提",
        "claim_types": ("ALL",),
        "tags": ("劳动关系",),
        "blocking": True,
    },
    {
        "check_id": "A02",
        "group": "A",
        "title": "用人单位主体信息",
        "requirement": "营业执照信息或国家企业信用信息公示系统截图，确定被申请人",
        "claim_types": ("ALL",),
        "tags": ("单位主体",),
        "blocking": True,
    },
    {
        "check_id": "A03",
        "group": "A",
        "title": "书面劳动合同签订情况",
        "requirement": "合同原件或未签合同的说明，决定二倍工资与条款依据",
        "claim_types": ("ALL",),
        "tags": ("合同签订",),
        "blocking": True,
    },
    {
        "check_id": "B01",
        "group": "B",
        "title": "一般仲裁时效起算与剩余期",
        "requirement": "自知道或应当知道权利被侵害之日起一年内提出",
        "claim_types": ("ALL",),
        "tags": (),
        "blocking": True,
    },
    {
        "check_id": "B02",
        "group": "B",
        "title": "劳动报酬特殊时效",
        "requirement": "存续期间不受一年限制，终止后一年内提出",
        "claim_types": ("工资", "加班费"),
        "tags": (),
        "blocking": True,
    },
    {
        "check_id": "B03",
        "group": "B",
        "title": "二倍工资逐月时效",
        "requirement": "按月分别起算，最迟一笔自用工满一年次日起一年",
        "claim_types": ("二倍工资",),
        "tags": (),
        "blocking": True,
    },
    {
        "check_id": "B04",
        "group": "B",
        "title": "时效中断证据",
        "requirement": "主张权利、对方同意履行或申请调解的记录可中断时效",
        "claim_types": ("ALL",),
        "tags": ("时效中断",),
        "blocking": False,
    },
    {
        "check_id": "B05",
        "group": "B",
        "title": "解除类请求时效",
        "requirement": "自解除或终止之日起一年内提出补偿或赔偿请求",
        "claim_types": ("经济补偿", "赔偿金"),
        "tags": (),
        "blocking": False,
    },
    {
        "check_id": "C01",
        "group": "C",
        "title": "欠付工资金额与期间",
        "requirement": "工资标准加欠付月份明细，能算出具体金额",
        "claim_types": ("工资",),
        "tags": ("工资标准", "欠付明细"),
        "blocking": True,
    },
    {
        "check_id": "C02",
        "group": "C",
        "title": "加班事实证据",
        "requirement": "考勤记录、排班表或工作沟通记录，证明加班时长",
        "claim_types": ("加班费",),
        "tags": ("考勤记录",),
        "blocking": True,
    },
    {
        "check_id": "C03",
        "group": "C",
        "title": "加班费计算基数",
        "requirement": "劳动合同约定工资或实发工资，作为折算基数",
        "claim_types": ("加班费",),
        "tags": ("工资标准",),
        "blocking": False,
    },
    {
        "check_id": "C04",
        "group": "C",
        "title": "工资支付记录",
        "requirement": "银行流水或工资条，印证实发金额与欠付事实",
        "claim_types": ("工资", "加班费"),
        "tags": ("银行流水",),
        "blocking": False,
    },
    {
        "check_id": "D01",
        "group": "D",
        "title": "解除事实与方式",
        "requirement": "解除通知、聊天记录或录音，确定谁提出、以何理由解除",
        "claim_types": ("经济补偿", "赔偿金"),
        "tags": ("解除通知",),
        "blocking": True,
    },
    {
        "check_id": "D02",
        "group": "D",
        "title": "解除通知送达证据",
        "requirement": "签收记录、邮件回执或公告，证明通知已到达",
        "claim_types": ("经济补偿", "赔偿金"),
        "tags": ("送达凭证",),
        "blocking": False,
    },
    {
        "check_id": "D03",
        "group": "D",
        "title": "解除理由合法性材料",
        "requirement": "规章制度、考核记录与违纪证据，用于反驳单位主张",
        "claim_types": ("赔偿金",),
        "tags": ("规章制度", "违纪证据"),
        "blocking": False,
    },
    {
        "check_id": "D04",
        "group": "D",
        "title": "补偿或赔偿金基数与年限",
        "requirement": "离职前十二个月平均工资与工作年限，程序已算定",
        "claim_types": ("经济补偿", "赔偿金"),
        "tags": (),
        "blocking": False,
    },
    {
        "check_id": "E01",
        "group": "E",
        "title": "社保缴纳记录",
        "requirement": "参保缴费明细，用于补缴主张或核对缴费基数",
        "claim_types": ("社保补缴",),
        "tags": ("社保记录",),
        "blocking": True,
    },
    {
        "check_id": "E02",
        "group": "E",
        "title": "未休年休假天数",
        "requirement": "考勤与休假审批记录，能算出未休天数",
        "claim_types": ("年休假",),
        "tags": ("年假记录",),
        "blocking": False,
    },
    {
        "check_id": "E03",
        "group": "E",
        "title": "工伤认定与鉴定",
        "requirement": "工伤认定决定书与劳动能力鉴定结论，是待遇请求前提",
        "claim_types": ("工伤",),
        "tags": ("工伤认定",),
        "blocking": True,
    },
    {
        "check_id": "F01",
        "group": "F",
        "title": "仲裁申请书与请求明细",
        "requirement": "逐项列明请求金额、期间与计算方式",
        "claim_types": ("ALL",),
        "tags": ("请求明细",),
        "blocking": True,
    },
    {
        "check_id": "F02",
        "group": "F",
        "title": "管辖与仲裁委选择",
        "requirement": "劳动合同履行地或用人单位所在地仲裁委",
        "claim_types": ("ALL",),
        "tags": (),
        "blocking": False,
    },
    {
        "check_id": "F03",
        "group": "F",
        "title": "被申请人主体资格",
        "requirement": "核对单位名称、统一社会信用代码与用工主体一致性",
        "claim_types": ("ALL",),
        "tags": ("单位主体",),
        "blocking": False,
    },
    {
        "check_id": "G01",
        "group": "G",
        "title": "证据原件与原始载体",
        "requirement": "书证原件、录音原始文件，复印件需说明来源",
        "claim_types": ("ALL",),
        "tags": ("原件",),
        "blocking": False,
    },
    {
        "check_id": "G02",
        "group": "G",
        "title": "电子证据完整性",
        "requirement": "聊天记录需含主体信息与完整上下文，保留原始设备",
        "claim_types": ("ALL",),
        "tags": ("电子数据",),
        "blocking": False,
    },
    {
        "check_id": "G03",
        "group": "G",
        "title": "证人证言可用性",
        "requirement": "证人身份、与当事人关系及能否出庭的说明",
        "claim_types": ("ALL",),
        "tags": ("证人证言",),
        "blocking": False,
    },
    {
        "check_id": "G04",
        "group": "G",
        "title": "调取单位掌握证据的申请",
        "requirement": "考勤、工资表由单位掌握，可申请仲裁委责令提交",
        "claim_types": ("ALL",),
        "tags": ("调证申请",),
        "blocking": False,
    },
)

CHECK_INDEX = {row["check_id"]: row for row in CHECKS}

# 检查顺序依赖：before 未落实时，after 即使形式齐备也不成立。
ORDER_EDGES: tuple[tuple[str, str], ...] = (
    ("A01", "A03"),
    ("A01", "B01"),
    ("A01", "C01"),
    ("A01", "D01"),
    ("A01", "E01"),
    ("A01", "F01"),
    ("A02", "F03"),
    ("A03", "B03"),
    ("A03", "C01"),
    ("B01", "F01"),
    ("B02", "C01"),
    ("B03", "F01"),
    ("C01", "F01"),
    ("C02", "C03"),
    ("D01", "D02"),
    ("D01", "D03"),
    ("D04", "F01"),
    ("E01", "F01"),
    ("E03", "F01"),
)

GENERAL_LIMITATION_DAYS = 365
DOUBLE_WAGE_MAX_MONTHS = 11
HOURLY_DAYS_PER_MONTH = 21.75
HOURLY_HOURS_PER_DAY = 8
WAGE_SPECIAL_CLAIM_TYPES = ("工资", "加班费")
TIME_EXEMPT_CLAIM_TYPES = ("社保补缴", "工伤")


class CaseValidationError(ValueError):
    """输入材料缺字段、日期不合法或结构不符合契约。"""


def sha256_value(value: Any) -> str:
    payload = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def parse_date(value: Any, field: str) -> date:
    if not isinstance(value, str) or not value.strip():
        raise CaseValidationError(f"{field} 必须是 YYYY-MM-DD 日期")
    try:
        return date.fromisoformat(value.strip())
    except ValueError as exc:
        raise CaseValidationError(f"{field} 不是合法日期：{value}") from exc


def months_between(start: date, end: date) -> int:
    """整月数，不足一月不计。"""
    if end <= start:
        return 0
    months = (end.year - start.year) * 12 + (end.month - start.month)
    if end.day < start.day:
        months -= 1
    return max(months, 0)


def money(value: float) -> float:
    return round(float(value) + 1e-9, 2)


__all__ = [
    "ARTIFACT_KIND",
    "CHANNELS",
    "CHECKS",
    "CHECK_INDEX",
    "CLAIM_TYPES",
    "CaseValidationError",
    "DOUBLE_WAGE_MAX_MONTHS",
    "EVIDENCE_KINDS",
    "GENERAL_LIMITATION_DAYS",
    "GROUPS",
    "HOURLY_DAYS_PER_MONTH",
    "HOURLY_HOURS_PER_DAY",
    "MODEL_TASK",
    "ORDER_EDGES",
    "OWNERS",
    "REMEDIATION_WINDOWS",
    "SEVERITIES",
    "TAGS",
    "TIERS",
    "TIME_EXEMPT_CLAIM_TYPES",
    "WAGE_SPECIAL_CLAIM_TYPES",
    "money",
    "months_between",
    "parse_date",
    "sha256_value",
]
