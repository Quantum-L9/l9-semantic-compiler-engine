"""tools/suite_baseline.py: each refusal and one acceptance, on synthetic records."""

from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path
from typing import Any

from l9_semantic_compiler.engine.canonical import digest as compiler_digest

_ROOT = Path(__file__).resolve().parents[1]
_SPEC = importlib.util.spec_from_file_location(
    "suite_baseline", _ROOT / "tools" / "suite_baseline.py"
)
tool = importlib.util.module_from_spec(_SPEC)  # type: ignore[arg-type]
_SPEC.loader.exec_module(tool)  # type: ignore[union-attr]

GATE_SDK = "bc1c74c06d70126e82eba73c47df8f2f2af4bc2b"
CONFORMANCE = "af00129cd6163be41c8fe858baf964fd4424a0f2"
CLOSURE_DIGEST = "sha256:" + "b" * 64
_DEFAULT = object()


def _suite_ir(**overrides: Any) -> dict[str, Any]:
    """A minimal compiler-shaped fixture IR (``l9.fixture-ir/v1``) for the rendered suite."""
    suite_ir: dict[str, Any] = {
        "schema": "l9.fixture-ir/v1",
        "subject": {"product_ref": "l9-state", "closure_digest": CLOSURE_DIGEST},
        "provenance": {"closure_digest": CLOSURE_DIGEST},
        "fixture_cases": [{"id": "case-1"}, {"id": "café"}],
    }
    suite_ir.update(overrides)
    return suite_ir


def _independent_digest(value: Any) -> str:
    # Recomputed here, not via the tool, the way engine/canonical.py digests a document.
    canonical = json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")
    return "sha256:" + hashlib.sha256(canonical).hexdigest()


SUITE_DIGEST = _independent_digest(_suite_ir())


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
        "suite_ir": "fixture-ir.json",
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
    tmp_path: Path,
    record: dict[str, Any],
    receipt: dict[str, Any] | None = None,
    suite_ir: Any = _DEFAULT,
):
    """Write the record, its receipt and (unless ``suite_ir=None``) its suite IR."""
    (tmp_path / "baseline.json").write_text(json.dumps(record))
    if receipt is not None:
        (tmp_path / "venv-receipt.json").write_text(json.dumps(receipt))
    if suite_ir is _DEFAULT:
        suite_ir = _suite_ir()
    if suite_ir is not None:
        (tmp_path / "fixture-ir.json").write_text(json.dumps(suite_ir))
    return tmp_path / "baseline.json"


#: The synthetic acceptance record's outcome: one assertion failure, so never an outcome PASS.
_ACCEPTED_OUTCOME = (
    "OUTCOME: FAIL (valid_pass 71 of 72 executed; "
    "assertion_failure=1, valid_pass=71, skip=1)"
)


def test_observed_record_states_structure_and_outcome_and_exits_zero(tmp_path):
    code, out, err = tool.evaluate(_write(tmp_path, _observed_record(), _receipt()))
    assert code == 0
    assert out.splitlines() == ["STRUCTURE: PASS", _ACCEPTED_OUTCOME]
    assert err == ""


def _counts(**nonzero: int) -> dict[str, int]:
    return {key: nonzero.get(key, 0) for key in tool.COUNT_KEYS}


def _outcome(tmp_path: Path, counts: dict[str, int]) -> tuple[int, list[str]]:
    total = sum(counts.values())
    record = _observed_record(
        counts=counts, case_total=total, executed_cases=total - counts["skip"]
    )
    code, out, err = tool.evaluate(_write(tmp_path, record, _receipt()))
    assert err == ""
    return code, out.splitlines()


def test_all_setup_errors_never_print_pass(tmp_path):
    # G6 (W4-STATE): 70 fixture-setup errors and 0 valid passes printed a bare PASS.
    code, lines = _outcome(tmp_path, _counts(fixture_setup_error=70))
    assert code == 0
    assert "PASS" not in lines
    assert lines == [
        "STRUCTURE: PASS",
        "OUTCOME: FAIL (valid_pass 0 of 70 executed; fixture_setup_error=70)",
    ]


def test_zero_valid_passes_is_outcome_fail(tmp_path):
    _, lines = _outcome(tmp_path, _counts(assertion_failure=3, skip=2))
    assert lines[1] == (
        "OUTCOME: FAIL (valid_pass 0 of 3 executed; assertion_failure=3, skip=2)"
    )


def test_one_setup_error_among_passes_is_outcome_fail(tmp_path):
    _, lines = _outcome(tmp_path, _counts(valid_pass=9, fixture_setup_error=1))
    assert lines[1].startswith("OUTCOME: FAIL (valid_pass 9 of 10 executed;")


def test_every_executed_case_passing_is_outcome_pass(tmp_path):
    code, lines = _outcome(tmp_path, _counts(valid_pass=5, skip=1))
    assert code == 0
    assert lines == [
        "STRUCTURE: PASS",
        "OUTCOME: PASS (valid_pass 5 of 5 executed; valid_pass=5, skip=1)",
    ]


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


# -- digests: well-formed on the record and bound from the suite IR ---------
# The venv receipt carries no digest (tools/build_rehearsal_venv.py emits none);
# both digests are bound from the executed suite's fixture IR.


def test_digests_absent_on_record_and_suite_ir_are_refused(tmp_path):
    record = _observed_record()
    for field in ("suite_digest", "closure_digest"):
        del record[field]
    suite_ir = _suite_ir(subject={"product_ref": "l9-state"}, provenance={})
    code, out, err = tool.evaluate(_write(tmp_path, record, _receipt(), suite_ir))
    assert code == 1
    assert out == ""
    assert "suite_digest" in err
    assert "well-formed" in err


def test_closure_digest_absent_on_record_and_suite_ir_is_refused(tmp_path):
    record = _observed_record()
    del record["closure_digest"]
    suite_ir = _suite_ir(subject={"product_ref": "l9-state"}, provenance={})
    code, _, err = tool.evaluate(_write(tmp_path, record, _receipt(), suite_ir))
    assert code == 1
    assert "record closure_digest" in err


def test_empty_digests_on_record_and_suite_ir_are_refused(tmp_path):
    record = _observed_record(closure_digest="")
    empty = {"product_ref": "l9-state", "closure_digest": ""}
    suite_ir = _suite_ir(subject=empty, provenance={"closure_digest": ""})
    code, _, err = tool.evaluate(_write(tmp_path, record, _receipt(), suite_ir))
    assert code == 1
    assert "record closure_digest" in err


def test_empty_suite_digest_on_record_is_refused(tmp_path):
    record = _observed_record(suite_digest="")
    code, _, err = tool.evaluate(_write(tmp_path, record, _receipt()))
    assert code == 1
    assert "record suite_digest" in err


def test_malformed_matching_digests_are_refused(tmp_path):
    for bad in ("sha256:abc", "a" * 64, "sha256:" + "A" * 64, "sha1:" + "a" * 40):
        record = _observed_record(closure_digest=bad)
        subject = {"product_ref": "l9-state", "closure_digest": bad}
        suite_ir = _suite_ir(subject=subject, provenance={"closure_digest": bad})
        code, _, err = tool.evaluate(_write(tmp_path, record, _receipt(), suite_ir))
        assert code == 1, bad
        assert "closure_digest" in err
        assert "well-formed" in err


def test_malformed_suite_ir_closure_digest_is_refused(tmp_path):
    # The record is well-formed; the evidence it names is not.
    bad = "sha256:abc"
    subject = {"product_ref": "l9-state", "closure_digest": bad}
    suite_ir = _suite_ir(subject=subject, provenance={"closure_digest": bad})
    code, _, err = tool.evaluate(
        _write(tmp_path, _observed_record(), _receipt(), suite_ir)
    )
    assert code == 1
    assert "suite IR subject.closure_digest" in err
    assert "well-formed" in err


def test_suite_ir_closure_digest_null_is_refused(tmp_path):
    subject = {"product_ref": "l9-state", "closure_digest": None}
    suite_ir = _suite_ir(subject=subject, provenance={"closure_digest": None})
    code, _, err = tool.evaluate(
        _write(tmp_path, _observed_record(), _receipt(), suite_ir)
    )
    assert code == 1
    assert "suite IR subject.closure_digest" in err


def test_suite_ir_provenance_disagreeing_with_subject_is_refused(tmp_path):
    suite_ir = _suite_ir(provenance={"closure_digest": "sha256:" + "d" * 64})
    code, _, err = tool.evaluate(
        _write(tmp_path, _observed_record(), _receipt(), suite_ir)
    )
    assert code == 1
    assert "provenance.closure_digest differs" in err


def test_record_naming_no_suite_ir_is_refused(tmp_path):
    record = _observed_record()
    del record["suite_ir"]
    code, _, err = tool.evaluate(_write(tmp_path, record, _receipt()))
    assert code == 1
    assert "names no 'suite_ir'" in err


def test_absent_suite_ir_file_is_refused(tmp_path):
    code, _, err = tool.evaluate(
        _write(tmp_path, _observed_record(), _receipt(), suite_ir=None)
    )
    assert code == 1
    assert "cannot read suite IR" in err


def test_unparseable_suite_ir_is_refused(tmp_path):
    path = _write(tmp_path, _observed_record(), _receipt())
    (tmp_path / "fixture-ir.json").write_text("{not json")
    code, _, err = tool.evaluate(path)
    assert code == 1
    assert "cannot read suite IR" in err


def test_suite_ir_with_wrong_schema_is_refused(tmp_path):
    suite_ir = _suite_ir(schema="l9.conformance-ir/v1")
    code, _, err = tool.evaluate(
        _write(tmp_path, _observed_record(), _receipt(), suite_ir)
    )
    assert code == 1
    assert "l9.fixture-ir/v1" in err


def test_changed_suite_ir_makes_suite_digest_stale(tmp_path):
    # A different executed suite (one case dropped) no longer matches the record.
    suite_ir = _suite_ir(fixture_cases=[{"id": "case-1"}])
    code, _, err = tool.evaluate(
        _write(tmp_path, _observed_record(), _receipt(), suite_ir)
    )
    assert code == 1
    assert "suite_digest" in err
    assert "stale" in err


def test_suite_digest_is_the_compiler_semantic_digest():
    # The oracle is the compiler's own engine.canonical.digest, imported from the package, not a
    # copy of its algorithm: the stdlib-only tool must equal the compiler on the same inputs.
    for value in (
        _suite_ir(),
        {"b": [1, 2.5, None, True], "a": {"z": "é", "y": ["ü", {"k": "→"}]}},
        ["café", {"nested": {"order": [3, 1, 2]}}],
    ):
        assert tool.semantic_digest(value) == compiler_digest(value)
    assert SUITE_DIGEST == compiler_digest(_suite_ir())


def test_receipt_digests_do_not_substitute_for_the_suite_ir(tmp_path):
    # Digests on the receipt that agree with the record do not rescue a stale suite IR.
    receipt = _receipt(suite_digest=SUITE_DIGEST, closure_digest=CLOSURE_DIGEST)
    suite_ir = _suite_ir(fixture_cases=[])
    code, _, err = tool.evaluate(
        _write(tmp_path, _observed_record(), receipt, suite_ir)
    )
    assert code == 1
    assert "suite_digest" in err
    assert "stale" in err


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


# -- the l9-conformance harness (tools/build_rehearsal_venv.py --harness-pin) --
# The builder records the harness under the receipt's own ``harness`` field. A
# receipt without that field predates it; its harness is read from ``installed``.


def _harness_receipt(commit: str = CONFORMANCE, **overrides: Any) -> dict[str, Any]:
    """A receipt in the builder's current shape: the harness recorded under ``harness``."""
    receipt = _receipt(conformance=commit)
    receipt["harness"] = [
        {
            "name": "l9-conformance",
            "source": "git+https://github.com/Quantum-L9/l9-conformance.git",
            "pinned_commit": commit,
            "commit": commit,
            "version": "0.2.0",
            "url": "https://github.com/Quantum-L9/l9-conformance.git",
        }
    ]
    receipt.update(overrides)
    return receipt


def _without_conformance_row(receipt: dict[str, Any]) -> dict[str, Any]:
    receipt["installed"] = [
        row for row in receipt["installed"] if row["name"] != "l9-conformance"
    ]
    return receipt


def test_harness_recorded_at_the_pin_passes(tmp_path):
    code, out, err = tool.evaluate(
        _write(tmp_path, _observed_record(), _harness_receipt())
    )
    assert (code, out.splitlines(), err) == (
        0,
        ["STRUCTURE: PASS", _ACCEPTED_OUTCOME],
        "",
    )


def test_harness_commit_differing_from_the_declared_pin_is_refused(tmp_path):
    code, out, err = tool.evaluate(
        _write(tmp_path, _observed_record(), _harness_receipt(commit="0" * 40))
    )
    assert code == 1
    assert out == ""
    assert "receipt harness l9-conformance commit differs from the declared pin" in err


def test_receipt_with_an_empty_harness_stays_blocked_never_pass(tmp_path):
    receipt = _without_conformance_row(_receipt())
    receipt["harness"] = []
    code, out, err = tool.evaluate(_write(tmp_path, _observed_record(), receipt))
    assert code == 0
    assert out.splitlines()[0] == "BLOCKED"
    assert "PASS" not in out
    assert "records no l9-conformance harness" in out
    assert err == ""


def test_receipt_without_a_harness_field_or_row_stays_blocked_never_pass(tmp_path):
    # The pre---harness-pin receipt shape the first E02 run produced.
    receipt = _without_conformance_row(_receipt())
    code, out, _ = tool.evaluate(_write(tmp_path, _observed_record(), receipt))
    assert code == 0
    assert out.splitlines()[0] == "BLOCKED"
    assert "PASS" not in out
    assert "--harness-pin l9-conformance@" + CONFORMANCE in out


def test_missing_harness_does_not_mask_a_refusal(tmp_path):
    receipt = _without_conformance_row(_receipt())
    receipt["harness"] = []
    code, out, err = tool.evaluate(
        _write(tmp_path, _observed_record(executed_cases=0), receipt)
    )
    assert (code, out) == (1, "")
    assert "zero executed cases" in err


def test_harness_disagreeing_with_its_installed_row_is_refused(tmp_path):
    receipt = _harness_receipt()
    receipt["installed"][1]["commit"] = "0" * 40
    code, out, err = tool.evaluate(_write(tmp_path, _observed_record(), receipt))
    assert (code, out) == (1, "")
    assert "conflicting install evidence" in err


def test_harness_recorded_twice_is_refused(tmp_path):
    receipt = _harness_receipt()
    receipt["harness"] = receipt["harness"] * 2
    code, _, err = tool.evaluate(_write(tmp_path, _observed_record(), receipt))
    assert code == 1
    assert "more than once" in err


# -- auditor findings (PR #80 audit at a171851) -----------------------------
# A receipt whose harness field records no l9-conformance entry while its installed set carries
# l9-conformance at another commit is conflicting install evidence, refused exactly as it is
# without a harness field; it is not "no harness recorded" (BLOCKED, exit 0).
# Builder: do not edit, move or delete this test.


def test_audit_empty_harness_with_wrong_installed_conformance_is_refused(tmp_path):
    receipt = _receipt(conformance="0" * 40, harness=[])
    code, out, err = tool.evaluate(_write(tmp_path, _observed_record(), receipt))
    assert code == 1
    assert out == ""
    assert "l9-conformance" in err


# M6 (lane T3): transcribe an l9-conformance receipt into a baseline record, never by hand. A
# receipt verdict is mapped only where it determines the count class (pass -> valid_pass,
# fail -> assertion_failure); `error` / `unresolved` take their class only from a structured
# per-case diagnostic, recorded with its digest, or the transcription is refused naming them.

import shutil  # noqa: E402

import pytest  # noqa: E402

_STATE = _ROOT / "docs/evidence/realization-fidelity-w4/STATE/rehearsal-354a177"
_STRUCTURAL = (
    "schema",
    "status",
    "subject",
    "subject_source_revision",
    "pins",
    "case_total",
    "executed_cases",
    "counts",
    "conformance_receipt",
    "suite_ir",
    "suite_digest",
    "closure_digest",
    "venv_receipt",
)


def _state_run(tmp_path: Path) -> Path:
    run = tmp_path / "run"
    (run / "closure").mkdir(parents=True)
    for name in ("conformance-receipt.json", "venv-receipt.json"):
        shutil.copy(_STATE / name, run / name)
    shutil.copy(_STATE / "closure/fixture-ir.json", run / "closure/fixture-ir.json")
    return run


def _state_case_ids() -> list[str]:
    receipt = json.loads((_STATE / "conformance-receipt.json").read_text())
    return sorted(
        {
            case["case_id"]
            for obligation in receipt["observation_or_outcome"]["obligations"]
            for case in obligation.get("cases") or []
        }
    )


def _transcribe(run: Path, *extra: str) -> int:
    committed = json.loads((_STATE / "baseline.json").read_text())
    return tool.main(
        [
            "suite_baseline.py",
            "transcribe",
            str(run / "baseline.json"),
            "--receipt",
            "conformance-receipt.json",
            "--venv-receipt",
            "venv-receipt.json",
            "--suite-ir",
            "closure/fixture-ir.json",
            "--subject",
            committed["subject"],
            "--command",
            committed["command"],
            "--counting-basis",
            committed["counting_basis"],
            "--note",
            committed["note"],
            *extra,
        ]
    )


def test_transcribe_refuses_a_receipt_alone_naming_the_undeterminable_cases(
    tmp_path, capsys
):
    run = _state_run(tmp_path)
    assert _transcribe(run) == 1
    err = capsys.readouterr().err
    assert "UNDETERMINED_COUNT_CLASS" in err
    assert "70 case(s)" in err
    assert "state.create.commits_revision_zero" in err
    assert not (run / "baseline.json").exists()


def test_transcribe_refuses_the_committed_unstructured_diagnostic(tmp_path, capsys):
    """runner-diagnostic/summary.json names one terminal error, not a class per case."""
    run = _state_run(tmp_path)
    shutil.copy(_STATE / "runner-diagnostic/summary.json", run / "summary.json")
    assert _transcribe(run, "--diagnostic", "summary.json") == 1
    err = capsys.readouterr().err
    assert "no per-case 'case_classes'" in err
    assert not (run / "baseline.json").exists()


def test_transcribe_reproduces_every_structural_field_of_the_state_baseline(
    tmp_path, capsys
):
    run = _state_run(tmp_path)
    diagnostic = {
        "schema": tool.DIAGNOSTIC_SCHEMA,
        "case_classes": {case: "fixture_setup_error" for case in _state_case_ids()},
    }
    (run / "diagnostic.json").write_text(json.dumps(diagnostic))
    assert _transcribe(run, "--diagnostic", "diagnostic.json") == 0
    written = json.loads((run / "baseline.json").read_text())
    committed = json.loads((_STATE / "baseline.json").read_text())
    assert {k: written[k] for k in _STRUCTURAL} == {
        k: committed[k] for k in _STRUCTURAL
    }
    assert written["diagnostic"] == {
        "path": "diagnostic.json",
        "sha256": "sha256:"
        + hashlib.sha256((run / "diagnostic.json").read_bytes()).hexdigest(),
    }
    assert written["caller_supplied"] == [
        "command",
        "counting_basis",
        "note",
        "subject",
    ]
    for field in ("command", "counting_basis", "note"):
        assert written[field] == committed[field]
    # The existing checker judges the transcription, unchanged.
    capsys.readouterr()
    code, out, _ = tool.evaluate(run / "baseline.json")
    assert code == 0
    assert out.startswith("STRUCTURE: PASS")


def test_transcribe_maps_only_determined_verdicts_without_a_diagnostic(tmp_path):
    receipt = json.loads((_STATE / "conformance-receipt.json").read_text())
    obligations = receipt["observation_or_outcome"]["obligations"]
    for obligation in obligations:
        for case in obligation.get("cases") or []:
            case["verdict"] = "pass" if case["case_id"] < "state.m" else "fail"
    assert tool.case_counts(receipt, None) == (
        {
            **{k: 0 for k in tool.COUNT_KEYS},
            "valid_pass": sum(1 for c in _state_case_ids() if c < "state.m"),
            "assertion_failure": sum(1 for c in _state_case_ids() if c >= "state.m"),
        },
        len(_state_case_ids()),
    )


def test_transcribe_refuses_a_case_with_conflicting_verdicts():
    receipt = json.loads((_STATE / "conformance-receipt.json").read_text())
    obligations = [
        o for o in receipt["observation_or_outcome"]["obligations"] if o.get("cases")
    ]
    case_id = obligations[0]["cases"][0]["case_id"]
    seen = 0
    for obligation in obligations:
        for case in obligation["cases"]:
            if case["case_id"] == case_id:
                case["verdict"] = "pass" if seen == 0 else "fail"
                seen += 1
    assert seen > 1
    with pytest.raises(tool.TranscriptionRefused, match="conflicting verdicts"):
        tool.case_counts(receipt, None)


def test_transcribe_refuses_a_diagnostic_class_outside_count_keys():
    receipt = json.loads((_STATE / "conformance-receipt.json").read_text())
    classes = {case: "fixture_setup_error" for case in _state_case_ids()}
    classes[_state_case_ids()[0]] = "flaky"
    with pytest.raises(tool.TranscriptionRefused, match="outside COUNT_KEYS"):
        tool.case_counts(receipt, classes)


def _state_diagnostic(run: Path) -> None:
    (run / "diagnostic.json").write_text(
        json.dumps(
            {
                "schema": tool.DIAGNOSTIC_SCHEMA,
                "case_classes": {c: "fixture_setup_error" for c in _state_case_ids()},
            }
        )
    )


def test_transcribe_refuses_a_suite_ir_the_receipt_did_not_execute(tmp_path, capsys):
    """Codex P1 (#108): the supplied fixture IR must be the one the receipt is bound to."""
    run = _state_run(tmp_path)
    _state_diagnostic(run)
    ir_path = run / "closure/fixture-ir.json"
    ir = json.loads(ir_path.read_text())
    other = "sha256:" + "0" * 64
    ir["subject"]["closure_digest"] = other
    ir["provenance"]["closure_digest"] = other
    ir_path.write_text(json.dumps(ir))
    assert _transcribe(run, "--diagnostic", "diagnostic.json") == 1
    err = capsys.readouterr().err
    assert "SUITE_IR_MISMATCH" in err
    assert not (run / "baseline.json").exists()


def test_a_refused_transcription_leaves_an_existing_baseline_intact(tmp_path):
    """Codex P2 (#108): a refusal never overwrites or deletes evidence already on disk."""
    run = _state_run(tmp_path)
    _state_diagnostic(run)
    existing = b'{"existing": "baseline"}\n'
    (run / "baseline.json").write_bytes(existing)
    receipt = json.loads((run / "venv-receipt.json").read_text())
    for row in receipt["installed"]:
        if row.get("name") == "constellation-node-sdk":
            row["commit"] = "f" * 40
    (run / "venv-receipt.json").write_text(json.dumps(receipt))
    assert _transcribe(run, "--diagnostic", "diagnostic.json") == 1
    assert (run / "baseline.json").read_bytes() == existing
    assert sorted(p.name for p in run.iterdir()) == sorted(
        [
            "baseline.json",
            "closure",
            "conformance-receipt.json",
            "diagnostic.json",
            "venv-receipt.json",
        ]
    )
