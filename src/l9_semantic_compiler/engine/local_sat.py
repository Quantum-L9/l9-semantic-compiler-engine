"""LocalSATBinding: the local pinned solver that may realize the Stage 7 satisfiability solver.

MI-ACTIVATION I1 (Founder D1=1, D2=1). The canonical profile projects a ``satisfiability``-class
solver for Stage 7 (``laws``); this module is a *validation binding only*: it decides whether an
already-encoded law set is satisfiable and reports the result as a :class:`StageVerdict` under the
solver identity the profile projects. It never selects a solver, never admits a law, never repairs
or rewrites its subject, and grants no authority (L9-VALIDATION-001, L9-EVIDENCE-001).

What it does not do yet, by decision (MC-A355):

- It does not parse ``l9.law-ir/v1``. That structural schema is an owner-owned Foundation Unknown;
  Lane B authors the candidate. Until an encoder for the admitted schema is supplied, Stage 7 is
  ``unknown`` (``inputs_unresolved``).
- It does not treat itself as admitted. The binding entry is a Foundation candidate; until it is
  admitted the compiler pins are UNKNOWN and Stage 7 is ``unknown`` (``binding_unadmitted``).

Determinism: the solver runs with a fixed ``random_seed`` and a deterministic resource limit
(``rlimit``), never a wall-clock timeout, so the same input yields the same result on any host.

The ``z3`` module is imported lazily and only at the pinned distribution version; the core
compiler does not depend on it (optional extra ``solver``).
"""

from __future__ import annotations

import importlib
import importlib.metadata
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from .errors import InvalidRequest
from .solver_profile import (
    BINDING_UNADMITTED,
    FAIL,
    INPUTS_UNRESOLVED,
    PASS,
    SOLVER_INCONCLUSIVE,
    SOLVER_UNREGISTERED,
    StageSolver,
    StageVerdict,
    unknown_verdict,
    verdict,
)

Z3_DISTRIBUTION = "z3-solver"
Z3_PINNED_VERSION = "5.5.0.0"
SATISFIABILITY_CLASS = "satisfiability"
# Deterministic work bound (z3 resource units). A law set that needs more is reported unknown.
DEFAULT_RLIMIT = 50_000_000
RANDOM_SEED = 0

SAT = "sat"
UNSAT = "unsat"
SOLVER_UNKNOWN = "unknown"

# An encoder turns a validated law document into assertions over the given z3 module.
Encoder = Callable[[Any, Any], Sequence[Any]]


@dataclass(frozen=True)
class SatOutcome:
    status: str
    assertion_count: int
    reason_unknown: str | None
    rlimit: int


@dataclass(frozen=True)
class LocalSATBinding:
    """The binding's identity and admission state.

    ``binding_ref`` and ``admitted`` come from the admitted binding catalog once Lane B's candidate
    is admitted; until then they are ``None`` and ``False``, and the binding judges nothing.
    """

    binding_ref: str | None = None
    admitted: bool = False
    rlimit: int = DEFAULT_RLIMIT
    validation_binding_only: bool = True

    def identity(self) -> dict[str, Any]:
        return {
            "binding_ref": self.binding_ref,
            "admitted": self.admitted,
            "validation_binding_only": self.validation_binding_only,
            "provider": {"distribution": Z3_DISTRIBUTION, "version": Z3_PINNED_VERSION},
            "rlimit": self.rlimit,
            "random_seed": RANDOM_SEED,
        }


def z3_module() -> Any | None:
    """The ``z3`` module when the pinned distribution is installed, else ``None``."""
    try:
        installed = importlib.metadata.version(Z3_DISTRIBUTION)
    except importlib.metadata.PackageNotFoundError:
        return None
    if installed != Z3_PINNED_VERSION:
        return None
    try:
        return importlib.import_module("z3")
    except ImportError:
        return None


def check_satisfiable(
    z3: Any, assertions: Sequence[Any], *, rlimit: int = DEFAULT_RLIMIT
) -> SatOutcome:
    """Decide the conjunction of *assertions* with a fresh, deterministically configured solver."""
    solver = z3.Solver()
    solver.set("random_seed", RANDOM_SEED)
    solver.set("rlimit", rlimit)
    for assertion in assertions:
        solver.add(assertion)
    result = solver.check()
    if result == z3.sat:
        return SatOutcome(SAT, len(assertions), None, rlimit)
    if result == z3.unsat:
        return SatOutcome(UNSAT, len(assertions), None, rlimit)
    return SatOutcome(
        SOLVER_UNKNOWN, len(assertions), str(solver.reason_unknown()), rlimit
    )


def outcome_verdict(
    solver: StageSolver, outcome: SatOutcome, binding: LocalSATBinding
) -> StageVerdict:
    """sat: the law set is consistent (pass); unsat: it is contradictory (fail); else unknown."""
    evidence = {
        "binding": binding.identity(),
        "sat_result": outcome.status,
        "assertion_count": outcome.assertion_count,
        "reason_unknown": outcome.reason_unknown,
    }
    if outcome.status == SAT:
        return verdict(solver, PASS, evidence)
    if outcome.status == UNSAT:
        return verdict(solver, FAIL, evidence)
    return unknown_verdict(solver, SOLVER_INCONCLUSIVE, evidence)


def laws_validator(
    binding: LocalSATBinding,
    encoder: Encoder | None = None,
    *,
    z3_loader: Callable[[], Any | None] = z3_module,
) -> Callable[[StageSolver, Mapping[str, Any]], StageVerdict]:
    """A Stage 7 validator realized by *binding*; register it under the profile's own solver id."""

    def validate(solver: StageSolver, subject: Mapping[str, Any]) -> StageVerdict:
        if solver.solver_class != SATISFIABILITY_CLASS:
            raise InvalidRequest(
                "LocalSATBinding realizes only a satisfiability-class solver",
                diagnostics={
                    "stage": solver.stage_id,
                    "solver_ref": solver.solver_ref,
                    "solver_class": solver.solver_class,
                },
            )
        identity = {"binding": binding.identity()}
        if not binding.validation_binding_only:
            raise InvalidRequest(
                "LocalSATBinding is a validation binding only", diagnostics=identity
            )
        if not binding.admitted:
            return unknown_verdict(
                solver,
                BINDING_UNADMITTED,
                {
                    **identity,
                    "detail": "no admitted binding entry authorizes this solver",
                },
            )
        z3 = z3_loader()
        if z3 is None:
            return unknown_verdict(
                solver,
                SOLVER_UNREGISTERED,
                {
                    **identity,
                    "detail": f"{Z3_DISTRIBUTION}=={Z3_PINNED_VERSION} is not installed",
                },
            )
        law_ir = subject.get("law_ir")
        if encoder is None or law_ir is None:
            return unknown_verdict(
                solver,
                INPUTS_UNRESOLVED,
                {
                    **identity,
                    "detail": "no admitted l9.law-ir/v1 schema and encoder, or no law input",
                    "law_ir_present": law_ir is not None,
                    "encoder_present": encoder is not None,
                },
            )
        assertions = list(encoder(law_ir, z3))
        return outcome_verdict(
            solver, check_satisfiable(z3, assertions, rlimit=binding.rlimit), binding
        )

    return validate
