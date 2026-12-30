"""Profile-driven stage solver identity and honest stage verdicts (MI-ACTIVATION Lane A, I0).

The admitted Foundation decides which solver judges each compilation stage:
``compilation_profiles.yaml`` projects ``Solver(Stage_n) = pi_solver(CanonicalCompilationProfile,
Stage_n)`` and ``solver_catalog.yaml`` declares each solver's class, stage and version. Its global
rules forbid the compiler from selecting a solver ad hoc (``compiler_must_not_select_solver_ad_hoc``)
and the catalog's compatibility block requires the solver identity and version to match the profile
and ``unknown_is_not_pass``.

This module is the compiler's only reader of those two catalogs:

- :func:`resolve_solver_profile` projects one canonical profile into a :class:`SolverProfile`, one
  :class:`StageSolver` per stage, refusing any stage whose ``solver_ref`` the catalog does not
  register for that same stage.
- :class:`SolverRegistry` binds local validators to solver ids. Only an id the profile projects can
  be registered; there is no other way to name a solver.
- :meth:`SolverRegistry.judge` returns a :class:`StageVerdict`. A stage whose solver has no local
  validator is ``unknown`` with ``unknown_reason == "solver_unregistered"``; it is never a pass.

Result vocabulary: a stage verdict's ``result`` is drawn only from the compiler-stage receipt domain
(``l9.schema/compiler-stage-receipt@1`` ``result``: pass, fail, invalid, unknown), which lies inside
the Foundation validation domain (``error_taxonomy.yaml`` ``result_domains.validation``). The brief's
"unavailable" and "unresolved" are both ``unknown`` here, distinguished by ``unknown_reason``, so no
value outside the admitted domain is ever emitted.

It imports no reasoning plane and no solver dependency.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .canonical import digest
from .errors import InvalidRequest, SemanticCompilerError, UnresolvedReference
from .loader import load_document

COMPILATION_PROFILES = "compilation_profiles.yaml"
SOLVER_CATALOG = "solver_catalog.yaml"
PRODUCT_BUILD_PROFILE = "l9.compilation/product-build@1"

# Byte pins of the two catalogs at the Foundation revision this engine admits (d0078430, v3.67.1).
# Same shape as PATTERN_DERIVATION_CATALOG_PINS: artifact id, git blob sha, semantic digest, sha256 of
# the raw bytes. A lock coherent at a replay revision loads the bytes that revision had: these, or the
# ones SOLVER_PROFILE_REPLAY_CATALOG_PINS names for it.
SOLVER_PROFILE_AUTHORITY_REVISION = "d00784301547a2e3fd97ff2fbb36b22093d7deff"
SOLVER_PROFILE_REPLAY_REVISIONS = frozenset(
    {
        "88f6f96c2c1d7b61d7be3ede05df603f2174110b",
        "218057b03a76f7af51cf51f5cc647831b1de772e",
        "1a98aa83a5c71492ea8a5746ebea63de0495783b",
        "bd9cf6641f8cd11837c5abce220381539e862227",
        "6f4ab2cfd6956353335612ba3ede6789233ff58d",
        "4926bd02f15716e07e472630a59b0eded081c198",
    }
)
SOLVER_PROFILE_CATALOG_PINS: dict[str, tuple[str, str, str, str]] = {
    COMPILATION_PROFILES: (
        "l9.compilation-profiles/global@1",
        "514c816b9196ea1758bc9354ee8b20bd2e6e4650",
        "sha256:159820dddde67a3eced84e3954b95b1a808f184777898f4647e8082304bf2959",
        "49476e117c8634e31592c7a359303d4d7fcd8142111a4405e82e3ba9eb7ed0c9",
    ),
    SOLVER_CATALOG: (
        "l9.solver-catalog/global@1",
        "f6cb667010db32deea8bfb2f701d9ae50893aeb5",
        "sha256:b7a72d4ce46d18a9e4bd69d1ef32eeb7fd5e3eeb50481f3cafcafc0768a57f8a",
        "9cc64acaec10063d1e6fb87d87bcb97f5fc264fec679a440995c287fe8a16760",
    ),
}
# compilation_profiles.yaml at bd9cf664 (v3.64.0).
COMPILATION_PROFILES_AT_BD9CF664 = (
    "l9.compilation-profiles/global@1",
    "6c8fe5a580f1315d246f3851d36d29e24afb7174",
    "sha256:0bdebade124280f0f1504a739aba7d51ead93de62298a04b58bdd0bb3a00d7f7",
    "dfd782a381d31b50932b2b37b905f5fcb90c1725c9e6f77637daf45447819198",
)
# compilation_profiles.yaml as it was up to 1a98aa83 (v3.63.0).
COMPILATION_PROFILES_AT_1A98AA83 = (
    "l9.compilation-profiles/global@1",
    "248b2bc78ff669025f4cb9d9c519b8f28288cc83",
    "sha256:c90270f3e288ff2c1e9a1d529abe7a2edaf2c7db891caae07c6bab9863462658",
    "1330eb48074544be8b55d66b9e262ffcb7f831789b3f08862a1d462887ca04bc",
)
SOLVER_PROFILE_REPLAY_CATALOG_PINS: dict[str, dict[str, tuple[str, str, str, str]]] = {
    **{
        revision: {COMPILATION_PROFILES: COMPILATION_PROFILES_AT_1A98AA83}
        for revision in (
            "88f6f96c2c1d7b61d7be3ede05df603f2174110b",
            "218057b03a76f7af51cf51f5cc647831b1de772e",
            "1a98aa83a5c71492ea8a5746ebea63de0495783b",
        )
    },
    "bd9cf6641f8cd11837c5abce220381539e862227": {
        COMPILATION_PROFILES: COMPILATION_PROFILES_AT_BD9CF664
    },
}

PASS = "pass"
FAIL = "fail"
INVALID = "invalid"
UNKNOWN = "unknown"
# l9.schema/compiler-stage-receipt@1 ``result`` enum.
RECEIPT_RESULTS = (PASS, FAIL, INVALID, UNKNOWN)
# The result of a stage in which nothing applied (compilation_profiles.yaml, v3.66.0, docs/adr/0027). It
# is no result of a validation, so no receipt schema has it, and only a profile that states it gives it.
NOT_APPLICABLE = "not_applicable"
STAGE_RESULTS = (*RECEIPT_RESULTS, NOT_APPLICABLE)

# Why a verdict is unknown. Each is explicit evidence, never a default (L9-UNKNOWN-001).
SOLVER_UNREGISTERED = "solver_unregistered"
INPUTS_UNRESOLVED = "inputs_unresolved"
PROFILE_UNRESOLVED = "profile_unresolved"
STAGE_NOT_IN_PROFILE = "stage_not_in_profile"
# A solver binding is implemented locally but no admitted binding entry authorizes it yet.
BINDING_UNADMITTED = "binding_unadmitted"
# The solver ran and itself returned unknown (resource limit reached, incomplete theory).
SOLVER_INCONCLUSIVE = "solver_inconclusive"
# The admitted binding is incompatible until resolved: a required capability of it is not
# established, or it does not name the provider version and artifact the compiler pins.
BINDING_CAPABILITY_UNKNOWN = "binding_capability_unknown"
BINDING_PROVIDER_UNRESOLVED = "binding_provider_unresolved"
# The solver decided, and the law IR's own result mapping caps that answer at unknown.
LAW_RESULT_CEILING = "law_result_ceiling"
# An obligation the law IR schema leaves to the solver was not decided, or was decided against it.
SOLVER_OBLIGATION_UNSATISFIED = "solver_obligation_unsatisfied"
UNKNOWN_REASONS = (
    SOLVER_UNREGISTERED,
    INPUTS_UNRESOLVED,
    PROFILE_UNRESOLVED,
    STAGE_NOT_IN_PROFILE,
    BINDING_UNADMITTED,
    SOLVER_INCONCLUSIVE,
    BINDING_CAPABILITY_UNKNOWN,
    BINDING_PROVIDER_UNRESOLVED,
    LAW_RESULT_CEILING,
    SOLVER_OBLIGATION_UNSATISFIED,
)

# Global rules the projection depends on; a profile document that does not assert them is refused.
_REQUIRED_GLOBAL_RULES = (
    "stage_solver_is_projected_from_compilation_profile",
    "compiler_must_not_select_solver_ad_hoc",
)


@dataclass(frozen=True)
class StageSolver:
    """The solver the canonical profile projects for one stage."""

    stage_id: str
    ordinal: int
    solver_ref: str
    solver_version: str
    solver_class: str
    subjects: tuple[str, ...]
    # Digest of the stage's profile entry together with the solver's catalog entry: the exact
    # ruleset the stage is judged under.
    ruleset_digest: str
    # The profile's own ``validation.required`` for this stage (MIC-D-ENF). True only when the
    # admitted profile says so; absent or any other value is not mandatory. Never chosen here.
    required: bool = False
    # Whether the authority revision the stage is judged under has the result ``not_applicable``. An
    # older one does not, and a replay keeps its result domain.
    states_not_applicable: bool = False

    @property
    def constraint_refs(self) -> tuple[str, ...]:
        return (
            f"{PRODUCT_BUILD_PROFILE_REF_PREFIX}{self.stage_id}.validation",
            f"{SOLVER_CATALOG}#solvers[id={self.solver_ref}]",
            f"{SOLVER_CATALOG}#compatibility",
        )


PRODUCT_BUILD_PROFILE_REF_PREFIX = (
    f"{COMPILATION_PROFILES}#profiles[id={PRODUCT_BUILD_PROFILE}].stages."
)


@dataclass(frozen=True)
class SolverProfile:
    profile_ref: str
    profile_digest: str
    catalog_digest: str
    stages: tuple[StageSolver, ...]

    @property
    def stage_ids(self) -> tuple[str, ...]:
        return tuple(s.stage_id for s in self.stages)

    def for_stage(self, stage_id: str) -> StageSolver | None:
        for stage in self.stages:
            if stage.stage_id == stage_id:
                return stage
        return None


@dataclass(frozen=True)
class StageVerdict:
    """One stage's validation verdict and the solver identity it was judged under."""

    stage_id: str
    result: str
    validator_or_solver_ref: str | None
    validator_or_solver_version: str | None
    validation_profile_or_ruleset_digest: str | None
    applicable_constraint_refs: tuple[str, ...]
    unknown_reason: str | None = None
    evidence: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.result not in STAGE_RESULTS:
            raise InvalidRequest(
                "stage verdict result outside the stage result domain",
                diagnostics={"stage": self.stage_id, "result": self.result},
            )
        if (self.result == UNKNOWN) != (self.unknown_reason is not None):
            raise InvalidRequest(
                "an unknown verdict, and only an unknown verdict, carries an unknown_reason",
                diagnostics={
                    "stage": self.stage_id,
                    "result": self.result,
                    "unknown_reason": self.unknown_reason,
                },
            )
        if (
            self.unknown_reason is not None
            and self.unknown_reason not in UNKNOWN_REASONS
        ):
            raise InvalidRequest(
                "unrecognised unknown_reason",
                diagnostics={
                    "stage": self.stage_id,
                    "unknown_reason": self.unknown_reason,
                },
            )

    @property
    def is_pass(self) -> bool:
        return self.result == PASS

    def receipt_fields(self) -> dict[str, Any]:
        """The Foundation validation receipt fields (``receipt_catalog.yaml`` receipts.validation)."""
        return {
            "result": self.result,
            "validator_or_solver_ref": self.validator_or_solver_ref,
            "validator_or_solver_version": self.validator_or_solver_version,
            "validation_profile_or_ruleset_digest": self.validation_profile_or_ruleset_digest,
            "applicable_constraint_refs": list(self.applicable_constraint_refs),
            "unknown_reason": self.unknown_reason,
            "evidence": dict(self.evidence),
        }


def _solver_version(solver_ref: str) -> str:
    """The version a solver id declares (``name/v1`` -> ``v1``); the catalog versions by id."""
    _, sep, version = solver_ref.rpartition("/")
    if not sep or not version.startswith("v") or not version[1:].isdigit():
        raise UnresolvedReference(
            "solver_ref does not declare a version",
            diagnostics={"solver_ref": solver_ref},
        )
    return version


def resolve_solver_profile(
    profiles: Mapping[str, Any],
    catalog: Mapping[str, Any],
    profile_ref: str = PRODUCT_BUILD_PROFILE,
) -> SolverProfile:
    """Project *profile_ref* of the canonical profiles into its per-stage solvers.

    Refuses (``UnresolvedReference``) anything the projection cannot establish: a missing global
    rule, an unknown profile, a stage without a ``solver_ref``, a solver the catalog does not
    register, or a catalog entry bound to a different stage.
    """
    rules = profiles.get("global_rules") or {}
    missing_rules = [r for r in _REQUIRED_GLOBAL_RULES if rules.get(r) is not True]
    if missing_rules:
        raise UnresolvedReference(
            "compilation profiles do not assert profile-projected solver selection",
            diagnostics={"missing_global_rules": missing_rules},
        )
    compat = catalog.get("compatibility") or {}
    if compat.get("selection_source") != "canonical_compilation_profile":
        raise UnresolvedReference(
            "solver catalog does not select from the canonical compilation profile",
            diagnostics={"selection_source": compat.get("selection_source")},
        )
    entry = next(
        (
            p
            for p in profiles.get("profiles") or []
            if isinstance(p, Mapping) and p.get("id") == profile_ref
        ),
        None,
    )
    if entry is None:
        raise UnresolvedReference(
            "compilation profile is not declared",
            diagnostics={"profile_ref": profile_ref},
        )
    solvers = {
        s["id"]: s
        for s in catalog.get("solvers") or []
        if isinstance(s, Mapping) and isinstance(s.get("id"), str)
    }
    states_not_applicable = NOT_APPLICABLE in (profiles.get("validation_results") or ())
    stages: list[StageSolver] = []
    for stage in entry.get("stages") or []:
        stage_id = stage.get("id")
        validation = stage.get("validation") or {}
        solver_ref = validation.get("solver_ref")
        if not isinstance(stage_id, str) or not isinstance(solver_ref, str):
            raise UnresolvedReference(
                "profile stage declares no solver_ref",
                diagnostics={"profile_ref": profile_ref, "stage": stage_id},
            )
        solver = solvers.get(solver_ref)
        if solver is None:
            raise UnresolvedReference(
                "profile stage solver is not in the solver catalog",
                diagnostics={"stage": stage_id, "solver_ref": solver_ref},
            )
        if solver.get("stage") != stage_id:
            raise UnresolvedReference(
                "solver catalog binds the solver to a different stage",
                diagnostics={
                    "stage": stage_id,
                    "solver_ref": solver_ref,
                    "catalog_stage": solver.get("stage"),
                },
            )
        if (solver.get("properties") or {}).get("registered") is not True:
            raise UnresolvedReference(
                "solver catalog does not register the solver",
                diagnostics={"stage": stage_id, "solver_ref": solver_ref},
            )
        stages.append(
            StageSolver(
                stage_id=stage_id,
                ordinal=int(stage.get("ordinal")),
                solver_ref=solver_ref,
                solver_version=_solver_version(solver_ref),
                solver_class=str(solver.get("class")),
                subjects=tuple(validation.get("subjects") or ()),
                ruleset_digest=digest(
                    {"profile_stage": dict(stage), "catalog_solver": dict(solver)}
                ),
                required=validation.get("required") is True,
                states_not_applicable=states_not_applicable,
            )
        )
    ordinals = [s.ordinal for s in stages]
    if ordinals != list(range(1, len(stages) + 1)):
        raise UnresolvedReference(
            "profile stages are not contiguously ordered",
            diagnostics={"profile_ref": profile_ref, "ordinals": ordinals},
        )
    return SolverProfile(
        profile_ref=profile_ref,
        profile_digest=digest(dict(entry)),
        catalog_digest=digest(dict(catalog)),
        stages=tuple(stages),
    )


def _git_blob_sha(raw: bytes) -> str:
    # Git object id (SHA-1 by git's design) used only to match the pinned blob, never for security.
    return hashlib.sha1(  # nosemgrep: python.lang.security.insecure-hash-algorithms.insecure-hash-algorithm-sha1
        b"blob %d\0" % len(raw) + raw, usedforsecurity=False
    ).hexdigest()


def load_pinned_catalogs(
    lock: Mapping[str, Any], lock_root: Path
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Return (compilation profiles, solver catalog) from *lock*'s exact pinned bytes.

    Each catalog must be a ``current_global_sources`` entry bound at
    :data:`SOLVER_PROFILE_AUTHORITY_REVISION` (or a replay revision) whose bytes match
    :data:`SOLVER_PROFILE_CATALOG_PINS`, or what :data:`SOLVER_PROFILE_REPLAY_CATALOG_PINS` names for that revision.
    Its revision must be the one every other revision-bound source of the lock names: a stage
    profile is never taken from a mixed lock. ``sha256`` is optional in the entry, because a derived
    product lock's entry shape has no such field; a declared one must equal the pin, and the bytes
    are checked against the pinned sha256 either way.
    Anything else is refused with the catalog and the problem; nothing is read unpinned.
    """
    authority = lock.get("authority") if isinstance(lock, Mapping) else None
    sources = (
        authority.get("current_global_sources")
        if isinstance(authority, Mapping)
        else None
    )
    lock_revisions = {
        str(entry["source_revision"])
        for entry in (sources.values() if isinstance(sources, Mapping) else ())
        if isinstance(entry, Mapping) and entry.get("source_revision") is not None
    }
    documents: list[dict[str, Any]] = []
    for name in (COMPILATION_PROFILES, SOLVER_CATALOG):
        source = sources.get(name) if isinstance(sources, Mapping) else None
        revision = (
            source.get("source_revision") if isinstance(source, Mapping) else None
        )
        artifact_id, blob_sha, semantic_digest, sha256 = {
            **SOLVER_PROFILE_CATALOG_PINS,
            **SOLVER_PROFILE_REPLAY_CATALOG_PINS.get(str(revision), {}),
        }[name]
        problem: str | None = None
        document: Any = None
        if not isinstance(source, Mapping):
            problem = "catalog_not_pinned_in_lock"
        elif (
            source.get("source_revision") != SOLVER_PROFILE_AUTHORITY_REVISION
            and source.get("source_revision") not in SOLVER_PROFILE_REPLAY_REVISIONS
        ):
            problem = "catalog_not_bound_at_the_admitted_authority_revision"
        elif (
            source.get("blob_sha") != blob_sha
            or source.get("semantic_digest") != semantic_digest
            or source.get("sha256", sha256) != sha256
        ):
            problem = "catalog_coordinates_differ_from_the_compiler_pin"
        elif not isinstance(source.get("path"), str) or not source["path"].strip():
            problem = "catalog_path_missing"
        else:
            path = Path(source["path"])
            if not path.is_absolute():
                path = lock_root / path
            try:
                raw = path.read_bytes()
                document = load_document(path).document
            except (OSError, SemanticCompilerError):
                problem = "catalog_bytes_unreadable"
            else:
                if (
                    _git_blob_sha(raw) != blob_sha
                    or hashlib.sha256(raw).hexdigest() != sha256
                    or digest(document) != semantic_digest
                ):
                    problem = "catalog_bytes_differ_from_the_pin"
                elif (
                    not isinstance(document, dict)
                    or document.get("artifact_id") != artifact_id
                    or document.get("canonical") is not True
                ):
                    problem = "catalog_identity_differs_from_the_pin"
        if problem is not None:
            raise UnresolvedReference(
                "solver profile catalog is not admitted",
                diagnostics={"catalog": name, "problem": problem},
            )
        documents.append(document)
    if len(lock_revisions) != 1:
        raise UnresolvedReference(
            "solver profile catalog is not admitted",
            diagnostics={
                "catalog": COMPILATION_PROFILES,
                "problem": "lock_sources_are_bound_at_mixed_revisions",
            },
        )
    return documents[0], documents[1]


Validator = Callable[[StageSolver, Mapping[str, Any]], StageVerdict]


class SolverRegistry:
    """Local validators bound to profile-projected solver ids.

    The registry is built from one :class:`SolverProfile` (or from none, when the profile itself is
    unresolved). It never chooses a solver: :meth:`judge` looks up the profile's solver for the
    stage and runs the validator registered under exactly that id, or reports ``unknown``.
    """

    def __init__(
        self,
        profile: SolverProfile | None,
        *,
        unresolved_reason: Mapping[str, Any] | None = None,
    ) -> None:
        self.profile = profile
        self.unresolved_reason = dict(unresolved_reason or {})
        self._validators: dict[str, Validator] = {}

    def register(self, solver_ref: str, validator: Validator) -> None:
        if self.profile is None:
            return
        projected = {s.solver_ref for s in self.profile.stages}
        if solver_ref not in projected:
            raise InvalidRequest(
                "a validator may register only under a solver id the canonical profile projects",
                diagnostics={"solver_ref": solver_ref, "projected": sorted(projected)},
            )
        if solver_ref in self._validators:
            raise InvalidRequest(
                "solver already has a registered validator",
                diagnostics={"solver_ref": solver_ref},
            )
        self._validators[solver_ref] = validator

    def registered(self) -> tuple[str, ...]:
        return tuple(sorted(self._validators))

    def solver_for(self, stage_id: str) -> StageSolver | None:
        return None if self.profile is None else self.profile.for_stage(stage_id)

    def judge(self, stage_id: str, subject: Mapping[str, Any]) -> StageVerdict:
        if self.profile is None:
            return StageVerdict(
                stage_id=stage_id,
                result=UNKNOWN,
                validator_or_solver_ref=None,
                validator_or_solver_version=None,
                validation_profile_or_ruleset_digest=None,
                applicable_constraint_refs=(),
                unknown_reason=PROFILE_UNRESOLVED,
                evidence=self.unresolved_reason,
            )
        solver = self.profile.for_stage(stage_id)
        if solver is None:
            return StageVerdict(
                stage_id=stage_id,
                result=UNKNOWN,
                validator_or_solver_ref=None,
                validator_or_solver_version=None,
                validation_profile_or_ruleset_digest=self.profile.profile_digest,
                applicable_constraint_refs=(),
                unknown_reason=STAGE_NOT_IN_PROFILE,
                evidence={"profile_ref": self.profile.profile_ref},
            )
        validator = self._validators.get(solver.solver_ref)
        if validator is None:
            return unknown_verdict(
                solver,
                SOLVER_UNREGISTERED,
                {"detail": "no local validator is registered for the profile's solver"},
            )
        verdict = validator(solver, subject)
        if (
            verdict.stage_id != stage_id
            or verdict.validator_or_solver_ref != solver.solver_ref
            or verdict.validator_or_solver_version != solver.solver_version
        ):
            raise InvalidRequest(
                "validator reported an identity other than the profile's solver",
                diagnostics={
                    "stage": stage_id,
                    "expected": solver.solver_ref,
                    "reported": verdict.validator_or_solver_ref,
                },
            )
        return verdict

    def judge_all(
        self, subjects: Mapping[str, Mapping[str, Any]]
    ) -> tuple[StageVerdict, ...]:
        """One verdict per profile stage, in profile order."""
        if self.profile is None:
            return ()
        return tuple(
            self.judge(stage.stage_id, subjects.get(stage.stage_id) or {})
            for stage in self.profile.stages
        )


def verdict(
    solver: StageSolver,
    result: str,
    evidence: Mapping[str, Any] | None = None,
    *,
    unknown_reason: str | None = None,
) -> StageVerdict:
    """A verdict carrying exactly *solver*'s projected identity."""
    return StageVerdict(
        stage_id=solver.stage_id,
        result=result,
        validator_or_solver_ref=solver.solver_ref,
        validator_or_solver_version=solver.solver_version,
        validation_profile_or_ruleset_digest=solver.ruleset_digest,
        applicable_constraint_refs=solver.constraint_refs,
        unknown_reason=unknown_reason,
        evidence=dict(evidence or {}),
    )


def unknown_verdict(
    solver: StageSolver, reason: str, evidence: Mapping[str, Any] | None = None
) -> StageVerdict:
    return verdict(solver, UNKNOWN, evidence, unknown_reason=reason)


def checks_verdict(
    solver: StageSolver,
    checks: Mapping[str, bool],
    *,
    unresolved: Sequence[str] = (),
) -> StageVerdict:
    """Judge a stage from named mechanical checks.

    A check named in *unresolved* has no admitted input to decide it; the stage is then ``unknown``
    (``inputs_unresolved``) unless a decided check already fails, which is a ``fail`` on its own.
    """
    failed = sorted(
        name for name, ok in checks.items() if not ok and name not in unresolved
    )
    evidence = {
        "checks": {
            name: bool(ok)
            for name, ok in sorted(checks.items())
            if name not in unresolved
        },
        "unresolved_checks": sorted(unresolved),
        "failed_checks": failed,
    }
    if failed:
        return verdict(solver, FAIL, evidence)
    if unresolved:
        return unknown_verdict(solver, INPUTS_UNRESOLVED, evidence)
    return verdict(solver, PASS, evidence)
