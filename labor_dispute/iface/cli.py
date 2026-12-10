"""Typer 命令行：劳动仲裁举证准备（劳动者侧，非法律意见）。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console

from labor_dispute import __version__
from labor_dispute.domain.analysis import CaseValidationError
from labor_dispute.domain.engine import (
    ModelConfigError,
    ModelOutputError,
    apply_action_edits,
    confirm_bundle,
    export_record,
    load_case,
    make_matrix_bundle,
    review_case,
)
from labor_dispute.domain.model import ModelCallError, model_status
from labor_dispute.domain.store import MatrixStore

app = typer.Typer(help="劳动仲裁：面向劳动者一方的举证准备")
console = Console()

EXIT_INPUT = 2
EXIT_CONFIG = 3
EXIT_CALL = 4
EXIT_OUTPUT = 5


def _write(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _read(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


@app.command()
def intake(
    input_path: Annotated[Path, typer.Option("--input", "-i", exists=True, dir_okay=False)],
    out: Annotated[Path, typer.Option("--out", "-o", dir_okay=False)],
) -> None:
    """校验材料并写出测算事实（不调用模型）。"""
    try:
        case = load_case(input_path)
        bundle = make_matrix_bundle(case)
    except (CaseValidationError, json.JSONDecodeError, OSError) as exc:
        console.print(f"[red]输入无效：{exc}[/red]")
        raise typer.Exit(EXIT_INPUT) from exc
    _write(out, bundle)
    summary = bundle["hard_fact_summary"]
    console.print(f"[green]已写出测算事实：{out}[/green]")
    console.print(
        f"主张 {summary['claims_total']} 项｜适用检查项 {summary['applicable_count']}"
        f"｜已具备 {summary['satisfied_count']}"
        f"｜风险条目 {summary['findings_total']}"
        f"（高 {summary['high']} 中 {summary['medium']} 低 {summary['low']}）"
        f"｜结论={summary['conclusion']}"
    )


@app.command()
def review(
    input_path: Annotated[Path, typer.Option("--input", "-i", exists=True, dir_okay=False)],
    out: Annotated[Path, typer.Option("--out", "-o", dir_okay=False)],
    edit: Annotated[
        list[str] | None,
        typer.Option("--edit", help="行动改写，格式 STEP=DETAIL，可重复"),
    ] = None,
) -> None:
    """调用运行时模型生成主张证据矩阵。"""
    try:
        case = load_case(input_path)
        bundle = review_case(case)
    except ModelConfigError as exc:
        console.print(f"[red]模型未配置：{exc}[/red]")
        raise typer.Exit(EXIT_CONFIG) from exc
    except ModelCallError as exc:
        console.print(f"[red]模型调用失败：{exc}[/red]")
        raise typer.Exit(EXIT_CALL) from exc
    except (ModelOutputError, CaseValidationError, json.JSONDecodeError, OSError) as exc:
        console.print(f"[red]模型输出不合规：{exc}[/red]")
        raise typer.Exit(EXIT_OUTPUT) from exc
    if edit:
        edits: dict[str, str] = {}
        for item in edit:
            if "=" not in item:
                console.print(f"[red]--edit 需要 STEP=DETAIL 形式：{item}[/red]")
                raise typer.Exit(EXIT_INPUT)
            key, value = item.split("=", 1)
            edits[key.strip()] = value
        try:
            bundle = apply_action_edits(bundle, edits)
        except (ModelOutputError, CaseValidationError) as exc:
            console.print(f"[red]改写后未通过门禁：{exc}[/red]")
            raise typer.Exit(EXIT_OUTPUT) from exc
    _write(out, bundle)
    console.print(f"[green]已写出主张证据矩阵：{out}[/green]")
    console.print(
        f"风险批注 {len(bundle['review']['risk_notes'])}"
        f"｜行动 {len(bundle['review']['actions'])}"
        f"｜话术 {len(bundle['review']['wordings'])}"
        f"｜改写={'是' if bundle['edited'] else '否'}"
    )


@app.command()
def confirm(
    input_path: Annotated[Path, typer.Option("--input", "-i", exists=True, dir_okay=False)],
    bundle_path: Annotated[Path, typer.Option("--bundle", "-b", exists=True, dir_okay=False)],
    out: Annotated[Path, typer.Option("--out", "-o", dir_okay=False)],
) -> None:
    """校验三段摘要并确认保存矩阵。"""
    try:
        case = load_case(input_path)
        record = confirm_bundle(case, _read(bundle_path), MatrixStore())
    except (ModelOutputError, CaseValidationError, json.JSONDecodeError, OSError) as exc:
        console.print(f"[red]确认失败：{exc}[/red]")
        raise typer.Exit(EXIT_OUTPUT) from exc
    _write(out, record)
    console.print(f"[green]已确认：{record['matrix_id']}[/green]")
    console.print(f"结论={record['hard_facts']['conclusion']}｜版本={record['version']}")


@app.command()
def show(
    matrix_id: Annotated[str, typer.Option("--matrix-id", "-m")],
) -> None:
    """按编号查看已确认矩阵。"""
    record = MatrixStore().get(matrix_id)
    if not record:
        console.print(f"[red]未找到矩阵：{matrix_id}[/red]")
        raise typer.Exit(EXIT_INPUT)
    facts = record["hard_facts"]
    console.print(f"矩阵 {record['matrix_id']}｜{facts['title']}")
    console.print(
        f"结论={facts['conclusion']}｜风险={facts['risk']['band']}"
        f"（{facts['risk']['score']}）｜条目 {len(facts['findings'])}"
    )
    console.print(f"确认版摘要={record['final_output_sha256']}")


@app.command()
def export(
    matrix_id: Annotated[str, typer.Option("--matrix-id", "-m")],
    fmt: Annotated[str, typer.Option("--format", "-f")] = "md",
    out: Annotated[Path, typer.Option("--out", "-o", dir_okay=False)] = Path("matrix.md"),
) -> None:
    """导出已确认矩阵（json 或 md）。"""
    record = MatrixStore().get(matrix_id)
    if not record:
        console.print(f"[red]未找到矩阵：{matrix_id}[/red]")
        raise typer.Exit(EXIT_INPUT)
    try:
        payload = export_record(record, fmt)
    except CaseValidationError as exc:
        console.print(f"[red]导出失败：{exc}[/red]")
        raise typer.Exit(EXIT_INPUT) from exc
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(payload, encoding="utf-8")
    console.print(f"[green]已导出：{out}（{fmt}，{len(payload)} 字符）[/green]")


@app.command()
def doctor() -> None:
    """报告版本、样例与模型配置状态。"""
    sample = Path(__file__).resolve().parents[2] / "examples" / "labor-dispute-case.json"
    console.print(f"package=labor_dispute version={__version__}")
    console.print(f"sample={'ok' if sample.exists() else 'missing'} path={sample}")
    status = model_status()
    if status["configured"]:
        console.print(f"model=configured host={status['host']} name={status['model']}")
    else:
        console.print(f"model=unconfigured reason={status['reason']}")
    if not sample.exists():
        raise typer.Exit(1)


if __name__ == "__main__":
    app()
