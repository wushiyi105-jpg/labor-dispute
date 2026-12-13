# 劳动仲裁

面向劳动者一方的举证准备工具：把当事人陈述、证据清单与事件时间线，整理成一张可执行的
**主张证据矩阵**。不做通用聊天壳，也不做企业侧合规。

## 现在能做什么

1. `intake`：校验案件材料，由程序算定主张金额、可请求月数、时效剩余天数与适用检查项。
2. `review`：调用运行时模型，在给定事实内写证据缺口、补证行动与沟通话术；模型输出必须
   通过七类门禁才会被接受，未配置模型直接失败，不写半成品。
3. `confirm`：核对输入、硬事实、模型原始输出与确认版四段摘要，写入 SQLite（同案同输入幂等）。
4. `export`：导出 JSON 或 Markdown（主张证据矩阵，十节）。
5. Web：三步工作台（载入材料 → 生成矩阵并改写行动 → 确认导出），窄屏自适应。

## 业务设计

- 26 项检查项，分 7 组：主体与劳动关系、仲裁时效、工资类主张、解除类主张、社保与福利、
  程序准备、证据能力。
- 每项检查项声明所需证据标签与是否阻断；程序按证据清单逐项核对，得出「已具备／部分／缺失」。
- 金额测算：欠付工资、加班费（1.5／2／3 倍按时薪折算）、二倍工资（上限 11 个月）、
  经济补偿（工作年限折算 × 月均工资）、赔偿金（二倍补偿）、未休年休假（200% 额外部分）。
- 时效推算：一般一年；劳动报酬在存续期间不受限制、终止后一年；二倍工资逐月起算；
  社保补缴与工伤走行政或认定路径。有书面主张记录时按中断顺延，并记录中断事件编号。
- 顺序约束：19 条依赖（如「劳动关系证据」先于「欠付工资明细」、「解除事实」先于「解除通知送达」），
  优先级会向后传递，避免出现「P1 等 P2」。

## 模型门禁

| 门禁 | 规则 |
| --- | --- |
| 键集 | 只允许 summary / risk_notes / actions / wordings |
| 覆盖 | 每条风险条目必须且只能被说明一次 |
| 等级 | severity 必须等于程序基线，不得下调 |
| 主张集合 | claim_ids 必须与该条目的主张集合完全一致 |
| 顺序 | P1 全在 P2 前、P2 全在 P3 前，依赖边 before 必须早于 after |
| 覆盖行动 | 阻断、高等级、缺失条目必须被至少一条行动引用 |
| 数字与措辞 | 数字必须回溯事实；拦截「必赢／保证胜诉／零风险／伪造／倒签」等表述 |

行动说明可改写，但改完必须重跑同一套门禁；改写前后都留痕，确认时用 final 哈希锁定。

## 快速开始

```bash
python -m venv .venv
. .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[dev]"

python -m labor_dispute intake --input examples/labor-dispute-case.json --out facts.json
python -m labor_dispute review --input examples/labor-dispute-case.json --out bundle.json
python -m labor_dispute confirm --input examples/labor-dispute-case.json --bundle bundle.json --out record.json
python -m labor_dispute export --matrix-id <id> --format md --out matrix.md
uvicorn labor_dispute.iface.web:app --reload
```

未配置模型时：`intake` 正常产出测算事实，`review` 返回退出码 3 且不写文件。

## 环境变量

```text
LLM_BASE_URL=          # OpenAI 兼容端点，必须以 http:// 或 https:// 开头
LLM_MODEL=
LLM_API_KEY=
LLM_TIMEOUT=60
LABOR_DISPUTE_DB=labor_dispute.db
```

## 样例

`examples/labor-dispute-case.json` 是合成案件：某运营岗员工被口头辞退，涉及欠薪、加班费、
二倍工资、赔偿金、年休假与社保补缴 6 项主张。样例结果为：适用检查项 25 项、已具备 13 项、
风险条目 12 条（高 5／中 6／低 1）、风险得分 9、结论「证据不足，建议先补证再申请」，
二倍工资一项已过时效（`CL-03`，到期日 2026-03-01）。

## 目录

```text
labor_dispute/
  domain/       analysis（检查项书目）/ claims（测算与时效）/ facts / model / engine / render / store
  iface/        Typer CLI / FastAPI Web
  templates/    Web 三步工作台
examples/       合成输入
docs/           商用标准、AI 能力边界、构建状态
tests/          契约、模型门禁、端到端流程
```

## 边界

- 结果用于举证准备，不构成法律意见；金额与时效为程序按输入事实推定，最终以仲裁机构认定为准。
- 样例为合成数据，真实使用须替换为授权材料并标注地区与来源版本。
- 不在仓库内提交真实 Key；`.env.example` 仅列变量名。

## 作者

Lucian Vale · GitHub @wuLucian Vale105-jpg · LoretaKlohs@outlook.com
