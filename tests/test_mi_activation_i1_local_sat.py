"""MI-ACTIVATION I1: LocalSATBinding realizes the Stage 7 satisfiability solver (validation only).

The encoders here are test doubles that build z3 terms directly. They are not an
``l9.law-ir/v1`` schema: that schema is Lane B's Foundation candidate, and the production path
has no encoder until it is admitted (Stage 7 then stays ``unknown``/``inputs_unresolved``).
"""

from __future__ import annotations

import subprocess
import sys
import tomllib
from pathlib import Path

import pytest
import yaml

from l9_semantic_compiler.engine import local_sat
from l9_semantic_compiler.engine.errors import InvalidRequest
from l9_semantic_compiler.engine.local_sat import (
    SAT,
    SOLVER_UNKNOWN,
    UNSAT,
    Z3_PINNED_VERSION,
    LocalSATBinding,
    check_satisfiable,
    laws_validator,
    z3_module,
)
from l9_semantic_compiler.engine.solver_profile import (
    BINDING_UNADMITTED,
    FAIL,
    INPUTS_UNRESOLVED,
    PASS,
    SOLVER_INCONCLUSIVE,
    SOLVER_UNREGISTERED,
    UNKNOWN,
    resolve_solver_profile,
)
from l9_semantic_compiler.product.stage_validation import build_registry

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures" / "solver_profile"

z3 = z3_module()
needs_z3 = pytest.mark.skipif(
    z3 is None,
    reason=(
        f"z3-solver=={Z3_PINNED_VERSION} (optional extra 'solver') is not installed; "
        "test_the_solver_extra_is_installed_where_the_suite_runs fails instead of hiding it"
    ),
)


def _docs():
    return (
        yaml.safe_load((FIXTURES / "compilation_profiles.yaml").read_text()),
        yaml.safe_load((FIXTURES / "solver_catalog.yaml").read_text()),
    )


def _laws_solver():
    return resolve_solver_profile(*_docs()).for_stage("laws")


def _consistent(_law_ir, z3m):
    x = z3m.Int("x")
    b = z3m.Bool("b")
    return [x > 2, x < 5, z3m.Or(b, x == 3)]


def _contradictory(_law_ir, z3m):
    x = z3m.Int("x")
    return [x > 5, x < 3]


# --- pin ------------------------------------------------------------------------------------


def test_the_solver_extra_pins_exactly_the_bound_version():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    assert project["optional-dependencies"]["solver"] == [
        f"z3-solver=={Z3_PINNED_VERSION}"
    ]
    assert not any("z3" in dep for dep in project["dependencies"])
    requirements = (ROOT / "requirements.txt").read_text()
    block = requirements.split(f"z3-solver=={Z3_PINNED_VERSION} \\\n", 1)
    assert len(block) == 2
    hashes = [
        line
        for line in block[1].splitlines()
        if line.strip().startswith("--hash=sha256:")
    ]
    assert hashes  # hash-pinned wheels


def test_the_solver_extra_is_installed_where_the_suite_runs():
    assert z3 is not None, (
        f"z3-solver=={Z3_PINNED_VERSION} must be installed (pip install -e '.[dev,solver]')"
    )


def test_the_core_compiler_never_imports_z3():
    probe = (
        "import sys; import l9_semantic_compiler.product.compiler; "
        "import l9_semantic_compiler.product.stage_validation; "
        "print('z3' in sys.modules)"
    )
    out = subprocess.run(
        [sys.executable, "-c", probe], capture_output=True, text=True, check=True
    )
    assert out.stdout.strip() == "False"


# --- solver core ----------------------------------------------------------------------------


@needs_z3
def test_qf_bool_lia_sat_and_unsat():
    assert check_satisfiable(z3, _consistent(None, z3)).status == SAT
    assert check_satisfiable(z3, _contradictory(None, z3)).status == UNSAT


@needs_z3
def test_results_are_deterministic():
    runs = {check_satisfiable(z3, _consistent(None, z3)).status for _ in range(5)}
    assert runs == {SAT}


@needs_z3
def test_resource_limit_yields_unknown_never_a_guess():
    # Pigeonhole: 9 integers in [0, 7] pairwise distinct is unsat but costly; a tiny rlimit
    # stops the search, and the outcome must be unknown with z3's own reason.
    xs = [z3.Int(f"p{i}") for i in range(9)]
    assertions = [z3.And(x >= 0, x <= 7) for x in xs] + [z3.Distinct(*xs)]
    outcome = check_satisfiable(z3, assertions, rlimit=1)
    assert outcome.status == SOLVER_UNKNOWN
    assert outcome.reason_unknown


# --- Stage 7 validator ----------------------------------------------------------------------


def test_unadmitted_binding_judges_nothing():
    v = laws_validator(LocalSATBinding(), _consistent)(_laws_solver(), {"law_ir": {}})
    assert v.result == UNKNOWN
    assert v.unknown_reason == BINDING_UNADMITTED
    assert v.validator_or_solver_ref == _laws_solver().solver_ref


def test_missing_solver_is_unknown():
    binding = LocalSATBinding(binding_ref="candidate", admitted=True)
    v = laws_validator(binding, _consistent, z3_loader=lambda: None)(
        _laws_solver(), {"law_ir": {}}
    )
    assert v.result == UNKNOWN
    assert v.unknown_reason == SOLVER_UNREGISTERED


@needs_z3
def test_no_admitted_law_schema_is_unresolved():
    binding = LocalSATBinding(binding_ref="candidate", admitted=True)
    assert (
        laws_validator(binding)(_laws_solver(), {"law_ir": {}}).unknown_reason
        == INPUTS_UNRESOLVED
    )
    assert (
        laws_validator(binding, _consistent)(_laws_solver(), {}).unknown_reason
        == INPUTS_UNRESOLVED
    )


@needs_z3
def test_admitted_binding_decides_consistency():
    binding = LocalSATBinding(binding_ref="candidate", admitted=True)
    solver = _laws_solver()
    ok = laws_validator(binding, _consistent)(solver, {"law_ir": {}})
    assert ok.result == PASS
    assert ok.evidence["binding"]["validation_binding_only"] is True
    assert ok.evidence["binding"]["provider"]["version"] == Z3_PINNED_VERSION
    bad = laws_validator(binding, _contradictory)(solver, {"law_ir": {}})
    assert bad.result == FAIL
    assert bad.evidence["sat_result"] == UNSAT


@needs_z3
def test_inconclusive_solver_is_unknown(monkeypatch):
    binding = LocalSATBinding(binding_ref="candidate", admitted=True, rlimit=1)

    def hard(_law_ir, z3m):
        xs = [z3m.Int(f"p{i}") for i in range(9)]
        return [z3m.And(x >= 0, x <= 7) for x in xs] + [z3m.Distinct(*xs)]

    v = laws_validator(binding, hard)(_laws_solver(), {"law_ir": {}})
    assert v.result == UNKNOWN
    assert v.unknown_reason == SOLVER_INCONCLUSIVE


def test_binding_realizes_only_a_satisfiability_solver():
    ports = resolve_solver_profile(*_docs()).for_stage("ports")
    binding = LocalSATBinding(binding_ref="candidate", admitted=True)
    with pytest.raises(InvalidRequest):
        laws_validator(binding, _consistent)(ports, {"law_ir": {}})


def test_binding_is_validation_only():
    binding = LocalSATBinding(
        binding_ref="candidate", admitted=True, validation_binding_only=False
    )
    with pytest.raises(InvalidRequest):
        laws_validator(binding, _consistent)(_laws_solver(), {"law_ir": {}})


# --- registry ---------------------------------------------------------------------------------


def test_stage_7_registers_only_under_the_profile_solver_and_only_when_supplied():
    profiles, catalog = _docs()
    laws_ref = _laws_solver().solver_ref
    assert laws_ref not in build_registry(profiles, catalog).registered()
    registry = build_registry(profiles, catalog, local_sat=LocalSATBinding())
    assert laws_ref in registry.registered()
    v = registry.judge("laws", {"law_ir": {}})
    assert v.validator_or_solver_ref == laws_ref
    assert v.unknown_reason == BINDING_UNADMITTED


def test_binding_module_names_no_solver_id():
    source = Path(local_sat.__file__).read_text()
    catalog = _docs()[1]
    assert not any(s["id"] in source for s in catalog["solvers"])
