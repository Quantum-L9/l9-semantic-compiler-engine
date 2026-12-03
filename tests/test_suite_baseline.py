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
        "executed_cases": 72,
        "counting_rule": "every collected case classified once; executed = total - skip",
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


def _blocked_record(**overrides: Any) -> dict[str, Any]:
    record: dict[str, Any] = {
        "schema": tool.SCHEMA,
        "status": "blocked",
        "subject": "tests/specimens/l9-state-711da68",
        "pins": {"gate_sdk": GATE_SDK, "l9_conformance": CONFORMANCE},
        "command": "python3 tools/build_rehearsal_venv.py ...",
        "error": "the pinned install was refused",
    }
    record.update(overrides)
    return record


def test_blocked_record_prints_blocked_and_exits_zero(tmp_path):
    code, out, err = tool.evaluate(_write(tmp_path, _blocked_record()))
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


def test_committed_blocked_record_evaluates_blocked_never_pass():
    record = _ROOT / "docs/evidence/realization-gap-2026-12/E02/baseline.json"
    code, out, err = tool.evaluate(record)
    assert code == 0
    assert out.strip() == "BLOCKED"
    assert "PASS" not in out
    assert err == ""


def test_contract_pins_are_the_e02_pins():
    assert tool.EXPECTED_PINS == {"gate_sdk": GATE_SDK, "l9_conformance": CONFORMANCE}


# -- digests must be present and well-formed on both sides ------------------


def test_digests_absent_on_both_sides_are_refused(tmp_path):
    record = _observed_record()
    receipt = _receipt()
    for field in ("suite_digest", "closure_digest"):
        del record[field]
        del receipt[field]
    code, out, err = tool.evaluate(_write(tmp_path, record, receipt))
    assert code == 1
    assert out == ""
    assert "suite_digest" in err
    assert "well-formed" in err


def test_closure_digest_absent_on_both_sides_is_refused(tmp_path):
    record = _observed_record()
    receipt = _receipt()
    del record["closure_digest"]
    del receipt["closure_digest"]
    code, _, err = tool.evaluate(_write(tmp_path, record, receipt))
    assert code == 1
    assert "record closure_digest" in err


def test_empty_digests_on_both_sides_are_refused(tmp_path):
    record = _observed_record(suite_digest="")
    receipt = _receipt(suite_digest="")
    code, _, err = tool.evaluate(_write(tmp_path, record, receipt))
    assert code == 1
    assert "record suite_digest" in err


def test_malformed_matching_digests_are_refused(tmp_path):
    for bad in ("sha256:abc", "a" * 64, "sha256:" + "A" * 64, "sha1:" + "a" * 40):
        record = _observed_record(closure_digest=bad)
        receipt = _receipt(closure_digest=bad)
        code, _, err = tool.evaluate(_write(tmp_path, record, receipt))
        assert code == 1, bad
        assert "closure_digest" in err
        assert "well-formed" in err


def test_receipt_digest_absent_is_refused(tmp_path):
    receipt = _receipt()
    del receipt["suite_digest"]
    code, _, err = tool.evaluate(_write(tmp_path, _observed_record(), receipt))
    assert code == 1
    assert "receipt suite_digest" in err
    assert "well-formed" in err


def test_receipt_digest_null_is_refused(tmp_path):
    receipt = _receipt(closure_digest=None)
    code, _, err = tool.evaluate(_write(tmp_path, _observed_record(), receipt))
    assert code == 1
    assert "receipt closure_digest" in err


# -- executed_cases must agree with the counting rule -----------------------


def test_executed_cases_with_empty_classification_is_refused(tmp_path):
    counts = {key: 0 for key in tool.COUNT_KEYS}
    record = _observed_record(executed_cases=1, case_total=0, counts=counts)
    code, out, err = tool.evaluate(_write(tmp_path, record, _receipt()))
    assert code == 1
    assert out == ""
    assert "executed_cases is inconsistent" in err


def test_executed_cases_counting_skips_is_refused(tmp_path):
    # 73 collected, 1 skipped: a skip is never executed, so 73 is wrong.
    record = _observed_record(executed_cases=73)
    code, _, err = tool.evaluate(_write(tmp_path, record, _receipt()))
    assert code == 1
    assert "executed_cases is inconsistent" in err


def test_executed_cases_below_rule_is_refused(tmp_path):
    record = _observed_record(executed_cases=71)
    code, _, err = tool.evaluate(_write(tmp_path, record, _receipt()))
    assert code == 1
    assert "executed_cases is inconsistent" in err


def test_all_skip_run_is_refused_as_zero_executed(tmp_path):
    counts = dict({key: 0 for key in tool.COUNT_KEYS}, skip=73)
    record = _observed_record(executed_cases=0, counts=counts)
    code, _, err = tool.evaluate(_write(tmp_path, record, _receipt()))
    assert code == 1
    assert "zero executed cases" in err


def test_boolean_executed_cases_is_refused(tmp_path):
    record = _observed_record(executed_cases=True)
    code, _, err = tool.evaluate(_write(tmp_path, record, _receipt()))
    assert code == 1
    assert "zero executed cases" in err


# -- declared pins must be the E02 contract pins ----------------------------


def test_observed_wrong_gate_sdk_pin_is_refused_even_when_receipt_agrees(tmp_path):
    wrong = "1" * 40
    record = _observed_record(pins={"gate_sdk": wrong, "l9_conformance": CONFORMANCE})
    code, out, err = tool.evaluate(_write(tmp_path, record, _receipt(gate_sdk=wrong)))
    assert code == 1
    assert out == ""
    assert "pins.gate_sdk is not the E02 contract pin" in err


def test_observed_wrong_conformance_pin_is_refused_even_when_receipt_agrees(tmp_path):
    wrong = "2" * 40
    record = _observed_record(pins={"gate_sdk": GATE_SDK, "l9_conformance": wrong})
    code, _, err = tool.evaluate(_write(tmp_path, record, _receipt(conformance=wrong)))
    assert code == 1
    assert "pins.l9_conformance is not the E02 contract pin" in err


def test_blocked_wrong_gate_sdk_pin_is_refused(tmp_path):
    record = _blocked_record(pins={"gate_sdk": "1" * 40, "l9_conformance": CONFORMANCE})
    code, out, err = tool.evaluate(_write(tmp_path, record))
    assert code == 1
    assert out == ""
    assert "pins.gate_sdk is not the E02 contract pin" in err


def test_blocked_wrong_conformance_pin_is_refused(tmp_path):
    record = _blocked_record(pins={"gate_sdk": GATE_SDK, "l9_conformance": "2" * 40})
    code, _, err = tool.evaluate(_write(tmp_path, record))
    assert code == 1
    assert "pins.l9_conformance is not the E02 contract pin" in err


def test_blocked_record_without_pins_is_refused(tmp_path):
    record = _blocked_record()
    del record["pins"]
    code, _, err = tool.evaluate(_write(tmp_path, record))
    assert code == 1
    assert "no 'pins' object" in err


# -- auditor findings (PR #78 audit at cede6c2) -----------------------------
# Conflicting or unclassified inputs must be refused, never silently reconciled
# (L9-UNKNOWN-001). Builder: do not edit, move or delete these tests.


def test_audit_duplicate_gate_sdk_install_entries_are_refused(tmp_path):
    # A receipt naming the Gate_SDK distribution twice, once at a wrong commit,
    # is conflicting evidence; last-entry-wins must not turn it into PASS.
    receipt = _receipt()
    receipt["installed"] = [
        {"name": "constellation-node-sdk", "version": "0.1.0", "commit": "0" * 40},
        {"name": "constellation_node_sdk", "version": "0.1.0", "commit": GATE_SDK},
        {"name": "l9-conformance", "version": "0.1.0", "commit": CONFORMANCE},
    ]
    code, out, err = tool.evaluate(_write(tmp_path, _observed_record(), receipt))
    assert code == 1
    assert out == ""
    assert "constellation-node-sdk" in err or "Gate_SDK" in err


def test_audit_duplicate_conformance_install_entries_are_refused(tmp_path):
    receipt = _receipt()
    receipt["installed"] = [
        {"name": "constellation-node-sdk", "version": "0.1.0", "commit": GATE_SDK},
        {"name": "l9-conformance", "version": "0.1.0", "commit": "0" * 40},
        {"name": "L9_Conformance", "version": "0.1.0", "commit": CONFORMANCE},
    ]
    code, out, err = tool.evaluate(_write(tmp_path, _observed_record(), receipt))
    assert code == 1
    assert out == ""
    assert "l9-conformance" in err


def test_audit_unknown_count_class_is_refused(tmp_path):
    # Every collected case is classified into exactly one of the seven classes;
    # a count under any other key is an unclassified case the checker would
    # otherwise drop from case_total without notice.
    counts = dict(_observed_record()["counts"], timeout=4)
    code, out, err = tool.evaluate(
        _write(tmp_path, _observed_record(counts=counts), _receipt())
    )
    assert code == 1
    assert out == ""
    assert "timeout" in err
