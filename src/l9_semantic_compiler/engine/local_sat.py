"""LocalSATBinding: the local pinned solver that realizes the Stage 7 satisfiability solver.

It judges ``l9.law-ir/v1`` documents under the solver identity the canonical profile projects for
Stage 7 (``laws``). It is a *validation binding only*: it never selects a solver, admits a law,
repairs its subject or grants authority (L9-VALIDATION-001, L9-EVIDENCE-001).

Three owners, none of them this module:

- the document rules and the ceilings: ``l9.schema/law-ir@1`` (:mod:`.law_ir`);
- what each query encodes: ``law_ir.schema.yaml#query_kinds`` (:mod:`.law_encoding`);
- what SAT and UNSAT mean: ``#result_mapping``, implemented once in :func:`query_result` and
  :func:`judge_law`. The binding may only narrow a result to UNKNOWN.

The schema also leaves four ``solver_obligations`` to the solver. Two hold by how results are mapped
and recorded. :func:`judge_law` decides the other two, and a law with one that is undecided or
violated is never ``pass`` (:func:`_source_obligation`, :func:`_guard_obligation`).

Identity, admission and qualification are read from the admitted binding catalog's entry
(:meth:`LocalSATBinding.from_catalog`). While a required capability is ``unknown``, or the entry
does not name the provider this compiler pins, the binding is ``incompatible_until_resolved``: the
solver still runs and its raw answers are recorded, and every query and law result is ``unknown``.

Determinism: each query runs in a fresh solver context with a fixed ``random_seed`` and a
deterministic resource limit (``rlimit``), never a wall-clock timeout.

The ``z3`` module is imported lazily and only at the pinned distribution version; the core
compiler does not depend on it (optional extra ``solver``). An entry that names an artifact qualifies
only where that artifact's files are the installed ones (:func:`installed_artifact`).
"""

from __future__ import annotations

import ctypes
import importlib
import importlib.metadata
import os
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any

from .canonical import digest, digest_bytes
from .errors import InvalidRequest, InvalidSpec, UnresolvedReference
from .law_encoding import LawEncoder
from .law_ir import (
    BOUNDED_REACHABILITY,
    LAW_IR,
    LAW_IR_SCHEMA,
    LAW_IR_SCHEMA_ID,
    WITNESS_KINDS,
    is_semantic_digest,
    law_ir_violations,
    normalize,
    pass_blockers,
    records_unbounded_domain,
    undigestible,
)
from .loader import load_document_bytes
from .solver_profile import (
    BINDING_CAPABILITY_UNKNOWN,
    BINDING_PROVIDER_UNRESOLVED,
    BINDING_UNADMITTED,
    FAIL,
    INPUTS_UNRESOLVED,
    INVALID,
    LAW_RESULT_CEILING,
    PASS,
    SOLVER_INCONCLUSIVE,
    SOLVER_OBLIGATION_UNSATISFIED,
    SOLVER_UNREGISTERED,
    UNKNOWN,
    StageSolver,
    StageVerdict,
    unknown_verdict,
    verdict,
)

Z3_DISTRIBUTION = "z3-solver"
Z3_PINNED_VERSION = "5.5.0.0"
# The artifacts requirements.txt pins for that version, each with the digest of its package files
# (``_contents``), computed from the artifact itself. The binding's pin_rule: the provider is pinned
# by exact version and artifact digest in the compiler's own lock before the binding is selectable.
# None is the source archive: what a build of it installs is not known here.
Z3_PINNED_ARTIFACTS: dict[str, str | None] = {
    "sha256:239cde079c115b0ae0cc5fea8c1d4e03c2ed769730080465ee8ae0a94205af1f": (  # linux riscv64
        "sha256:67df393c2826d61cb869cbfe7a5db0265fde42166589516ad6ca83b8c6adf3ea"
    ),
    "sha256:671188afcc1f551c7ca6001e33be5ba5ffeafe1c99aeb592bda8cb8dd54d989a": (  # win32
        "sha256:5644d2acd19403c99be2fe2b55970d4f057d66ddb307ed056e861ce7a6b4ad7c"
    ),
    "sha256:9dcffbd8f18f12307611d484d37eb562dacb2c7bb2df3fedbc93e9c61ed1c915": None,
    "sha256:a48f023c77cbd15a9b1a91289e72a4cf186670478a06434e1bc77c98c76b2374": (  # macos x86_64
        "sha256:f9d99cf54cb073ac7cc9ec00e58c14c05433aa2d905ff76fde5c7b7b9d87780c"
    ),
    "sha256:bbd26dcdadf3e40f234fa51680298602831746741edb5346a55b6ee898d2834a": (  # win arm64
        "sha256:67b9c4b9db2576342a7ca97171925fba894003ee9540767cd219ff5ad0aeb66b"
    ),
    "sha256:c5b8e9128dc835a341ab603541e8439af2c8643ee90900f77dc37e8edd6442f4": (  # linux aarch64
        "sha256:e5ba04da24d4b60a173b4033a2f8436e012da0e9bec45b90ee7eb66adb20ea42"
    ),
    "sha256:da263914d924fae7893d4c85a6fcecfe5fd114a6db44919d38ed7b7ff7efef5c": (  # win amd64
        "sha256:3fca775270674b09920b6e4849247eaeb3909c9af7128a2cd64f63a30b893ffb"
    ),
    "sha256:e891d3a0e31f5899d3beed8345b4565787cb59d9e2bb205ec86a776674096e89": (  # macos arm64
        "sha256:280973899959230a9f034390fb6218d5f6f3b3eca6af99184b4905b7459bb075"
    ),
    "sha256:fd14a8733748c4e5a6f8aa458ab592753436c97ee0900a17bcfd6f618bc7d060": (  # linux x86_64
        "sha256:a4def52932b7c93eb13480066e2e1c4d2aa5fa2481c21fdb22310c33941dabe8"
    ),
}
Z3_PINNED_ARTIFACT_DIGESTS = frozenset(Z3_PINNED_ARTIFACTS)
SATISFIABILITY_CLASS = "satisfiability"
# Deterministic work bound (z3 resource units) per query. A query that needs more is unknown.
DEFAULT_RLIMIT = 50_000_000
# Terms one query may encode. Only an explicit reachability depth can reach it.
MAX_ENCODED_TERMS = 250_000
RANDOM_SEED = 0

SAT = "sat"
UNSAT = "unsat"
SOLVER_UNKNOWN = "unknown"

BINDING_FAMILY = "LocalSATBinding"
INCOMPATIBLE_UNTIL_RESOLVED = "incompatible_until_resolved"
QUALIFIED = "qualified"
RESULT_MAPPING_REF = f"{LAW_IR_SCHEMA}#result_mapping"
NARROW_ONLY_RULE = (
    "the_binding_may_only_narrow_a_law_ir_result_to_unknown_and_never_reinterprets_"
    "sat_unsat_or_a_verdict"
)
_REALIZED_ENCODING_KEYS = frozenset({"input", "lowering", "result_mapping"})
# What this module relies on the solver for. An entry that leaves one out would qualify without it.
_RELIED_ON_CAPABILITIES = (
    "decides_qf_lia_bounded",
    "deterministic_for_identical_input_and_version",
    "reports_unknown_on_resource_limit",
    "returns_model_on_sat",
)
_QUALIFICATION_KEYS = frozenset(
    {"probe_id", "deployment_profiles", "status", "verdict"}
)
# Keys through which a binding would state its own SAT, UNSAT or verdict meaning (Foundation RC-049).
_REINTERPRETING_KEYS = frozenset(
    {
        "sat_means",
        "unsat_means",
        "verdicts",
        "query_kinds",
        "law_result",
        "result_overrides",
    }
)

VALIDATION_RECEIPT = "l9.receipt/validation@1"
WITHIN_DECLARED_BOUNDS = "within_declared_bounds"
BOUNDED_K = "bounded_k"

LAW_DOCUMENTS = "law_documents"
LAW_OWNER_ARTIFACTS = "law_owner_artifacts"
# (owner, artifact, revision) -> the artifact's bytes at that revision, or None when the owner has no
# such artifact there. An absent key says nothing. The supplier answers for the bytes being the
# owner's at that revision; the bytes alone cannot show it.
OwnerArtifacts = Mapping[tuple[str, str, str], bytes | None]

# law_ir.schema.yaml#solver_obligations
SOURCE_OBLIGATION = (
    "law_source_digest_equals_the_semantic_digest_of_the_owner_record_at_its_revision"
)
GUARD_OBLIGATION = (
    "a_guard_that_is_unsatisfiable_within_bounds_is_vacuous_and_is_reported_by_a_"
    "consistency_query_not_by_this_schema"
)
# Held by judge_law and query_result for every law, so they are not judged law by law.
OBLIGATIONS_HELD_BY_CONSTRUCTION = frozenset(
    {
        "every_query_result_is_recorded_as_a_validation_receipt_and_unknown_is_never_pass",
        "no_result_is_pass_while_the_law_ir_records_an_unbounded_domain_entry_and_"
        "bounded_reachability_unsat_is_never_pass",
    }
)
SATISFIED = "satisfied"
VIOLATED = "violated"
UNDECIDED = "undecided"
# The two forms the Foundation's specimens use: a top-level field, or the entry of a top-level list
# with that id. The schema states no locator grammar, so any other form leaves the source undecided.
_LOCATOR = re.compile(r"(?P<field>[^.\[\]]+)(?:\[id=(?P<id>[^\[\]]+)\])?")
# Most severe first; the law and the stage take the first one present.
_SEVERITY = (INVALID, FAIL, UNKNOWN, PASS)
_REASON_ORDER = (
    BINDING_CAPABILITY_UNKNOWN,
    BINDING_PROVIDER_UNRESOLVED,
    SOLVER_UNREGISTERED,
    SOLVER_INCONCLUSIVE,
    LAW_RESULT_CEILING,
    SOLVER_OBLIGATION_UNSATISFIED,
)


@dataclass(frozen=True)
class SatOutcome:
    status: str
    assertion_count: int
    reason_unknown: str | None
    rlimit: int
    model: Any = None


# --- the binding ------------------------------------------------------------------------------


@dataclass(frozen=True)
class LocalSATBinding:
    """The admitted binding entry that authorizes this solver, or none.

    Without an entry the binding is unadmitted and judges nothing. Nothing here asserts
    qualification: :meth:`gaps` derives it from the entry's own facts.
    """

    entry: Mapping[str, Any] | None = None
    owner: str | None = None
    rlimit: int = DEFAULT_RLIMIT

    @classmethod
    def from_catalog(
        cls,
        catalog: Mapping[str, Any],
        solver: StageSolver,
        *,
        rlimit: int = DEFAULT_RLIMIT,
    ) -> LocalSATBinding:
        """The catalog's one validation binding for *solver*; unadmitted when it has none.

        Refuses (``UnresolvedReference``) an entry this module does not realize exactly: another
        family, stage, IR or schema, or one that changes what a result means.
        """
        entries = [
            b
            for b in catalog.get("bindings") or []
            if isinstance(b, Mapping) and b.get("solver_ref") == solver.solver_ref
        ]
        if not entries:
            return cls(rlimit=rlimit)
        problems = (
            ["more_than_one_binding_realizes_the_solver"]
            if len(entries) > 1
            else _entry_problems(entries[0], solver)
        )
        if problems:
            raise UnresolvedReference(
                "the binding catalog entry is not one LocalSATBinding realizes",
                diagnostics={
                    "solver_ref": solver.solver_ref,
                    "binding_refs": [b.get("id") for b in entries],
                    "problems": problems,
                },
            )
        return cls(
            entry=entries[0],
            owner=(catalog.get("authority") or {}).get("owner"),
            rlimit=rlimit,
        )

    @property
    def admitted(self) -> bool:
        return self.entry is not None

    @property
    def binding_ref(self) -> str | None:
        return None if self.entry is None else self.entry["id"]

    def _provider(self) -> Mapping[str, Any]:
        return (self.entry or {}).get("provider") or {}

    def gaps(self) -> list[dict[str, str]]:
        """What still keeps the binding ``incompatible_until_resolved``; empty when qualified.

        A capability needs status ``provided`` and a vendor citation, recorded the way
        ``l9.binding/provider/mongodb@1`` records a fact, and a runtime qualification that was
        executed and passed. Any other value, or a shape this does not recognise, stays a gap.
        """
        out: list[dict[str, str]] = []
        capabilities = (self.entry or {}).get("required_capabilities") or {}
        for name, fact in sorted(capabilities.items()):
            gap = _capability_gap(fact if isinstance(fact, Mapping) else {})
            if gap is not None:
                out.append({"subject": f"required_capabilities.{name}", "gap": gap})
        version = self._provider().get("version")
        if version != Z3_PINNED_VERSION:
            out.append(
                {
                    "subject": "provider.version",
                    "gap": "provider_version_unresolved"
                    if version in (None, "UNRESOLVED")
                    else "provider_version_is_not_the_compiler_pin",
                }
            )
        gap = _artifact_gap(self._provider().get("artifact_digest"))
        if gap is not None:
            out.append({"subject": "provider.artifact_digest", "gap": gap})
        return out

    def unqualified_reason(self) -> str | None:
        gaps = [g["gap"] for g in self.gaps()]
        if any(g.startswith("capability_") for g in gaps):
            return BINDING_CAPABILITY_UNKNOWN
        return BINDING_PROVIDER_UNRESOLVED if gaps else None

    def provider_version(self) -> dict[str, Any]:
        """The provider version and artifact digest *the binding entry* states."""
        return {
            "version": self._provider().get("version"),
            "artifact_digest": self._provider().get("artifact_digest"),
        }

    def identity(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "binding_ref": self.binding_ref,
            "admitted": self.admitted,
            "compiler_pin": {
                "distribution": Z3_DISTRIBUTION,
                "version": Z3_PINNED_VERSION,
            },
            "rlimit": self.rlimit,
            "random_seed": RANDOM_SEED,
        }
        if self.entry is not None:
            gaps = self.gaps()
            out |= {
                "class": self.entry["class"],
                "entry_digest": digest(dict(self.entry)),
                "provider": self.provider_version(),
                "qualification": {
                    "status": INCOMPATIBLE_UNTIL_RESOLVED if gaps else QUALIFIED,
                    "gaps": gaps,
                    "requires": [
                        self.entry.get("capability_rule"),
                        self._provider().get("pin_rule"),
                    ],
                    "owner": self.owner,
                },
            }
        return out


def _text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _capability_gap(fact: Mapping[str, Any]) -> str | None:
    """Why the recorded *fact* does not establish its capability, or None."""
    if fact.get("status") == "not_provided":
        return "capability_not_provided"
    if fact.get("status") != "provided":
        return "capability_unknown"
    basis = fact.get("fact_basis")
    if basis != "vendor_statement" and not (
        basis == "inference_from_vendor_statements" and _text(fact.get("inference"))
    ):
        return "capability_without_vendor_fact_basis"
    citations = fact.get("citations")
    if (
        not isinstance(citations, list)
        or not citations
        or not all(
            isinstance(c, Mapping)
            and _text(c.get("url"))
            and c["url"].startswith("https://")
            and _text(c.get("quote"))
            for c in citations
        )
    ):
        return "capability_without_vendor_citation"
    qualification = fact.get("runtime_qualification_obligation")
    if (
        not isinstance(qualification, Mapping)
        or qualification.get("status") != "executed"
    ):
        return "capability_without_executed_runtime_qualification"
    # No admitted field records the outcome here. ``verdict: pass`` is how the Foundation's runtime
    # receipt states one, and a key outside this shape may state another.
    if qualification.get("verdict") != PASS or set(qualification) - _QUALIFICATION_KEYS:
        return "capability_without_passing_runtime_qualification"
    return None


def _artifact_gap(artifact: Any) -> str | None:
    """Why *artifact* is not shown to be the solver that answers here, or None."""
    if artifact is None:
        return "provider_artifact_digest_unresolved"
    if not isinstance(artifact, str) or artifact not in Z3_PINNED_ARTIFACTS:
        return "provider_artifact_digest_is_not_in_the_compiler_lock"
    if artifact != installed_artifact():
        return "provider_artifact_is_not_shown_to_be_the_installed_solver"
    return None


def _entry_problems(entry: Mapping[str, Any], solver: StageSolver) -> list[str]:
    expected = {
        "class": "validation",
        "family": BINDING_FAMILY,
        "stage": solver.stage_id,
        "source_ir": "law_ir",
        "schema_ref": LAW_IR_SCHEMA_ID,
    }
    problems = [
        f"{field}_is_not_{want}"
        for field, want in expected.items()
        if entry.get(field) != want
    ]
    ownership = (entry.get("provider") or {}).get("semantic_ownership") or {}
    if ownership.get("implied") is not False:
        problems.append("provider_claims_semantic_ownership")
    encoding = entry.get("encoding") or {}
    if not str(encoding.get("result_mapping") or "").startswith(RESULT_MAPPING_REF):
        problems.append("result_mapping_is_not_taken_by_reference")
    if NARROW_ONLY_RULE not in (entry.get("rules") or []):
        problems.append("narrow_only_rule_is_missing")
    problems += [
        f"encoding_declares_unrealized_{key}"
        for key in sorted(set(encoding) - _REALIZED_ENCODING_KEYS)
    ]
    problems += [f"restates_{key}" for key in sorted(_restated(entry))]
    declared = entry.get("required_capabilities")
    if not isinstance(declared, Mapping) or not declared:
        problems.append("no_required_capability_is_declared")
    else:
        problems += [
            f"required_capability_is_not_declared:{name}"
            for name in _RELIED_ON_CAPABILITIES
            if name not in declared
        ]
    return problems


def _restated(node: Any) -> set[str]:
    if isinstance(node, Mapping):
        return (set(node) & _REINTERPRETING_KEYS).union(
            *(_restated(child) for child in node.values())
        )
    if isinstance(node, list):
        return set().union(*(_restated(child) for child in node))
    return set()


# --- the solver -------------------------------------------------------------------------------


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


def installed_artifact() -> str | None:
    """The pinned artifact the solver in this process came from, or None when that is not shown.

    The version string names all nine artifacts, and the installer writes the installed metadata.
    So the package files themselves are compared with the artifact's. The loaded library must be one
    of them: z3 looks in the working directory before its own package.
    """
    z3 = z3_module()
    if z3 is None:
        return None
    package = Path(z3.__file__).parent.resolve()
    library = _loaded_library(z3)
    if library is None or library.parent.resolve() != package / "lib":
        return None
    return _artifact_of(package)


class _SymbolInfo(ctypes.Structure):
    """``Dl_info`` of dladdr(3)."""

    _fields_ = [
        ("file", ctypes.c_char_p),
        ("base", ctypes.c_void_p),
        ("symbol", ctypes.c_char_p),
        ("address", ctypes.c_void_p),
    ]


def _loaded_library(z3: Any) -> Path | None:
    """The file z3's functions were loaded from, or None where the platform does not say."""
    try:
        dladdr = ctypes.CDLL(None).dladdr
    except (AttributeError, OSError, TypeError):  # no POSIX dynamic loader
        return None
    info = _SymbolInfo()
    # The wrappers of the pinned version hold the library's own function here.
    function = ctypes.cast(z3.z3core.Z3_mk_solver.__defaults__[0].f, ctypes.c_void_p)
    if not dladdr(function, ctypes.byref(info)) or not info.file:
        return None
    return Path(os.fsdecode(info.file))


@cache
def _artifact_of(package: Path) -> str | None:
    files = {
        file.relative_to(package): file for file in package.rglob("*") if file.is_file()
    }
    found = _contents(
        {
            f"z3/{name.as_posix()}": file.read_bytes()
            for name, file in files.items()
            if "__pycache__" not in name.parts
        }
    )
    return next((a for a, c in Z3_PINNED_ARTIFACTS.items() if c == found), None)


def _contents(files: Mapping[str, bytes]) -> str:
    """The digest of package files by name, the same from a wheel as from its installation."""
    return digest({name: digest_bytes(raw) for name, raw in files.items()})


def check_satisfiable(
    z3: Any,
    assertions: Sequence[Any],
    *,
    rlimit: int = DEFAULT_RLIMIT,
    context: Any = None,
) -> SatOutcome:
    """Decide the conjunction of *assertions* with a fresh, deterministically configured solver."""
    solver = z3.Solver(ctx=context)
    solver.set("random_seed", RANDOM_SEED)
    solver.set("rlimit", rlimit)
    for assertion in assertions:
        solver.add(assertion)
    result = solver.check()
    if result == z3.sat:
        return SatOutcome(SAT, len(assertions), None, rlimit, solver.model())
    if result == z3.unsat:
        return SatOutcome(UNSAT, len(assertions), None, rlimit)
    return SatOutcome(
        SOLVER_UNKNOWN, len(assertions), str(solver.reason_unknown()), rlimit
    )


# --- results (law_ir.schema.yaml#result_mapping) ----------------------------------------------


def query_result(
    kind: str, raw_answer: str | None, *, unbounded_domain: bool
) -> tuple[str, str | None]:
    """The verdict *raw_answer* has for a query of *kind*, and the qualifier of a ceiling.

    ``unbounded_domain`` says whether the law IR records that reason; it caps the UNSAT of a proving
    query, which would otherwise rest on steps the bounds excluded.
    """
    if raw_answer not in (SAT, UNSAT):
        return UNKNOWN, None
    if kind in WITNESS_KINDS:
        return (PASS if raw_answer == SAT else FAIL), None
    if raw_answer == SAT:
        return FAIL, None
    if kind == BOUNDED_REACHABILITY:
        return UNKNOWN, BOUNDED_K
    return (UNKNOWN, WITHIN_DECLARED_BOUNDS) if unbounded_domain else (PASS, None)


def _ordered(reasons: set[str]) -> list[str]:
    return [r for r in _REASON_ORDER if r in reasons]


def _judge_query(
    query: Mapping[str, Any],
    encoder: LawEncoder | None,
    binding: LocalSATBinding,
    *,
    unbounded_domain: bool,
) -> dict[str, Any]:
    kind = query["kind"]
    evidence: dict[str, Any] = {"query_kind": kind, "raw_answer": None}
    if kind == BOUNDED_REACHABILITY:
        evidence["k"] = query["k"]
    reasons: set[str] = set()
    if encoder is None:
        reasons.add(SOLVER_UNREGISTERED)
    elif encoder.cost(query) > MAX_ENCODED_TERMS:
        evidence["solver_reason_unknown"] = (
            f"the query encodes more than {MAX_ENCODED_TERMS} terms"
        )
        reasons.add(SOLVER_INCONCLUSIVE)
    else:
        encoded = encoder.encode(query)
        outcome = check_satisfiable(
            encoder.z3,
            encoded.assertions,
            rlimit=binding.rlimit,
            context=encoded.context,
        )
        evidence["raw_answer"] = outcome.status
        if outcome.status == SAT:
            evidence["model"] = encoded.witness(outcome.model)
        elif outcome.status == SOLVER_UNKNOWN:
            evidence["solver_reason_unknown"] = outcome.reason_unknown
            reasons.add(SOLVER_INCONCLUSIVE)
    result, qualifier = query_result(
        kind, evidence["raw_answer"], unbounded_domain=unbounded_domain
    )
    if qualifier is not None:
        evidence["qualifier"] = qualifier
        reasons.add(LAW_RESULT_CEILING)
    unqualified = binding.unqualified_reason()
    if unqualified is not None:
        result = UNKNOWN
        reasons.add(unqualified)
    return {
        "applicable_constraint_refs": [query["id"]],
        "result": result,
        "unknown_reasons": _ordered(reasons),
        "evidence": evidence,
    }


# --- solver obligations (law_ir.schema.yaml#solver_obligations) ---------------------------------


def _obligation(name: str, status: str, finding: str | None, **facts: Any) -> dict:
    return {"obligation": name, "status": status, "finding": finding, **facts}


def _source_obligation(
    law: Mapping[str, Any], owner_artifacts: OwnerArtifacts
) -> dict[str, Any]:
    """Compare ``law.source.digest`` with the semantic digest of the owner record it names."""
    source = law["source"]
    key = (law["owner"], source["artifact"], source["revision"])

    def outcome(status: str, finding: str | None, **facts: Any) -> dict[str, Any]:
        return _obligation(SOURCE_OBLIGATION, status, finding, **facts)

    if key not in owner_artifacts:
        return outcome(UNDECIDED, "owner_artifact_not_supplied")
    raw = owner_artifacts[key]
    if raw is None:
        return outcome(VIOLATED, "owner_artifact_missing_at_revision")
    facts: dict[str, Any] = {"owner_artifact_digest": digest_bytes(raw)}
    located = _LOCATOR.fullmatch(source["locator"])
    if located is None:
        return outcome(UNDECIDED, "locator_form_not_supported", **facts)
    try:
        artifact = load_document_bytes(source["artifact"], raw).document
    except InvalidSpec:
        return outcome(UNDECIDED, "owner_artifact_unreadable", **facts)
    field, wanted = located["field"], located["id"]
    records = (
        [artifact[field]] if isinstance(artifact, Mapping) and field in artifact else []
    )
    if wanted is not None:
        entries = records[0] if records and isinstance(records[0], list) else []
        records = [
            e for e in entries if isinstance(e, Mapping) and e.get("id") == wanted
        ]
    if not records:
        return outcome(VIOLATED, "owner_record_missing_at_revision", **facts)
    if len(records) > 1:
        return outcome(UNDECIDED, "locator_names_more_than_one_record", **facts)
    if undigestible(records[0]) is not None:
        return outcome(UNDECIDED, "owner_record_has_no_semantic_digest", **facts)
    facts["owner_record_digest"] = digest(records[0])
    if facts["owner_record_digest"] != source["digest"]:
        return outcome(VIOLATED, "source_digest_is_not_the_owner_records", **facts)
    return outcome(SATISFIED, None, **facts)


def _guard_obligation(
    encoder: LawEncoder | None, binding: LocalSATBinding
) -> tuple[dict[str, Any], str | None]:
    """Ask the solver for each branch guard whether any state and input within bounds satisfies it.

    A consistency query cannot show a dead guard while another branch still applies, so the guards
    are asked for directly. Also returns why the law is unknown when an answer is missing.
    """
    if encoder is None:
        return (
            _obligation(GUARD_OBLIGATION, UNDECIDED, "no_solver"),
            SOLVER_UNREGISTERED,
        )
    answers = {
        ref: check_satisfiable(
            encoder.z3, asked.assertions, rlimit=binding.rlimit, context=asked.context
        ).status
        for ref, asked in encoder.guards()
    }
    facts = {
        "guards_unsatisfiable_within_bounds": sorted(
            ref for ref, answer in answers.items() if answer == UNSAT
        ),
        "guards_not_decided": sorted(
            ref for ref, answer in answers.items() if answer not in (SAT, UNSAT)
        ),
    }
    unqualified = binding.unqualified_reason()
    if unqualified is not None:
        return (
            _obligation(GUARD_OBLIGATION, UNDECIDED, "binding_not_qualified", **facts),
            unqualified,
        )
    if facts["guards_unsatisfiable_within_bounds"]:
        return (
            _obligation(GUARD_OBLIGATION, VIOLATED, "a_guard_is_vacuous", **facts),
            SOLVER_OBLIGATION_UNSATISFIED,
        )
    if facts["guards_not_decided"]:
        return (
            _obligation(GUARD_OBLIGATION, UNDECIDED, "solver_inconclusive", **facts),
            SOLVER_INCONCLUSIVE,
        )
    return _obligation(GUARD_OBLIGATION, SATISFIED, None, **facts), None


def _solver_obligations(
    law: Mapping[str, Any],
    schema: Mapping[str, Any],
    encoder: LawEncoder | None,
    binding: LocalSATBinding,
    owner_artifacts: OwnerArtifacts,
) -> tuple[list[dict[str, Any]], set[str]]:
    """Every obligation judged for this law, and the typed reasons that keep it from ``pass``."""
    source = _source_obligation(law, owner_artifacts)
    guards, reason = _guard_obligation(encoder, binding)
    judged = [source, guards]
    known = {SOURCE_OBLIGATION, GUARD_OBLIGATION} | OBLIGATIONS_HELD_BY_CONSTRUCTION
    judged += [
        _obligation(name, UNDECIDED, "not_realized_by_this_compiler")
        for name in schema.get("solver_obligations") or []
        if name not in known
    ]
    reasons = {reason} if reason is not None else set()
    if any(o["status"] != SATISFIED for o in judged if o is not guards):
        reasons.add(SOLVER_OBLIGATION_UNSATISFIED)
    return judged, reasons


# --- one law ----------------------------------------------------------------------------------


def judge_law(
    document: Any,
    schema: Mapping[str, Any],
    solver: StageSolver,
    binding: LocalSATBinding,
    z3: Any | None,
    owner_artifacts: OwnerArtifacts | None = None,
) -> dict[str, Any]:
    """One law's result and one record per query, each with the validation receipt fields.

    A document the schema rejects is ``invalid`` whether or not the binding is qualified, and never
    reaches the solver. *owner_artifacts* holds the owner bytes the law's source digest is compared
    with. ``#result_mapping.law_result`` gives a source that differs, or a missing record, no result
    of its own; both fall under its "Otherwise UNKNOWN".
    """
    violations = law_ir_violations(document, schema)
    declared = document.get("law_ir_digest") if isinstance(document, Mapping) else None
    record: dict[str, Any] = {
        "receipt_family": VALIDATION_RECEIPT,
        "candidate_ref": None,
        "candidate_digest": declared if is_semantic_digest(declared) else None,
        "validator_or_solver_ref": solver.solver_ref,
        "provider_binding_ref": binding.binding_ref,
        "validator_or_solver_version": binding.provider_version(),
        "validation_profile_or_ruleset_digest": digest(dict(schema)),
    }
    if violations:
        return {
            **record,
            "applicable_constraint_refs": sorted({v[0] for v in violations}),
            "result": INVALID,
            "unknown_reasons": [],
            "evidence": {
                "violations": [
                    {"rule": rule, "location": location, "detail": detail}
                    for rule, location, detail in violations
                ]
            },
            "queries": [],
        }
    law = document["law"]
    record["candidate_ref"] = f"{LAW_IR}#{law['ref']}"
    normal = normalize(document)
    variables_digest = digest(normal["variables"])
    encoder = None if z3 is None else LawEncoder(z3, document)
    unbounded = records_unbounded_domain(document)
    queries = []
    for query in normal["queries"]:
        judged = _judge_query(query, encoder, binding, unbounded_domain=unbounded)
        judged["evidence"]["declared_variables_digest"] = variables_digest
        queries.append({**record, **judged})
    blockers = pass_blockers(document)
    obligations, unmet = _solver_obligations(
        law, schema, encoder, binding, owner_artifacts or {}
    )
    results = {q["result"] for q in queries}
    if FAIL in results:
        result = FAIL
    elif results == {PASS} and not blockers and not unmet:
        result = PASS
    else:
        result = UNKNOWN
    reasons = {r for q in queries for r in q["unknown_reasons"]} | unmet
    if blockers:
        reasons.add(LAW_RESULT_CEILING)
    return {
        **record,
        "applicable_constraint_refs": [o["id"] for o in law["obligations"]],
        "result": result,
        "unknown_reasons": _ordered(reasons) if result == UNKNOWN else [],
        "evidence": {
            "query_results": {
                q["applicable_constraint_refs"][0]: q["result"] for q in queries
            },
            "pass_blockers": blockers,
            "solver_obligations": obligations,
            "declared_variables_digest": variables_digest,
        },
        "queries": queries,
    }


# --- Stage 7 ----------------------------------------------------------------------------------


def laws_validator(
    binding: LocalSATBinding,
    law_ir_schema_loader: Callable[[], Mapping[str, Any] | None],
    *,
    z3_loader: Callable[[], Any | None] = z3_module,
) -> Callable[[StageSolver, Mapping[str, Any]], StageVerdict]:
    """A Stage 7 validator realized by *binding*; register it under the profile's own solver id.

    *law_ir_schema_loader* returns the admitted ``l9.schema/law-ir@1`` document, or None. It is
    called only when there is a law to check. The stage takes the most severe law result; it passes
    only when every supplied law passes.
    """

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
        evidence: dict[str, Any] = {"binding": binding.identity()}
        documents = list(subject.get(LAW_DOCUMENTS) or ())
        if not documents:
            evidence["detail"] = f"no {LAW_IR} document is supplied to this stage"
            return unknown_verdict(solver, INPUTS_UNRESOLVED, evidence)
        if not binding.admitted:
            evidence["detail"] = "no admitted binding entry authorizes this solver"
            return unknown_verdict(solver, BINDING_UNADMITTED, evidence)
        law_ir_schema = law_ir_schema_loader()
        if law_ir_schema is None:
            evidence["detail"] = f"{LAW_IR_SCHEMA_ID} is not resolved from the lock"
            return unknown_verdict(solver, INPUTS_UNRESOLVED, evidence)
        z3 = z3_loader()
        if z3 is None:
            evidence["detail"] = (
                f"{Z3_DISTRIBUTION}=={Z3_PINNED_VERSION} is not installed"
            )
        owner_artifacts = subject.get(LAW_OWNER_ARTIFACTS) or {}
        laws = [
            judge_law(d, law_ir_schema, solver, binding, z3, owner_artifacts)
            for d in documents
        ]
        evidence["laws"] = laws
        results = {law["result"] for law in laws}
        result = next(r for r in _SEVERITY if r in results)
        if result != UNKNOWN:
            return verdict(solver, result, evidence)
        reasons = _ordered({r for law in laws for r in law["unknown_reasons"]})
        return unknown_verdict(solver, reasons[0], evidence)

    return validate
