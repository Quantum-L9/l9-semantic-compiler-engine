from __future__ import annotations

import json
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from copy import deepcopy
from typing import Any

from ..engine.canonical import digest, normalize
from ..engine.errors import (
    AmbiguousSemantics,
    InvalidProfile,
    InvalidRequest,
    RevisionMismatch,
    SemanticDivergence,
    StructuralValidationFailed,
    TargetCapabilityInsufficient,
    UnknownSemanticOperator,
    UnresolvedReference,
)
from ..engine.models import SemanticIR
from ..engine.receipts import validate_receipt_document
from ..engine.registry import CanonicalAuthority, CanonicalDocument, ResolvedProfile
from ..engine.selectors import (
    select,
    select_records,
    selections_overlap,
    selects_content,
)
from .equivalence import _first_divergence
from .payload_validation import (
    PAYLOAD_VALIDATION_FIELD,
    RegisteredSchema,
    declared_protocol,
    resolve_registered_schema,
    validate_composition_payload,
    validate_projection_payload,
    verify_profile_source_membership,
)
from .validate import schema_violations


def _profile_version(ref: str) -> str:
    return ref.rsplit("@", 1)[1] if "@" in ref else "unversioned"


def _eval_shape(value: Any, sources: dict[str, Any]) -> Any:
    if isinstance(value, dict):
        if set(value) == {"$literal"}:
            return deepcopy(value["$literal"])
        if set(value) == {"$select"}:
            spec = value["$select"]
            if (
                not isinstance(spec, dict)
                or not spec.get("source")
                or not spec.get("selector")
            ):
                raise InvalidProfile("projection $select requires source and selector")
            source_ref = str(spec["source"])
            if source_ref not in sources:
                raise UnresolvedReference(f"projection source missing: {source_ref}")
            return select(sources[source_ref], str(spec["selector"]))
        return {str(k): _eval_shape(v, sources) for k, v in value.items()}
    if isinstance(value, list):
        return [_eval_shape(v, sources) for v in value]
    return deepcopy(value)


_PRODUCT_MANIFEST_SCHEMA = "l9.product-manifest/v1"
# The wiring a ProductManifest realizes is copied verbatim from its source topology by the product
# compiler. A manifest subject may be lowered only when these sections still equal the exact
# resolved topology's declarations, so an edited manifest with a recomputed self-digest cannot pass
# fabricated wiring off as realization evidence. (Contract closure itself stays the manifest's
# gate claim; re-resolving it needs the RepositorySpec and lock, which a compilation does not hold.)
_MANIFEST_REALIZATION_SECTIONS = ("capabilities", "ports", "adapters")
# Carried only when the source topology declares them (v3.29.0, ADR-026), and then exactly.
_MANIFEST_DECLARED_SECTIONS = ("interfaces", "effects")
_MANIFEST_PRODUCT_FIELDS = ("id", "kind", "archetype_ref")
# The product compiler preserves the exact product-kind exception coordinate whenever the source
# topology declares one (product_manifest.schema.yaml: manifest_product_kind_exception_ref_is_required_
# when_the_source_topology_declares_one), so the realization comparison carries it under the same rule.
_MANIFEST_PRODUCT_DECLARED_FIELDS = ("kind_exception_ref",)


def _require_applicable_subject(
    semantic_ir: SemanticIR,
    subject: Any,
    *,
    binding_id: str,
    sources: dict[str, Any],
) -> None:
    """A binding that declares the subject it realizes refuses every other subject.

    ``subject.schema`` names the schema the root document must carry and ``subject.product_kind``
    the ProductKind the binding realizes, so a Dependency manifest never satisfies a Node binding:
    kind is read from the subject's own declaration, never inferred from names or paths. A
    ProductManifest subject is realization evidence of one exact topology, so its lowering is
    current only when that topology, by the exact coordinate the manifest declares (ref and
    digest), is itself a P2-resolved dependency of this compilation, and only when the wiring the
    manifest carries is still that topology's own declaration; anything else fails closed before
    any artifact is planned.
    """
    if not isinstance(subject, dict) or not subject.get("schema"):
        raise InvalidProfile(f"binding {binding_id} projection.subject requires schema")
    root = semantic_ir.payload
    observed_schema = root.get("schema") if isinstance(root, dict) else None
    if observed_schema != subject["schema"]:
        raise TargetCapabilityInsufficient(
            f"binding {binding_id} applies to {subject['schema']} subjects",
            diagnostics={
                "binding_ref": binding_id,
                "required_subject_schema": subject["schema"],
                "observed_subject_schema": observed_schema,
            },
        )
    required_kind = subject.get("product_kind")
    if required_kind is not None:
        product = root.get("product")
        observed_kind = product.get("kind") if isinstance(product, dict) else None
        if observed_kind != required_kind:
            raise TargetCapabilityInsufficient(
                f"binding {binding_id} realizes ProductKind {required_kind}, not {observed_kind}",
                diagnostics={
                    "binding_ref": binding_id,
                    "required_product_kind": required_kind,
                    "observed_product_kind": observed_kind,
                },
            )
    if subject["schema"] == _PRODUCT_MANIFEST_SCHEMA:
        source_topology = root.get("source_topology")
        declared = (
            {key: source_topology.get(key) for key in ("ref", "digest")}
            if isinstance(source_topology, dict)
            else {"ref": None, "digest": None}
        )
        resolved = [
            {"ref": c.ref, "digest": c.digest} for c in semantic_ir.source_coordinates
        ]
        if declared not in resolved or declared["ref"] not in sources:
            raise RevisionMismatch(
                "ProductManifest source topology is not a resolved dependency of this compilation",
                diagnostics={
                    "binding_ref": binding_id,
                    "source_topology": declared,
                    "resolved_dependencies": resolved,
                },
            )
        topology = sources[declared["ref"]]
        if not isinstance(topology, dict):
            raise RevisionMismatch(
                "ProductManifest source topology is not a mapping",
                diagnostics={"binding_ref": binding_id, "source_topology": declared},
            )
        topology_product = topology.get("product")
        product_fields = _MANIFEST_PRODUCT_FIELDS + tuple(
            key
            for key in _MANIFEST_PRODUCT_DECLARED_FIELDS
            if isinstance(topology_product, dict) and key in topology_product
        )
        expected = {
            "product": {
                key: (topology_product or {}).get(key)
                if isinstance(topology_product, dict)
                else None
                for key in product_fields
            },
            **{
                section: topology.get(section, {})
                for section in _MANIFEST_REALIZATION_SECTIONS
            },
            **{
                section: topology.get(section)
                for section in _MANIFEST_DECLARED_SECTIONS
            },
        }
        disagreeing = sorted(
            section
            for section, value in expected.items()
            if normalize(root.get(section)) != normalize(value)
        )
        if disagreeing:
            raise RevisionMismatch(
                "ProductManifest wiring disagrees with its resolved source topology",
                diagnostics={
                    "binding_ref": binding_id,
                    "source_topology": declared,
                    "disagreeing_sections": disagreeing,
                },
            )


def project_for_binding(
    semantic_ir: SemanticIR,
    binding: dict[str, Any],
    *,
    sources: dict[str, Any],
    compiler_version: str,
    source_digest: str | None = None,
) -> Any:
    projection = binding.get("projection")
    if not projection:
        return semantic_ir.payload
    shape = projection.get("shape")
    if shape is None:
        raise InvalidProfile(f"binding {binding.get('id')} projection.shape required")
    if "subject" in projection:
        _require_applicable_subject(
            semantic_ir,
            projection["subject"],
            binding_id=str(binding.get("id")),
            sources=sources,
        )
    payload = _eval_shape(shape, sources)
    if not isinstance(payload, dict):
        raise InvalidProfile(
            f"binding {binding.get('id')} projection must produce mapping payload"
        )
    material_digest = digest(payload)
    metadata = {
        "source_semantic_digest": source_digest or digest(semantic_ir.payload),
        "semantic_input_digests": {
            c.ref: c.digest for c in semantic_ir.source_coordinates
        },
        "compiler_version": compiler_version,
        "projection_profile_ref": binding.get("id"),
        "projection_profile_version": _profile_version(str(binding.get("id", ""))),
        "generated_digest": material_digest,
    }
    payload = deepcopy(payload)
    if binding.get("target") == "markdown-regions":
        regions = payload.setdefault("regions", {})
        if not isinstance(regions, dict):
            raise InvalidProfile("markdown-regions projection requires mapping regions")
        payload["_l9_projection_metadata"] = metadata
    else:
        payload["_l9_projection_metadata"] = metadata
    return payload


# ---------------------------------------------------------------------------------------------
# Canonical projection and composition (l9.compiler/projection-engine@1,
# l9.compiler/composition-engine@1).
#
# A projection artifact carries exactly one source coordinate (l9.schema/projection-artifact@1),
# so a profile declaring several source classes yields one artifact per source; a bounded
# multi-source view for a consumer is their composition under a composition profile. Every
# criterion the engine cannot mechanically evaluate is reported as unresolved and keeps the
# result out of PASS.

PROJECTION_ENGINE_REF = "l9.compiler/projection-engine@1"
COMPOSITION_ENGINE_REF = "l9.compiler/composition-engine@1"
SELECTOR_MODEL_REF = "l9.selector-model/global@1"
PROJECTION_SCHEMA_REF = "l9.schema/projection-artifact@1"
COMPOSED_SCHEMA_REF = "l9.schema/composed-projection@1"
RECEIPT_SCHEMA_REF = "l9.schema/compiler-receipt@1"
PROJECTION_ARTIFACT_SCHEMA = "l9.projection-artifact/v1"
COMPOSED_ARTIFACT_SCHEMA = "l9.composed-projection/v1"
SUPPORTED_SELECTOR_LANGUAGE = {"name": "l9.selector", "version": 1}

# The exact, ordered pipelines of the canonical engine contracts that this engine realizes. A
# contract whose pipeline adds, drops or reorders a step is not the pipeline this engine runs,
# so it fails closed rather than being receipted as conformant.
_PROJECTION_STEPS = (
    "resolve_canonical_source",
    "verify_source_digest",
    "resolve_projection_profile",
    "verify_profile_digest",
    "execute_selectors",
    "reshape_if_declared",
    "validate_projected_payload",
    "canonicalize_payload",
    "compute_projection_digest",
    "emit_projection_artifact",
    "emit_compiler_receipt",
)
_COMPOSITION_STEPS = (
    "verify_component_projection_digests",
    "verify_component_projection_freshness",
    "resolve_composition_profile",
    "verify_composition_profile_digest",
    "detect_identity_collisions",
    "detect_semantic_conflicts",
    "merge_compatible_payloads",
    "validate_composed_payload",
    "canonicalize_payload",
    "compute_composition_digest",
    "emit_composed_projection",
    "emit_compiler_receipt",
)
# Projection-profile fields the engine evaluates mechanically, and declared constraints it can
# only report. Any other field could alter the projection and is refused.
_PROJECTION_MECHANICAL = frozenset(
    {
        "id",
        "class",
        "consumer",
        "purpose",
        "sources",
        "output",
        "successor_of",
        "breaking_changes",
        PAYLOAD_VALIDATION_FIELD,
    }
)
_PROJECTION_DECLARED = frozenset({"forbidden", "rules"})

# -- computed membership closure (SCU P2, pending admission) -----------------------------------
# I_effective = I_explicit ∪ I_required_by_selected_contracts, as ONE selector operation:
# ``reference_closure`` in the candidate successor ``l9.selector-model/global@2`` (Foundation lane
# F1, ``MEMBERSHIP_CLOSURE_CANDIDATE``; not admitted).
# A profile uses it by listing ``MEMBERSHIP_CLOSURE_SELECTOR`` among its ``invariants``
# selectors. The operation takes exactly one hop: the roots are every contract record the
# profile's ``contracts`` selectors select (exact id, whole collection, wildcard or filter
# alike); each root contributes the ids in its canonical ``source_invariants``; nothing those
# invariants reference is followed (no transitive walk, no governed_by traversal). The
# profile's other ``invariants`` selectors are the explicit set. The operation is realized by
# one exact-id selector per required invariant not already selected, so the result is still a
# selection of the canonical source, kept in canonical ledger order, and selection equivalence
# re-proves it. A reference that does not resolve fails closed (L9-UNKNOWN-001). It is the
# check the .github validator runs as RC-017, RC-028, RC-037 and DOMAIN-006; the compiler held
# no copy of that loop before, so this is its only one here.
#
# Pending admission: until the operation is admitted, a profile using it is refused unless the
# caller explicitly enters ``pending_admission_membership_closure()``. Outside tests the one way
# in is the named gate ``MEMBERSHIP_CLOSURE_PENDING_ADMISSION_GATE``, passed as the CLI's
# ``--pending-admission-gate`` on the projection commands (PHASE-AUDIT F1-2), as A3's
# port_obligation_ir gate was before its admission. Without it nothing changes. Output produced under it carries
# ``MEMBERSHIP_CLOSURE_PENDING_ADMISSION`` and the candidate pin, never an admitted status;
# admission of the selector model stays with the Foundation. No admitted profile uses the
# operation, so admitted output is unchanged. The opt-in is a successor profile entry whose
# selector uses the operation, never a field on an admitted one.
MEMBERSHIP_CLOSURE_OPERATION = "reference_closure"
MEMBERSHIP_CLOSURE_SELECTOR = (
    "$.invariants[?(@.id in $sources.contracts[*].source_invariants)]"
)
MEMBERSHIP_CLOSURE_PENDING_ADMISSION = (
    "scu-2026-12 P2: reference_closure is a candidate operation of l9.selector-model/global@2 "
    "(Quantum-L9/.github#312, not admitted); admission is the operator's batch decision"
)
# The candidate the names above bind to, pinned by revision and bytes. Candidate status only:
# canonical: false, admission: not_granted. Never read as admitted authority.
MEMBERSHIP_CLOSURE_CANDIDATE = {
    "status": "candidate_pending_admission",
    "repository": "Quantum-L9/.github",
    "pull_request": 312,
    "revision": "31e848d8b07770261a456f12e7cb9c15b5ed3343",
    "files": {
        "docs/candidates/scu-2026-12/F1-selector-model-successor.candidate.yaml": (
            "sha256:18e2e22e3b411bdd74d6be98725844670c306f8eb054d8a55b5cef421580a137"
        ),
        "docs/candidates/scu-2026-12/F1-successor-profiles.candidate.yaml": (
            "sha256:fc8064ae4295fe003b7d8d3d78ba0f622dcf9a5bc53dddcf36969256abc7160e"
        ),
    },
    "selector_model": "l9.selector-model/global@2",
}
# -- admission of reference_closure (SCU P3) ---------------------------------------------------
# Admission is data, not a code branch: the operation leaves pending admission only when
# ``MEMBERSHIP_CLOSURE_ADMISSION`` names the admitted coordinates, and then only for the exact
# successor profiles in ``MEMBERSHIP_CLOSURE_SUCCESSORS``. In admitted mode the governing
# authority must itself declare the admitted selector model (compiler catalog
# ``l9.selector-model/global@2``) at the pinned digest and with the operation's declared syntax,
# so the compiler consumes the admitted record rather than its own copy. While the value is None
# (pending), behaviour is exactly P2's: refused unless inside the pending-admission switch.
SELECTOR_MODEL_V2_REF = "l9.selector-model/global@2"
MEMBERSHIP_CLOSURE_OPERATION_SYNTAX = (
    "$.items[?(@.field in $sources.source[*].reference_field)]"
)
MEMBERSHIP_CLOSURE_SUCCESSORS = frozenset(
    {
        "l9.projection/auditor-execution@2",
        "l9.projection/strategic-planner-value@2",
    }
)
# Set at admission (P3) to {"status": "admitted", "repository", "revision", "selector_model":
# {"ref", "path", "digest"}}; None while the operation is pending admission.
# SCE-REPIN: admitted. Quantum-L9/.github@88f6f96c (#349) admits v3.55.0 (ADR-046), which admits
# l9.selector-model/global@2 (ADR-046:32, 51). The coordinate is the one the admitted authority
# declares at that revision, read by CanonicalAuthority.compiler_catalog, not typed by hand.
MEMBERSHIP_CLOSURE_ADMISSION: dict[str, Any] | None = {
    "status": "admitted",
    "repository": "Quantum-L9/.github",
    "revision": "88f6f96c2c1d7b61d7be3ede05df603f2174110b",
    "selector_model": {
        "ref": "l9.selector-model/global@2",
        "path": "semantics/selector_model_v2.yaml",
        "digest": "sha256:02df02209b11716bc9f9750fc0233921f107ef88bb51cb50b343c7231419633f",
    },
}
_CLOSURE_ROOTS = "contracts"
_CLOSURE_EDGE = "source_invariants"
_CLOSURE_TARGET = "invariants"
_closure_switch: ContextVar[bool] = ContextVar(
    "l9_membership_closure_pending_admission", default=False
)


# The named gate a caller outside tests passes to compile a candidate profile that uses the
# operation. Its value names the state honestly: the operation is a pending Foundation candidate.
MEMBERSHIP_CLOSURE_PENDING_ADMISSION_GATE = (
    "l9.semantic-compiler.gate/membership-closure-pending-foundation-admission@1"
)


@contextmanager
def pending_admission_membership_closure() -> Iterator[None]:
    """Enable the pending-admission closure operation for this context only."""
    token = _closure_switch.set(True)
    try:
        yield
    finally:
        _closure_switch.reset(token)


@contextmanager
def membership_closure_gate(gate: str | None) -> Iterator[None]:
    """The explicit opt-in for callers outside tests (PHASE-AUDIT F1-2).

    ``None`` changes nothing: the operation stays refused. The exact
    ``MEMBERSHIP_CLOSURE_PENDING_ADMISSION_GATE`` enables it for this context. Any other value
    is refused, so a mistyped gate never silently compiles or silently refuses.
    """
    if gate is None:
        yield
        return
    if gate != MEMBERSHIP_CLOSURE_PENDING_ADMISSION_GATE:
        raise InvalidRequest(
            "unknown pending-admission gate for the membership-closure operation",
            diagnostics={
                "gate": gate,
                "expected": MEMBERSHIP_CLOSURE_PENDING_ADMISSION_GATE,
                "operation": MEMBERSHIP_CLOSURE_OPERATION,
            },
        )
    with pending_admission_membership_closure():
        yield


# A profile's ``forbidden`` categories are evaluated only through criteria its catalog declares
# in this language; a category the catalog leaves undefined stays unresolved.
FORBIDDEN_CRITERION_LANGUAGE = {"name": "l9.forbidden-constraint", "version": 1}
_COMPOSITION_MECHANICAL = frozenset(
    {
        "id",
        "purpose",
        "accepts",
        "composes",
        "merge_strategy",
        "conflict_result",
        "output",
        PAYLOAD_VALIDATION_FIELD,
    }
)
_COMPOSITION_DECLARED = frozenset({"required_provenance"})
# A composition profile's ``required_provenance`` tokens are evaluated only through criteria
# its catalog declares in this language; a token the catalog leaves undefined stays unresolved.
PROVENANCE_CRITERION_LANGUAGE = {"name": "l9.provenance-constraint", "version": 1}
_PROVENANCE_CRITERIA = frozenset(
    {
        "component_projection_refs",
        "component_projection_digests",
        "composition_profile_ref",
        "composition_profile_digest",
    }
)
_SUPPORTED_MERGE = {
    "mappings": "deep_merge_if_disjoint",
    "sequences": "preserve_source_order",
    "scalar_collision": "conflict",
    "semantic_identity_collision": "require_equivalence",
}
# Source-class namespace placement (composition contract ``placement_strategies``): every
# component payload is kept whole under the source class that declares it in the composed
# projection profile, so no two sources ever share a merge path.
_NAMESPACED_MERGE = {
    "placement": "source_class_namespace",
    "source_coverage": "exact",
    "duplicate_source": "conflict",
    "semantic_identity_collision": "require_equivalence",
}


def projection_ref(profile_ref: str, source_ref: str) -> str:
    return f"{profile_ref}#{source_ref}"


def envelope_digest(artifact: dict[str, Any], digest_field: str) -> str:
    """Digest of an artifact envelope over every field except its own digest field."""
    return digest({k: v for k, v in artifact.items() if k != digest_field})


def render_artifact_bytes(artifact: dict[str, Any]) -> bytes:
    return (
        json.dumps(normalize(artifact), sort_keys=True, indent=2, ensure_ascii=False)
        + "\n"
    ).encode("utf-8")


def _criterion(status: str, **evidence: Any) -> dict[str, Any]:
    return {"status": status, **evidence}


def _require_pipeline(
    authority: CanonicalAuthority, contract_ref: str, realized: tuple[str, ...]
) -> list[str]:
    contract = authority.contract(contract_ref)
    pipeline = contract.document.get("pipeline")
    if not isinstance(pipeline, list) or not pipeline:
        raise UnresolvedReference(
            "engine contract declares no pipeline",
            diagnostics={"contract": contract_ref},
        )
    if tuple(pipeline) != realized:
        raise UnknownSemanticOperator(
            "engine contract pipeline is not the exact ordered pipeline this compiler realizes",
            diagnostics={
                "contract": contract_ref,
                "unsupported_steps": [
                    step for step in pipeline if step not in realized
                ],
                "missing_steps": [step for step in realized if step not in pipeline],
                "declared": list(pipeline),
                "realized": list(realized),
            },
        )
    return list(pipeline)


def _require_selector_language(authority: CanonicalAuthority) -> CanonicalDocument:
    model = authority.compiler_catalog(SELECTOR_MODEL_REF)
    language = model.document.get("selector_language")
    if language != SUPPORTED_SELECTOR_LANGUAGE:
        raise UnknownSemanticOperator(
            "canonical selector language is not the language this compiler executes",
            diagnostics={
                "declared": language,
                "supported": SUPPORTED_SELECTOR_LANGUAGE,
            },
        )
    return model


def _declared_constraints(
    record: dict[str, Any], declared_keys: frozenset[str]
) -> dict[str, dict[str, Any]]:
    criteria: dict[str, dict[str, Any]] = {}
    for key in sorted(declared_keys & set(record)):
        values = record[key] if isinstance(record[key], list) else [record[key]]
        for value in values:
            criteria[f"declared_constraint:{key}:{value}"] = _criterion(
                "unresolved",
                reason="no_admitted_mechanical_criterion_for_declared_constraint",
            )
    output = record.get("output") or {}
    for key in sorted(k for k in output if k != "schema"):
        criteria[f"declared_output:{key}"] = _criterion(
            "unresolved",
            reason="output_declaration_not_realized_by_this_operation",
            value=output[key],
        )
    return criteria


def _forbidden_definitions(catalog: CanonicalDocument) -> dict[str, Any] | None:
    """The catalog's declared forbidden-constraint definitions, or None when it declares none."""
    declared = catalog.document.get("forbidden_constraints")
    if declared is None:
        return None
    if not isinstance(declared, dict) or set(declared) != {
        "criterion_language",
        "definitions",
    }:
        raise InvalidProfile(
            "forbidden_constraints must declare exactly criterion_language and definitions",
            diagnostics={"catalog": catalog.path},
        )
    if declared["criterion_language"] != FORBIDDEN_CRITERION_LANGUAGE:
        raise UnknownSemanticOperator(
            "forbidden-constraint criterion language is not the language this compiler evaluates",
            diagnostics={
                "declared": declared["criterion_language"],
                "supported": FORBIDDEN_CRITERION_LANGUAGE,
            },
        )
    if not isinstance(declared["definitions"], dict):
        raise InvalidProfile(
            "forbidden_constraints.definitions must map each category to its criterion",
            diagnostics={"catalog": catalog.path},
        )
    return declared["definitions"]


def _forbidden_criterion(
    catalog: CanonicalDocument,
    name: str,
    definition: Any,
    source_class: str,
    source: CanonicalDocument,
    selectors: list[str],
    payload: Any,
) -> dict[str, Any]:
    """Evaluate one declared forbidden category against one projected payload, failing closed.

    ``source_authority`` requires the source ledger to be owned by the catalog's own authority,
    so a profile cannot carry a ledger a domain semantic owner holds. ``payload_excludes`` names
    canonical paths that carry the category; the profile's selection of the matching source class
    must reach nothing they select in the canonical source, and the payload must select nothing at
    any of them.
    """
    kind = definition.get("criterion") if isinstance(definition, dict) else None
    if kind == "source_authority":
        if set(definition) != {"criterion"}:
            raise InvalidProfile(
                "source_authority takes no parameters", diagnostics={"criterion": name}
            )
        expected = (catalog.document.get("authority") or {}).get("owner")
        observed = (source.document.get("authority") or {}).get("owner")
        if not isinstance(expected, str) or not expected:
            raise UnresolvedReference(
                "profile catalog declares no authority owner",
                diagnostics={"criterion": name, "catalog": catalog.path},
            )
        if observed != expected:
            raise StructuralValidationFailed(
                "projected source is not owned by the profile catalog's authority",
                diagnostics={
                    "criterion": name,
                    "source_class": source_class,
                    "expected_owner": expected,
                    "observed_owner": observed,
                },
            )
        return _criterion("pass", criterion=kind, owner=expected)
    if kind != "payload_excludes":
        raise UnknownSemanticOperator(
            "forbidden category declares a criterion this compiler cannot evaluate",
            diagnostics={"criterion": name, "declared": definition},
        )
    excluded = definition.get("excluded_selections")
    if (
        set(definition) != {"criterion", "excluded_selections"}
        or not isinstance(excluded, list)
        or not excluded
    ):
        raise InvalidProfile(
            "payload_excludes requires a non-empty excluded_selections list",
            diagnostics={"criterion": name},
        )
    declared_classes = catalog.document.get("source_classes") or {}
    applicable = 0
    for entry in excluded:
        if not isinstance(entry, dict) or set(entry) != {"source_class", "selector"}:
            raise InvalidProfile(
                "each excluded selection is exactly a source_class and a selector",
                diagnostics={"criterion": name, "entry": entry},
            )
        if entry["source_class"] not in declared_classes:
            raise UnresolvedReference(
                "excluded selection names a source class the catalog does not declare",
                diagnostics={"criterion": name, "source_class": entry["source_class"]},
            )
        if entry["source_class"] != source_class:
            selects_content({}, entry["selector"])  # grammar is checked for every entry
            continue
        applicable += 1
        # Decided against the canonical source, not only the payload: a selection that keeps
        # fields of an excluded record but drops its filter discriminator still overlaps it.
        if selections_overlap(
            source.document, selectors, entry["selector"]
        ) or selects_content(payload, entry["selector"]):
            raise StructuralValidationFailed(
                "projected payload carries content its profile forbids",
                diagnostics={
                    "criterion": name,
                    "source_class": source_class,
                    "excluded_selector": entry["selector"],
                },
            )
    return _criterion("pass", criterion=kind, applicable_selections=applicable)


def _forbidden_criteria(
    profile: ResolvedProfile,
    source_class: str,
    source: CanonicalDocument,
    payload: Any,
    selectors: list[str],
) -> dict[str, dict[str, Any]]:
    """``selectors`` are the source class's effective selectors (closure-expanded if any)."""
    tokens = profile.record.get("forbidden")
    if tokens is None:
        return {}
    definitions = _forbidden_definitions(profile.catalog)
    criteria: dict[str, dict[str, Any]] = {}
    for token in tokens if isinstance(tokens, list) else [tokens]:
        name = f"declared_constraint:forbidden:{token}"
        definition = (
            definitions.get(token)
            if definitions is not None and isinstance(token, str)
            else None
        )
        criteria[name] = (
            _criterion(
                "unresolved",
                reason="no_admitted_mechanical_criterion_for_declared_constraint",
            )
            if definition is None
            else _forbidden_criterion(
                profile.catalog,
                name,
                definition,
                source_class,
                source,
                selectors,
                payload,
            )
        )
    return criteria


def _provenance_definitions(catalog: CanonicalDocument) -> dict[str, Any] | None:
    """The catalog's declared provenance-constraint definitions, or None when it declares none.

    Like ``forbidden_constraints``, the authority lives in the canonical catalog: the compiler
    evaluates a ``required_provenance`` token only through a definition the catalog declares in
    the language this compiler implements, and only with a criterion kind it implements.
    """
    declared = catalog.document.get("provenance_constraints")
    if declared is None:
        return None
    if not isinstance(declared, dict) or set(declared) != {
        "criterion_language",
        "definitions",
    }:
        raise InvalidProfile(
            "provenance_constraints must declare exactly criterion_language and definitions",
            diagnostics={"catalog": catalog.path},
        )
    if declared["criterion_language"] != PROVENANCE_CRITERION_LANGUAGE:
        raise UnknownSemanticOperator(
            "provenance-constraint criterion language is not the language this compiler evaluates",
            diagnostics={
                "declared": declared["criterion_language"],
                "supported": PROVENANCE_CRITERION_LANGUAGE,
            },
        )
    definitions = declared["definitions"]
    if not isinstance(definitions, dict):
        raise InvalidProfile(
            "provenance_constraints.definitions must map each token to its criterion",
            diagnostics={"catalog": catalog.path},
        )
    for token, definition in definitions.items():
        if (
            not isinstance(definition, dict)
            or set(definition) != {"criterion"}
            or definition["criterion"] not in _PROVENANCE_CRITERIA
        ):
            raise UnknownSemanticOperator(
                "provenance definition names a criterion this compiler does not implement",
                diagnostics={
                    "token": token,
                    "definition": definition,
                    "supported": sorted(_PROVENANCE_CRITERIA),
                },
            )
    return definitions


def _provenance_failure(name: str, message: str, **evidence: Any) -> RevisionMismatch:
    return RevisionMismatch(message, diagnostics={"criterion": name, **evidence})


def _provenance_criterion(
    name: str,
    kind: str,
    authority: CanonicalAuthority,
    profile: ResolvedProfile,
    composed: dict[str, Any],
    components: list[dict[str, Any]],
    component_reports: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Re-derive one provenance fact from the verified inputs; any disagreement fails closed."""
    entries = composed.get("components") or []
    declared_refs = [e.get("projection_ref") for e in entries]
    if kind == "composition_profile_ref":
        observed = (composed.get("composition_profile") or {}).get("ref")
        if observed != profile.ref:
            raise _provenance_failure(
                name, "composed view names a different composition profile",
                observed=observed, expected=profile.ref,
            )  # fmt: skip
        return _criterion("pass", criterion=kind, ref=profile.ref)
    if kind == "composition_profile_digest":
        observed = (composed.get("composition_profile") or {}).get("digest")
        recomputed = digest(profile.record)
        if not observed == profile.digest == recomputed:
            raise _provenance_failure(
                name, "composition profile digest does not bind the profile at this revision",
                observed=observed, expected=recomputed, revision=authority.revision,
            )  # fmt: skip
        return _criterion(
            "pass", criterion=kind, digest=recomputed, revision=authority.revision
        )
    if kind == "component_projection_refs":
        expected_profile = (profile.record.get("composes") or {}).get(
            "projection_profile"
        )
        problems = []
        if len(set(declared_refs)) != len(declared_refs):
            problems.append("duplicate component reference")
        if sorted(declared_refs) != sorted(component_reports):
            problems.append("component references differ from the verified components")
        for entry in entries:
            report = component_reports.get(entry.get("projection_ref"))
            if report is None:
                continue
            if "source_ref" in entry and entry["source_ref"] != report["source_ref"]:
                problems.append(f"{entry['projection_ref']}: source reference differs")
            if (
                expected_profile is not None
                and report["projection_profile_ref"] != expected_profile
            ):
                problems.append(
                    f"{entry['projection_ref']}: foreign projection profile"
                )
        if problems:
            raise _provenance_failure(
                name, "component references are not the verified source projections",
                problems=problems,
            )  # fmt: skip
        return _criterion("pass", criterion=kind, refs=sorted(declared_refs))
    # component_projection_digests: each digest binds the exact verified artifact, whose
    # source digest is the canonical source at this authority revision.
    by_ref = {
        projection_ref(c["projection_profile_ref"], c["source_ref"]): c
        for c in components
        if isinstance(c, dict)
    }
    bound: dict[str, str] = {}
    problems = []
    for entry in entries:
        ref = entry.get("projection_ref")
        artifact = by_ref.get(ref)
        report = component_reports.get(ref)
        if artifact is None or report is None:
            problems.append(f"{ref}: no verified component artifact")
            continue
        recomputed = envelope_digest(artifact, "projection_digest")
        if (
            not entry.get("projection_digest")
            == artifact["projection_digest"]
            == recomputed
        ):
            problems.append(f"{ref}: projection digest does not bind the artifact")
        source_profile = authority.resolve_profile(report["projection_profile_ref"])
        current = [
            authority.resolve_source(source_profile.catalog, cls)
            for cls in source_profile.record.get("sources") or {}
        ]
        sources = [s for s in current if s.ref == report["source_ref"]]
        if len(sources) != 1 or sources[0].document.digest != report["source_digest"]:
            problems.append(f"{ref}: source digest is not the source at this revision")
        if (
            "source_digest" in entry
            and entry["source_digest"] != report["source_digest"]
        ):
            problems.append(f"{ref}: composed source digest differs")
        bound[ref] = recomputed
    if problems:
        raise _provenance_failure(
            name, "component digests do not bind the verified source projections",
            problems=problems, revision=authority.revision,
        )  # fmt: skip
    return _criterion(
        "pass", criterion=kind, digests=bound, revision=authority.revision
    )


def _provenance_criteria(
    authority: CanonicalAuthority,
    profile: ResolvedProfile,
    composed: dict[str, Any],
    components: list[dict[str, Any]],
    component_reports: dict[str, dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    tokens = profile.record.get("required_provenance")
    if tokens is None:
        return {}
    definitions = _provenance_definitions(profile.catalog)
    criteria: dict[str, dict[str, Any]] = {}
    for token in tokens if isinstance(tokens, list) else [tokens]:
        name = f"declared_constraint:required_provenance:{token}"
        definition = (
            definitions.get(token)
            if definitions is not None and isinstance(token, str)
            else None
        )
        criteria[name] = (
            _criterion(
                "unresolved",
                reason="no_admitted_mechanical_criterion_for_declared_constraint",
            )
            if definition is None
            else _provenance_criterion(
                name,
                definition["criterion"],
                authority,
                profile,
                composed,
                components,
                component_reports,
            )
        )
    return criteria


def _succession_criterion(
    authority: CanonicalAuthority, profile: ResolvedProfile
) -> dict[str, Any]:
    """PROJECTION-014: preserve selections or declare an exact major-version break.

    A change of class, consumer, or catalog is never an admissible succession.
    An unannotated or partially annotated deletion is never accepted. Existing
    profile revisions remain immutable and historical selection is explicit.
    """
    record = profile.record
    ref, target = record.get("id"), record.get("successor_of")
    if not isinstance(target, str) or target == ref:
        raise InvalidProfile(
            "successor_of must name one other exact profile version",
            diagnostics={"profile_ref": ref, "successor_of": target},
        )
    predecessor = authority.resolve_profile(target)
    predecessor_sources = predecessor.record.get("sources")
    if (
        predecessor.catalog.path != profile.catalog.path
        or not isinstance(predecessor_sources, dict)
        or not predecessor_sources
    ):
        raise InvalidProfile(
            "successor_of must name a projection profile of the same catalog",
            diagnostics={
                "criterion": "successor_of",
                "profile_ref": ref,
                "successor_of": target,
                "predecessor_catalog": predecessor.catalog.path,
                "successor_catalog": profile.catalog.path,
            },
        )
    for key in ("class", "consumer"):
        if predecessor.record.get(key) != record.get(key):
            raise InvalidProfile(
                "a successor keeps its predecessor's class and consumer",
                diagnostics={
                    "criterion": "successor_of",
                    "profile_ref": ref,
                    "field": key,
                    "predecessor": predecessor.record.get(key),
                    "successor": record.get(key),
                },
            )

    # A successor using reference_closure keeps a predecessor's exact-id invariant selector when
    # the closure selects that record: the selection is preserved, now computed instead of
    # enumerated. Only records the effective selection still carries count as kept, so a
    # record the closure does not reach is still a removal that must be declared.
    closure = membership_closure(authority, profile)
    derived = (
        {
            f'$.{closure["target_source_class"]}[?(@.id=="{member["id"]}")]'
            for member in closure["members"]
        }
        if closure is not None
        else set()
    )
    removed: list[dict[str, Any]] = []
    for source_class, spec in predecessor_sources.items():
        kept = set((record["sources"].get(source_class) or {}).get("selectors") or [])
        if closure is not None and source_class == closure["target_source_class"]:
            kept |= derived
        removed.extend(
            {"source_class": source_class, "selector": selector}
            for selector in (spec or {}).get("selectors") or []
            if selector not in kept
        )
    breaking = record.get("breaking_changes")
    if removed:
        # Explicit major successor only: the identity before @ must be the same
        # and the decimal successor version must be greater than the predecessor.
        prior_base, prior_sep, prior_version = target.rpartition("@")
        next_base, next_sep, next_version = str(ref).rpartition("@")
        if not (
            prior_sep
            and next_sep
            and prior_base == next_base
            and prior_version.isdecimal()
            and next_version.isdecimal()
            and int(next_version) > int(prior_version)
        ):
            raise InvalidProfile(
                "removed selections require a higher numbered major version of the same profile",
                diagnostics={
                    "criterion": "successor_of",
                    "predecessor": target,
                    "successor": ref,
                },
            )
        if not isinstance(breaking, dict) or set(breaking) != {
            "removed_selections",
            "rationale",
            "consumer_migration",
        }:
            raise InvalidProfile(
                "major-version selection removals require exact breaking_changes declaration",
                diagnostics={
                    "criterion": "successor_of",
                    "profile_ref": ref,
                    "missing_selections": removed,
                },
            )
        records = breaking["removed_selections"]
        if not isinstance(records, list) or not all(
            isinstance(item, dict)
            and set(item) == {"source_class", "selector"}
            and isinstance(item["source_class"], str)
            and isinstance(item["selector"], str)
            for item in records
        ):
            raise InvalidProfile(
                "breaking_changes.removed_selections must be an exact typed list",
                diagnostics={"criterion": "successor_of", "profile_ref": ref},
            )
        actual = [(x["source_class"], x["selector"]) for x in removed]
        claimed = [(x["source_class"], x["selector"]) for x in records]
        if len(set(claimed)) != len(claimed) or set(claimed) != set(actual):
            raise InvalidProfile(
                "breaking_changes must declare every removed selector, and no others",
                diagnostics={
                    "criterion": "successor_of",
                    "profile_ref": ref,
                    "missing_selections": removed,
                    "declared_removals": records,
                },
            )
        if (
            not isinstance(breaking["rationale"], str)
            or not breaking["rationale"].strip()
        ):
            raise InvalidProfile(
                "major-version selection removals require a nonempty rationale",
                diagnostics={"criterion": "successor_of", "profile_ref": ref},
            )
        if breaking["consumer_migration"] != "explicit":
            raise InvalidProfile(
                "major-version successor requires explicit consumer migration",
                diagnostics={"criterion": "successor_of", "profile_ref": ref},
            )
    elif "breaking_changes" in record:
        # Key presence, not value: `breaking_changes: null` on an additive successor
        # is a malformed declaration, not an absent one.
        raise InvalidProfile(
            "breaking_changes without removed selections is not a declared break",
            diagnostics={"criterion": "successor_of", "profile_ref": ref},
        )
    return _criterion(
        "pass",
        rule="PROJECTION-014",
        predecessor=predecessor.ref,
        predecessor_digest=predecessor.digest,
        breaking_major=bool(removed),
        removed_selections=removed,
    )


def _payload_schema_criterion(
    authority: CanonicalAuthority, record: dict[str, Any], payload: Any
) -> dict[str, Any]:
    schema_id = (record.get("output") or {}).get("schema")
    if not schema_id:
        return _criterion("not_applicable", reason="profile_declares_no_output_schema")
    defining = authority.schema_defining(str(schema_id))
    if defining is None:
        return _criterion(
            "unresolved",
            schema=schema_id,
            reason="no_artifact_schema_at_the_governing_revision_defines_the_declared_output_schema",
        )
    violations = schema_violations(payload, defining.document)
    if violations:
        raise StructuralValidationFailed(
            "projected payload violates its declared output schema",
            diagnostics={
                "criterion": "payload_schema",
                "schema": schema_id,
                "violations": violations,
            },
        )
    return _criterion("pass", schema=schema_id, schema_artifact=defining.coordinate())


# -- source-class dispatch (l9.payload-validation/source-class-dispatch@1) --------------------
# The output schema is chosen from the verified profile and the verified source class at the
# pinned authority revision, never from any field of the payload. Profiles that do not declare
# the protocol keep the legacy criterion above unchanged.


def _projection_schema(
    authority: CanonicalAuthority, profile: ResolvedProfile
) -> RegisteredSchema:
    registered = resolve_registered_schema(
        authority,
        profile.record["output"]["schema"],
        kind="projection",
        profile_ref=profile.ref,
    )
    verify_profile_source_membership(registered, list(profile.record["sources"]))
    return registered


def _composition_namespaces(
    authority: CanonicalAuthority, profile: ResolvedProfile
) -> list[tuple[str, str]]:
    """The composed projection profile's classes and sources, re-resolved from authority."""
    target = resolve_projection_profile(
        authority, profile.record["composes"]["projection_profile"]
    )
    return [
        (cls, authority.resolve_source(target.catalog, cls).ref)
        for cls in target.record["sources"]
    ]


def _successor_composition_criterion(
    authority: CanonicalAuthority, profile: ResolvedProfile, payload: Any
) -> dict[str, Any]:
    registered = resolve_registered_schema(
        authority,
        profile.record["output"]["schema"],
        kind="composition",
        profile_ref=profile.ref,
    )
    return validate_composition_payload(
        payload,
        schema=registered,
        namespaces=_composition_namespaces(authority, profile),
    )


def _check_profile_fields(
    record: dict[str, Any], mechanical: frozenset[str], declared: frozenset[str]
) -> None:
    unknown = sorted(set(record) - mechanical - declared)
    if unknown:
        raise UnknownSemanticOperator(
            "profile declares fields this compiler cannot realize",
            diagnostics={"profile_ref": record.get("id"), "fields": unknown},
        )


def uses_membership_closure(record: dict[str, Any]) -> bool:
    """Whether a profile record lists the closure operation among any of its selectors."""
    sources = record.get("sources")
    return isinstance(sources, dict) and any(
        isinstance(spec, dict)
        and isinstance(spec.get("selectors"), list)
        and MEMBERSHIP_CLOSURE_SELECTOR in spec["selectors"]
        for spec in sources.values()
    )


def _verify_admitted_selector_model(
    authority: CanonicalAuthority, admission: dict[str, Any]
) -> None:
    """The governing authority declares the admitted selector model, byte-bound to its pin."""
    pinned = admission["selector_model"]
    declared = authority.compiler_catalogs.get(pinned["ref"])
    operation = (
        (declared.document.get("operations") or {}).get(MEMBERSHIP_CLOSURE_OPERATION)
        if declared is not None and isinstance(declared.document, dict)
        else None
    )
    if (
        declared is None
        or declared.path != pinned["path"]
        or declared.digest != pinned["digest"]
        or not isinstance(operation, dict)
        or operation.get("syntax") != MEMBERSHIP_CLOSURE_OPERATION_SYNTAX
    ):
        raise UnknownSemanticOperator(
            "the governing authority does not declare the admitted reference_closure "
            "selector model",
            diagnostics={
                "operation": MEMBERSHIP_CLOSURE_OPERATION,
                "selector_model": pinned,
                "declared": None if declared is None else declared.coordinate(),
                "revision": authority.revision,
            },
        )


def membership_closure_admission_state() -> dict[str, Any]:
    """Receipt coordinates of the operation's admission state in this context."""
    if _closure_switch.get() or MEMBERSHIP_CLOSURE_ADMISSION is None:
        return {
            "pending_admission": MEMBERSHIP_CLOSURE_PENDING_ADMISSION,
            "candidate": {
                key: MEMBERSHIP_CLOSURE_CANDIDATE[key]
                for key in ("status", "repository", "revision", "selector_model")
            },
        }
    return {"admission": deepcopy(MEMBERSHIP_CLOSURE_ADMISSION)}


def _check_closure_opt_in(
    record: dict[str, Any],
    profile_ref: str,
    authority: CanonicalAuthority | None = None,
) -> None:
    """Admit the closure operation in its one place.

    Pending admission: only inside the pending-admission switch (tests, fixtures). Admitted:
    only for the exact admitted successor profiles, and, wherever the governing authority is at
    hand, only when it declares the admitted selector model at its pinned coordinates.
    """
    admission = MEMBERSHIP_CLOSURE_ADMISSION
    admitted = (
        not _closure_switch.get()
        and admission is not None
        and profile_ref in MEMBERSHIP_CLOSURE_SUCCESSORS
    )
    if admitted and admission is not None and authority is not None:
        _verify_admitted_selector_model(authority, admission)
    if not _closure_switch.get() and not admitted:
        raise UnknownSemanticOperator(
            "the membership-closure selector operation is pending admission"
            if admission is None
            else "the membership-closure selector operation is admitted only for its successors",
            diagnostics={
                "profile_ref": profile_ref,
                "operation": MEMBERSHIP_CLOSURE_OPERATION,
                "selector": MEMBERSHIP_CLOSURE_SELECTOR,
                "pending_admission": MEMBERSHIP_CLOSURE_PENDING_ADMISSION,
                "admitted_successors": sorted(MEMBERSHIP_CLOSURE_SUCCESSORS),
            },
        )
    sources = record["sources"]
    misplaced = [
        cls
        for cls, spec in sources.items()
        if cls != _CLOSURE_TARGET
        and MEMBERSHIP_CLOSURE_SELECTOR in (spec.get("selectors") or [])
    ]
    target = (sources.get(_CLOSURE_TARGET) or {}).get("selectors") or []
    if misplaced or target.count(MEMBERSHIP_CLOSURE_SELECTOR) != 1:
        raise InvalidProfile(
            "the membership-closure operation appears exactly once, among invariants selectors",
            diagnostics={"profile_ref": profile_ref, "misplaced": misplaced},
        )
    if _CLOSURE_ROOTS not in sources:
        raise InvalidProfile(
            "the membership-closure operation requires a contracts source to take roots from",
            diagnostics={"profile_ref": profile_ref, "undeclared": [_CLOSURE_ROOTS]},
        )


def _closure_reference(value: Any, root: Any) -> str:
    # An id is spliced into an exact-id selector, so it must be a plain selector string literal.
    # A non-string citation means closure cannot be decided, so it fails closed.
    if not isinstance(value, str) or not value or '"' in value or "\\" in value:
        raise InvalidProfile(
            "membership closure root cites a reference that is not an exact identifier",
            diagnostics={"root": root, "edge": _CLOSURE_EDGE, "reference": value},
        )
    return value


def _record_ids(payload: Any, collection: str, context: str) -> list[str]:
    records = payload.get(collection) if isinstance(payload, dict) else None
    if not isinstance(records, list):
        raise InvalidProfile(
            "membership closure selection carries no record collection",
            diagnostics={"collection": collection, "context": context},
        )
    ids = []
    for record in records:
        identity = record.get("id") if isinstance(record, dict) else None
        if not isinstance(identity, str) or not identity:
            raise InvalidProfile(
                "membership closure requires every selected record to carry its id",
                diagnostics={"collection": collection, "context": context},
            )
        ids.append(identity)
    return ids


def close_membership(
    roots_document: Any,
    roots_selectors: list[str],
    target_document: Any,
    explicit_selectors: list[str],
) -> dict[str, Any]:
    """The closure operation over canonical documents: one hop, deterministic, fail closed.

    ``roots_selectors`` select the root contracts in any selector form. Each root's canonical
    ``source_invariants`` are required; ``explicit_selectors`` (possibly empty) are kept as they
    are. Returns the effective target selectors (explicit, then one exact-id selector per
    required id not already selected, in root order), the ids that closure added, the selected
    roots, and every effective member in canonical ledger order with its provenance: ``explicit``
    or ``required_by:<first selected root that cites it>``.
    """
    roots_payload, _ = select_records(roots_document, roots_selectors)
    root_ids = _record_ids(roots_payload, _CLOSURE_ROOTS, "roots")
    # The edge is read from the canonical root record, not from the selected fields, so a
    # profile selecting only some contract fields still closes over the whole citation.
    canonical_roots = {
        record.get("id"): record
        for record in (roots_document.get(_CLOSURE_ROOTS) or [])
        if isinstance(record, dict)
    }
    explicit: set[str] = set()
    if explicit_selectors:
        explicit_payload, _ = select_records(target_document, explicit_selectors)
        explicit = set(_record_ids(explicit_payload, _CLOSURE_TARGET, "explicit"))
    required_by: dict[str, str] = {}
    for root in root_ids:
        cited = canonical_roots[root].get(_CLOSURE_EDGE) or []
        if not isinstance(cited, list):
            raise InvalidProfile(
                "membership closure edge is not a list of references",
                diagnostics={"root": root, "edge": _CLOSURE_EDGE},
            )
        for value in cited:
            required_by.setdefault(_closure_reference(value, root), root)
    added = [ref for ref in required_by if ref not in explicit]
    selectors = list(explicit_selectors) + [
        f'$.{_CLOSURE_TARGET}[?(@.id=="{ref}")]' for ref in added
    ]
    if not selectors:
        raise InvalidProfile(
            "membership closure selects no invariant: no explicit selector and no cited root",
            diagnostics={"roots": root_ids},
        )
    # A cited invariant absent from the ledger fails here, closed, as a missing selector result.
    effective, _ = select_records(target_document, selectors)
    members = [
        {
            "id": ref,
            "provenance": "explicit"
            if ref in explicit
            else f"required_by:{required_by[ref]}",
        }
        for ref in _record_ids(effective, _CLOSURE_TARGET, "effective")
    ]
    return {
        "selectors": selectors,
        "added": added,
        "roots": root_ids,
        "members": members,
    }


def membership_closure(
    authority: CanonicalAuthority, profile: ResolvedProfile
) -> dict[str, Any] | None:
    """The computed closure of a profile that uses the operation, or None for every other one."""
    if not uses_membership_closure(profile.record):
        return None
    _check_closure_opt_in(profile.record, profile.ref, authority)
    sources = profile.record["sources"]
    roots_source = authority.resolve_source(profile.catalog, _CLOSURE_ROOTS)
    target_source = authority.resolve_source(profile.catalog, _CLOSURE_TARGET)
    closed = close_membership(
        roots_source.document.document,
        sources[_CLOSURE_ROOTS]["selectors"],
        target_source.document.document,
        [
            s
            for s in sources[_CLOSURE_TARGET]["selectors"]
            if s != MEMBERSHIP_CLOSURE_SELECTOR
        ],
    )
    return {
        "operation": MEMBERSHIP_CLOSURE_OPERATION,
        **membership_closure_admission_state(),
        "target_source_class": _CLOSURE_TARGET,
        "roots": {
            "source_class": _CLOSURE_ROOTS,
            "ref": roots_source.ref,
            "digest": roots_source.document.digest,
            "path": roots_source.document.path,
            "selected": closed["roots"],
        },
        "edge": _CLOSURE_EDGE,
        "selectors": closed["selectors"],
        "members": closed["members"],
    }


def closure_execution_selectors(
    declared: dict[str, list[str]],
    documents: dict[str, Any],
    profile_ref: str = "<synthesis>",
    authority: CanonicalAuthority | None = None,
) -> dict[str, list[str]]:
    """Per-class selectors to execute: the declared ones, with reference_closure expanded.

    For callers that hold the source documents themselves (schema synthesis): the declared
    selectors stay the profile's identity; only execution sees the closure's exact-id
    selectors. A declaration without the operation is returned unchanged. ``profile_ref`` (and
    ``authority`` where the caller holds it) bind the admitted-mode check to the exact profile.
    """
    target = declared.get(_CLOSURE_TARGET)
    if not isinstance(target, list) or MEMBERSHIP_CLOSURE_SELECTOR not in target:
        return {cls: list(selectors) for cls, selectors in declared.items()}
    _check_closure_opt_in(
        {"sources": {cls: {"selectors": s} for cls, s in declared.items()}},
        profile_ref,
        authority,
    )
    if _CLOSURE_ROOTS not in documents or _CLOSURE_TARGET not in documents:
        raise InvalidProfile(
            "reference_closure needs both its root and target source documents",
            diagnostics={"classes": sorted(documents)},
        )
    closed = close_membership(
        documents[_CLOSURE_ROOTS],
        declared[_CLOSURE_ROOTS],
        documents[_CLOSURE_TARGET],
        [s for s in target if s != MEMBERSHIP_CLOSURE_SELECTOR],
    )
    expanded = {cls: list(selectors) for cls, selectors in declared.items()}
    expanded[_CLOSURE_TARGET] = closed["selectors"]
    return expanded


def _selectors_for(
    profile: ResolvedProfile, source_class: str, closure: dict[str, Any] | None
) -> list[str]:
    if closure is not None and source_class == closure["target_source_class"]:
        return closure["selectors"]
    return profile.record["sources"][source_class]["selectors"]


def membership_closure_inputs(
    authority: CanonicalAuthority, profile_ref: str, source_ref: str
) -> list[dict[str, str]]:
    """Extra receipt inputs for a closure target artifact: the roots source it was closed over."""
    profile = resolve_projection_profile(authority, profile_ref)
    closure = membership_closure(authority, profile)
    if closure is None:
        return []
    target = authority.resolve_source(profile.catalog, closure["target_source_class"])
    if target.ref != source_ref:
        return []
    roots = closure["roots"]
    return [
        {
            "ref": roots["ref"],
            "digest": roots["digest"],
            "revision": authority.revision,
            "path": roots["path"],
        }
    ]


def resolve_projection_profile(
    authority: CanonicalAuthority, profile_ref: str
) -> ResolvedProfile:
    profile = authority.resolve_profile(profile_ref)
    record = profile.record
    _check_profile_fields(record, _PROJECTION_MECHANICAL, _PROJECTION_DECLARED)
    declared_protocol(record, profile_ref)
    sources = record.get("sources")
    if not isinstance(sources, dict) or not sources:
        raise InvalidProfile(
            "projection profile declares no sources",
            diagnostics={"profile_ref": profile_ref},
        )
    for source_class, spec in sources.items():
        if (
            not isinstance(spec, dict)
            or set(spec) != {"selectors"}
            or not isinstance(spec["selectors"], list)
        ):
            raise UnknownSemanticOperator(
                "projection source declaration must consist of a selector list",
                diagnostics={"profile_ref": profile_ref, "source_class": source_class},
            )
    if uses_membership_closure(record):
        _check_closure_opt_in(record, profile_ref, authority)
    if "breaking_changes" in record and "successor_of" not in record:
        raise InvalidProfile("breaking_changes requires a declared successor_of")
    if "successor_of" in record:
        _succession_criterion(authority, profile)
    return profile


def requested_source_classes(
    profile: ResolvedProfile, source_classes: Any
) -> list[str]:
    """The declared source classes a request covers, in profile order.

    `None` is the whole profile. An explicit list must name distinct classes the profile
    declares; an undeclared class is a request error, never silently ignored, so a
    restricted request can only ever narrow the profile, not extend it.
    """
    declared = [str(cls) for cls in profile.record["sources"]]
    if source_classes is None:
        return declared
    if not isinstance(source_classes, (list, tuple)):
        raise InvalidRequest(
            "source_classes must name distinct declared source classes",
            diagnostics={"profile_ref": profile.ref, "source_classes": source_classes},
        )
    requested = list(source_classes)
    if (
        not requested
        or not all(isinstance(cls, str) and cls for cls in requested)
        or len(set(requested)) != len(requested)
    ):
        raise InvalidRequest(
            "source_classes must name distinct declared source classes",
            diagnostics={"profile_ref": profile.ref, "source_classes": requested},
        )
    undeclared = [cls for cls in requested if cls not in declared]
    if undeclared:
        raise InvalidRequest(
            "requested source class is not declared by the projection profile",
            diagnostics={
                "profile_ref": profile.ref,
                "undeclared": undeclared,
                "declared": declared,
            },
        )
    return [cls for cls in declared if cls in requested]


def projection_coordinates(
    authority: CanonicalAuthority,
    profile_ref: str,
    source_classes: list[str] | tuple[str, ...] | None = None,
) -> dict[str, Any]:
    """Resolve the exact pins a projection request must carry; performs no projection.

    With `source_classes`, only those declared classes are resolved and pinned, and the
    returned request carries the same restriction, so a profile whose other classes the
    authority cannot resolve at this revision can still be projected source by source.
    """
    profile = resolve_projection_profile(authority, profile_ref)
    classes = requested_source_classes(profile, source_classes)
    sources = [authority.resolve_source(profile.catalog, cls) for cls in classes]
    coordinates = {
        "authority": {
            "repository": authority.repository,
            "revision": authority.revision,
        },
        "projection_profile": {"ref": profile.ref, "digest": profile.digest},
        "sources": [{"ref": s.ref, "digest": s.document.digest} for s in sources],
    }
    if source_classes is not None:
        coordinates["source_classes"] = classes
    return coordinates


def _verify_pin(kind: str, ref: str, expected: Any, observed: str) -> None:
    if expected != observed:
        raise RevisionMismatch(
            f"{kind} digest mismatch for {ref}",
            diagnostics={
                "criterion": f"{kind}_digest",
                "ref": ref,
                "expected_digest": expected,
                "observed_digest": observed,
            },
        )


def project_profile(
    authority: CanonicalAuthority,
    *,
    profile_ref: str,
    profile_digest: str,
    source_pins: dict[str, str],
    compiler_version: str,
    source_classes: list[str] | tuple[str, ...] | None = None,
) -> list[dict[str, Any]]:
    """Execute the projection pipeline; returns one envelope-complete artifact per covered source.

    The whole profile is covered unless `source_classes` restricts the request to an
    explicit subset of its declared classes. Each artifact binds exactly one source, so
    the bytes emitted for a source do not depend on which sibling classes were requested.
    """
    _require_pipeline(authority, PROJECTION_ENGINE_REF, _PROJECTION_STEPS)
    _require_selector_language(authority)
    profile = resolve_projection_profile(authority, profile_ref)
    _verify_pin("profile", profile_ref, profile_digest, profile.digest)
    classes = requested_source_classes(profile, source_classes)
    resolved = [authority.resolve_source(profile.catalog, cls) for cls in classes]
    declared_refs = [s.ref for s in resolved]
    if len(set(declared_refs)) != len(declared_refs):
        raise AmbiguousSemantics(
            "profile declares two source classes resolving to one source",
            diagnostics={"sources": declared_refs},
        )
    if set(source_pins) != set(declared_refs):
        raise InvalidRequest(
            "source pins must name exactly the profile-declared sources the request covers",
            diagnostics={
                "declared": declared_refs,
                "pinned": sorted(source_pins),
                "source_classes": classes,
            },
        )
    registered = (
        _projection_schema(authority, profile)
        if declared_protocol(profile.record, profile.ref) is not None
        else None
    )
    closure = membership_closure(authority, profile)
    if closure is not None and closure["target_source_class"] in classes:
        # The target's bytes depend on the roots source, so the request must pin it too.
        roots = closure["roots"]
        if roots["source_class"] not in classes:
            raise InvalidRequest(
                "a membership-closure target is projected only with its pinned root source",
                diagnostics={
                    "profile_ref": profile.ref,
                    "target_source_class": closure["target_source_class"],
                    "root_source_class": roots["source_class"],
                    "source_classes": classes,
                },
            )
        _verify_pin("source", roots["ref"], source_pins[roots["ref"]], roots["digest"])
    artifacts = []
    for source in resolved:
        _verify_pin(
            "source", source.ref, source_pins[source.ref], source.document.digest
        )
        payload, _ = select_records(
            source.document.document,
            _selectors_for(profile, source.source_class, closure),
        )
        if registered is not None:
            # validate_projected_payload: the verified source class selects the descriptor.
            validate_projection_payload(
                normalize(payload),
                schema=registered,
                source_class=source.source_class,
                source_ref=source.ref,
            )
        artifact = {
            "schema": PROJECTION_ARTIFACT_SCHEMA,
            "source_ref": source.ref,
            "source_digest": source.document.digest,
            "projection_profile_ref": profile.ref,
            "projection_profile_digest": profile.digest,
            "payload": normalize(payload),
            "generated_by": {
                "compiler": "l9-semantic-compiler",
                "version": compiler_version,
            },
        }
        artifact["projection_digest"] = envelope_digest(artifact, "projection_digest")
        artifacts.append(artifact)
    return artifacts


def verify_projection_artifact(
    authority: CanonicalAuthority, artifact: Any
) -> dict[str, Any]:
    """Independently verify a projection artifact against the governing authority.

    Fails closed on any refuted or stale criterion; returns the criteria that hold, including
    those that remain unresolved, and the per-selector coverage of the re-executed selection.
    """
    _require_pipeline(authority, PROJECTION_ENGINE_REF, _PROJECTION_STEPS)
    _require_selector_language(authority)
    schema = authority.artifact_schema(PROJECTION_SCHEMA_REF)
    violations = schema_violations(artifact, schema.document)
    if violations:
        raise StructuralValidationFailed(
            "projection artifact violates the canonical projection-artifact schema",
            diagnostics={"criterion": "envelope_schema", "violations": violations},
        )
    criteria: dict[str, dict[str, Any]] = {
        "envelope_schema": _criterion("pass", schema=schema.coordinate())
    }
    recomputed = envelope_digest(artifact, "projection_digest")
    if artifact["projection_digest"] != recomputed:
        raise RevisionMismatch(
            "projection digest does not bind the artifact content",
            diagnostics={
                "criterion": "projection_digest",
                "expected_digest": recomputed,
                "observed_digest": artifact["projection_digest"],
            },
        )
    criteria["projection_digest"] = _criterion("pass", digest=recomputed)
    profile = resolve_projection_profile(authority, artifact["projection_profile_ref"])
    if artifact["projection_profile_digest"] != profile.digest:
        raise RevisionMismatch(
            "projection profile changed since the artifact was produced; the artifact is stale",
            diagnostics={
                "criterion": "profile_currentness",
                "profile_ref": profile.ref,
                "artifact_digest": artifact["projection_profile_digest"],
                "current_digest": profile.digest,
            },
        )
    criteria["profile_currentness"] = _criterion(
        "pass", ref=profile.ref, digest=profile.digest
    )
    # The artifact binds exactly one source. A sibling class that resolves to no
    # canonical source at this revision can never be that source, so it is reported
    # on the criterion rather than refuting an artifact it does not touch. Only that
    # case is tolerated: an ambiguous class (a path registered more than once) or a
    # non-projectable one could still name the artifact's source, so those stay
    # fail-closed. The artifact's own source must resolve, match, and be current.
    match = []
    unresolved_siblings = []
    for cls in profile.record["sources"]:
        try:
            src = authority.resolve_source(profile.catalog, cls)
        except UnresolvedReference as exc:
            unresolved_siblings.append(
                {"source_class": cls, "error": exc.__class__.__name__}
            )
            continue
        if src.ref == artifact["source_ref"]:
            match.append((cls, src))
    if len(match) != 1:
        raise UnresolvedReference(
            "artifact source is not a source declared by its projection profile",
            diagnostics={
                "criterion": "source_identity",
                "source_ref": artifact["source_ref"],
                "profile_ref": profile.ref,
                "unresolved_source_classes": unresolved_siblings,
            },
        )
    source_class, source = match[0]
    identity = {
        "ref": source.ref,
        "source_class": source_class,
        "path": source.document.path,
    }
    if unresolved_siblings:
        identity["unresolved_sibling_classes"] = unresolved_siblings
    criteria["source_identity"] = _criterion("pass", **identity)
    if artifact["source_digest"] != source.document.digest:
        raise RevisionMismatch(
            "canonical source changed since the artifact was produced; the artifact is stale",
            diagnostics={
                "criterion": "source_currentness",
                "source_ref": source.ref,
                "artifact_digest": artifact["source_digest"],
                "current_digest": source.document.digest,
            },
        )
    criteria["source_currentness"] = _criterion(
        "pass", digest=source.document.digest, revision=authority.revision
    )
    closure = membership_closure(authority, profile)
    if closure is not None and source_class != closure["target_source_class"]:
        closure = None
    expected_payload, coverage = select_records(
        source.document.document, _selectors_for(profile, source_class, closure)
    )
    if not _selection_matches(normalize(expected_payload), artifact["payload"]):
        raise SemanticDivergence(
            "projected payload is not the declared selection of the canonical source",
            diagnostics={
                "criterion": "selection_equivalence",
                "source_ref": source.ref,
            },
            first_divergence=_first_divergence(
                normalize(expected_payload), artifact["payload"]
            ),
        )
    criteria["selection_equivalence"] = _criterion("pass", selectors=len(coverage))
    if closure is not None:
        # Re-derived from the governing authority, so a changed root source refutes the
        # artifact through selection equivalence above rather than being receipted here.
        criteria["membership_closure"] = _criterion(
            "pass",
            operation=closure["operation"],
            # Pending: pending_admission + candidate (P2 bytes); admitted: admission.
            **{
                key: closure[key]
                for key in ("pending_admission", "candidate", "admission")
                if key in closure
            },
            roots={
                key: closure["roots"][key]
                for key in ("source_class", "ref", "digest", "selected")
            },
            edge=closure["edge"],
            members=closure["members"],
        )
    if declared_protocol(profile.record, profile.ref) is None:
        criteria["payload_schema"] = _payload_schema_criterion(
            authority, profile.record, artifact["payload"]
        )
    else:
        criteria["payload_schema"] = validate_projection_payload(
            artifact["payload"],
            schema=_projection_schema(authority, profile),
            source_class=source_class,
            source_ref=source.ref,
        )
    if "successor_of" in profile.record:
        criteria["successor_of"] = _succession_criterion(authority, profile)
    criteria.update(
        _forbidden_criteria(
            profile,
            source_class,
            source.document,
            artifact["payload"],
            _selectors_for(profile, source_class, closure),
        )
    )
    criteria.update(
        _declared_constraints(profile.record, _PROJECTION_DECLARED - {"forbidden"})
    )
    return {"criteria": criteria, "selection_coverage": coverage}


def _selection_matches(expected: Any, observed: Any) -> bool:
    return digest(expected) == digest(observed)


def result_from_criteria(criteria: dict[str, dict[str, Any]]) -> tuple[str, list[str]]:
    """Map criteria to a receipt result: PASS only when every applicable criterion passed."""
    unresolved = sorted(
        name
        for name, c in criteria.items()
        if c["status"] not in {"pass", "not_applicable"}
    )
    return ("pass" if not unresolved else "unknown"), unresolved


class _Conflict(Exception):
    def __init__(self, path: str, kind: str) -> None:
        super().__init__(path)
        self.path = path
        self.kind = kind


def _identity(item: Any) -> str | None:
    return (
        item["id"]
        if isinstance(item, dict) and isinstance(item.get("id"), str)
        else None
    )


def _merge(left: Any, right: Any, path: str) -> Any:
    """Merge two payload values under the consumer-view merge strategy, failing closed.

    Mappings deep-merge only where their keys are disjoint; any scalar (or type) collision at one
    path is a conflict, equal or not, so no record is assembled that neither component asserts.
    Sequences keep component order; an identity-bearing record (``id``) appearing in both must be
    canonically equivalent and is kept once.
    """
    if isinstance(left, dict) and isinstance(right, dict):
        merged = dict(left)
        for key, value in right.items():
            merged[key] = (
                _merge(left[key], value, f"{path}.{key}")
                if key in left
                else deepcopy(value)
            )
        return merged
    if isinstance(left, list) and isinstance(right, list):
        merged_items = list(left)
        positions = {
            ident: index
            for index, ident in enumerate(_identity(v) for v in merged_items)
            if ident is not None
        }
        for item in right:
            ident = _identity(item)
            if ident is not None and ident in positions:
                if digest(merged_items[positions[ident]]) != digest(item):
                    raise _Conflict(
                        f"{path}[id={ident}]", "semantic_identity_collision"
                    )
                continue
            if ident is not None:
                positions[ident] = len(merged_items)
            merged_items.append(deepcopy(item))
        return merged_items
    raise _Conflict(
        path, "scalar_collision" if type(left) is type(right) else "type_collision"
    )


def resolve_composition_profile(
    authority: CanonicalAuthority, profile_ref: str
) -> ResolvedProfile:
    profile = authority.resolve_profile(profile_ref)
    record = profile.record
    _check_profile_fields(record, _COMPOSITION_MECHANICAL, _COMPOSITION_DECLARED)
    protocol = declared_protocol(record, profile_ref)
    accepts = record.get("accepts")
    if not isinstance(accepts, list) or "projection_artifact" not in accepts:
        raise InvalidProfile(
            "composition profile does not accept projection artifacts",
            diagnostics={"profile_ref": profile_ref},
        )
    strategy = record.get("merge_strategy")
    supported = (
        record.get("conflict_result") == "invalid"
        and (strategy == _NAMESPACED_MERGE) == ("composes" in record)
        and strategy in (_SUPPORTED_MERGE, _NAMESPACED_MERGE)
    )
    if not supported:
        raise UnknownSemanticOperator(
            "composition profile declares a merge strategy this compiler does not realize",
            diagnostics={
                "profile_ref": profile_ref,
                "merge_strategy": strategy,
                "conflict_result": record.get("conflict_result"),
                "supported": [_SUPPORTED_MERGE, _NAMESPACED_MERGE],
            },
        )
    if strategy == _NAMESPACED_MERGE:
        composes = record["composes"]
        if (
            not isinstance(composes, dict)
            or set(composes) != {"projection_profile"}
            or not isinstance(composes["projection_profile"], str)
        ):
            raise InvalidProfile(
                "source-namespaced composition names exactly one projection_profile",
                diagnostics={"profile_ref": profile_ref, "composes": composes},
            )
        target = resolve_projection_profile(authority, composes["projection_profile"])
        if declared_protocol(target.record, target.ref) != protocol:
            raise InvalidProfile(
                "a composition and the projection profile it composes must declare one "
                "payload-validation protocol",
                diagnostics={
                    "criterion": "payload_schema",
                    "profile_ref": profile_ref,
                    "projection_profile": target.ref,
                },
            )
    elif protocol is not None:
        raise InvalidProfile(
            "source-class dispatch requires a source-namespaced composition",
            diagnostics={"criterion": "payload_schema", "profile_ref": profile_ref},
        )
    return profile


def _identity_records(value: Any, path: str = "$") -> list[tuple[str, str, Any]]:
    """Every identity-bearing record (a sequence member carrying a string ``id``) under *value*."""
    found: list[tuple[str, str, Any]] = []
    if isinstance(value, dict):
        for key, child in value.items():
            found.extend(_identity_records(child, f"{path}.{key}"))
    elif isinstance(value, list):
        for index, item in enumerate(value):
            ident = _identity(item)
            if ident is not None:
                found.append((ident, f"{path}[{index}]", item))
            found.extend(_identity_records(item, f"{path}[{index}]"))
    return found


def _namespace_components(
    authority: CanonicalAuthority,
    profile: ResolvedProfile,
    verified: list[tuple[dict[str, Any], dict[str, Any]]],
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Place each verified component under its declared source class, failing closed.

    Coverage is exact: every component was projected under the composed projection profile at
    its current digest, and together they cover each declared source class once. A record
    identity asserted by two sources must be canonically equivalent in both.
    """
    target = resolve_projection_profile(
        authority, profile.record["composes"]["projection_profile"]
    )
    classes = list(target.record["sources"])
    by_source = {
        authority.resolve_source(target.catalog, cls).ref: cls for cls in classes
    }
    placed: dict[str, dict[str, Any]] = {}
    for component, _ in verified:
        if (
            component["projection_profile_ref"] != target.ref
            or component["projection_profile_digest"] != target.digest
            or component["source_ref"] not in by_source
        ):
            raise InvalidRequest(
                "component was not projected under the composed projection profile",
                diagnostics={
                    "criterion": "source_coverage",
                    "projection_profile_ref": component["projection_profile_ref"],
                    "expected_profile_ref": target.ref,
                    "source_ref": component["source_ref"],
                },
            )
        placed[by_source[component["source_ref"]]] = component
    missing = [cls for cls in classes if cls not in placed]
    if missing:
        raise InvalidRequest(
            "composition must cover exactly the source classes the projection profile declares",
            diagnostics={
                "criterion": "source_coverage",
                "missing_source_classes": missing,
            },
        )
    owners: dict[str, tuple[str, str, Any]] = {}
    for cls in classes:
        for ident, path, record in _identity_records(placed[cls]["payload"]):
            prior = owners.get(ident)
            if prior is None:
                owners[ident] = (cls, path, record)
            elif prior[0] != cls and digest(prior[2]) != digest(record):
                raise AmbiguousSemantics(
                    "two sources assert one semantic identity with different content",
                    diagnostics={
                        "criterion": "semantic_conflict",
                        "kind": "semantic_identity_collision",
                        "id": ident,
                        "locations": [f"{prior[0]}:{prior[1]}", f"{cls}:{path}"],
                    },
                )
    payload = {cls: placed[cls]["payload"] for cls in classes}
    components = [
        {
            "projection_ref": projection_ref(
                placed[cls]["projection_profile_ref"], placed[cls]["source_ref"]
            ),
            "projection_digest": placed[cls]["projection_digest"],
            "source_class": cls,
            "source_ref": placed[cls]["source_ref"],
            "source_digest": placed[cls]["source_digest"],
        }
        for cls in classes
    ]
    return payload, components


def composed_ref(profile_ref: str, components: list[dict[str, Any]]) -> str:
    profiles = list(dict.fromkeys(str(c["projection_profile_ref"]) for c in components))
    return f"{profile_ref}#{'+'.join(profiles)}"


def compose_projections(
    authority: CanonicalAuthority,
    *,
    profile_ref: str,
    profile_digest: str,
    components: list[Any],
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Execute the composition pipeline over verified component projections."""
    _require_pipeline(authority, COMPOSITION_ENGINE_REF, _COMPOSITION_STEPS)
    if not isinstance(components, list) or not components:
        raise InvalidRequest("composition requires at least one component projection")
    verified: list[tuple[dict[str, Any], dict[str, Any]]] = []
    seen: dict[str, str] = {}
    duplicates: list[str] = []
    for component in components:
        report = verify_projection_artifact(authority, component)
        ref = projection_ref(
            component["projection_profile_ref"], component["source_ref"]
        )
        if ref in seen:
            if seen[ref] != component["projection_digest"]:
                raise AmbiguousSemantics(
                    "two components claim one projection identity with different content",
                    diagnostics={
                        "criterion": "identity_collision",
                        "projection_ref": ref,
                    },
                )
            duplicates.append(ref)
            continue
        seen[ref] = component["projection_digest"]
        verified.append((component, report))
    profile = resolve_composition_profile(authority, profile_ref)
    _verify_pin("composition_profile", profile_ref, profile_digest, profile.digest)
    protocol = declared_protocol(profile.record, profile.ref)
    for component, _ in verified:
        component_profile = resolve_projection_profile(
            authority, component["projection_profile_ref"]
        )
        if (
            declared_protocol(component_profile.record, component_profile.ref)
            != protocol
        ):
            raise InvalidProfile(
                "component was projected under a different payload-validation protocol",
                diagnostics={
                    "criterion": "payload_schema",
                    "profile_ref": profile.ref,
                    "projection_profile_ref": component_profile.ref,
                },
            )
    if profile.record["merge_strategy"] == _NAMESPACED_MERGE:
        if duplicates:
            raise AmbiguousSemantics(
                "a source projection may be composed once; duplicate components conflict",
                diagnostics={
                    "criterion": "duplicate_source",
                    "projection_refs": duplicates,
                },
            )
        payload, component_refs = _namespace_components(authority, profile, verified)
    else:
        payload = verified[0][0]["payload"]
        for component, _ in verified[1:]:
            try:
                payload = _merge(payload, component["payload"], "$")
            except _Conflict as conflict:
                raise AmbiguousSemantics(
                    "component projections conflict; composition fails closed",
                    diagnostics={
                        "criterion": "semantic_conflict",
                        "kind": conflict.kind,
                        "path": conflict.path,
                        "component": projection_ref(
                            component["projection_profile_ref"], component["source_ref"]
                        ),
                    },
                ) from None
        component_refs = [
            {
                "projection_ref": projection_ref(
                    c["projection_profile_ref"], c["source_ref"]
                ),
                "projection_digest": c["projection_digest"],
            }
            for c, _ in verified
        ]
    if protocol is not None:
        # validate_composed_payload: exact namespaces, each by its own source class.
        _successor_composition_criterion(authority, profile, normalize(payload))
    composed = {
        "schema": COMPOSED_ARTIFACT_SCHEMA,
        "composition_profile": {"ref": profile.ref, "digest": profile.digest},
        "components": component_refs,
        "payload": normalize(payload),
    }
    composed["composition_digest"] = envelope_digest(composed, "composition_digest")
    component_reports = {
        projection_ref(c["projection_profile_ref"], c["source_ref"]): {
            "source_ref": c["source_ref"],
            "source_digest": c["source_digest"],
            "projection_profile_ref": c["projection_profile_ref"],
            "projection_profile_digest": c["projection_profile_digest"],
            "criteria": r["criteria"],
        }
        for c, r in verified
    }
    return composed, component_reports


def verify_composed_projection(
    authority: CanonicalAuthority, composed: Any, components: list[Any]
) -> dict[str, Any]:
    """Verify a composed projection by recomposing it from its verified components."""
    schema = authority.artifact_schema(COMPOSED_SCHEMA_REF)
    violations = schema_violations(composed, schema.document)
    if violations:
        raise StructuralValidationFailed(
            "composed projection violates the canonical composed-projection schema",
            diagnostics={"criterion": "envelope_schema", "violations": violations},
        )
    recomputed = envelope_digest(composed, "composition_digest")
    if composed["composition_digest"] != recomputed:
        raise RevisionMismatch(
            "composition digest does not bind the composed content",
            diagnostics={
                "criterion": "composition_digest",
                "expected_digest": recomputed,
                "observed_digest": composed["composition_digest"],
            },
        )
    expected, component_reports = compose_projections(
        authority,
        profile_ref=composed["composition_profile"]["ref"],
        profile_digest=composed["composition_profile"]["digest"],
        components=components,
    )
    if digest(expected) != digest(composed):
        raise SemanticDivergence(
            "composed projection is not the composition of its declared components",
            diagnostics={"criterion": "composition_equivalence"},
            first_divergence=_first_divergence(expected, composed),
        )
    profile = authority.resolve_profile(composed["composition_profile"]["ref"])
    criteria: dict[str, dict[str, Any]] = {
        "envelope_schema": _criterion("pass", schema=schema.coordinate()),
        "composition_digest": _criterion("pass", digest=recomputed),
        "composition_profile_currentness": _criterion(
            "pass", ref=profile.ref, digest=profile.digest
        ),
        "component_provenance": _criterion(
            "pass", components=sorted(component_reports)
        ),
        "component_freshness": _criterion("pass", revision=authority.revision),
        "composition_equivalence": _criterion("pass"),
        "payload_schema": (
            _payload_schema_criterion(authority, profile.record, composed["payload"])
            if declared_protocol(profile.record, profile.ref) is None
            else _successor_composition_criterion(
                authority, profile, composed["payload"]
            )
        ),
    }
    # Output declarations stay unresolved here; required_provenance is evaluated through the
    # catalog's declared provenance criteria (and stays unresolved where none is declared).
    criteria.update(_declared_constraints(profile.record, frozenset()))
    criteria.update(
        _provenance_criteria(
            authority, profile, composed, components, component_reports
        )
    )
    for ref, report in sorted(component_reports.items()):
        for name, criterion in report["criteria"].items():
            if criterion["status"] not in {"pass", "not_applicable"}:
                criteria[f"component:{ref}:{name}"] = criterion
    return {"criteria": criteria, "components": component_reports}


# -- receipt binding (consumer side) ------------------------------------------------------------


def _verify_receipt_binding(
    receipt: Any,
    *,
    subject_ref: str,
    output_digest: str,
    profile: dict[str, Any],
    criteria: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """A receipt binds exactly what independent re-resolution recomputes, nothing it asserts."""
    validate_receipt_document(receipt, expected_subject_ref=subject_ref)
    identity = digest(
        {
            **{k: v for k, v in receipt.items() if k != "receipt_digest"},
            "receipt_identity": "pending",
        }
    )
    expected_identity = "l9.receipt-instance/" + identity.split(":", 1)[1]
    observed = {
        "receipt_identity": receipt.get("receipt_identity"),
        "output": receipt.get("output"),
        "profile": receipt.get("profile"),
        "payload_schema": (
            (receipt.get("verification_basis") or {}).get("criteria") or {}
        ).get("payload_schema"),
    }
    expected = {
        "receipt_identity": expected_identity,
        "output": {"ref": subject_ref, "digest": output_digest},
        "profile": profile,
        "payload_schema": criteria["payload_schema"],
    }
    for field, value in expected.items():
        if normalize(observed[field]) != normalize(value):
            raise RevisionMismatch(
                "receipt does not bind the independently re-resolved result",
                diagnostics={
                    "criterion": f"receipt_{field}",
                    "expected": value,
                    "observed": observed[field],
                },
            )
    return {"status": "pass", "receipt_identity": expected_identity}


def verify_projection_receipt(
    authority: CanonicalAuthority, artifact: Any, receipt: Any
) -> dict[str, Any]:
    """Verify a projection receipt by re-resolving its artifact from pinned authority.

    The payload schema, source class and source identity the receipt records are
    recomputed independently; a producer-supplied name is never trusted.
    """
    report = verify_projection_artifact(authority, artifact)
    return _verify_receipt_binding(
        receipt,
        subject_ref=projection_ref(
            artifact["projection_profile_ref"], artifact["source_ref"]
        ),
        output_digest=artifact["projection_digest"],
        profile={
            "ref": artifact["projection_profile_ref"],
            "digest": artifact["projection_profile_digest"],
        },
        criteria=report["criteria"],
    )


def verify_composed_receipt(
    authority: CanonicalAuthority,
    composed: Any,
    components: list[Any],
    receipt: Any,
) -> dict[str, Any]:
    """Verify a composition receipt by recomposing from verified components."""
    report = verify_composed_projection(authority, composed, components)
    return _verify_receipt_binding(
        receipt,
        subject_ref=composed_ref(composed["composition_profile"]["ref"], components),
        output_digest=composed["composition_digest"],
        profile=dict(composed["composition_profile"]),
        criteria=report["criteria"],
    )
