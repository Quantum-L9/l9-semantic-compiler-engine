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
  ``L9_CONFORMANCE_OUTCOMES`` (JSON) by the conftest; the pytest exit status is not the verdict;
* when ``L9_CONFORMANCE_RUN`` names a path, the conftest also writes the run record there: the same
  outcomes plus the subject the run exercised (``subject``, ``subject_status``,
  ``qualification``). The outcome record itself is unchanged.

The driver is the one runtime input the suite does not carry: ``L9_CONFORMANCE_DRIVER`` names
``module:factory``. A driver provides ``fresh_subject()``, ``interface_action(action_ref, request,
context)``, ``port_fixture(contract_ref, request)``, ``harness_control(ref, request)``,
``harness_observation(ref, request)``, ``result_contract(operation, result)`` and optional ``close()``. Without it every executable case is an error. Entry-point plugins are disabled
by the caller (``PYTEST_DISABLE_PLUGIN_AUTOLOAD=1``); the suite needs none.

A driver may also provide ``subject_identity()``, returning exactly ``subject_ref`` and
``subject_kind`` (non-empty strings) and ``provider`` and ``provider_server_version`` (non-empty
strings or ``None``). The values are the driver's own report; the compiler defines no
vocabulary for them and infers nothing. The run record's ``subject_status`` is ``identified`` only
when every executable case's driver reported the same well-formed identity; a driver that reports
none is ``absent``, one that raises or reports a different shape is ``malformed``, and identities
that differ between cases are ``inconsistent``. Anything but ``identified`` is
``qualification: unqualified``.

The run record is evidence only and qualifies nothing. ``subject_identified`` names the subject and
nothing more; it is not runtime qualification, and runtime qualification is the consumer's
responsibility. No compiler path enforces a non-live-subject rule on a run record today:
``passes/provider_compatibility.py`` holds such a rule but no executed compiler path imports it.
"""

from __future__ import annotations

import ast
import inspect
import json
from collections.abc import Mapping, Sequence
from typing import Any

from . import fixture_ir as _evaluator

SUITE_BINDING = "pytest/v2"
EVAL_MODULE = "l9_conformance_eval.py"
CASES_FILE = "l9_conformance_cases.json"
CONFTEST = "conftest.py"
TEST_MODULE = "test_l9_conformance.py"
# The run record's location: set by the caller, written by the rendered conftest.
RUN_RECORD_ENV = "L9_CONFORMANCE_RUN"
SUBJECT_IDENTIFIED = "subject_identified"


def runtime_receipt_subject(run_record: Mapping[str, Any]) -> dict[str, Any] | None:
    """The receipt coordinates a run record can supply, or None when its subject is not identified.

    Only an identified subject is ever offered; an unqualified run supplies nothing. This is a
    consumer convenience and decides nothing: whether the subject qualifies as runtime evidence is
    the consumer's responsibility, and no compiler path judges it.
    """
    if run_record.get("qualification") != SUBJECT_IDENTIFIED:
        return None
    subject = run_record.get("subject")
    if not isinstance(subject, Mapping):
        return None
    return {
        "subject_kind": subject.get("subject_kind"),
        "provider_server_version": subject.get("provider_server_version"),
    }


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

_CONFTEST = '''"""Rendered by l9-semantic-compiler (pytest/v2). Driver fixture, outcome record and run record."""

from __future__ import annotations

import importlib
import json
import os

import pytest

_OUTCOMES: dict[str, str] = {}
# Per executable case: the identity the driver reported, or "absent" / "malformed".
_SUBJECTS: dict[str, object] = {}
_IDENTITY_KEYS = ("subject_ref", "subject_kind", "provider", "provider_server_version")
_REQUIRED_IDENTITY_KEYS = ("subject_ref", "subject_kind")


class SetupError(Exception):
    """A given step precondition that does not hold: an error of the case, never a failure."""


class L9Unresolved(Exception):
    """An unresolved case: reported, never passed and never skipped."""


class L9EvaluationError(Exception):
    """An assertion that evaluated to error (for example an absent relational path)."""


def _subject_identity(driver):
    """The driver's reported subject identity, or "absent" / "malformed"; never inferred."""
    report = getattr(driver, "subject_identity", None)
    if report is None:
        return "absent"
    try:
        identity = report()
    except Exception:
        return "malformed"
    if not isinstance(identity, dict) or set(identity) != set(_IDENTITY_KEYS):
        return "malformed"
    for key in _IDENTITY_KEYS:
        value = identity[key]
        if key in _REQUIRED_IDENTITY_KEYS:
            if not isinstance(value, str) or not value:
                return "malformed"
        elif value is not None and (not isinstance(value, str) or not value):
            return "malformed"
    return {key: identity[key] for key in _IDENTITY_KEYS}


@pytest.fixture
def l9_driver(request):
    case = getattr(request.function, "l9_case", None)
    if case is not None:
        # Absent until the driver exists and reports: a case whose driver never comes up has no identity.
        _SUBJECTS[case] = "absent"
    spec = os.environ.get("L9_CONFORMANCE_DRIVER", "")
    module, _, factory = spec.partition(":")
    if not module or not factory:
        raise SetupError("no conformance driver: set L9_CONFORMANCE_DRIVER=module:factory")
    driver = getattr(importlib.import_module(module), factory)()
    if case is not None:
        _SUBJECTS[case] = _subject_identity(driver)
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


def _run_subject():
    """The run's subject and its status: identified only when every case reported the same one."""
    # One entry per case that requested the driver, recorded before the driver is constructed.
    reported = list(_SUBJECTS.values())
    if any(value == "malformed" for value in reported):
        return None, "malformed"
    if not reported or any(value == "absent" for value in reported):
        return None, "absent"
    distinct = {json.dumps(value, sort_keys=True) for value in reported}
    if len(distinct) != 1:
        return None, "inconsistent"
    return reported[0], "identified"


def pytest_sessionfinish(session, exitstatus):
    path = os.environ.get("L9_CONFORMANCE_OUTCOMES")
    if path:
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(_OUTCOMES, handle, sort_keys=True, indent=1)
    run_path = os.environ.get("L9_CONFORMANCE_RUN")
    if run_path:
        subject, status = _run_subject()
        record = {
            "binding": "pytest/v2",
            "outcomes": dict(sorted(_OUTCOMES.items())),
            "subject": subject,
            "subject_status": status,
            # Evidence only: names the subject and never claims runtime qualification, which is
            # the consumer's responsibility.
            "qualification": "subject_identified" if status == "identified" else "unqualified",
        }
        with open(run_path, "w", encoding="utf-8") as handle:
            json.dump(record, handle, sort_keys=True, indent=1)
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


class SuiteUntraceable(ValueError):
    """A test function cannot be traced to exactly one fixture case; ``reason`` names why."""

    def __init__(self, reason: str, detail: str) -> None:
        super().__init__(f"{reason}: {detail}")
        self.reason = reason
        self.detail = detail


def _traceable_case_ids(cases: Sequence[Any]) -> list[str]:
    """The case id of every case, in order; refuse a case that cannot carry a traceable id."""
    ids: list[str] = []
    for position, case in enumerate(cases):
        case_id = case.get("id") if isinstance(case, Mapping) else None
        if not isinstance(case_id, str) or not case_id:
            raise SuiteUntraceable(
                "case_without_id", f"fixture_cases[{position}] carries no string id"
            )
        if case_id in ids:
            raise SuiteUntraceable(
                "duplicate_case_id", f"{case_id!r} would name two test functions"
            )
        ids.append(case_id)
    return ids


def render_pytest_suite(
    fixture_ir: Mapping[str, Any], harness_surface: Mapping[str, Any] | None
) -> dict[str, bytes]:
    """The pytest/v2 suite files for one validated fixture IR (path -> bytes, deterministic).

    Every test function is bound to its case id by ``@_case(...)``; a case without a string id, or
    a repeated id, is refused (:class:`SuiteUntraceable`) rather than rendered untraceable.
    """
    _traceable_case_ids(fixture_ir["fixture_cases"])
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


# ─────────────────────────────────────────────────────────────────────────────
# TEST-COGEN-R2 (DevPack TASK-004): trace every rendered test function to a fixture case
# ─────────────────────────────────────────────────────────────────────────────
#
# Read-only over rendered bytes: the suite is parsed (never imported or executed) and each module-level
# ``test_*`` function must be decorated by exactly one ``@_case(<literal>)`` whose id resolves to one
# fixture case of the fixture IR. A test outside the case table, a test without a case and two tests
# for one case are each reported as untraced; traced == total is the traceability gate.

TRACE_SCHEMA = "l9.generated-suite-trace/v1"


def _decorated_case(node: ast.FunctionDef) -> tuple[str | None, str | None]:
    """(case id, problem) of one function node: exactly one ``@_case(<str literal>)``."""
    found = [
        d
        for d in node.decorator_list
        if isinstance(d, ast.Call)
        and isinstance(d.func, ast.Name)
        and d.func.id == "_case"
    ]
    if len(found) != 1:
        return None, "no_case_binding" if not found else "multiple_case_bindings"
    call = found[0]
    if (
        len(call.args) != 1
        or call.keywords
        or not isinstance(call.args[0], ast.Constant)
        or not isinstance(call.args[0].value, str)
    ):
        return None, "case_binding_not_a_literal"
    return call.args[0].value, None


def suite_trace(
    suite_files: Mapping[str, bytes], fixture_ir: Mapping[str, Any]
) -> dict[str, Any]:
    """The trace of every rendered ``test_*`` to its fixture case (deterministic, no execution)."""
    case_ids = _traceable_case_ids(fixture_ir["fixture_cases"])
    known = set(case_ids)
    module = suite_files.get(TEST_MODULE)
    if module is None:
        raise SuiteUntraceable("test_module_absent", TEST_MODULE)
    tree = ast.parse(module.decode("utf-8"), filename=TEST_MODULE)
    tests: list[dict[str, Any]] = []
    claimed: dict[str, list[str]] = {}
    for node in tree.body:
        if not isinstance(node, ast.FunctionDef) or not node.name.startswith("test_"):
            continue
        case_id, problem = _decorated_case(node)
        if problem is None and case_id not in known:
            problem = "case_not_in_fixture_ir"
        if case_id is not None and problem is None:
            claimed.setdefault(case_id, []).append(node.name)
        tests.append({"test": node.name, "case_id": case_id, "problem": problem})
    for entry in tests:
        if entry["problem"] is None and len(claimed[entry["case_id"]]) > 1:
            entry["problem"] = "case_bound_to_several_tests"
    untraced = [e for e in tests if e["problem"] is not None]
    return {
        "schema": TRACE_SCHEMA,
        "binding": SUITE_BINDING,
        "closure_digest": fixture_ir["subject"]["closure_digest"],
        "total": len(tests),
        "traced": len(tests) - len(untraced),
        "case_ids": len(case_ids),
        "cases_without_test": sorted(
            known - {e["case_id"] for e in tests if e["problem"] is None}
        ),
        "tests": tests,
    }


# ─────────────────────────────────────────────────────────────────────────────
# W2-RG08: local-call (non-Gate) driver, rendered from the fixture IR
# ─────────────────────────────────────────────────────────────────────────────
#
# A product consumed in-process (for example a dependency package) declares public programmatic
# surfaces, not Gate actions. The local-call suite calls the callable bound to the case's when
# operation in-process with the declared request and evaluates the declared assertions with the
# same copied evaluator. No Gate, no transport, no network, no driver factory. A case the local
# call cannot run as declared (setup steps, observations, a group when, result_contract_is, or an
# operation with no callable binding) renders as UNRESOLVED with a named reason: never a pass and
# never a skip. The Gate suite above is unchanged. No digest basis is claimed (U-07).

LOCAL_CALL_BINDING = "local-call/v1"
LOCAL_CASES_FILE = "l9_local_call_cases.json"
LOCAL_TEST_MODULE = "test_l9_local_call.py"
LOCAL_CALL_CONVENTION = "single_mapping_argument"


class LocalCallRefused(ValueError):
    """The local-call suite cannot be rendered for this product; ``reason`` names why."""

    def __init__(self, reason: str, detail: str) -> None:
        super().__init__(f"{reason}: {detail}")
        self.reason = reason
        self.detail = detail


_LOCAL_CONFTEST = '''"""Rendered by l9-semantic-compiler (local-call/v1). Outcome record; no driver, no Gate."""

from __future__ import annotations

import json
import os

import pytest

_OUTCOMES: dict[str, str] = {}


class L9Unresolved(Exception):
    """An unresolved case: reported, never passed and never skipped."""


class L9EvaluationError(Exception):
    """An assertion that evaluated to error (for example an absent relational path)."""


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


def pytest_sessionfinish(session, exitstatus):
    path = os.environ.get("L9_CONFORMANCE_OUTCOMES")
    if path:
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(_OUTCOMES, handle, sort_keys=True, indent=1)
'''

_LOCAL_TEST_HEADER = '''"""Rendered by l9-semantic-compiler (local-call/v1): one in-process call per fixture case."""

from __future__ import annotations

import copy
import importlib
import json
from pathlib import Path

from conftest import L9EvaluationError, L9Unresolved
from l9_conformance_eval import evaluate_assertion

_DATA = json.loads((Path(__file__).parent / "l9_local_call_cases.json").read_text(encoding="utf-8"))
_CASES = {case["id"]: case for case in _DATA["cases"]}


def _callable(operation):
    module, _, name = _DATA["bindings"][operation].partition(":")
    return getattr(importlib.import_module(module), name)


def _check(case_id):
    case = _CASES[case_id]
    if case["disposition"] != "executable":
        raise L9Unresolved(f"{case_id}: {case.get('blocked_by')}")
    when = case["when"]
    # The declared request is the single mapping argument; the callable never sees the case.
    result = _callable(when["operation"])(copy.deepcopy(when["request"]))
    recorded = {"when": result}
    outcomes = {a["id"]: evaluate_assertion(a, recorded, [result]) for a in case["expect"]["assertions"]}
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


def _binding_target_ok(target: Any) -> bool:
    if not isinstance(target, str):
        return False
    module, sep, name = target.partition(":")
    return bool(sep) and all(part.isidentifier() for part in module.split(".") + [name])


def _local_blocker(case: Mapping[str, Any], bindings: Mapping[str, str]) -> str | None:
    """Why the local call cannot run *case* as declared, or None."""
    if case.get("disposition") != "executable":
        return "fixture_case_unresolved"
    when = case.get("when") or {}
    if when.get("mode") != "single" or (case.get("given") or {}).get("steps"):
        return "local_call_supports_one_single_when_without_setup"
    expect = case.get("expect") or {}
    if expect.get("observations"):
        return "local_call_has_no_observation_surface"
    for assertion in expect.get("assertions") or []:
        if assertion.get("predicate") in ("result_contract_is", "count_where"):
            return "local_call_has_no_result_contract_or_group"
        if (assertion.get("target") or {}).get("kind") != "step":
            return "local_call_asserts_only_the_when_result"
    if when.get("operation") not in bindings:
        return "local_call_binding_not_declared"
    return None


def render_local_call_suite(
    fixture_ir: Mapping[str, Any],
    *,
    public_surfaces: Sequence[Mapping[str, Any]],
    bindings: Mapping[str, str],
) -> dict[str, bytes]:
    """The local-call/v1 suite files for one fixture IR of a non-Gate product (path -> bytes).

    *public_surfaces* are the product's declared ``interfaces.public_programmatic_surfaces``; every
    when operation must be one of their ids. *bindings* maps a surface id to ``module:callable``,
    an explicit input (no declared source binds a surface to a callable; see the lane spec). A
    product that declares no public programmatic surface is refused. Deterministic.
    """
    raw_ids = [s.get("id") for s in public_surfaces or [] if isinstance(s, Mapping)]
    surface_ids = [i for i in raw_ids if isinstance(i, str) and i]
    if not surface_ids or len(surface_ids) != len(raw_ids):
        raise LocalCallRefused(
            "no_public_programmatic_surface",
            "the product declares no public programmatic surface to call in-process",
        )
    declared = set(surface_ids)
    for surface, target in sorted(bindings.items()):
        if surface not in declared:
            raise LocalCallRefused(
                "binding_names_no_public_surface",
                f"{surface!r} is not a declared public programmatic surface",
            )
        if not _binding_target_ok(target):
            raise LocalCallRefused(
                "binding_target_malformed", f"{surface!r} -> {target!r}"
            )
    cases: list[dict[str, Any]] = []
    for case in fixture_ir["fixture_cases"]:
        operation = (case.get("when") or {}).get("operation")
        if (case.get("when") or {}).get(
            "mode"
        ) == "single" and operation not in declared:
            raise LocalCallRefused(
                "operation_not_a_public_surface",
                f"case {case.get('id')!r} calls {operation!r}",
            )
        blocker = _local_blocker(case, bindings)
        rendered = dict(case)
        if blocker is not None and case.get("disposition") == "executable":
            rendered = {**case, "disposition": "unresolved", "blocked_by": [blocker]}
        cases.append(rendered)
    names = [_identifier(c["id"]) for c in cases]
    if len(names) != len(set(names)):
        raise ValueError("fixture case ids do not map to distinct test function names")
    data = {
        "binding": LOCAL_CALL_BINDING,
        "call_convention": LOCAL_CALL_CONVENTION,
        "product_ref": fixture_ir["subject"]["product_ref"],
        "public_surfaces": sorted(declared),
        "bindings": {k: bindings[k] for k in sorted(bindings)},
        "digest_basis": {"result": "unknown", "unknown_ref": "U-07"},
        "cases": cases,
    }
    tests = [_LOCAL_TEST_HEADER]
    for case, name in zip(cases, names, strict=True):
        tests.append(
            f"\n\n@_case({case['id']!r})\ndef {name}():\n    _check({case['id']!r})\n"
        )
    return {
        EVAL_MODULE: _evaluator_source().encode(),
        LOCAL_CASES_FILE: (json.dumps(data, sort_keys=True, indent=1) + "\n").encode(),
        CONFTEST: _LOCAL_CONFTEST.encode(),
        LOCAL_TEST_MODULE: "".join(tests).encode(),
    }
