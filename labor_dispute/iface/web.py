"""FastAPI 工作台：三步生成主张证据矩阵。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi import Body, FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, PlainTextResponse
from fastapi.templating import Jinja2Templates

from labor_dispute import __version__
from labor_dispute.domain.analysis import CaseValidationError
from labor_dispute.domain.engine import (
    ModelConfigError,
    ModelOutputError,
    apply_action_edits,
    confirm_bundle,
    export_record,
    make_matrix_bundle,
    review_case,
)
from labor_dispute.domain.model import ModelCallError, model_status
from labor_dispute.domain.store import MatrixStore

ROOT = Path(__file__).resolve().parents[1]
SAMPLE_PATH = ROOT.parent / "examples" / "labor-dispute-case.json"

app = FastAPI(title="劳动仲裁", version=__version__)
templates = Jinja2Templates(directory=str(ROOT / "templates"))
JSON_BODY = Body(...)


def _sample() -> dict[str, Any]:
    return json.loads(SAMPLE_PATH.read_text(encoding="utf-8"))


@app.get("/", response_class=HTMLResponse)
def index(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={
            "title": "劳动仲裁",
            "difference": "面向劳动者一方的举证准备，非法律意见",
            "model_task": "整理主张与证据链，指出缺口与时效事项",
            "artifact": "主张证据矩阵",
            "version": __version__,
        },
    )


@app.get("/api/sample")
def sample() -> dict[str, Any]:
    return _sample()


@app.get("/api/model-status")
def api_model_status() -> dict[str, Any]:
    return model_status()


@app.post("/api/intake")
def api_intake(case: dict[str, Any] = JSON_BODY) -> dict[str, Any]:
    try:
        return make_matrix_bundle(case)
    except CaseValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/review")
def api_review(payload: dict[str, Any] = JSON_BODY) -> dict[str, Any]:
    case = payload.get("case") if isinstance(payload.get("case"), dict) else payload
    try:
        bundle = review_case(case)
    except ModelConfigError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ModelCallError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except (ModelOutputError, CaseValidationError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return bundle


@app.post("/api/review/edit")
def api_review_edit(payload: dict[str, Any] = JSON_BODY) -> dict[str, Any]:
    bundle = payload.get("bundle")
    edits = payload.get("edits")
    if not isinstance(bundle, dict) or not isinstance(edits, dict):
        raise HTTPException(status_code=422, detail="需要 bundle 对象与 edits 对象")
    try:
        return apply_action_edits(bundle, {str(k): str(v) for k, v in edits.items()})
    except (ModelOutputError, CaseValidationError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/confirm")
def api_confirm(payload: dict[str, Any] = JSON_BODY) -> dict[str, Any]:
    case = payload.get("case")
    bundle = payload.get("bundle")
    if not isinstance(case, dict) or not isinstance(bundle, dict):
        raise HTTPException(status_code=422, detail="需要 case 与 bundle")
    try:
        return confirm_bundle(case, bundle, MatrixStore())
    except (ModelOutputError, CaseValidationError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/api/matrices/{matrix_id}")
def api_matrix_get(matrix_id: str) -> dict[str, Any]:
    record = MatrixStore().get(matrix_id)
    if not record:
        raise HTTPException(status_code=404, detail="未找到矩阵")
    return record


@app.get("/api/matrices/{matrix_id}/export.json", response_class=PlainTextResponse)
def api_export_json(matrix_id: str) -> PlainTextResponse:
    record = MatrixStore().get(matrix_id)
    if not record:
        raise HTTPException(status_code=404, detail="未找到矩阵")
    return PlainTextResponse(export_record(record, "json"), media_type="application/json")


@app.get("/api/matrices/{matrix_id}/export.md", response_class=PlainTextResponse)
def api_export_md(matrix_id: str) -> PlainTextResponse:
    record = MatrixStore().get(matrix_id)
    if not record:
        raise HTTPException(status_code=404, detail="未找到矩阵")
    return PlainTextResponse(export_record(record, "md"), media_type="text/markdown")


@app.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok", "version": __version__}
