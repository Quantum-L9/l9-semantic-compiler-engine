"""pytest/v2 rendering of a validated ``l9.fixture-ir/v1`` (binding ``pytest/v2``, F1 candidate v3.40.0).

The binding declares the mapping; it never lowers. The rendered suite is data plus one runner:

* ``l9_conformance_eval.py`` -- the compiler's own evaluator functions, copied by source from
  :mod:`.fixture_ir` so the suite and the validator can never disagree;
* ``l9_conformance_cases.json`` -- the fixture cases, the declared harness refs and the per-case
  disposition, canonical JSON;
* ``conftest.py`` -- the system-under-test driver fixture and the outcome record;
* ``test_l9_conformance.py`` -- one test function per fixture case.

Semantics of the binding, as rendered:

* given steps run in a fixture, so a precondition that does not hold is a pytest *error*, never an
  assertion failure; assertions run in the test body;
* a parallel when group is issued concurrently, without ordering guarantee;
* ``$from`` / ``$observed`` resolve from recorded step results only;
* a context is passed to the driver as the Gate invocation context, never inside the request;
* ``result_contract_is`` compares the contract the driver reports for the target's recorded result;
* harness controls and observations are refused unless declared by the product harness surface;
* an unresolved case renders as a test that raises ``L9Unresolved``: never a pass, never a skip;
* only an ``AssertionError`` in the test body is ``fail`` (raised explicitly, so ``python -O`` cannot
  drop it); any other exception, and a failing teardown, is ``error``;
* the outcome of every case (``pass`` / ``fail`` / ``error`` / ``unresolved``) is written to
  ``L9_CONFORMANCE_OUTCOMES`` (JSON) by the conftest; the pytest exit status is not the verdict.

The driver is the one runtime input the suite does not carry: ``L9_CONFORMANCE_DRIVER`` names
``module:factory``. A driver provides ``fresh_subject()``, ``interface_action(action_ref, request,
context)``, ``port_fixture(contract_ref, request)``, ``harness_control(ref, request)``,
``harness_observation(ref, request)``, ``result_contract(operation, result)`` and optional ``close()``. Without it every executable case is an error. Entry-point plugins are disabled
by the caller (``PYTEST_DISABLE_PLUGIN_AUTOLOAD=1``); the suite needs none.
"""

from __future__ import annotations

import inspect
import json
from collections.abc import Mapping
from typing import Any

from . import fixture_ir as _evaluator

SUITE_BINDING = "pytest/v2"
EVAL_MODULE = "l9_conformance_eval.py"
CASES_FILE = "l9_conformance_cases.json"
CONFTEST = "conftest.py"
TEST_MODULE = "test_l9_conformance.py"

# The evaluator surface the suite needs, in dependency order; copied verbatim by source.
_EVAL_FUNCTIONS = (
    "value_references",
    "resolve_path",
    "count_where_operand_problem",
    "_scalar",
    "_clause_holds",
    "evaluate_count_where",
    "evaluate_precondition",
    "evaluate_assertion",
)

_EVAL_HEADER = '''"""Rendered by l9-semantic-compiler (pytest/v2): evaluator copied from passes/fixture_ir.py."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

OPERAND_FREE = frozenset({"is_null", "is_present", "is_absent"})
_MISSING = object()
_CLAUSE_PREDICATES = frozenset(
    {"equals", "not_equals", "includes", "excludes", "greater_than", "less_than"}
) | OPERAND_FREE
'''

_CONFTEST = '''"""Rendered by l9-semantic-compiler (pytest/v2). Driver fixture and outcome record."""

from __future__ import annotations

import importlib
import json
import os

import pytest

_OUTCOMES: dict[str, str] = {}


class SetupError(Exception):
    """A given step precondition that does not hold: an error of the case, never a failure."""


class L9Unresolved(Exception):
    """An unresolved case: reported, never passed and never skipped."""


class L9EvaluationError(Exception):
    """An assertion that evaluated to error (for example an absent relational path)."""


@pytest.fixture
def l9_driver():
    spec = os.environ.get("L9_CONFORMANCE_DRIVER", "")
    module, _, factory = spec.partition(":")
    if not module or not factory:
        raise SetupError("no conformance driver: set L9_CONFORMANCE_DRIVER=module:factory")
    driver = getattr(importlib.import_module(module), factory)()
    yield driver
    close = getattr(driver, "close", None)
    if close is not None:
        close()


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    report = outcome.get_result()
    case = getattr(item.function, "l9_case", None)
    if case is None:
        return
    if report.when == "setup" and report.failed:
        _OUTCOMES[case] = "error"
    elif report.when == "call":
        if report.passed:
            _OUTCOMES[case] = "pass"
        elif call.excinfo is not None and call.excinfo.errisinstance(L9Unresolved):
            _OUTCOMES[case] = "unresolved"
        elif call.excinfo is not None and call.excinfo.errisinstance(AssertionError):
            _OUTCOMES[case] = "fail"
        else:
            _OUTCOMES[case] = "error"
    elif report.when == "teardown" and report.failed:
        # A failing teardown (driver.close()) makes the case an error, whatever the call reported.
        _OUTCOMES[case] = "error"


def pytest_sessionfinish(session, exitstatus):
    path = os.environ.get("L9_CONFORMANCE_OUTCOMES")
    if path:
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(_OUTCOMES, handle, sort_keys=True, indent=1)
'''

_TEST_HEADER = '''"""Rendered by l9-semantic-compiler (pytest/v2): one test function per fixture case."""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from conftest import L9EvaluationError, L9Unresolved, SetupError
from l9_conformance_eval import evaluate_assertion, evaluate_precondition, resolve_path, _MISSING

_DATA = json.loads((Path(__file__).parent / "l9_conformance_cases.json").read_text(encoding="utf-8"))
_CASES = {case["id"]: case for case in _DATA["cases"]}
_CONTROLS = set(_DATA["harness_controls"])
_OBSERVATIONS = set(_DATA["harness_observations"])


def _resolve(value, recorded):
    """Replace every {"$from": {step, path}} with the recorded value; absent is a setup error."""
    if isinstance(value, dict):
        if len(value) == 1 and next(iter(value)) == "$from":
            ref = value["$from"]
            source = recorded.get(ref.get("step"), _MISSING)
            found = _MISSING if source is _MISSING else resolve_path(source, ref.get("path", ""))
            if found is _MISSING:
                raise SetupError(f"$from {ref!r} names no recorded value")
            return found
        return {key: _resolve(child, recorded) for key, child in value.items()}
    if isinstance(value, list):
        return [_resolve(child, recorded) for child in value]
    return value


def _call(driver, operation, request, context, contracts, step_id):
    result = driver.interface_action(operation, request, context)
    contracts[step_id] = driver.result_contract(operation, result)
    return result


def _given(driver, case, recorded, contracts):
    for step in case["given"]["steps"]:
        request = _resolve(step.get("request"), recorded)
        kind = step["kind"]
        if kind == "interface_action":
            result = _call(driver, step["operation"], request, step.get("context"), contracts, step["id"])
        elif kind == "port_fixture":
            result = driver.port_fixture(step["operation"], request)
        elif kind == "harness_control":
            if step["operation"] not in _CONTROLS:
                raise SetupError(f"undeclared harness control {step['operation']}")
            result = driver.harness_control(step["operation"], request)
            contracts[step["id"]] = driver.result_contract(step["operation"], result)
        else:
            raise SetupError(f"unknown given step kind {kind}")
        recorded[step["id"]] = result
        if "precondition" in step and evaluate_precondition(step["precondition"], result) != "hold":
            raise SetupError(f"precondition of {step['id']} does not hold")


def _when(driver, case, recorded, contracts):
    when = case["when"]
    if when["mode"] == "single":
        steps = [{"id": "when", "operation": when["operation"], "request": when["request"], **({"context": when["context"]} if "context" in when else {})}]
    else:
        steps = when["steps"]

    def issue(step, visible):
        return _call(driver, step["operation"], _resolve(step.get("request"), visible), step.get("context"), contracts, step["id"])

    if when["mode"] == "parallel":
        visible = dict(recorded)
        with ThreadPoolExecutor(max_workers=len(steps)) as pool:
            futures = {step["id"]: pool.submit(issue, step, visible) for step in steps}
        for step_id, future in futures.items():
            recorded[step_id] = future.result()
    else:
        for step in steps:
            recorded[step["id"]] = issue(step, recorded)
    return [recorded[step["id"]] for step in steps]


def _observe(driver, case, recorded, contracts):
    for obs in case["expect"]["observations"]:
        request = _resolve(obs.get("request"), recorded)
        if obs["kind"] == "interface_action":
            recorded[obs["id"]] = _call(driver, obs["operation"], request, obs.get("context"), contracts, obs["id"])
        elif obs["operation"] in _OBSERVATIONS:
            recorded[obs["id"]] = driver.harness_observation(obs["operation"], request)
            contracts[obs["id"]] = driver.result_contract(obs["operation"], recorded[obs["id"]])
        else:
            raise SetupError(f"undeclared harness observation {obs['operation']}")


@pytest.fixture
def l9_run(request):
    case = _CASES[request.function.l9_case]
    if case["disposition"] != "executable":
        return None
    driver = request.getfixturevalue("l9_driver")
    driver.fresh_subject()
    recorded, contracts = {}, {}
    _given(driver, case, recorded, contracts)
    group = _when(driver, case, recorded, contracts)
    _observe(driver, case, recorded, contracts)
    return recorded, group, contracts


def _check(case_id, run):
    case = _CASES[case_id]
    if case["disposition"] != "executable":
        raise L9Unresolved(f"{case_id}: {case.get('blocked_by')}")
    recorded, group, contracts = run
    outcomes = {}
    for assertion in case["expect"]["assertions"]:
        if assertion["predicate"] == "result_contract_is":
            ref = assertion["target"].get("ref")
            if assertion["target"]["kind"] == "group" or ref not in contracts:
                result = "error"
            else:
                result = "pass" if contracts[ref] == assertion["operand"] else "fail"
        else:
            result = evaluate_assertion(assertion, recorded, group)
        outcomes[assertion["id"]] = result
    if "error" in outcomes.values():
        raise L9EvaluationError(f"{case_id}: {outcomes}")
    # Explicit raise, never `assert`: python -O / PYTHONOPTIMIZE must not turn a fail into a pass.
    if any(o != "pass" for o in outcomes.values()):
        raise AssertionError(outcomes)


def _case(case_id):
    def mark(function):
        function.l9_case = case_id
        return function

    return mark
'''


def _evaluator_source() -> str:
    parts = [_EVAL_HEADER]
    for name in _EVAL_FUNCTIONS:
        parts.append("\n\n" + inspect.getsource(getattr(_evaluator, name)))
    return "".join(parts)


def _identifier(case_id: str) -> str:
    # ASCII [A-Za-z0-9_] only: a non-ASCII id can neither break the module nor collide under NFKC.
    cleaned = "".join(
        ch if ch.isascii() and (ch.isalnum() or ch == "_") else "_" for ch in case_id
    )
    return f"test_{cleaned}"


def render_pytest_suite(
    fixture_ir: Mapping[str, Any], harness_surface: Mapping[str, Any] | None
) -> dict[str, bytes]:
    """The pytest/v2 suite files for one validated fixture IR (path -> bytes, deterministic)."""
    surface = harness_surface or {}
    data = {
        "binding": SUITE_BINDING,
        "product_ref": fixture_ir["subject"]["product_ref"],
        "closure_digest": fixture_ir["subject"]["closure_digest"],
        "harness_controls": sorted(
            c["control_ref"] for c in surface.get("harness_controls") or []
        ),
        "harness_observations": sorted(
            o["observation_ref"] for o in surface.get("harness_observations") or []
        ),
        "cases": list(fixture_ir["fixture_cases"]),
    }
    names = [_identifier(c["id"]) for c in fixture_ir["fixture_cases"]]
    if len(names) != len(set(names)):
        raise ValueError("fixture case ids do not map to distinct test function names")
    tests = [_TEST_HEADER]
    for case, name in zip(fixture_ir["fixture_cases"], names, strict=True):
        tests.append(
            f"\n\n@_case({case['id']!r})\ndef {name}(l9_run):\n    _check({case['id']!r}, l9_run)\n"
        )
    return {
        EVAL_MODULE: _evaluator_source().encode(),
        CASES_FILE: (json.dumps(data, sort_keys=True, indent=1) + "\n").encode(),
        CONFTEST: _CONFTEST.encode(),
        TEST_MODULE: "".join(tests).encode(),
    }
