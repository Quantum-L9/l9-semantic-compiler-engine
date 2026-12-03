"""tools/suite_baseline.py: each refusal and one acceptance, on synthetic records."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parents[1]
_SPEC = importlib.util.spec_from_file_location(
    "suite_baseline", _ROOT / "tools" / "suite_baseline.py"
)
tool = importlib.util.module_from_spec(_SPEC)  # type: ignore[arg-type]
_SPEC.loader.exec_module(tool)  # type: ignore[union-attr]

GATE_SDK = "bc1c74c06d70126e82eba73c47df8f2f2af4bc2b"
CONFORMANCE = "b9d8153797f053712443e96b328cd49babe4f856"
SUITE_DIGEST = "sha256:" + "a" * 64
CLOSURE_DIGEST = "sha256:" + "b" * 64


def _receipt(
    gate_sdk: str = GATE_SDK,
    conformance: str = CONFORMANCE,
    **overrides: Any,
) -> dict[str, Any]:
    receipt: dict[str, Any] = {
        "schema": tool.RECEIPT_SCHEMA,
        "python": "3.12.14",
        "pip": "25.0",
        "requirements": [],
        "installed": [
            {"name": "constellation-node-sdk", "version": "0.1.0", "commit": gate_sdk},
            {"name": "l9-conformance", "version": "0.1.0", "commit": conformance},
        ],
        "suite_digest": SUITE_DIGEST,
        "closure_digest": CLOSURE_DIGEST,
    }
    receipt.update(overrides)
    return receipt


def _observed_record(**overrides: Any) -> dict[str, Any]:
    record: dict[str, Any] = {
        "schema": tool.SCHEMA,
        "status": "baseline_observed",
        "subject": "tests/specimens/l9-state-711da68",
        "pins": {"gate_sdk": GATE_SDK, "l9_conformance": CONFORMANCE},
        "case_total": 73,
        "executed_cases": 73,
        "counting_rule": "synthetic: every case the runner attempted, classified exactly once",
        "counted_at_revision": "synthetic",
        "venv_receipt": "venv-receipt.json",
        "suite_digest": SUITE_DIGEST,
        "closure_digest": CLOSURE_DIGEST,
        "counts": {
            "compile_error": 0,
            "dependency_install_refusal": 0,
            "runner_error": 0,
            "fixture_setup_error": 0,
            "assertion_failure": 1,
            "valid_pass": 71,
            "skip": 1,
        },
    }
    record.update(overrides)
    return record


def _write(
    tmp_path: Path, record: dict[str, Any], receipt: dict[str, Any] | None = None
):
    (tmp_path / "baseline.json").write_text(json.dumps(record))
    if receipt is not None:
        (tmp_path / "venv-receipt.json").write_text(json.dumps(receipt))
    return tmp_path / "baseline.json"


def test_observed_record_prints_pass_and_exits_zero(tmp_path):
    code, out, err = tool.evaluate(_write(tmp_path, _observed_record(), _receipt()))
    assert code == 0
    assert out.strip() == "PASS"
    assert err == ""


def test_blocked_record_prints_blocked_and_exits_zero(tmp_path):
    record = {
        "schema": tool.SCHEMA,
        "status": "blocked",
        "subject": "tests/specimens/l9-state-711da68",
        "command": "python3 tools/build_rehearsal_venv.py ...",
        "error": "the pinned install was refused",
    }
    code, out, err = tool.evaluate(_write(tmp_path, record))
    assert code == 0
    assert out.strip() == "BLOCKED"
    assert "PASS" not in out
    assert err == ""


def test_zero_executed_cases_is_refused(tmp_path):
    code, out, err = tool.evaluate(
        _write(tmp_path, _observed_record(executed_cases=0), _receipt())
    )
    assert code == 1
    assert out == ""
    assert "zero executed cases" in err


def test_gate_sdk_commit_mismatch_is_refused(tmp_path):
    code, _, err = tool.evaluate(
        _write(tmp_path, _observed_record(), _receipt(gate_sdk="0" * 40))
    )
    assert code == 1
    assert "Gate_SDK commit differs" in err


def test_l9_conformance_commit_mismatch_is_refused(tmp_path):
    code, _, err = tool.evaluate(
        _write(tmp_path, _observed_record(), _receipt(conformance="0" * 40))
    )
    assert code == 1
    assert "l9-conformance commit differs" in err


def test_counts_not_summing_to_case_total_is_refused(tmp_path):
    counts = dict(_observed_record()["counts"], valid_pass=70)
    code, _, err = tool.evaluate(
        _write(tmp_path, _observed_record(counts=counts), _receipt())
    )
    assert code == 1
    assert "do not sum to the case total" in err


def test_stale_suite_digest_is_refused(tmp_path):
    record = _observed_record(suite_digest="sha256:" + "c" * 64)
    code, _, err = tool.evaluate(_write(tmp_path, record, _receipt()))
    assert code == 1
    assert "suite_digest" in err
    assert "stale" in err


def test_stale_closure_digest_is_refused(tmp_path):
    record = _observed_record(closure_digest="sha256:" + "c" * 64)
    code, _, err = tool.evaluate(_write(tmp_path, record, _receipt()))
    assert code == 1
    assert "closure_digest" in err
    assert "stale" in err
