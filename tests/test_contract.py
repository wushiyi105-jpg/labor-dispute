"""契约测试：样例、测算事实、CLI 与 Web 输入校验。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from typer.testing import CliRunner

from labor_dispute.domain.analysis import CaseValidationError, sha256_value
from labor_dispute.domain.engine import make_matrix_bundle
from labor_dispute.domain.facts import build_draft
from labor_dispute.iface.cli import app
from labor_dispute.iface.web import app as web_app

ROOT = Path(__file__).resolve().parents[1]
SAMPLE_PATH = ROOT / "examples" / "labor-dispute-case.json"
runner = CliRunner()
client = TestClient(web_app)


def sample() -> dict[str, Any]:
    return json.loads(SAMPLE_PATH.read_text(encoding="utf-8"))


def test_sample_is_synthetic_and_complete() -> None:
    case = sample()
    assert case["case_id"] == "labor-dispute-synthetic-001"
    assert case["synthetic"] is True
    assert case["sources"]
    assert len(case["claims"]) >= 5


def test_draft_keeps_claim_amounts_and_digest() -> None:
    draft = build_draft(sample())
    assert draft["status"] == "facts_ready"
    assert draft["artifact_kind"] == "主张证据矩阵"
    assert len(draft["input_sha256"]) == 64
    assert len(draft["hard_facts_sha256"]) == 64
    assert len(draft["claims"]) == len(sample()["claims"])
    assert draft["hard_facts"]["conclusion"]


def test_missing_sources_is_rejected() -> None:
    case = sample()
    case["sources"] = []
    try:
        build_draft(case)
    except CaseValidationError as exc:
        assert "sources" in str(exc)
    else:
        raise AssertionError("empty sources must be rejected")


def test_non_synthetic_case_is_rejected() -> None:
    case = sample()
    case["synthetic"] = False
    try:
        build_draft(case)
    except CaseValidationError as exc:
        assert "synthetic" in str(exc)
    else:
        raise AssertionError("non-synthetic input must be rejected")


def test_unknown_claim_type_is_rejected() -> None:
    case = sample()
    case["claims"][0]["type"] = "精神损害"
    try:
        build_draft(case)
    except CaseValidationError as exc:
        assert "未知主张类型" in str(exc)
    else:
        raise AssertionError("unknown claim type must be rejected")


def test_digest_is_stable() -> None:
    assert sha256_value(sample()) == sha256_value(sample())


def test_cli_intake_writes_facts(tmp_path: Path) -> None:
    out = tmp_path / "facts.json"
    result = runner.invoke(app, ["intake", "--input", str(SAMPLE_PATH), "--out", str(out)])
    assert result.exit_code == 0, result.output
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert payload["status"] == "facts_ready"
    assert payload["hard_fact_summary"]["claims_total"] == 6


def test_web_intake_rejects_empty_claims() -> None:
    case = sample()
    case["claims"] = []
    response = client.post("/api/intake", json=case)
    assert response.status_code == 422
    assert "claims" in response.json()["detail"]


def test_web_intake_returns_summary() -> None:
    response = client.post("/api/intake", json=sample())
    assert response.status_code == 200
    body = response.json()
    assert body["hard_fact_summary"]["conclusion"] == "证据不足，建议先补证再申请"
    assert body["hard_fact_summary"]["claims_total"] == 6


def test_bundle_reports_model_status_without_key() -> None:
    bundle = make_matrix_bundle(sample())
    assert bundle["status"] == "facts_ready"
    assert bundle["model_status"]["configured"] is False
