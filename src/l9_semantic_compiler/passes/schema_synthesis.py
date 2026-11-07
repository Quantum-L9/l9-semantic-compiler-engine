"""Experimental, non-authoritative schema-synthesis prerequisite diagnostic.

Purpose: inspect selections observed at a Git revision against registered output schemas,
without generating or admitting schemas.  Owner/component: the L9
semantic compiler, projection/composition passes.  Status: experimental scaffolding;
it is not a synthesis operation, qualification, or an authority decision.

The paths in the report are repository-relative Git-tree coordinates, not local paths.
Digests are observed, not independently verified against caller-supplied pins. Neither
a selected value nor a legacy interpreter observation establishes a field grammar,
semantic constraint, schema equivalence, repository origin authentication, or admission.
"""

from __future__ import annotations

import math
from typing import Any

from ..engine.canonical import digest
from ..engine.errors import (
    AmbiguousSemantics,
    InvalidProfile,
    UnknownSemanticOperator,
    UnresolvedReference,
)
from ..engine.registry import CanonicalAuthority, CanonicalDocument, ResolvedProfile
from ..engine.selectors import select_records
from .projection import (
    _NAMESPACED_MERGE,
    _require_selector_language,
    resolve_composition_profile,
    resolve_projection_profile,
)
from .validate import schema_violations


def _require_json_value(value: Any, *, context: str) -> None:
    """Reject values the canonical normalizer could change, collapse, or fail to encode."""
    active: set[int] = set()

    def fail(reason: str, **details: Any) -> None:
        raise UnknownSemanticOperator(
            "diagnostic input is not safely representable as JSON",
            diagnostics={"context": context, "reason": reason, **details},
        )

    def visit(item: Any) -> None:
        kind = type(item)
        if item is None or kind is bool:
            return
        if kind is int:
            try:
                str(item)  # Respect the JSON encoder's configured integer size limit.
            except ValueError:
                fail("integer_not_encodable")
            return
        if kind is float:
            if not math.isfinite(item):
                fail("non_finite_number")
            return
        if kind is str:
            try:
                item.encode("utf-8")
            except UnicodeEncodeError:
                fail("string_not_utf8_encodable")
            return
        if kind not in (dict, list):
            fail("unsupported_non_json_value", value_type=kind.__name__)
        identity = id(item)
        if identity in active:
            fail("cyclic_container")
        active.add(identity)
        try:
            if kind is dict:
                for key, child in item.items():
                    if type(key) is not str:
                        fail("non_string_mapping_key", key_type=type(key).__name__)
                    visit(key)
                    visit(child)
            else:
                for child in item:
                    visit(child)
        finally:
            active.remove(identity)

    try:
        visit(value)
    except RecursionError:
        fail("json_nesting_too_deep")


def _json_digest(value: Any, *, context: str) -> str:
    """Digest only checked JSON values, translating encoder limits into typed unknowns."""
    _require_json_value(value, context=context)
    try:
        return digest(value)
    except (TypeError, ValueError, OverflowError, RecursionError, UnicodeError):
        raise UnknownSemanticOperator(
            "diagnostic input cannot be safely canonicalized",
            diagnostics={"context": context, "reason": "json_canonicalization_failed"},
        ) from None


def _validate_profile_records_before_resolution(
    authority: CanonicalAuthority, *refs: str
) -> None:
    """Validate records before profile resolution itself computes their digests.

    Projection profile resolution can also resolve a successor's predecessor, so
    include that chain without changing or normalizing any catalog record.
    """
    pending = [ref for ref in refs if isinstance(ref, str)]
    seen: set[str] = set()
    while pending:
        ref = pending.pop()
        if ref in seen:
            continue
        seen.add(ref)
        for catalog in authority.profile_catalogs:
            if not isinstance(catalog.document, dict):
                continue
            for value in catalog.document.values():
                if not isinstance(value, list):
                    continue
                for record in value:
                    if isinstance(record, dict) and record.get("id") == ref:
                        _require_json_value(record, context="profile_record")
                        predecessor = record.get("successor_of")
                        if isinstance(predecessor, str):
                            pending.append(predecessor)


def _registered_schema(
    authority: CanonicalAuthority, profile: ResolvedProfile
) -> tuple[str | None, CanonicalDocument | None]:
    """Find only the manifest-registered schema named by the profile, if any."""
    output = profile.record.get("output")
    if output is None:
        return None, None
    if not isinstance(output, dict):
        raise InvalidProfile(
            "profile output must be a mapping",
            diagnostics={"profile_ref": profile.ref},
        )
    schema_id = output.get("schema")
    if schema_id is None:
        return None, None
    if not isinstance(schema_id, str) or not schema_id.strip():
        raise InvalidProfile(
            "profile output schema must be a non-empty string",
            diagnostics={"profile_ref": profile.ref},
        )
    return schema_id, authority.schema_defining(schema_id)


def _instance_check(
    value: Any,
    schema: CanonicalDocument | None,
    *,
    selected_projection_payload: bool = True,
) -> dict[str, Any]:
    """Report legacy interpreter observations, not proof of enforced grammar."""
    if schema is None:
        return {"status": "missing", "violations": None}
    try:
        violations = schema_violations(value, schema.document)
    except RecursionError:
        raise UnknownSemanticOperator(
            "legacy interpreter observation exceeds supported nesting",
            diagnostics={
                "context": "legacy_interpreter",
                "reason": "json_nesting_too_deep",
            },
        ) from None
    properties = (
        schema.document.get("properties") if isinstance(schema.document, dict) else None
    )
    marker = properties.get("schema") if isinstance(properties, dict) else None
    if (
        selected_projection_payload
        and isinstance(value, dict)
        and "schema" in value
        and isinstance(marker, dict)
        and "const" in marker
        and value["schema"] != marker["const"]
    ):
        return {
            "status": "unknown",
            "reason": "output_schema_marker_collides_with_selected_schema_field",
            "violations": None,
            "basis": "legacy_interpreter_observation_only",
            "limitation": "The legacy interpreter observation does not prove that all grammar is enforced.",
            "ambiguous_legacy_interpreter_diagnostic": {
                "violations": violations,
                "interpretation": "ambiguous_observation_not_a_payload_rejection",
            },
        }
    return {
        "status": "rejected" if violations else "no_violations_reported",
        "violations": violations,
        "basis": "legacy_interpreter_observation_only",
        "limitation": "The legacy interpreter observation does not prove that all grammar is enforced.",
    }


def inspect_synthesis(
    authority: CanonicalAuthority, projection_ref: str, composition_ref: str
) -> dict[str, Any]:
    """Inspect prerequisites at one authority revision, never synthesize a schema.

    Source order is the declared profile order.  Selected samples remain separated by
    source class and are not returned as contracts.  A registered schema is used only
    for the legacy interpreter's instance check, not as a synthesis field grammar.
    """
    _validate_profile_records_before_resolution(
        authority, projection_ref, composition_ref
    )
    try:
        projection = resolve_projection_profile(authority, projection_ref)
        composition = resolve_composition_profile(authority, composition_ref)
    except (TypeError, ValueError, OverflowError, RecursionError, UnicodeError):
        raise UnknownSemanticOperator(
            "profile record cannot be safely resolved or canonicalized",
            diagnostics={
                "context": "profile_record",
                "reason": "profile_resolution_failed",
            },
        ) from None
    if composition.record.get("merge_strategy") != _NAMESPACED_MERGE:
        raise UnknownSemanticOperator(
            "schema-synthesis diagnostics require exact source-class namespace placement",
            diagnostics={"profile_ref": composition.ref},
        )
    composes = composition.record.get("composes")
    if composes != {"projection_profile": projection.ref}:
        raise InvalidProfile(
            "composition must declare exactly the requested projection profile",
            diagnostics={
                "composition_ref": composition.ref,
                "projection_ref": projection.ref,
                "composes": composes,
            },
        )
    selector_model = _require_selector_language(authority)

    classes = list(projection.record["sources"])
    if not all(isinstance(cls, str) and cls.strip() for cls in classes):
        raise InvalidProfile(
            "projection source classes must be non-empty strings",
            diagnostics={"profile_ref": projection.ref},
        )
    resolved = [authority.resolve_source(projection.catalog, cls) for cls in classes]
    refs = [source.ref for source in resolved]
    if len(set(refs)) != len(refs):
        raise AmbiguousSemantics(
            "projection source classes must resolve to distinct source refs",
            diagnostics={"criterion": "duplicate_source", "sources": refs},
        )
    registry_sources = authority.source_registry.document.get("sources") or []
    for source in resolved:
        ref = source.ref
        base, separator, version = ref.rpartition("@")
        if (
            not separator
            or not base.strip()
            or not version.strip()
            or source.entry.get("id") != ref
        ):
            raise UnresolvedReference(
                "source must have an exact versioned registry ref",
                diagnostics={"source_class": source.source_class, "source_ref": ref},
            )
        matching = [
            entry
            for entry in registry_sources
            if isinstance(entry, dict) and entry.get("id") == ref
        ]
        if len(matching) != 1:
            raise AmbiguousSemantics(
                "source ref must identify exactly one registry entry",
                diagnostics={"criterion": "duplicate_source", "source_ref": ref},
            )

    projection_schema_id, projection_schema = _registered_schema(authority, projection)
    composition_schema_id, composition_schema = _registered_schema(
        authority, composition
    )
    sources: list[dict[str, Any]] = []
    payloads: dict[str, Any] = {}
    projection_checks: list[dict[str, Any]] = []
    for source in resolved:
        source_class = source.source_class
        selectors = projection.record["sources"][source_class]["selectors"]
        _require_json_value(source.document.document, context="source_document")
        try:
            selected, coverage = select_records(source.document.document, selectors)
        except InvalidProfile as error:
            if "records_lacking_selection" not in error.diagnostics:
                raise
            safe_diagnostics = {
                key: value
                for key, value in error.diagnostics.items()
                if key != "records_lacking_selection"
            }
            safe_diagnostics["records_lacking_selection_count"] = len(
                error.diagnostics["records_lacking_selection"]
            )
            raise InvalidProfile(
                str(error),
                diagnostics=safe_diagnostics,
                first_divergence=error.first_divergence,
                pass_ref=error.pass_ref,
            ) from None
        except RecursionError:
            raise UnknownSemanticOperator(
                "selector execution exceeds supported nesting",
                diagnostics={
                    "context": "source_document",
                    "reason": "json_nesting_too_deep",
                },
            ) from None
        selected_digest = _json_digest(selected, context="selected_payload")
        payloads[source_class] = selected
        sources.append(
            {
                "source_class": source_class,
                "source_ref": source.ref,
                "path": source.document.path,
                "source_digest": source.document.digest,
                "source_digest_basis": "raw_git_blob_bytes",
                "selectors": list(selectors),
                "selection_coverage": [
                    {
                        "selector": item["selector"],
                        "status": item["status"],
                        "records_lacking_selection_count": len(
                            item["records_lacking_selection"]
                        ),
                    }
                    for item in coverage
                ],
                "selected_payload_digest": selected_digest,
                "observed_top_level_keys": sorted(selected)
                if isinstance(selected, dict)
                else [],
            }
        )
        projection_checks.append(
            {
                "source_class": source_class,
                "source_ref": source.ref,
                **_instance_check(selected, projection_schema),
            }
        )

    # This is the namespace instance that placement would examine, not an emitted
    # composition artifact or evidence that the full composition pipeline passed.
    namespace = payloads
    namespace_check = {
        "selected_namespace_digest": _json_digest(
            namespace, context="selected_namespace"
        ),
        **_instance_check(
            namespace, composition_schema, selected_projection_payload=False
        ),
    }
    comparison = {
        "status": "unknown",
        "basis": "legacy_interpreter_instance_observations_only",
        "equivalence": {
            "status": "unknown",
            "reason": "no_synthesized_schema_to_compare",
        },
        "projection_schema": {
            "status": "missing" if projection_schema is None else "registered",
            "schema": projection_schema_id,
            "coordinate": projection_schema.coordinate() if projection_schema else None,
            "instance_checks": projection_checks,
        },
        "composition_schema": {
            "status": "missing" if composition_schema is None else "registered",
            "schema": composition_schema_id,
            "coordinate": composition_schema.coordinate()
            if composition_schema
            else None,
            "namespace_instance_check": namespace_check,
        },
    }
    unresolved: list[dict[str, Any]] = [
        {
            "code": "synthesis_operation_contract_not_bound",
            "reason": "An authoritative schema-synthesis operation contract has not been resolved and bound by this diagnostic.",
        },
        {
            "code": "source_dispatch_not_established",
            "reason": "A supported source-class dispatch mechanism for synthesis has not been established; the instance interpreter is not a source-dispatch contract.",
        },
        {
            "code": "composition_identity_conflicts_not_evaluated",
            "reason": "No composition or composition verifier is run, so identity and semantic conflicts are not evaluated.",
        },
        {
            "code": "profile_forbidden_criteria_not_evaluated",
            "reason": "No projection verifier is run, so profile forbidden criteria are not evaluated.",
        },
    ]
    unresolved.extend(
        {
            "code": "source_field_grammar_not_bound",
            "source_class": source.source_class,
            "source_ref": source.ref,
            "reason": "An authoritative field grammar for this source's selected fields has not been resolved and bound.",
        }
        for source in resolved
    )
    if projection_schema is None:
        unresolved.append(
            {
                "code": "projection_schema_missing",
                "schema": projection_schema_id,
                "reason": "The projection output schema is undeclared or has no manifest-registered definition.",
            }
        )
    if composition_schema is None:
        unresolved.append(
            {
                "code": "composition_schema_missing",
                "schema": composition_schema_id,
                "reason": "The composition output schema is undeclared or has no manifest-registered definition.",
            }
        )
    unresolved.append(
        {
            "code": "schema_equivalence_not_established",
            "reason": "No synthesized schema exists to compare; legacy interpreter observations do not establish equivalence.",
        }
    )
    return {
        "status": "unknown",
        "canonical": False,
        "kind": "schema-synthesis-diagnostic",
        "pin_verification": "not_independently_supplied",
        "repository_identity_basis": "caller_asserted_owner_check_only",
        "digest_observation_basis": "observed_at_git_revision",
        "authority": authority.coordinates(),
        "governing_coordinates": {
            **authority.coordinates(),
            "projection_catalog": projection.catalog.coordinate(),
            "composition_catalog": composition.catalog.coordinate(),
            "selector_model": selector_model.coordinate(),
        },
        "projection_profile": {
            "ref": projection.ref,
            "digest": projection.digest,
            "digest_basis": "canonical_profile_record",
            "catalog": projection.catalog.coordinate(),
        },
        "composition_profile": {
            "ref": composition.ref,
            "digest": composition.digest,
            "digest_basis": "canonical_profile_record",
            "catalog": composition.catalog.coordinate(),
        },
        "selector_model": selector_model.coordinate(),
        "sources": sources,
        "comparison": comparison,
        "unresolved": unresolved,
        "schemas_emitted": [],
    }
