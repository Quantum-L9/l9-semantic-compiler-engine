"""pytest/v2 suite rendering, run end to end on the F1 candidate positive corpus.

The system under test is a small counter written in this test (the corpus is synthetic and names no
real product). The rendered suite runs in a subprocess with entry-point plugins disabled; its
outcome record, not the pytest exit status, is the per-case result.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from test_f1_corpus import HARNESS_SURFACE
from test_fixture_ir import POSITIVE as FIXTURE_IR

from l9_semantic_compiler.passes.pytest_suite import (
    CASES_FILE,
    CONFTEST,
    EVAL_MODULE,
    TEST_MODULE,
    render_pytest_suite,
)

COUNTER_DRIVER = """
import hashlib, threading

RECEIPT, VALUE, PROBLEM = "urn:example:CounterReceipt:1", "urn:example:CounterValue:1", "urn:example:CounterProblem:1"
MUTATION = {"counter.create", "counter.increment"}


class Counter:
    BROKEN = False

    def __init__(self):
        self.lock = threading.Lock()
        self.fresh_subject()

    def fresh_subject(self):
        self.state, self.ops, self.receipts, self.erased, self.fault, self.allow = {}, {}, [], set(), None, None

    def _receipt(self, counter_id, op):
        receipt = {"status": "committed", "receipt_id": f"r{len(self.receipts) + 1}", "revision": self.state[counter_id]["revision"], "operation_id": op}
        self.receipts.append(receipt)
        self.ops[op] = receipt
        return receipt

    def interface_action(self, action, request, context):
        assert "context" not in request
        with self.lock:
            if self.allow is not None and action not in self.allow:
                return {"status": "refused", "code": "FORBIDDEN"}
            op = request.get("operation_id")
            if op in self.ops and action in MUTATION:
                return dict(self.ops[op])
            cid = request["counter_id"]
            if action == "counter.get":
                state = self.state[cid]
                return {"value": state["value"], "revision": state["revision"]}
            if action == "counter.create":
                if cid in self.state or cid in self.erased:
                    return {"status": "refused", "code": "EXISTS"}
                self.state[cid] = {"value": 0, "revision": 0}
                receipt = self._receipt(cid, op)
                if self.fault == "after":
                    self.fault = None
                    return {"status": "error", "code": "OUTCOME_UNKNOWN"}
                return receipt
            if action == "counter.increment":
                state = self.state[cid]
                if request["expected_revision"] != state["revision"]:
                    return {"status": "conflict"}
                state["value"] += 1 if not self.BROKEN else 2
                state["revision"] += 1
                return self._receipt(cid, op)
        raise AssertionError(action)

    def result_contract(self, operation, result):
        if operation == "urn:example:harness:receipt-count":
            return "urn:example:harness:ReceiptCount:1"
        if operation == "urn:example:harness:retention-erase":
            return "urn:example:harness:EraseReceipt:1"
        if isinstance(result, dict) and result.get("status") == "error":
            return PROBLEM
        return VALUE if operation == "counter.get" else RECEIPT

    def port_fixture(self, contract_ref, request):
        return {"admitted": True, **request}

    def harness_control(self, ref, request):
        if ref.endswith("store-fault"):
            self.fault = request["after_effect"]
            return {}
        if ref.endswith("authz-policy"):
            self.allow = set(request["allow"])
            return {}
        if ref.endswith("retention-erase"):
            cid = request["counter_id"]
            digest = hashlib.sha256(repr(self.state.pop(cid)).encode()).hexdigest()
            self.erased.add(cid)
            return {"state_digest": digest}
        raise AssertionError(ref)

    def harness_observation(self, ref, request):
        return {"count": sum(1 for r in self.receipts if r["operation_id"] == request["operation_id"])}


def counter():
    return Counter()


def broken():
    Counter.BROKEN = True
    return Counter()


class BadClose(Counter):
    def close(self):
        raise RuntimeError("close failed")


def bad_close():
    return BadClose()
"""


def _run(
    tmp_path: Path,
    files: dict[str, bytes],
    driver: str | None,
    extra_env: dict[str, str] | None = None,
) -> dict[str, str]:
    suite = tmp_path / "suite"
    suite.mkdir()
    for name, content in files.items():
        (suite / name).write_bytes(content)
    (tmp_path / "drivers").mkdir()
    (tmp_path / "drivers" / "counter_driver.py").write_text(COUNTER_DRIVER)
    outcomes = tmp_path / "outcomes.json"
    env = {
        **os.environ,
        "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
        "PYTHONPATH": str(tmp_path / "drivers"),
        "L9_CONFORMANCE_OUTCOMES": str(outcomes),
        **(extra_env or {}),
    }
    env.pop("L9_CONFORMANCE_DRIVER", None)
    if driver is not None:
        env["L9_CONFORMANCE_DRIVER"] = driver
    subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", str(suite)],
        cwd=suite,
        env=env,
        capture_output=True,
        check=False,
    )
    return json.loads(outcomes.read_text())


@pytest.fixture(scope="module")
def suite_files() -> dict[str, bytes]:
    return render_pytest_suite(FIXTURE_IR, HARNESS_SURFACE)


def test_rendering_is_deterministic_and_complete(suite_files):
    assert set(suite_files) == {EVAL_MODULE, CASES_FILE, CONFTEST, TEST_MODULE}
    assert render_pytest_suite(FIXTURE_IR, HARNESS_SURFACE) == suite_files
    tests = suite_files[TEST_MODULE].decode()
    for case in FIXTURE_IR["fixture_cases"]:
        assert f"_check({case['id']!r}, l9_run)" in tests


def test_rendered_suite_runs_the_corpus_and_never_passes_an_unresolved_case(
    tmp_path, suite_files
):
    outcomes = _run(tmp_path, suite_files, "counter_driver:counter")
    assert outcomes == {
        "ambiguous_commit_reconciles": "pass",
        "concurrent_increments_one_commit": "pass",
        "create_starts_at_zero": "pass",
        "erased_identity_not_reused": "pass",
        "exact_retry_returns_original": "pass",
        "lease_expiry_reassigns": "unresolved",
    }


def test_a_wrong_system_under_test_fails(tmp_path, suite_files):
    outcomes = _run(tmp_path, suite_files, "counter_driver:broken")
    assert outcomes["concurrent_increments_one_commit"] == "fail"
    assert outcomes["create_starts_at_zero"] == "pass"


def test_a_failure_stays_a_failure_under_python_optimize(tmp_path, suite_files):
    """T5-C: PYTHONOPTIMIZE strips a plain `assert`; the fail path is an explicit raise.

    pytest's assertion rewriting would mask the hazard, so it is turned off (--assert=plain), as a
    runner or plugin configuration could do.
    """
    outcomes = _run(
        tmp_path,
        suite_files,
        "counter_driver:broken",
        {"PYTHONOPTIMIZE": "2", "PYTEST_ADDOPTS": "--assert=plain"},
    )
    assert outcomes["concurrent_increments_one_commit"] == "fail"
    assert outcomes["create_starts_at_zero"] == "pass"


def test_a_failing_driver_teardown_makes_the_case_an_error(tmp_path, suite_files):
    """T5-H: an error in driver.close() turns the case's outcome into error."""
    outcomes = _run(tmp_path, suite_files, "counter_driver:bad_close")
    assert outcomes["lease_expiry_reassigns"] == "unresolved"
    assert {o for c, o in outcomes.items() if c != "lease_expiry_reassigns"} == {
        "error"
    }


def test_case_ids_map_to_ascii_identifiers_and_must_stay_distinct():
    """T5-I: non-ASCII never reaches the module; distinctness is checked after mapping."""
    from l9_semantic_compiler.passes.pytest_suite import _identifier

    assert _identifier("caf\u00e9.case-1") == "test_caf__case_1"
    assert _identifier("\uff11\u0131") == "test___"
    ir = json.loads(json.dumps(FIXTURE_IR))
    ir["fixture_cases"][0]["id"] = "a\u00e9"
    ir["fixture_cases"][1]["id"] = "a\u00e8"
    with pytest.raises(ValueError, match="distinct test function names"):
        render_pytest_suite(ir, HARNESS_SURFACE)


def test_without_a_driver_every_executable_case_is_an_error(tmp_path, suite_files):
    outcomes = _run(tmp_path, suite_files, None)
    assert outcomes["lease_expiry_reassigns"] == "unresolved"
    assert {o for c, o in outcomes.items() if c != "lease_expiry_reassigns"} == {
        "error"
    }


def test_a_precondition_that_does_not_hold_is_an_error_not_a_failure(tmp_path):
    ir = json.loads(json.dumps(FIXTURE_IR))
    ir["fixture_cases"][1]["given"]["steps"][0]["precondition"] = {"status": "conflict"}
    outcomes = _run(
        tmp_path, render_pytest_suite(ir, HARNESS_SURFACE), "counter_driver:counter"
    )
    assert outcomes["exact_retry_returns_original"] == "error"


def test_rendered_evaluator_is_the_compiler_evaluator(tmp_path, suite_files):
    module = tmp_path / "evalcopy"
    module.mkdir()
    (module / EVAL_MODULE).write_bytes(suite_files[EVAL_MODULE])
    sys.path.insert(0, str(module))
    try:
        import l9_conformance_eval as rendered  # type: ignore[import-not-found]
    finally:
        sys.path.remove(str(module))
    from test_f1_corpus import EVALUATIONS

    for case in EVALUATIONS:
        if "precondition" in case:
            got = rendered.evaluate_precondition(case["precondition"], case["result"])
        else:
            got = rendered.evaluate_assertion(
                case["assertion"], case.get("recorded") or {}, case.get("group")
            )
        assert got == case["expected_outcome"], case["id"]


def test_external_runner_and_rehearsal_verdicts(tmp_path, suite_files):
    """tools/run_conformance_suite.py executes outside the compiler; apply_outcomes folds verdicts."""
    import importlib.util

    from l9_semantic_compiler.passes.conformance_ir import derive_conformance_ir
    from l9_semantic_compiler.passes.driver_factory import resolve_driver_factory
    from l9_semantic_compiler.product.rehearsal import (
        REHEARSAL_FAILED,
        apply_outcomes,
    )

    spec = importlib.util.spec_from_file_location(
        "run_conformance_suite",
        Path(__file__).parents[1] / "tools" / "run_conformance_suite.py",
    )
    runner = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
    spec.loader.exec_module(runner)  # type: ignore[union-attr]
    suite_dir = tmp_path / "suite"
    suite_dir.mkdir()
    for name, content in suite_files.items():
        (suite_dir / name).write_bytes(content)
    # A synthetic product whose driver factory lies under its declared conformance harness root.
    product = tmp_path / "product"
    (product / "src" / "counter_harness").mkdir(parents=True)
    (product / "src" / "counter_harness" / "counter_driver.py").write_text(
        COUNTER_DRIVER
    )
    repository = {
        "packaging": {"build_system": {"package_dir": {"": "src"}}},
        "repository_structure": {"conformance_harness_roots": ["src/counter_harness/"]},
    }
    factory, refusals = resolve_driver_factory(
        "counter_harness.counter_driver:counter", repository, product
    )
    assert refusals == [] and factory is not None
    outcomes, reason = runner.run_suite(suite_dir, product, factory, 120)
    assert reason == "" and outcomes["create_starts_at_zero"] == "pass"

    # The runner re-verifies the checked bytes: a module changed after the check never runs.
    (product / "src" / "counter_harness" / "counter_driver.py").write_text(
        COUNTER_DRIVER + "\n# changed\n"
    )
    assert runner.run_suite(suite_dir, product, factory, 120) == (
        None,
        "driver module src/counter_harness/counter_driver.py differs from the checked digest",
    )

    conformance_ir = derive_conformance_ir(
        FIXTURE_IR,
        authority_revision="Quantum-L9/.github@" + "0" * 40,
        compiler_version="t",
    )
    record = {
        "status": REHEARSAL_FAILED,
        "stages": {},
        "refusals": [],
        "digests": {},
        "artifacts": {"conformance_ir": conformance_ir},
    }
    folded = apply_outcomes(record, outcomes)
    verdicts = folded["stages"]["execution"]["verdicts"]
    # The corpus carries a static_inspection law and an unresolved case: never pass, so never passed.
    assert (
        verdicts["obl.urn-example-law-counter-store-is-the-only-writer"] == "unresolved"
    )
    assert verdicts["obl.urn-example-law-lease-expiry"] == "unresolved"
    assert verdicts["obl.urn-example-law-revision-compare-and-set"] == "pass"
    assert folded["status"] == REHEARSAL_FAILED

    timed_out = apply_outcomes(
        {**record, "refusals": [], "stages": {}},
        None,
        "the suite exceeded the 1s timeout",
    )
    assert [r["code"] for r in timed_out["refusals"]] == ["suite_did_not_complete"]


def test_an_empty_obligation_set_never_passes_the_rehearsal():
    """T5-D: apply_outcomes over zero obligations is rehearsal_failed."""
    from l9_semantic_compiler.product.rehearsal import REHEARSAL_FAILED, apply_outcomes

    record = {
        "status": REHEARSAL_FAILED,
        "stages": {},
        "refusals": [],
        "digests": {},
        "artifacts": {"conformance_ir": {"obligations": []}},
    }
    assert apply_outcomes(record, {})["status"] == REHEARSAL_FAILED
