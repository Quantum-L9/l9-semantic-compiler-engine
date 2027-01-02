"""Birth closure (ADR-0007): the conformance closure and birth requirements a factory birth consumes.

One command, ``l9-semantic-compiler birth-closure``, run for every product the factory births:

1. birth requirements (:mod:`..passes.birth_requirements`): conformance need, the profile admission
   candidates ``.github`` must admit, and the birth class;
2. when conformance is required (``conformance.final_conformance_required: true``), the full
   conformance closure, or a refusal -- never a silent omission:

   * Stages 1-6 exactly as :func:`.rehearsal.rehearse` runs them (product gate, the declared
     conformance files, harness surface, Stage 8 fixture IR, Stage 12 conformance IR, the pytest/v2
     suite), validated against the candidate schemas bound by ``l9.binding/conformance-closure@1``
     (``resources/conformance/BINDING.yaml``, byte- and digest-verified before use);
   * for a product with several conformance classes, one fixture-case set per declared class and
     the lock's per-class profile binding (ADR-0008), combined into one conformance IR and recorded
     per class under the closure's ``fixture_case_sets``;
   * the conformance driver factory the RepositorySpec declares
     (``repository_structure.conformance_driver``, ``module:factory``), checked statically by
     :func:`..passes.driver_factory.resolve_driver_factory`; never imported;
   * Stages 13-15 (``node-build``), for ``product.kind: node`` only: the node artifact and its
     evidence (``evidence/artifact-manifest.yaml`` + ``evidence/compilation-receipt.yaml``), the
     exact subject the conformance runner binds;
   * for any other kind (DEP-C): no Node stage, no Gate transport, no constellation identity. The
     kind may not expose Gate actions (an inbound adapter or a transport contract), the target
     binding must be an admitted binding for that kind (otherwise the typed refusal of
     :mod:`..passes.binding_selection`, at the ``binding`` stage), and the product is lowered
     (Stages 13-14) under that binding, from the ImplementationIR contract the binding's own rules
     declare; the conformance closure is still built in full or refused;
   * a ``dependency`` that declares conformance cases, and a ``service`` (ADR-0032), gets
     ``l9.conformance-closure/v3`` (:mod:`.dependency_closure`, ADR-0014, ADR-0025): bound product source plus the package build as
     the subject, the compiled packages it was built against, and a ``local-call/v2`` case table. It
     needs no driver and no harness surface.

   Any refusal of any step refuses the whole closure (exit 2), listing every typed refusal met.

Nothing here executes product code or the suite, and nothing here is authority. A closure records
``authority_status: candidate_not_admitted`` (L9-DERIVED-001), unless it is a dependency's, compiled
from admitted inputs at the release :func:`admitted_release` records: that one states ``admitted``, a
claim the runner checks. A conformance run over either is evidence only (L9-EVIDENCE-001).

Output (``<out>`` must lie outside the product source tree)::

    <out>/birth-requirements.json            l9.semantic-compiler.birth-requirements/v1 (always)
    <out>/conformance/closure.json           l9.conformance-closure/v1 (only when required)
    <out>/conformance/conformance-ir.json    l9.conformance-ir/v1
    <out>/conformance/fixture-ir.json        l9.fixture-ir/v1 (lowered)
    <out>/conformance/suite/*                pytest/v2 rendered suite
    <out>/conformance/node/**                node-build output (package + evidence; node only)

For a dependency closure (``l9.conformance-closure/v3``) the suite is one data file, there is no
``node/``, and there are further::

    <out>/conformance/subject/**             the importable source conformance runs
    <out>/conformance/subject-manifest.yaml  l9-conformance/source-subject-manifest@0
    <out>/conformance/subject-evidence.json  which subject file is generated, which product-authored
    <out>/conformance/package/**             package-build output (generated files + evidence)
    <out>/conformance/consumed/<n>/**        each compiled package the product was built against
    <out>/birth-package/**                   Repo.mk, .l9/ci.json, repository contracts, documents

A refused run removes every file a previous run wrote there, so no stale closure survives.
"""

from __future__ import annotations

import copy
import json
import shutil
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from importlib import resources
from pathlib import Path
from typing import Any

import yaml

from ..engine.canonical import digest, digest_bytes
from ..engine.errors import (
    InvalidRequest,
    OutputPathForbidden,
    SemanticCompilerError,
    TargetBindingMissing,
    TargetCapabilityInsufficient,
    UnsatisfiedPrecondition,
)
from ..engine.loader import load_document, require_unrepeated_keys
from ..passes.binding_selection import applicable_bindings, select_target_binding
from ..passes.birth_ready import verify_birth_ready
from ..passes.birth_requirements import (
    BIRTH_REQUIREMENTS_SCHEMA,
    admission_candidates,
    birth_class,
    conformance_requirement,
)
from ..passes.declared_shapes import require_declared_shapes
from ..passes.driver_factory import (
    declared_harness_data_files,
    resolve_driver_factory,
)
from ..passes.fixture_lowering import FIXTURE_IR_SCHEMA_V2, FIXTURE_IR_V2_KEY
from ..passes.harness_surface import HARNESS_SURFACE_SCHEMA_V2
from ..passes.packaging import INCLUDE_VERIFIED_BOUND_SOURCE
from ..passes.witness_suite import WITNESS_FIELD
from . import compiler as _compiler
from .compiler import (
    NODE_STAGE,
    PACKAGE_STAGE,
    ImplementationBuild,
    ImplementationV2Candidate,
    ProductBuild,
    SemanticCompiler,
    compile_implementation,
    compile_node,
    compile_product,
    reuse_node_stage,
    reuse_package_stage,
    write_node_build,
    write_package_build,
    write_repo_contracts,
)
from .dependency_closure import (
    DEPENDENCY_KIND,
    PACKAGE_DIR,
    SERVICE_KIND,
    DependencyConformance,
    _birth_package,
    compile_dependency_conformance,
    declared_witness_suite,
    declares_cases,
)
from .rehearsal import rehearse
from .service_readiness import (
    NOT_DEFINED,
    ServiceEvidence,
    admitted_kind_rules,
    judge_service,
    no_known_server_in,
    service_refusals,
)

CLOSURE_SCHEMA = "l9.conformance-closure/v1"
BINDING_REF = "l9.binding/conformance-closure@1"
REQUIREMENTS_FILE = "birth-requirements.json"
CONFORMANCE_DIR = "conformance"
BIRTH_PACKAGE_DIR = "birth-package"
CLOSURE_FILE = "closure.json"
IR_FILE = "conformance-ir.json"
FIXTURE_IR_FILE = "fixture-ir.json"
SUITE_DIR = "suite"
NODE_DIR = "node"
NODE_MANIFEST = "evidence/artifact-manifest.yaml"
NODE_RECEIPT = "evidence/compilation-receipt.yaml"
DRIVER_FIELD = "repository_structure.conformance_driver"
NODE_KIND = "node"
GATE_ACTION_ENTRY_MODE = "gate_action"
_SCHEMA_KEYS = ("fixture_ir", "conformance_ir", "harness_surface")


class BirthClosureRefused(UnsatisfiedPrecondition):
    """A required conformance closure cannot be built; ``diagnostics['refusals']`` lists why."""


@dataclass(frozen=True)
class BirthClosure:
    requirements: dict[str, Any]
    files: dict[str, bytes] = field(
        default_factory=dict
    )  # path under conformance/ -> bytes
    node: Any = None  # NodeBuild, written to conformance/node
    package: Any = None  # PackageBuild, written to conformance/package
    birth_package: Any = None  # RepoContractsBuild, written to birth-package
    # stage -> digest of the checkpoint it was taken from; reported, and in no file (docs/adr/0043)
    reused_stages: Mapping[str, str] = field(default_factory=dict)


def _json_bytes(document: Any) -> bytes:
    return (
        json.dumps(document, sort_keys=True, indent=1, ensure_ascii=False) + "\n"
    ).encode()


def bound_schemas() -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    """The binding record and its three schema documents, each verified against the record."""
    base = resources.files("l9_semantic_compiler") / "resources" / "conformance"
    binding = yaml.safe_load((base / "BINDING.yaml").read_bytes())
    schemas: dict[str, dict[str, Any]] = {}
    for key in _SCHEMA_KEYS:
        pin = binding["schemas"][key]
        raw = (base / pin["path"]).read_bytes()
        # SHA-256 is the verification; git_blob_sha1 is provenance (tests prove it).
        observed = digest_bytes(raw)
        if observed != pin["digest"]:
            raise UnsatisfiedPrecondition(
                f"bound {key} schema bytes do not match {BINDING_REF}",
                diagnostics={
                    "schema": key,
                    "observed": observed,
                    "expected": pin["digest"],
                },
            )
        schemas[key] = yaml.safe_load(raw)
    return binding, schemas


def rehearsal_schemas(schemas: Mapping[str, Any]) -> dict[str, Any]:
    """The bound schemas plus the candidate v2 schemas a v2 surface or v2 fixture IR is checked against."""
    _, v2_schema = bound_harness_surface_v2()
    _, fixture_v2_schema = bound_fixture_ir_v2()
    return {
        **schemas,
        HARNESS_SURFACE_V2_KEY: v2_schema,
        FIXTURE_IR_V2_KEY: fixture_v2_schema,
    }


FIXTURE_IR_V2_RECORD = "FIXTURE_IR_V2.yaml"
# The closure's schema-binding entry for the fixture IR the closure carries, v1 or v2.
FIXTURE_IR_BINDING_KEY = "fixture_ir"


def bound_fixture_ir_v2() -> tuple[dict[str, Any], dict[str, Any]]:
    """The candidate ``l9.binding/conformance-closure@2`` record and its ``l9.fixture-ir/v2`` schema.

    Quantum-L9/.github#369, v3.57.0 (option A). Read only when a product's fixture document declares
    ``l9.fixture-ir/v2`` (:func:`_schema_bindings` records it then), so a v1 closure carries none of it.
    """
    base = resources.files("l9_semantic_compiler") / "resources" / "conformance"
    record = yaml.safe_load((base / FIXTURE_IR_V2_RECORD).read_bytes())
    pin = record["schemas"][FIXTURE_IR_V2_KEY]
    raw = (base / pin["path"]).read_bytes()
    observed = digest_bytes(raw)
    if observed != pin["digest"]:
        raise UnsatisfiedPrecondition(
            f"bound {FIXTURE_IR_V2_KEY} schema bytes do not match {record['binding_ref']}",
            diagnostics={
                "schema": FIXTURE_IR_V2_KEY,
                "observed": observed,
                "expected": pin["digest"],
            },
        )
    return record, yaml.safe_load(raw)


ADMITTED_RELEASE_RECORD = "ADMITTED_RELEASE.yaml"


def admitted_release() -> dict[str, Any]:
    """The ``l9.binding/conformance-closure@3`` record: the closure schemas of one admitted release.

    Its digests must be those of the files :func:`bound_schemas` verified, so what a closure states as
    admitted is what it was validated against.
    """
    base = resources.files("l9_semantic_compiler") / "resources" / "conformance"
    record = yaml.safe_load((base / ADMITTED_RELEASE_RECORD).read_bytes())
    verified = bound_schemas()[0]["schemas"]
    for key, pin in record["schemas"].items():
        held = verified[key]
        if (pin["ref"], pin["digest"]) != (held["ref"], held["digest"]):
            raise UnsatisfiedPrecondition(
                f"{record['binding_ref']} binds a schema the compiler does not validate against",
                diagnostics={
                    "schema": key,
                    "bound": pin["digest"],
                    "held": held["digest"],
                },
            )
    return record


def _dependency_schema_binding(
    binding: Mapping[str, Any],
    fixture_schema: str,
    authority_revision: str,
    candidate: ImplementationV2Candidate | None,
) -> dict[str, Any]:
    """The schema binding of a dependency closure, ``admitted`` only for an admitted build.

    *authority_revision* comes from the verified bytes of the lock, never from its label. A build at
    any other revision, or one that read an unadmitted candidate, keeps the candidate binding. So does
    one whose fixture IR is ``l9.fixture-ir/v2``: the release admits that schema, but l9-conformance
    0.4.0 issues a receipt for an admitted closure only over ``l9.fixture-ir/v1`` (docs/adr/0025).
    """
    v2 = fixture_schema == FIXTURE_IR_SCHEMA_V2
    release = admitted_release()
    source = release["source"]
    if (
        candidate is not None
        or v2
        or authority_revision != f"{source['repository']}@{source['revision']}"
    ):
        return _schema_bindings(binding, fixture_ir_v2=v2)
    return {
        "binding_ref": release["binding_ref"],
        "authority_status": release["authority_status"],
        "source": dict(source),
        "schemas": {
            k: {"ref": v["ref"], "digest": v["digest"]}
            for k, v in release["schemas"].items()
        },
    }


HARNESS_SURFACE_V2_KEY = "harness_surface_v2"
HARNESS_SURFACE_V2_RECORD = "HARNESS_SURFACE_V2.yaml"


def bound_harness_surface_v2() -> tuple[dict[str, Any], dict[str, Any]]:
    """The candidate ``l9.harness-surface/v2`` pin and its schema, verified against the pin.

    Read only when a product's surface is v2 (:func:`_schema_bindings` records it then), so a v1
    closure carries none of it.
    """
    base = resources.files("l9_semantic_compiler") / "resources" / "conformance"
    record = yaml.safe_load((base / HARNESS_SURFACE_V2_RECORD).read_bytes())
    pin = record["schemas"][HARNESS_SURFACE_V2_KEY]
    raw = (base / pin["path"]).read_bytes()
    observed = digest_bytes(raw)
    if observed != pin["digest"]:
        raise UnsatisfiedPrecondition(
            "bound harness_surface_v2 schema bytes do not match its candidate pin",
            diagnostics={
                "schema": HARNESS_SURFACE_V2_KEY,
                "observed": observed,
                "expected": pin["digest"],
            },
        )
    return record, yaml.safe_load(raw)


def _schema_bindings(
    binding: Mapping[str, Any],
    *,
    harness_surface_v2: bool = False,
    fixture_ir_v2: bool = False,
) -> dict[str, Any]:
    record = {
        "binding_ref": binding["binding_ref"],
        "authority_status": binding["authority_status"],
        "source": dict(binding["source"]),
        "schemas": {
            k: {"ref": v["ref"], "digest": v["digest"]}
            for k, v in sorted(binding["schemas"].items())
        },
    }
    if harness_surface_v2:
        # Only a v2 surface reads the candidate v2 pin, so only its closure names it.
        v2, _ = bound_harness_surface_v2()
        pin = v2["schemas"][HARNESS_SURFACE_V2_KEY]
        record["schemas"][HARNESS_SURFACE_V2_KEY] = {
            "ref": pin["ref"],
            "digest": pin["digest"],
            "authority_status": v2["authority_status"],
            "source": dict(v2["source"]),
        }
    if fixture_ir_v2:
        # Only a v2 fixture IR reads the @2 binding, so only its closure names it. The closure's
        # `fixture_ir` entry names the fixture IR schema the closure actually carries: a consumer
        # (l9-conformance K2 CONF-FIXIR2) requires the fixture IR's schema to equal
        # `schemas.fixture_ir.ref`. So under @2 that entry is the v2 pin, and no separate
        # `fixture_ir_v2` entry is written beside a stale v1 one. Every other @1 entry is unchanged.
        # The entry keeps the @1 shape ({ref, digest}); the pin's provenance is resolved through
        # `binding_ref` (the @2 record carries its source) rather than copied into the entry.
        successor, _ = bound_fixture_ir_v2()
        pin = successor["schemas"][FIXTURE_IR_V2_KEY]
        record["binding_ref"] = successor["binding_ref"]
        record["successor_of"] = successor["successor_of"]
        record["schemas"][FIXTURE_IR_BINDING_KEY] = {
            "ref": pin["ref"],
            "digest": pin["digest"],
        }
    return record


def _refused(
    refusals: list[dict[str, str]],
    requirements: dict[str, Any],
    reasons: Iterable[str] = (),
) -> BirthClosureRefused:
    """The refusal in its frozen shape. *reasons* are notes of the error, never part of its diagnostics."""
    refused = BirthClosureRefused(
        "the product requires a conformance closure that cannot be built",
        diagnostics={
            "product_ref": requirements["product_ref"],
            "requirement_basis": requirements["conformance"]["basis"],
            "refusals": refusals,
        },
    )
    for reason in reasons:
        refused.add_note(reason)
    return refused


def gate_exposure(topology: Mapping[str, Any], kind: Any = None) -> list[str]:
    """The declarations by which a product of *kind* exposes Gate actions (empty when it exposes none).

    A product's interface actions reach Gate through an inbound adapter, a declared transport
    contract, or a ``gate_action`` public entry mode (``consumption.public_entry_modes``, the way a
    node declares its Gate action surface). A ``dependency`` is consumed by local composition and
    forbids implicit Gate registration and remote invocation as canonical consumption
    (``product_kinds.yaml``), so any of these declarations on a non-node product is refused. A ``service``
    is used at an endpoint it operates itself, so its inbound adapter is that endpoint and not Gate; the
    other two still are.
    """
    exposed = []
    adapters = topology.get("adapters") or {}
    if (
        kind != SERVICE_KIND
        and isinstance(adapters, Mapping)
        and adapters.get("inbound")
    ):
        exposed.append("adapters.inbound")
    communication = topology.get("communication") or {}
    if isinstance(communication, Mapping) and communication.get(
        "transport_contract_refs"
    ):
        exposed.append("communication.transport_contract_refs")
    consumption = topology.get("consumption") or {}
    entry_modes = (
        consumption.get("public_entry_modes")
        if isinstance(consumption, Mapping)
        else None
    )
    if isinstance(entry_modes, list) and GATE_ACTION_ENTRY_MODE in entry_modes:
        exposed.append("consumption.public_entry_modes")
    return exposed


def check_target_binding(
    authority_lock_path: Path,
    kind: Any,
    target_binding: str,
    candidate: ImplementationV2Candidate | None = None,
) -> None:
    """Binding stage: the binding the closure lowers under must be one of the product kind's.

    Raises a typed error whose diagnostics carry ``field: --target-binding`` and ``product_kind``
    (the keys the factory caller keys on), never an aggregate refusal:

    * a non-node kind with no applicable binding in the pinned catalog, unless *target_binding* is one of
      the kind that is chosen only by its name: the ``UNRESOLVED_REFERENCE`` of :func:`..passes.binding_selection.select_target_binding`;
    * several applicable bindings are not refused here: an explicit binding names one of them;
    * an explicit binding whose ``applies_to.product_kind`` is another kind:
      ``TARGET_CAPABILITY_INSUFFICIENT``; it is never silently used;
    * a non-node kind naming a binding the catalog does not hold: ``TARGET_BINDING_MISSING``.

    A ``node`` naming an unknown binding keeps its existing node-stage refusal from lowering. What the
    product itself names is judged where the binding is chosen
    (:func:`..passes.binding_selection.product_target_binding`).
    """
    authority = (
        _compiler.implementation_authority(authority_lock_path)
        if candidate is None
        else candidate.authority
    )
    entry = authority.binding(target_binding)
    applies = ((entry or {}).get("applies_to") or {}).get("product_kind")
    if (
        kind != NODE_KIND
        and applies != kind
        and not applicable_bindings(authority, kind)
    ):
        # No candidate at all: the frozen UNRESOLVED_REFERENCE. Several candidates are not a
        # refusal here: the caller named one, and uniqueness only matters when it did not.
        select_target_binding(authority, kind)
    diagnostics: dict[str, Any] = {
        "field": "--target-binding",
        "product_kind": kind,
        "binding_ref": target_binding,
        "revision": authority.revision,
    }
    if entry is None:
        if kind == NODE_KIND:
            return
        raise TargetBindingMissing(
            f"{target_binding} is not a binding of the pinned catalog at {authority.revision}",
            diagnostics=diagnostics,
        )
    if applies != kind:
        raise TargetCapabilityInsufficient(
            f"{target_binding} applies to product kind {applies!r}, not {kind!r}; "
            f"applicable: {', '.join(sorted(str(e.get('id')) for e in applicable_bindings(authority, kind))) or 'none'}",
            diagnostics={**diagnostics, "binding_product_kind": applies},
        )


def _lower_without_node(
    *,
    built_product: ProductBuild,
    repository_path: Path,
    authority_lock_path: Path,
    target_binding: str,
    candidate: ImplementationV2Candidate | None = None,
) -> tuple[ImplementationBuild | None, list[dict[str, str]], list[str]]:
    """Stages 13-14 for a non-node kind: the product and its ImplementationIR, never a node.

    The ImplementationIR contract is the one the target binding's own rules declare, as in the
    Stage 14 command (operator ruling 2026-12-22, docs/adr/0014). The build is returned only when it
    is realizable; otherwise every blocker is a refusal. The birth factory keys on the shape and the text
    of those (``tests/test_dependency_realization_seam.py``), so why each one is a blocker is returned
    beside them, what to correct first.

    SCE-09 P1: *built_product* is the attempt's single ``compile_product`` result.
    """
    try:
        implementation = compile_implementation(
            built_product,
            authority_lock_path=authority_lock_path,
            repository_path=repository_path,
            target_binding=target_binding,
            candidate=candidate,
            binding_declared_ir=candidate is None,
        )
    except SemanticCompilerError as exc:
        return (
            None,
            [
                {
                    "stage": "implementation",
                    "code": exc.typed_ref,
                    "field": "implementation",
                    "detail": str(exc),
                }
            ],
            [],
        )
    blockers = [
        {
            "stage": "implementation",
            "code": "implementation_not_realizable",
            "field": str(b["obligation_ref"]),
            "detail": "a realization blocker leaves the product unrealized under its binding",
        }
        for b in implementation.blockers
    ]
    reasons = [
        f"{b['obligation_ref']}: "
        + (
            f"it follows from {', '.join(map(str, b['follows_from']))}"
            if "follows_from" in b
            else str(b["reason"])
        )
        for b in implementation.diagnostics
    ]
    return (None if blockers else implementation), blockers, reasons


def _dependency_closure(
    refusals: list[dict[str, str]],
    requirements: dict[str, Any],
    *,
    lowerable: bool,
    built_product: ProductBuild,
    topology: Mapping[str, Any],
    workflow: Any,
    paths: Mapping[str, Path],
    target_binding: str,
    source_revision: str | None,
    schemas: Mapping[str, Any],
    binding: Mapping[str, Any],
    strict: bool,
    candidate: ImplementationV2Candidate | None = None,
    consumed_packages: Iterable[Any] = (),
    stage_store: Path | None = None,
    seen: ServiceEvidence | None = None,
) -> BirthClosure:
    """The ``l9.conformance-closure/v3`` of a dependency that declares conformance cases.

    *seen* takes what was made of a service whose strict closure is asked for, also when it is refused.
    """
    implementation = None
    lowering: list[dict[str, str]] = []
    reasons: list[str] = []
    package, reused = None, {}
    if stage_store is not None:
        # Given, so Stages 14 and 15 do not run. A product no package could be built for has none recorded.
        package, checkpoint = reuse_package_stage(
            built_product,
            stage_store=stage_store,
            authority_lock_path=paths["authority_lock_path"],
            repository_path=paths["repository_path"],
            target_binding=target_binding,
        )
        reused = {PACKAGE_STAGE: checkpoint}
    elif lowerable:
        implementation, lowering, reasons = _lower_without_node(
            built_product=built_product,
            repository_path=paths["repository_path"],
            authority_lock_path=paths["authority_lock_path"],
            target_binding=target_binding,
            candidate=candidate,
        )
    built = compile_dependency_conformance(
        topology=topology,
        workflow=workflow,
        paths=paths,
        product=built_product,
        implementation=implementation,
        source_revision=source_revision,
        schemas=rehearsal_schemas(schemas),
        schema_binding=lambda schema, revision: _dependency_schema_binding(
            binding, schema, revision, candidate
        ),
        strict=strict,
        candidate=candidate,
        consumed_packages=consumed_packages,
        package=package,
    )
    if seen is not None:
        _note_service(seen, built, built_product, paths)
    refusals = [*refusals, *built.refusals, *lowering]
    if not refusals and built.birth_ready is not None:
        requirements["birth_ready"] = built.birth_ready
        refusals = _birth_ready_refusals(built.birth_ready)
    if refusals:
        raise _refused(refusals, requirements, reasons)
    if not built.closure:
        raise UnsatisfiedPrecondition(
            "no dependency closure was built and no stage reported why",
            diagnostics={"product_ref": requirements["product_ref"]},
        )
    requirements["conformance"].update(built.conformance_requirements)
    return BirthClosure(
        requirements,
        {**built.files, CLOSURE_FILE: _json_bytes(built.closure)},
        package=built.package,
        birth_package=built.birth_package,
        reused_stages=reused,
    )


def _note_service(
    seen: ServiceEvidence,
    built: DependencyConformance,
    product: ProductBuild,
    paths: Mapping[str, Path],
) -> None:
    """What Stages 14 and 15 and the closure made. The birth files are made also when no closure was."""
    seen.closure = built.closure
    if built.package is None:
        return
    seen.package_manifest = built.package.manifest
    repository = yaml.safe_load(paths["repository_path"].read_text())
    seen.no_known_server_in = no_known_server_in(repository)
    try:
        files, unknowns = _birth_package(product, built.package, repository, paths)
    except SemanticCompilerError as exc:
        seen.birth_unknowns = [
            {"field": "birth-package", "reason": f"{exc.typed_ref}: {exc}"}
        ]
        return
    seen.birth_files = {a.relative_path: a.content for a in files.plan.artifacts}
    seen.birth_unknowns = unknowns


def _readable_workflow(path: Path) -> Any:
    """The WorkflowSpec document, or None: ``compile_product`` refuses one it cannot read."""
    try:
        return load_document(path).document
    except (OSError, SemanticCompilerError):
        return None


def _birth_ready_refusals(verdict: Mapping[str, Any]) -> list[dict[str, str]]:
    """One refusal per obligation a birth-ready verdict names as missing."""
    return [
        {
            "stage": "birth_ready",
            "code": str(item.get("obligation")),
            "field": str(item.get("field")),
            "detail": str(item.get("detail") or item.get("reason") or ""),
        }
        for item in verdict["missing"]
    ]


def _birth_ready_undefined(kind: Any) -> dict[str, str]:
    return {
        "stage": "birth_ready",
        "code": "birth_ready_not_defined_for_product_kind",
        "field": "--birth-ready",
        "detail": f"birth-ready acceptance (ADR-0010) is defined over a node artifact; "
        f"product kind {kind!r} has none",
    }


def service_evidence(
    topology: Any, target_binding: str | None
) -> ServiceEvidence | None:
    """What the topology alone shows of a service, before any stage made something; None for another kind."""
    product = topology.get("product") if isinstance(topology, Mapping) else None
    if not isinstance(product, Mapping) or product.get("kind") != SERVICE_KIND:
        return None
    return ServiceEvidence(
        topology,
        target_binding=target_binding,
        gate_exposure=gate_exposure(topology, SERVICE_KIND),
    )


def list_service_requirements(
    refused: SemanticCompilerError, seen: ServiceEvidence
) -> None:
    """Add to a refusal of a strict closure what the admitted rules ask of a service (docs/adr/0044).

    Nothing of the refusal is taken away. That the mode defines no readiness comes last.
    """
    judged = judge_service(seen)
    given = refused.diagnostics.get("refusals")
    refused.diagnostics = {
        **refused.diagnostics,
        "refusals": [
            *(
                r
                for r in (given if isinstance(given, list) else ())
                if not (isinstance(r, Mapping) and r.get("code") == NOT_DEFINED)
            ),
            *service_refusals(judged),
        ],
        "birth_ready": judged,
    }


_CONSUMED_NOT_EXPRESSIBLE = {
    "stage": "inputs",
    "code": "consumed_package_not_expressible",
    "field": "--consumed-package",
    "detail": "only the closure of a dependency or a service that declares conformance cases, "
    "compiled from admitted inputs, names the packages it was built against",
}

_STAGE_STORE_NOT_APPLICABLE = {
    "stage": "inputs",
    "code": "stage_store_not_applicable",
    "field": "--stage-store",
    "detail": "only the closure of a node, and of a dependency or a service that declares conformance "
    "cases, compiled from admitted inputs, is made from a recorded build",
}


def compile_birth_closure(
    *,
    topology_path: Path,
    repository_path: Path,
    workflow_path: Path,
    authority_lock_path: Path,
    target_binding: str,
    source_revision: str | None,
    contract_catalog_path: Path | None = None,
    authority_root: Path | None = None,
    strict: bool = False,
    candidate: ImplementationV2Candidate | None = None,
    consumed_packages: Iterable[Any] = (),
    stage_store: Path | None = None,
) -> BirthClosure:
    """Build the birth requirements and, when required, the conformance closure (in memory).

    *candidate* is a behavior-contract candidate (docs/adr/0019, 0020), for a node or a dependency. The
    artifact and the requirements then carry its pending-admission label, and no birth-ready claim is made.

    *consumed_packages* are ``package-build`` outputs, resolved as ``package-build`` resolves them
    (docs/adr/0023). Only a dependency closure with conformance cases has a field for them, so any other
    product given one is refused.

    *stage_store* holds the build of this product that an earlier ``package-build`` or ``node-build``
    recorded. It is used in place of Stages 14 and 15, or refused by name (docs/adr/0043).
    """
    consumed_packages = tuple(consumed_packages)
    topology = yaml.safe_load(Path(topology_path).read_text())
    repository = yaml.safe_load(Path(repository_path).read_text())
    require_unrepeated_keys(topology_path)
    require_unrepeated_keys(repository_path, "repository spec")
    repo_root = Path(repository_path).resolve().parent
    require_declared_shapes(
        topology, repository, _readable_workflow(Path(workflow_path))
    )
    requirement = conformance_requirement(topology)
    product = topology.get("product") or {}
    requirements: dict[str, Any] = {
        "schema": BIRTH_REQUIREMENTS_SCHEMA,
        "product_ref": product.get("id"),
        "product_kind": product.get("kind"),
        "archetype_ref": product.get("archetype_ref"),
        "birth_class": birth_class(topology, repository),
        "conformance": {
            "required": requirement["required"],
            "basis": requirement["basis"],
            "required_classes": requirement["required_classes"],
            "profile_refs": requirement["profile_refs"],
            "admission_candidates": admission_candidates(topology),
            "closure": f"{CONFORMANCE_DIR}/{CLOSURE_FILE}"
            if requirement["required"]
            else None,
        },
        "compiler": {
            "name": "l9-semantic-compiler",
            "version": SemanticCompiler.version,
        },
    }
    if candidate is not None:
        if strict or requirements["product_kind"] not in (NODE_KIND, DEPENDENCY_KIND):
            raise InvalidRequest(
                "a candidate authority builds only a node or dependency closure and never a "
                "birth-ready one",
                diagnostics={
                    "product_kind": requirements["product_kind"],
                    "birth_ready": strict,
                },
            )
        requirements["pending_admission"] = copy.deepcopy(candidate.label)
    if not requirement["required"]:
        if strict:
            # A birth-ready claim binds the closure of the artifact it accepts. A product that
            # declares no final conformance proof has no closure to bind, so the claim cannot be
            # made honestly; the non-strict path keeps reporting the requirement as absent.
            raise BirthClosureRefused(
                "a birth-ready build requires a conformance closure, and this product declares none",
                diagnostics={
                    "product_ref": requirements["product_ref"],
                    "field": "conformance.final_conformance_required",
                    "declared_classes": requirement["required_classes"],
                    "remedy": (
                        "declare final_conformance_required: true, or run birth-closure without "
                        "--birth-ready and keep the partial result"
                    ),
                },
            )
        if consumed_packages:
            raise BirthClosureRefused(
                "a consumed package was given, and this product declares no conformance closure",
                diagnostics={"refusals": [dict(_CONSUMED_NOT_EXPRESSIBLE)]},
            )
        if stage_store is not None:
            raise BirthClosureRefused(
                "a stage store was given, and this product declares no conformance closure",
                diagnostics={"refusals": [dict(_STAGE_STORE_NOT_APPLICABLE)]},
            )
        return BirthClosure(requirements)

    # Binding stage, before any other: a typed error, never a fallback to another kind's binding.
    check_target_binding(
        Path(authority_lock_path),
        requirements["product_kind"],
        target_binding,
        candidate,
    )

    refusals: list[dict[str, str]] = []
    if not isinstance(source_revision, str) or not source_revision.strip():
        refusals.append(
            {
                "stage": "inputs",
                "code": "source_revision_not_supplied",
                "field": "--source-revision",
                "detail": "the closure binds the exact product source revision; none was supplied",
            }
        )
    # The local-call/v2 suite of a dependency or a service has no driver and no harness surface to declare.
    # A service has no other suite, so without cases it is refused there; a dependency without them keeps the
    # refusal the factory reads.
    kind = requirements["product_kind"]
    packaged = kind in (DEPENDENCY_KIND, SERVICE_KIND)
    workflow = _readable_workflow(Path(workflow_path)) if packaged else None
    witnesses = declared_witness_suite(repository) is not None
    local_call = kind == SERVICE_KIND or (
        packaged and (witnesses or declares_cases(topology, workflow))
    )
    if witnesses and not packaged:
        refusals.append(
            {
                "stage": "witnesses",
                "code": "conformance_witnesses_not_defined_for_product_kind",
                "field": WITNESS_FIELD,
                "detail": f"product kind {kind!r} is not consumed in-process; its suite is its driver's",
            }
        )
    if strict and kind == SERVICE_KIND:
        # Always, whatever the requirements say; list_service_requirements puts its reason in place of this.
        refusals.append(_birth_ready_undefined(kind))
    if consumed_packages and (not local_call or candidate is not None):
        refusals.append(dict(_CONSUMED_NOT_EXPRESSIBLE))
    if stage_store is not None and (
        candidate is not None or not (local_call or kind == NODE_KIND)
    ):
        refusals.append(dict(_STAGE_STORE_NOT_APPLICABLE))
        stage_store = None
    structure = repository.get("repository_structure") or {}
    driver = (
        structure.get("conformance_driver") if isinstance(structure, Mapping) else None
    )
    if local_call:
        pass
    elif driver is None:
        refusals.append(
            {
                "stage": "driver",
                "code": "conformance_driver_not_declared",
                "field": DRIVER_FIELD,
                "detail": "the rendered suite cannot run without the product's driver factory "
                "(module:factory under a declared conformance harness root)",
            }
        )
    else:
        _, driver_refusals = resolve_driver_factory(driver, repository, repo_root)
        refusals.extend(
            {
                "stage": "driver",
                "code": r["code"],
                "field": DRIVER_FIELD,
                "detail": r["detail"],
            }
            for r in driver_refusals
        )

    lowerable = True
    if kind != NODE_KIND:
        exposed = gate_exposure(topology, kind)
        if exposed:
            refusals.append(
                {
                    "stage": "kind",
                    "code": "dependency_declares_gate_actions"
                    if kind == "dependency"
                    else "non_node_declares_gate_actions",
                    "field": ", ".join(exposed),
                    "detail": f"product kind {kind!r} may not expose Gate actions; only a node "
                    "is invoked through Gate",
                }
            )
        lowerable = not exposed

    binding, schemas = bound_schemas()
    lock = _compiler._load_authority_lock(authority_lock_path)
    authority_revision = str(
        (lock.get("authority") or {}).get("effective_revision") or ""
    )
    compile_args: dict[str, Any] = {"authority_root": authority_root}
    if contract_catalog_path is not None:
        compile_args["contract_catalog_path"] = contract_catalog_path
    # SCE-09 P1: the product is compiled once per attempt, here, at the point the rehearsal used
    # to compile it first. A failure propagates exactly as it did from inside the rehearsal; the
    # one build then serves the rehearsal, the node branch and the non-node lowering, each of which
    # used to compile the same inputs again.
    built_product = compile_product(
        topology_path=topology_path,
        repository_path=repository_path,
        workflow_path=workflow_path,
        authority_lock_path=authority_lock_path,
        consumed_packages=consumed_packages if local_call else (),
        **compile_args,
    )
    if local_call:
        seen = service_evidence(topology, target_binding) if strict else None
        if seen is not None:
            seen.product_manifest = built_product.product_manifest
            seen.admitted_rules = admitted_kind_rules(
                _compiler._pinned_catalog(
                    lock,
                    Path(authority_lock_path).resolve().parent,
                    _compiler._PRODUCT_KIND_CATALOG,
                )
            )
        try:
            return _dependency_closure(
                refusals,
                requirements,
                lowerable=lowerable,
                built_product=built_product,
                topology=topology,
                workflow=workflow,
                paths={
                    "topology_path": Path(topology_path),
                    "repository_path": Path(repository_path),
                    "workflow_path": Path(workflow_path),
                    "authority_lock_path": Path(authority_lock_path),
                },
                target_binding=target_binding,
                source_revision=source_revision,
                schemas=schemas,
                binding=binding,
                strict=strict,
                candidate=candidate,
                consumed_packages=consumed_packages,
                stage_store=stage_store,
                seen=seen,
            )
        except SemanticCompilerError as exc:
            if seen is not None:
                list_service_requirements(exc, seen)
            raise
    record = rehearse(
        topology_path=Path(topology_path),
        repository_path=Path(repository_path),
        workflow_path=Path(workflow_path),
        authority_lock_path=Path(authority_lock_path),
        authority_revision=authority_revision,
        schemas=rehearsal_schemas(schemas),
        driver=driver if isinstance(driver, str) and not refusals else None,
        product=built_product,
        **compile_args,
    )
    refusals.extend(record["refusals"])
    artifacts = record["artifacts"]
    if "suite" not in artifacts and not record["refusals"]:
        refusals.append(
            {
                "stage": "conformance",
                "code": "conformance_closure_incomplete",
                "field": "suite",
                "detail": "no suite was rendered and no stage reported why",
            }
        )

    node, reused = None, {}
    if kind == NODE_KIND and stage_store is not None:
        # Given, so Stages 14 and 15 do not run. A product no node could be built for has none recorded.
        node, checkpoint = reuse_node_stage(
            built_product,
            stage_store=stage_store,
            authority_lock_path=authority_lock_path,
            repository_path=repository_path,
            topology_path=topology_path,
            workflow_path=workflow_path,
            target_binding=target_binding,
        )
        reused = {NODE_STAGE: checkpoint}
    if kind != NODE_KIND:
        reasons: list[str] = []
        if lowerable:
            _, blockers, reasons = _lower_without_node(
                built_product=built_product,
                repository_path=repository_path,
                authority_lock_path=authority_lock_path,
                target_binding=target_binding,
                candidate=candidate,
            )
            refusals.extend(blockers)
        if strict:
            refusals.append(_birth_ready_undefined(kind))
        if refusals:
            raise _refused(refusals, requirements, reasons)
    else:
        try:
            if node is None:
                implementation = compile_implementation(
                    built_product,
                    authority_lock_path=authority_lock_path,
                    repository_path=repository_path,
                    target_binding=target_binding,
                    candidate=candidate,
                )
                refusals.extend(
                    {
                        "stage": "node",
                        "code": "implementation_not_realizable",
                        "field": str(b["obligation_ref"]),
                        "detail": "a realization blocker leaves no node artifact to bind",
                    }
                    for b in implementation.blockers
                )
                if implementation.realizable:
                    node = compile_node(
                        built_product,
                        implementation,
                        authority_lock_path=authority_lock_path,
                        repository_path=repository_path,
                        packaging_mode=INCLUDE_VERIFIED_BOUND_SOURCE,
                        topology_path=topology_path,
                        workflow_path=workflow_path,
                        candidate=candidate,
                    )
        except SemanticCompilerError as exc:
            refusals.append(
                {
                    "stage": "node",
                    "code": exc.typed_ref,
                    "field": "node-build",
                    "detail": str(exc),
                }
            )
        if refusals or node is None:
            raise _refused(refusals, requirements)
        if strict:
            verdict = verify_birth_ready(
                node, topology=topology, product_manifest=built_product.product_manifest
            )
            requirements["birth_ready"] = verdict
            if not verdict["ready"]:
                raise _refused(_birth_ready_refusals(verdict), requirements)

    conformance_ir = artifacts["conformance_ir"]
    ir_bytes = _json_bytes(conformance_ir)
    fixture_ir = _fixture_ir_from(record, conformance_ir)
    suite: dict[str, bytes] = artifacts["suite"]
    files: dict[str, bytes] = {
        IR_FILE: ir_bytes,
        FIXTURE_IR_FILE: _json_bytes(fixture_ir),
        **{f"{SUITE_DIR}/{name}": content for name, content in sorted(suite.items())},
    }
    closure = {
        "schema": CLOSURE_SCHEMA,
        "product_ref": conformance_ir["subject"]["product_ref"],
        "ir": IR_FILE,
        "ir_digest": digest_bytes(ir_bytes),
        "fixture_ir": FIXTURE_IR_FILE,
        "fixture_ir_digest": conformance_ir["subject"]["fixture_ir_digest"],
        "suite_dir": SUITE_DIR,
        "suite_files": [
            {"path": name, "sha256": digest_bytes(content)}
            for name, content in sorted(suite.items())
        ],
        "suite_binding": "pytest/v2",
        "source_revision": str(source_revision).strip(),
        "driver_factory": _driver_factory_with_data_files(
            record.get("driver_factory"), topology, repository, repo_root, requirements
        ),
        "profile_refs": requirement["profile_refs"],
        "authority_revision": authority_revision,
        "authority_status": binding["authority_status"],
        "schema_binding": _schema_bindings(
            binding,
            harness_surface_v2=record.get("harness_surface_schema")
            == HARNESS_SURFACE_SCHEMA_V2,
            fixture_ir_v2=fixture_ir.get("schema") == FIXTURE_IR_SCHEMA_V2,
        ),
        "product_manifest_closure_digest": record["digests"][
            "product_manifest_closure"
        ],
        "compiler": {
            "name": "l9-semantic-compiler",
            "version": SemanticCompiler.version,
        },
    }
    if node is not None:
        # The node artifact is the runner's subject for a node; a non-node closure carries none.
        closure["artifact_dir"] = NODE_DIR
        closure["artifact_manifest"] = f"{NODE_DIR}/{NODE_MANIFEST}"
        closure["artifact_manifest_digest"] = node.receipt["output"]["digest"]
    sets = record.get("fixture_case_sets")
    if sets:
        # Per-class conformance (ADR-0008): one digest-bound fixture-case set and one bound profile
        # per declared class, in required_classes order. A single-set closure carries neither key.
        closure["fixture_case_sets"] = [dict(entry) for entry in sets]
    files[CLOSURE_FILE] = _json_bytes(closure)
    return BirthClosure(requirements, files, node, reused_stages=reused)


def _driver_factory_with_data_files(
    factory: Any,
    topology: Mapping[str, Any],
    repository: Mapping[str, Any],
    repo_root: Path,
    requirements: dict[str, Any],
) -> Any:
    """The closure's driver factory, with ``data_files`` when declared files exist (G1-C).

    ``data_files`` is omitted when there are none, so a closure whose harness reads no declared
    product file is byte-identical to before. The bounding ``harness_data_files_undeclared``
    unknown is recorded in the birth requirements, never in the closure contract.
    """
    if not isinstance(factory, Mapping):
        return factory
    entries, unknowns = declared_harness_data_files(
        topology, repository, repo_root, str(factory.get("harness_root") or "")
    )
    requirements["conformance"]["unknowns"] = unknowns
    if not entries:
        return factory
    return {**factory, "data_files": entries}


def _fixture_ir_from(
    record: Mapping[str, Any], conformance_ir: Mapping[str, Any]
) -> Any:
    fixture_ir = record["artifacts"].get("fixture_ir")
    if (
        fixture_ir is None
        or digest(fixture_ir) != conformance_ir["subject"]["fixture_ir_digest"]
    ):
        raise UnsatisfiedPrecondition(
            "the lowered fixture IR does not match the conformance IR's subject digest"
        )
    return fixture_ir


def birth_closure_outputs(output_dir: Path) -> dict[str, Callable[[], None]]:
    """Everything this stage writes under *output_dir*, with the call that removes each.

    Two of them are whole directories, so a caller must establish that an entry is not product
    source before it runs that entry's call (``cli._claim_output``).
    """
    out = Path(output_dir)

    def tree(name: str) -> Callable[[], None]:
        return lambda: shutil.rmtree(out / name, ignore_errors=True)

    return {
        REQUIREMENTS_FILE: lambda: (out / REQUIREMENTS_FILE).unlink(missing_ok=True),
        CONFORMANCE_DIR: tree(CONFORMANCE_DIR),
        BIRTH_PACKAGE_DIR: tree(BIRTH_PACKAGE_DIR),
    }


def clear_birth_closure(output_dir: Path, *, product_root: Path) -> None:
    """Remove everything a previous run wrote, so a refused run leaves no stale closure behind.

    Nothing is removed when any of it is, contains or lies inside *product_root*.
    """
    outputs = birth_closure_outputs(output_dir)
    root = Path(product_root).resolve()
    for name in outputs:
        path = (Path(output_dir) / name).resolve()
        if path == root or root in path.parents or path in root.parents:
            raise OutputPathForbidden(
                "birth-closure output must not be, contain or lie in the product source tree",
                diagnostics={"output_dir": str(output_dir), "meets_source_root": name},
            )
    for clear in outputs.values():
        clear()


def write_birth_closure(
    build: BirthClosure, output_dir: Path, *, product_root: Path
) -> list[str]:
    """Write the closure; refuses an output that is, contains or lies in the product source tree."""
    out = Path(output_dir).resolve()
    clear_birth_closure(out, product_root=product_root)
    out.mkdir(parents=True, exist_ok=True)
    written = []
    for rel, content in sorted(build.files.items()):
        path = out / CONFORMANCE_DIR / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        written.append(f"{CONFORMANCE_DIR}/{rel}")
    if build.node is not None:
        write_node_build(build.node, out / CONFORMANCE_DIR / NODE_DIR)
        written.append(f"{CONFORMANCE_DIR}/{NODE_DIR}/")
    if build.package is not None:
        write_package_build(build.package, out / CONFORMANCE_DIR / PACKAGE_DIR)
        written.append(f"{CONFORMANCE_DIR}/{PACKAGE_DIR}/")
    if build.birth_package is not None:
        write_repo_contracts(build.birth_package, out / BIRTH_PACKAGE_DIR)
        written.append(f"{BIRTH_PACKAGE_DIR}/")
    (out / REQUIREMENTS_FILE).write_bytes(_json_bytes(build.requirements))
    written.append(REQUIREMENTS_FILE)
    return written


__all__ = [
    "BINDING_REF",
    "BirthClosure",
    "BirthClosureRefused",
    "CLOSURE_SCHEMA",
    "admitted_release",
    "birth_closure_outputs",
    "bound_fixture_ir_v2",
    "bound_schemas",
    "clear_birth_closure",
    "compile_birth_closure",
    "list_service_requirements",
    "service_evidence",
    "write_birth_closure",
]
