"""Per-stage verdicts of a ProductBuild under the canonical ``l9.compilation/product-build@1`` profile.

MI-ACTIVATION Lane A (I0). ``compile_product`` already decides its ``resolved_manifest_gate`` from
named mechanical checks. This module groups those checks under the 15 canonical stages and judges
each stage through :class:`~l9_semantic_compiler.engine.solver_profile.SolverRegistry`, so every
verdict names the solver the admitted profile projects for that stage, never one chosen here.

The verdicts are evidence beside the build. They do not enter the ProductManifest, its digest or
its gate: what State consumes is unchanged.

Honesty rules this module keeps (L9-UNKNOWN-001, L9-DEGRADE-001):

- Stage 4 (``requirement_resolution``): ``hard_requirements_resolved`` only checks that hard
  constraints are declared. No requirement closure is solved, so the stage is ``unknown``
  (``inputs_unresolved``) unless a decided check fails.
- Stage 7 (``laws``): judged by ``engine.local_sat`` when the lock's binding catalog carries an entry
  for the stage's solver. No product field carries ``l9.law-ir/v1`` documents, so
  ``compile_product`` supplies none and the stage is ``unknown`` (``inputs_unresolved``). With
  documents it stays ``unknown`` (``binding_capability_unknown``) until the owner qualifies the
  binding; a rejected document is ``invalid``. A lock without an entry leaves the solver
  ``solver_unregistered``.
- Stage 11 (``provider_bindings``): judged by ``passes.provider_compatibility.evaluate``, once per
  declared provider entry and port. No admitted product-side field carries the required tokens,
  deployment profile or server version (BLK-1), so by default the stage is ``unknown``
  (``inputs_unresolved``). Behind the candidate gate the topology declares them
  (``passes/topology_inputs.py``) and the stage aggregates the entries: a refusal is ``invalid``,
  one incompatible entry is ``fail``, one unresolved entry or unjudged port is ``unknown``, and
  only every entry compatible is ``pass``. A product with no provider has nothing to judge
  (``not_applicable``, below). Structural
  provider independence (``provider_bindings_admissible``) is evidence of independence, never of
  compatibility; when it is false the stage fails.
- Stages 8 and 12 are ``pass`` only when the conformance compilation reports ``compiled``;
  ``refused`` fails, anything else is unresolved.
- A stage that owns no obligation that applies is ``not_applicable``, and never ``pass``, when the
  search is complete: every section that could state one is there in the form it is read in
  (``compilation_profiles.yaml#validation_result_semantics``, docs/adr/0027). An incomplete search
  that found nothing is ``unknown``. A lock of a revision without that result keeps the results it had:
  ``pass`` for stages 9 and 10, ``unknown`` for stage 11.
- Stages 14 and 15 are not executed by ``compile_product``; their verdict here is unresolved.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from ..engine.errors import SemanticCompilerError
from ..engine.law_ir import LAW_IR_SCHEMA
from ..engine.local_sat import (
    LAW_DOCUMENTS,
    LAW_OWNER_ARTIFACTS,
    LocalSATBinding,
    OwnerArtifacts,
    laws_validator,
)
from ..engine.solver_profile import (
    COMPILATION_PROFILES,
    FAIL,
    INPUTS_UNRESOLVED,
    INVALID,
    NOT_APPLICABLE,
    PASS,
    SOLVER_CATALOG,
    UNKNOWN,
    SolverProfile,
    SolverRegistry,
    StageSolver,
    StageVerdict,
    Validator,
    checks_verdict,
    load_pinned_catalogs,
    resolve_solver_profile,
    unknown_verdict,
    verdict,
)
from ..passes import provider_compatibility
from ..passes.conformance import COMPILED, REFUSED
from .topology_semantics import NOT_APPLICABLE as PROVIDERS_NOT_APPLICABLE

# Canonical stage -> the resolved_manifest_gate checks that decide it. A check absent from a given
# build's gate (conditional checks) is simply not part of that stage's evidence.
STAGE_CHECKS: dict[str, tuple[str, ...]] = {
    "product_topology": (
        "source_product_topology_valid",
        "product_topology_schema_valid",
        "product_topology_exact_binding_current",
        "self_host_current_root_revisions_resolved",
    ),
    "identity_topology_resolution": (
        "dependency_identity_dimensions_resolved",
        "governance_profile_separate_from_identity",
        "identity_resolution_contract_resolved",
        "identity_topology_resolved",
    ),
    "global_baseline": ("derived_authority_lock_verified",),
    "requirement_resolution": (
        "product_kind_resolved",
        "product_archetype_resolved",
        "admission_requirements_resolved",
        "admission_authority_resolved",
        "conformance_requirements_resolved",
        "product_kind_exception_absent_or_exactly_bound_and_admitted",
    ),
    "semantic_resolution": (
        "unresolved_hard_semantic_gaps_empty",
        "conformance_profile_coordinate_bound",
        "conformance_profile_artifact_current",
        "state_boundary_resolved",
    ),
    "product_contracts": (
        "capability_closure_resolved",
        "local_contract_catalog_valid",
        "local_composition_boundary_resolved",
        "authority_boundaries_valid",
        "product_relationships_resolved",
    ),
    "architecture": ("architecture_obligations_resolved",),
    "ports": ("required_ports_resolved", "required_adapters_resolved"),
    "product_manifest": (
        "repository_structure_realized",
        "repository_source_surfaces_resolved",
        "repository_ledger_paths_resolved",
    ),
}

# Presence-only checks that a stage cannot treat as solved (named in the stage's evidence).
REQUIREMENT_CLOSURE_UNSOLVED = "requirement_closure_solved"
HARD_REQUIREMENTS_DECLARED = "hard_requirements_declared"
# Evidence name -> the gate check it reports, where a validator uses a narrower name on purpose.
_EVIDENCE_GATE_CHECK = {HARD_REQUIREMENTS_DECLARED: "hard_requirements_resolved"}
PROVIDER_INDEPENDENCE = "provider_bindings_admissible"
PROVIDER_STAGE = "provider_bindings"
PROVIDER_COMPATIBILITY = "provider_compatibility"
# How many ways the topology names a provider or asks something of one (0 when it does neither).
PROVIDER_STATEMENTS = "provider_statements"
BLK_1 = "BLK-1"
BINDING_CATALOG = "binding_catalog.yaml"
LAWS_STAGE = "laws"
NOT_EXECUTED = "stage_not_executed_by_compile_product"
# The provider-compatibility inputs a product build needs per provider entry (BLK-1).
PROVIDER_INPUTS = (
    "required_capabilities",
    "semantics",
    "binding",
    "binding_admission",
    "deployment_profile",
    "server_version",
)


# Stages whose checks also hold when the topology declares nothing to check, and how much was judged.
STAGE_COUNTS: dict[str, tuple[str, ...]] = {
    "architecture": ("selected_patterns", "residual_obligations"),
    "ports": ("ports", "adapters"),
}
# What the profile gives a stage to judge beside that, and no check here evaluates.
STAGE_UNEVALUATED: dict[str, tuple[str, ...]] = {"ports": ("relationships",)}


def _nothing_applied(
    solver: StageSolver, subject: Mapping[str, Any], evidence: Mapping[str, Any]
) -> StageVerdict:
    """No obligation was found: ``not_applicable`` when the search was complete, else ``unknown``."""
    complete = (subject.get("search_complete") or {}).get(solver.stage_id) is True
    stated = {
        **evidence,
        "obligations_found": 0,
        "obligations_applied": 0,
        "search": {
            "complete": complete,
            "basis": "every topology section that can state one is present as lists",
        },
    }
    if complete:
        return verdict(solver, NOT_APPLICABLE, stated)
    return unknown_verdict(solver, INPUTS_UNRESOLVED, stated)


def _gate_verdict(solver: StageSolver, subject: Mapping[str, Any]) -> StageVerdict:
    gate = subject.get("gate") or {}
    checks = {
        name: bool(gate[name])
        for name in STAGE_CHECKS.get(solver.stage_id, ())
        if name in gate
    }
    if not checks:
        return unknown_verdict(
            solver,
            INPUTS_UNRESOLVED,
            {"detail": "no gate check decides this stage in this build"},
        )
    judged = checks_verdict(solver, checks)
    counts = subject.get("counts") or {}
    named = {k: counts[k] for k in STAGE_COUNTS.get(solver.stage_id, ()) if k in counts}
    if not named:
        return judged
    evidence = {**judged.evidence, "judged": named}
    if (
        solver.states_not_applicable
        and judged.result == PASS
        and not any(named.values())
    ):
        left = {
            k: counts[k]
            for k in STAGE_UNEVALUATED.get(solver.stage_id, ())
            if counts.get(k)
        }
        if left:
            return unknown_verdict(
                solver, INPUTS_UNRESOLVED, {**evidence, "not_evaluated": left}
            )
        return _nothing_applied(solver, subject, evidence)
    # An older result domain has no ``not_applicable``: its pass over nothing says it judged nothing.
    return replace(judged, evidence=evidence)


def _requirement_verdict(
    solver: StageSolver, subject: Mapping[str, Any]
) -> StageVerdict:
    gate = subject.get("gate") or {}
    checks = {
        name: bool(gate[name])
        for name in STAGE_CHECKS["requirement_resolution"]
        if name in gate
    }
    # Declared hard constraints are recorded, but presence is not a solved closure.
    checks[HARD_REQUIREMENTS_DECLARED] = bool(gate.get("hard_requirements_resolved"))
    checks[REQUIREMENT_CLOSURE_UNSOLVED] = False
    return checks_verdict(solver, checks, unresolved=(REQUIREMENT_CLOSURE_UNSOLVED,))


def _conformance_status_verdict(
    solver: StageSolver, status: Any, gate_check: str, subject: Mapping[str, Any]
) -> StageVerdict:
    gate = subject.get("gate") or {}
    evidence = {"status": status}
    if gate_check in gate:
        evidence[gate_check] = bool(gate[gate_check])
    if status == COMPILED:
        return verdict(solver, PASS, evidence)
    if status == REFUSED or gate.get(gate_check) is False:
        return verdict(solver, FAIL, evidence)
    return unknown_verdict(solver, INPUTS_UNRESOLVED, evidence)


def _fixtures_verdict(solver: StageSolver, subject: Mapping[str, Any]) -> StageVerdict:
    record = (subject.get("conformance_record") or {}).get("fixtures") or {}
    return _conformance_status_verdict(
        solver, record.get("status"), "fixture_ir_valid", subject
    )


def _conformance_verdict(
    solver: StageSolver, subject: Mapping[str, Any]
) -> StageVerdict:
    record = (subject.get("conformance_record") or {}).get("conformance") or {}
    return _conformance_status_verdict(
        solver, record.get("status"), "conformance_ir_valid", subject
    )


def provider_bindings_verdict(
    solver: StageSolver, subject: Mapping[str, Any]
) -> StageVerdict:
    """Stage 11: the build's provider record (``product/topology_semantics.py``), aggregated."""
    independence = (subject.get("gate") or {}).get(PROVIDER_INDEPENDENCE)
    record = subject.get("provider_compatibility") or {}
    evidence: dict[str, Any] = {PROVIDER_INDEPENDENCE: independence}
    if independence is False:
        evidence["detail"] = "structural provider independence is not declared"
        return verdict(solver, FAIL, evidence)
    if (
        not record
        and solver.states_not_applicable
        and (subject.get("counts") or {}).get(PROVIDER_STATEMENTS) == 0
    ):
        return _nothing_applied(solver, subject, evidence)
    if not record:
        evidence.update(
            {
                "blocker": BLK_1,
                "missing_inputs": list(PROVIDER_INPUTS),
                "detail": "no admitted product-side field carries these compatibility inputs",
            }
        )
        return unknown_verdict(solver, INPUTS_UNRESOLVED, evidence)
    evidence[PROVIDER_COMPATIBILITY] = dict(record)
    outcomes = {entry["outcome"] for entry in record.get("entries") or ()}
    if record.get("refusals"):
        return verdict(solver, INVALID, evidence)
    if provider_compatibility.INCOMPATIBLE in outcomes:
        return verdict(solver, FAIL, evidence)
    if outcomes == {provider_compatibility.RESOLVED} and not (
        record.get("port_capabilities_unjudged") or record.get("unjudged")
    ):
        return verdict(solver, PASS, evidence)
    if (
        solver.states_not_applicable
        and record.get("applicability") == PROVIDERS_NOT_APPLICABLE
    ):
        return _nothing_applied(solver, subject, evidence)
    # Unresolved entries, an unjudged port, a provider entry or a provider adapter that nothing
    # judged, unresolved catalogs, or no provider at all: each is stated in the record, and none is
    # a pass, whatever else was judged.
    return unknown_verdict(solver, INPUTS_UNRESOLVED, evidence)


def _not_executed_verdict(
    solver: StageSolver, subject: Mapping[str, Any]
) -> StageVerdict:
    return unknown_verdict(solver, INPUTS_UNRESOLVED, {"detail": NOT_EXECUTED})


# Canonical stage -> local validator. ``laws`` is absent: it needs the admitted validation binding.
_VALIDATORS = {
    "product_topology": _gate_verdict,
    "identity_topology_resolution": _gate_verdict,
    "global_baseline": _gate_verdict,
    "requirement_resolution": _requirement_verdict,
    "semantic_resolution": _gate_verdict,
    "product_contracts": _gate_verdict,
    "fixtures": _fixtures_verdict,
    "architecture": _gate_verdict,
    "ports": _gate_verdict,
    PROVIDER_STAGE: provider_bindings_verdict,
    "conformance": _conformance_verdict,
    "product_manifest": _gate_verdict,
    "implementation": _not_executed_verdict,
    "target_artifacts": _not_executed_verdict,
}


def build_registry(
    profiles: Any,
    catalog: Any,
    *,
    local_sat: LocalSATBinding | None = None,
    law_ir_schema_loader: Callable[[], Mapping[str, Any] | None] = lambda: None,
) -> SolverRegistry:
    """A registry with every local validator bound under the profile's own solver id.

    Stage 7 (``laws``) is bound only when a :class:`LocalSATBinding` is supplied (MI-ACTIVATION I1);
    it is then registered under the profile's own Stage 7 solver id, never a name chosen here.
    Without one, Stage 7 stays ``unknown`` (``solver_unregistered``). *law_ir_schema_loader* returns
    the admitted ``l9.schema/law-ir@1`` document that stage checks its subjects against.
    """
    profile = resolve_solver_profile(profiles, catalog)
    registry = SolverRegistry(profile)
    for stage in profile.stages:
        validator: Validator | None = _VALIDATORS.get(stage.stage_id)
        if validator is None and stage.stage_id == LAWS_STAGE and local_sat is not None:
            validator = laws_validator(local_sat, law_ir_schema_loader)
        if validator is not None:
            registry.register(stage.solver_ref, validator)
    return registry


def registry_from_lock(lock: Mapping[str, Any], lock_root: Path) -> SolverRegistry:
    """The registry the lock admits, or an unresolved one naming why it cannot be built."""
    try:
        profiles, catalog = load_pinned_catalogs(lock, lock_root)
        return build_registry(
            profiles,
            catalog,
            local_sat=_law_binding(
                lock, lock_root, resolve_solver_profile(profiles, catalog)
            ),
            law_ir_schema_loader=lambda: _pinned(lock, lock_root, LAW_IR_SCHEMA),
        )
    except SemanticCompilerError as exc:
        return SolverRegistry(
            None,
            unresolved_reason={
                "message": str(exc),
                "diagnostics": dict(getattr(exc, "diagnostics", None) or {}),
            },
        )


def _pinned(
    lock: Mapping[str, Any], lock_root: Path, name: str
) -> dict[str, Any] | None:
    """A Foundation source from the lock's exact pinned bytes, or None."""
    from .compiler import _pinned_catalog

    return _pinned_catalog(dict(lock), lock_root, name)


def _law_binding(
    lock: Mapping[str, Any], lock_root: Path, profile: SolverProfile
) -> LocalSATBinding | None:
    """Stage 7's binding from the lock's binding catalog, or None when it has no entry.

    Every revision before v3.62.0 has none, so its replay keeps the verdict it had.
    """
    solver = profile.for_stage(LAWS_STAGE)
    catalog = _pinned(lock, lock_root, BINDING_CATALOG)
    if solver is None or catalog is None:
        return None
    binding = LocalSATBinding.from_catalog(catalog, solver)
    return binding if binding.admitted else None


def stage_profile_failures(
    lock: Mapping[str, Any], registry: SolverRegistry
) -> tuple[str, ...]:
    """The stage catalog *lock* names that did not load, and why; empty when it names neither.

    Without a stage profile no stage is mandatory, so a damaged catalog would otherwise switch
    stage enforcement off in silence. A lock derived before the catalogs were pinned names none.
    """
    if registry.profile is not None:
        return ()
    authority = lock.get("authority")
    sources = (
        authority.get("current_global_sources")
        if isinstance(authority, Mapping)
        else None
    )
    if not isinstance(sources, Mapping) or not any(
        name in sources for name in (COMPILATION_PROFILES, SOLVER_CATALOG)
    ):
        return ()
    reason = registry.unresolved_reason.get("diagnostics") or {}
    catalog = reason.get("catalog", "catalogs")
    return (f"stage_profile:{catalog}:{reason.get('problem', 'does_not_resolve')}",)


def judge_product_build(
    registry: SolverRegistry,
    *,
    gate: Mapping[str, bool],
    conformance_record: Mapping[str, Any],
    provider_record: Mapping[str, Any] | None = None,
    law_documents: Sequence[Mapping[str, Any]] = (),
    law_owner_artifacts: OwnerArtifacts | None = None,
    counts: Mapping[str, int] | None = None,
    search_complete: Mapping[str, bool] | None = None,
) -> tuple[StageVerdict, ...]:
    """One verdict per canonical stage; the same subject is shown to every stage's validator.

    *counts* (:data:`STAGE_COUNTS`) is how many entries the topology gave a stage to judge, and
    *search_complete* names the stages for which every place that can state one was read.

    *law_owner_artifacts* holds the owner bytes each law's source digest is compared with. A law
    whose owner record is not among them never passes.
    """
    subject = {
        "gate": dict(gate),
        "conformance_record": dict(conformance_record),
        "provider_compatibility": dict(provider_record or {}),
        LAW_DOCUMENTS: list(law_documents),
        LAW_OWNER_ARTIFACTS: dict(law_owner_artifacts or {}),
        "counts": dict(counts or {}),
        "search_complete": dict(search_complete or {}),
    }
    if registry.profile is None:
        return tuple(
            registry.judge(stage_id, subject) for stage_id in CANONICAL_STAGE_IDS
        )
    return registry.judge_all({s: subject for s in registry.profile.stage_ids})


# ─────────────────────────────────────────────────────────────────────────────
# MI-ACTIVATION-CLOSURE MIC-D-ENF (gap G-D): mandatory stage outcomes control resolution
# ─────────────────────────────────────────────────────────────────────────────

# A decided negative verdict. ``compilation_profiles.yaml`` commits a stage only when its receipt is
# PASS and ``failed_stage_blocks_downstream_advancement``; ``fail`` and ``invalid`` are the decided
# non-pass results of the compiler-stage receipt domain.
BLOCKING_RESULTS = (FAIL, INVALID)
STAGE_FAILURE_PREFIX = "stage_verdict:"


@dataclass(frozen=True)
class StageResolution:
    """How the stage verdicts of one build bear on its resolution and qualification.

    - ``blocking``: mandatory stages whose result is ``fail`` or ``invalid``. Each blocks
      ``resolved`` and qualification (decision Q-MIC1).
    - ``newly_named``: the blocking stages no failed gate check of the same build already names;
      they are added to the build's failures as ``stage_verdict:<stage_id>``, so a failure is
      named once and never hidden.
    - ``not_applicable``: the mandatory stages in which nothing applied. The profile lets such a stage
      advance like a passed one, so it does not stop qualification. It is listed, never counted as pass.
    - ``not_qualified``: every other mandatory stage that is not ``pass``, with its result and
      ``unknown_reason``. An ``unknown`` lands here and nowhere else: it is never a pass, and it
      leaves ``resolved`` unchanged (decision Q-MIC1).
    - ``mandatory``: the stages the admitted profile marks ``validation.required: true``. With an
      unresolved profile no stage is known mandatory, so nothing blocks and nothing qualifies.
    """

    mandatory: tuple[str, ...]
    blocking: tuple[str, ...]
    newly_named: tuple[str, ...]
    not_qualified: tuple[Mapping[str, Any], ...]
    profile_resolved: bool
    not_applicable: tuple[str, ...] = ()

    @property
    def qualified(self) -> bool:
        return (
            self.profile_resolved
            and bool(self.mandatory)
            and not self.blocking
            and not self.not_qualified
        )

    @property
    def failure_names(self) -> tuple[str, ...]:
        return tuple(f"{STAGE_FAILURE_PREFIX}{stage}" for stage in self.newly_named)

    def record(self) -> dict[str, Any]:
        return {
            "qualified": self.qualified,
            "profile_resolved": self.profile_resolved,
            "mandatory_stages": list(self.mandatory),
            "blocking_stages": list(self.blocking),
            "not_qualified": [dict(entry) for entry in self.not_qualified],
            **(
                {"not_applicable": list(self.not_applicable)}
                if self.not_applicable
                else {}
            ),
        }


def _gate_failures_named_by(
    stage_verdict: StageVerdict, failed_checks: frozenset[str]
) -> bool:
    """True only when the verdict's own evidence names a gate check that failed in this build."""
    evidence = stage_verdict.evidence or {}
    named = set(evidence.get("failed_checks") or ())
    named.update(
        key
        for key, value in evidence.items()
        if isinstance(key, str) and value is False
    )
    named.update(
        gate_check for name, gate_check in _EVIDENCE_GATE_CHECK.items() if name in named
    )
    return bool(named & failed_checks)


def profile_from_lock(lock: Mapping[str, Any], lock_root: Path) -> SolverProfile | None:
    """The admitted product-build profile the lock pins, or None when it cannot be established.

    Read from the same exact pinned bytes as :func:`registry_from_lock`; only the profile, never a
    validator, so the mandatory stage set does not depend on which validators are registered.
    """
    try:
        profiles, catalog = load_pinned_catalogs(lock, lock_root)
        return resolve_solver_profile(profiles, catalog)
    except SemanticCompilerError:
        return None


def resolve_stage_outcomes(
    profile: SolverProfile | None,
    verdicts: Sequence[StageVerdict],
    *,
    failed_checks: Sequence[str] = (),
) -> StageResolution:
    """Classify *verdicts* against the mandatory stages of the admitted *profile*.

    Mandatory is read from the profile (``validation.required``), never listed here. A stage the
    profile does not mark mandatory neither blocks nor counts toward qualification.
    """
    if profile is None:
        return StageResolution(
            mandatory=(),
            blocking=(),
            newly_named=(),
            not_qualified=(),
            profile_resolved=False,
        )
    mandatory = tuple(s.stage_id for s in profile.stages if s.required)
    by_stage = {v.stage_id: v for v in verdicts}
    gate_failed = frozenset(failed_checks)
    blocking: list[str] = []
    newly_named: list[str] = []
    not_qualified: list[dict[str, Any]] = []
    not_applicable: list[str] = []
    for stage_id in mandatory:
        stage_verdict = by_stage.get(stage_id)
        if stage_verdict is None:
            # A mandatory stage with no verdict was never judged: unknown, never a pass.
            not_qualified.append(
                {
                    "stage_id": stage_id,
                    "result": UNKNOWN,
                    "unknown_reason": INPUTS_UNRESOLVED,
                }
            )
            continue
        if stage_verdict.result == PASS:
            continue
        if stage_verdict.result == NOT_APPLICABLE:
            not_applicable.append(stage_id)
            continue
        not_qualified.append(
            {
                "stage_id": stage_id,
                "result": stage_verdict.result,
                "unknown_reason": stage_verdict.unknown_reason,
            }
        )
        if stage_verdict.result in BLOCKING_RESULTS:
            blocking.append(stage_id)
            if not _gate_failures_named_by(stage_verdict, gate_failed):
                newly_named.append(stage_id)
    return StageResolution(
        mandatory=mandatory,
        blocking=tuple(blocking),
        newly_named=tuple(newly_named),
        not_qualified=tuple(not_qualified),
        profile_resolved=True,
        not_applicable=tuple(not_applicable),
    )


# The canonical stage order, used only to report an unresolved profile stage by stage.
CANONICAL_STAGE_IDS: Sequence[str] = (
    "product_topology",
    "identity_topology_resolution",
    "global_baseline",
    "requirement_resolution",
    "semantic_resolution",
    "product_contracts",
    "laws",
    "fixtures",
    "architecture",
    "ports",
    "provider_bindings",
    "conformance",
    "product_manifest",
    "implementation",
    "target_artifacts",
)
