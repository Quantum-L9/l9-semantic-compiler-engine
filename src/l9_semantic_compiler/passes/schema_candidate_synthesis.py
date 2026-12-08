"""Build non-admitted schema candidates from independently pinned requests.

The public operation resolves and verifies the request's pins before projecting
each source grammar through the selector-backed projection core. It does not
authenticate identities, establish freshness or qualification, or register a
schema. The result is not a v1 schema definition or input for a legacy
producer/consumer.
"""

from __future__ import annotations

import re
from copy import deepcopy
from pathlib import PurePosixPath
from typing import Any, NoReturn

from ..engine.canonical import canonical_json, digest, digest_bytes
from ..engine.errors import (
    AmbiguousSemantics,
    InvalidProfile,
    RevisionMismatch,
    StructuralValidationFailed,
    UnknownSemanticOperator,
)
from ..engine.schema_grammar_projection import SELECTED, project_selected_grammar
from ..engine.selectors import select_records
from .projection import SELECTOR_MODEL_REF, closure_execution_selectors
from .schema_candidate_v2 import (
    CANDIDATE_DIALECT_REF,
    validate_candidate_composition,
    validate_candidate_projection,
)
from .schema_candidate_v2 import (
    _candidate as _validate_candidate_structure,
)
from .schema_synthesis import _require_json_value
from .schema_synthesis_binding import (
    _SUPPORTED_SELECTOR_MODEL_DIGESTS,
)
from .schema_synthesis_binding import (
    resolve_candidate_inputs as _resolve_candidate_inputs,
)

_SHA256 = re.compile(r"sha256:[0-9a-f]{64}\Z")
_COMMIT = re.compile(r"[0-9a-f]{40}\Z")
_MAX_CANDIDATE_PAIR_BYTES = 2_000_000
_NAMESPACE_STRATEGY = {
    "placement": "source_class_namespace",
    "source_coverage": "exact",
    "duplicate_source": "conflict",
    "semantic_identity_collision": "require_equivalence",
}
_CONSTRAINTS = (
    "type",
    "required",
    "additional_properties",
    "const",
    "enum",
    "min_items",
)


def _unknown(reason: str, *, context: str) -> NoReturn:
    raise UnknownSemanticOperator(
        "candidate schema synthesis cannot be established",
        diagnostics={"context": context, "reason": reason},
    )


def _mapping(value: Any, context: str) -> dict:
    if type(value) is not dict:
        _unknown("expected_mapping", context=context)
    return value


def _text(value: Any, context: str) -> str:
    if type(value) is not str or not value.strip():
        _unknown("expected_nonempty_string", context=context)
    try:
        value.encode("utf-8")
    except UnicodeError:
        _unknown("invalid_utf8_string", context=context)
    return value


def _pin(value: Any, context: str) -> str:
    value = _text(value, context)
    if not _SHA256.fullmatch(value):
        _unknown("invalid_sha256_digest", context=context)
    return value


def _revision(value: Any, context: str) -> str:
    value = _text(value, context)
    if not _COMMIT.fullmatch(value):
        _unknown("revision_not_full_commit", context=context)
    return value


def _relative_path(value: Any, context: str) -> str:
    value = _text(value, context)
    # Only exact, unambiguous POSIX Git-tree paths are exported, never local roots.
    if (
        value.startswith("/")
        or "\\" in value
        or any(ord(c) < 32 or ord(c) == 127 for c in value)
        or any(part in ("", ".", "..") for part in value.split("/"))
        or str(PurePosixPath(value)) != value
    ):
        _unknown("unsafe_relative_path", context=context)
    return value


def _coordinate(value: Any, context: str) -> dict[str, Any]:
    coord = _mapping(value, context)
    required_keys = {"ref", "path", "revision", "digest", "owner", "approval_status"}
    optional_keys = {"owner_identity_basis", "approval_status_basis"}
    if not required_keys <= set(coord) or set(coord) - required_keys - optional_keys:
        _unknown("unsupported_coordinate_fields", context=context)
    result = {
        "ref": _text(coord.get("ref"), f"{context}.ref"),
        "path": _relative_path(coord.get("path"), f"{context}.path"),
        "revision": _revision(coord.get("revision"), f"{context}.revision"),
        "digest": _pin(coord.get("digest"), f"{context}.digest"),
        "owner": _text(coord.get("owner"), f"{context}.owner"),
        "approval_status": coord.get("approval_status"),
    }
    if result["approval_status"] != "candidate":
        _unknown("governance_document_not_candidate", context=context)
    expected_bases = {
        "owner_identity_basis": "caller_asserted_not_independently_verified",
        "approval_status_basis": "document_declared_not_authenticated",
    }
    for key, expected in expected_bases.items():
        if key in coord:
            if coord[key] != expected:
                _unknown("unsupported_coordinate_assurance", context=f"{context}.{key}")
            result[key] = expected
    result["digest_basis"] = "raw_git_blob_bytes"
    result["owner_basis"] = (
        "caller_asserted_and_document_declared_not_externally_authenticated"
    )
    return result


def _selector_model(value: Any, authority_revision: str) -> dict[str, str]:
    """Check resolver metadata, without re-reading or authenticating its blob."""
    context = "selector_model"
    model = _mapping(value, context)
    if set(model) != {
        "ref",
        "path",
        "revision",
        "digest",
        "digest_basis",
        "fingerprint_basis",
    }:
        _unknown("unsupported_selector_model_fields", context=context)
    ref = _text(model["ref"], f"{context}.ref")
    if ref != SELECTOR_MODEL_REF:
        _unknown("unsupported_selector_model_ref", context=f"{context}.ref")
    path = _relative_path(model["path"], f"{context}.path")
    # Match the resolver's stricter canonical path rules, without normalization.
    if path != path.strip() or ":" in path:
        _unknown("unsafe_relative_path", context=f"{context}.path")
    revision = _revision(model["revision"], f"{context}.revision")
    if revision != authority_revision:
        raise RevisionMismatch(
            "selector model revision differs from authority revision",
            diagnostics={"context": f"{context}.revision"},
        )
    fingerprint = _pin(model["digest"], f"{context}.digest")
    if fingerprint not in _SUPPORTED_SELECTOR_MODEL_DIGESTS:
        _unknown("unsupported_selector_model_fingerprint", context=f"{context}.digest")
    if (
        type(model["digest_basis"]) is not str
        or model["digest_basis"] != "raw_git_blob_bytes"
    ):
        _unknown("unsupported_selector_digest_basis", context=f"{context}.digest_basis")
    if (
        type(model["fingerprint_basis"]) is not str
        or model["fingerprint_basis"]
        != "raw_git_blob_bytes_implementation_compatibility_only"
    ):
        _unknown(
            "unsupported_selector_fingerprint_basis",
            context=f"{context}.fingerprint_basis",
        )
    return dict(model)


def _profile(value: Any, context: str) -> tuple[dict, dict]:
    profile = _mapping(value, context)
    ref = _text(profile.get("ref"), f"{context}.ref")
    declared_digest = _pin(profile.get("digest"), f"{context}.digest")
    record = _mapping(profile.get("record"), f"{context}.record")
    _require_json_value(record, context=f"{context}.record")
    try:
        observed = digest(record)
    except (TypeError, ValueError, OverflowError, RecursionError, UnicodeError):
        _unknown("canonicalization_failed", context=f"{context}.record")
    if record.get("id") != ref or declared_digest != observed:
        raise RevisionMismatch(
            "resolved profile and canonical-record pin disagree",
            diagnostics={"context": context},
        )
    output = _mapping(record.get("output"), f"{context}.record.output")
    schema_id = _text(output.get("schema"), f"{context}.record.output.schema")
    return record, {
        "ref": ref,
        "digest": declared_digest,
        "digest_basis": "canonical_profile_record_json_utf8_no_newline",
        "schema_id": schema_id,
    }


def _pointer(path: str, part: str | int) -> str:
    return path + "/" + str(part).replace("~", "~0").replace("/", "~1")


def _constraint_traces(
    *,
    source_class: str,
    source_ref: str,
    source_grammar: dict,
    descriptor: dict,
    shape_index: int,
) -> tuple[list[dict], list[dict]]:
    """Trace each emitted keyword to its exact grammar descriptor JSON pointer.

    The walk follows only the projected descriptor structure, not selector syntax.
    In particular, it does not recover or invent constraints from selected data.
    The (source_class, source_ref) pair identifies exactly one provenance.sources
    record, which carries the full grammar coordinate once. Both candidate
    schemas carry identical source_shapes, so one trace with two candidates
    represents both without repeating the constraint or its coordinate.
    Descriptor pointers are recovered by removing the final keyword from each
    constraint pointer, rather than storing both strings in every trace.
    """
    traces: list[dict] = []
    dropped: list[dict] = []

    def visit(
        original: Any, projected: Any, grammar_path: str, output_path: str
    ) -> None:
        if type(original) is not dict or type(projected) is not dict:
            _unknown("descriptor_trace_not_provable", context=grammar_path)
        kind = projected.get("type")
        if kind != original.get("type") or type(kind) is not str:
            _unknown("projected_type_not_from_grammar", context=grammar_path)
        if kind == "object":
            if "additional_properties" not in projected:
                _unknown("object_openness_not_explicit", context=grammar_path)
            openness = projected["additional_properties"]
            if type(openness) is not bool:
                _unknown("invalid_additional_properties", context=grammar_path)
            fields = projected.get("fields")
            if type(fields) is not dict:
                _unknown("object_trace_not_provable", context=grammar_path)
            if openness and not fields:
                _unknown("unrestricted_object_descriptor", context=grammar_path)
        for keyword in _CONSTRAINTS:
            if keyword not in projected:
                continue
            # A descriptor keyword may be lowered from the grammar's payload-scoped
            # ``selected`` block (F117-2/F117-3); it is then traced to that block.
            selected_block = original.get(SELECTED)
            selected: dict[str, Any] = (
                selected_block if type(selected_block) is dict else {}
            )
            lowered = keyword not in original and keyword in selected
            if keyword not in original and not lowered:
                _unknown("projected_constraint_not_from_grammar", context=grammar_path)
            if lowered:
                expected = selected[keyword]
            elif keyword == "required":
                fields = projected.get("fields")
                original_required = original[keyword]
                if type(fields) is not dict or type(original_required) is not list:
                    _unknown("required_trace_not_provable", context=grammar_path)
                expected = [key for key in original_required if key in fields]
            else:
                expected = original[keyword]
            if canonical_json(projected[keyword]) != canonical_json(expected):
                _unknown(
                    "projected_constraint_differs_from_grammar", context=grammar_path
                )
            if lowered:
                derivation = "lowered_from_selected"
                grammar_pointer = _pointer(_pointer(grammar_path, SELECTED), keyword)
            elif keyword == "required" and expected != original[keyword]:
                derivation = "filtered_to_projected_fields"
                grammar_pointer = _pointer(grammar_path, keyword)
            else:
                derivation = "copied_from_grammar"
                grammar_pointer = _pointer(grammar_path, keyword)
            traces.append(
                {
                    "candidates": ["projection_schema", "composition_schema"],
                    "candidate_constraint_path": _pointer(output_path, keyword),
                    "source_class": source_class,
                    "source_ref": source_ref,
                    "grammar_constraint_path": grammar_pointer,
                    "constraint": keyword,
                    "derivation": derivation,
                }
            )
        if kind == "object":
            original_fields, projected_fields = (
                original.get("fields"),
                projected.get("fields"),
            )
            if type(original_fields) is not dict or type(projected_fields) is not dict:
                _unknown("object_trace_not_provable", context=grammar_path)
            for key, child in projected_fields.items():
                if key not in original_fields:
                    _unknown("projected_field_not_from_grammar", context=grammar_path)
                visit(
                    original_fields[key],
                    child,
                    _pointer(_pointer(grammar_path, "fields"), key),
                    _pointer(_pointer(output_path, "fields"), key),
                )
        elif kind in {"array", "string_list"}:
            if "min_items" in original and "min_items" not in projected:
                dropped.append(
                    {
                        "source_class": source_class,
                        "source_ref": source_ref,
                        "grammar_descriptor_path": grammar_path,
                        "grammar_constraint_path": _pointer(grammar_path, "min_items"),
                        "candidate_descriptor_path": output_path,
                        "candidates": ["projection_schema", "composition_schema"],
                        "constraint": "min_items",
                        "declared_value": original["min_items"],
                        "reason": "partial_array_projection_does_not_entail_source_min_items",
                    }
                )
            if kind == "array":
                if "items" not in original or "items" not in projected:
                    _unknown("array_trace_not_provable", context=grammar_path)
                visit(
                    original["items"],
                    projected["items"],
                    _pointer(grammar_path, "items"),
                    _pointer(output_path, "items"),
                )

    visit(
        source_grammar,
        descriptor,
        "/grammar",
        f"/source_shapes/{shape_index}/descriptor",
    )
    return traces, dropped


def candidate_bytes(result: dict) -> bytes:
    """Serialize a JSON value as sorted canonical UTF-8 plus one newline.

    Output schema digest entries use this exact encoding, and the selected
    payload/profile digest uses the existing newline-free ``digest`` convention.
    """
    _require_json_value(result, context="candidate_output")
    try:
        return canonical_json(result) + b"\n"
    except (TypeError, ValueError, OverflowError, RecursionError, UnicodeError):
        _unknown("canonicalization_failed", context="candidate_output")


def verify_candidate_pair(result: dict) -> None:
    """Check pair structure and its self-contained output-digest manifest.

    The manifest is not signed or externally authenticated and can be changed
    together with a candidate. This does not verify the input pins, provenance,
    envelope identities, selected instances, admission or consumer acceptance.
    """
    expected_keys = {
        "status",
        "canonical",
        "admission",
        "projection_schema",
        "composition_schema",
        "provenance",
        "output_digests",
    }
    if type(result) is not dict or set(result) != expected_keys:
        _unknown("malformed_or_partial_candidate_pair", context="result")
    if (
        result["status"] != "candidate"
        or result["canonical"] is not False
        or result["admission"] != "not_granted"
    ):
        _unknown("candidate_pair_not_non_admitted", context="result")
    provenance = _mapping(result["provenance"], "provenance")
    if (
        provenance.get("canonical") is not False
        or provenance.get("admission") != "not_granted"
    ):
        _unknown("provenance_not_non_admitted", context="provenance")
    manifest = _mapping(result["output_digests"], "output_digests")
    if set(manifest) != {
        "digest_basis",
        "projection_schema",
        "composition_schema",
        "provenance",
    }:
        _unknown("malformed_output_digest_manifest", context="output_digests")
    if manifest["digest_basis"] != "canonical_json_utf8_sorted_keys_with_newline":
        _unknown("unsupported_output_digest_basis", context="output_digests")
    for name in ("projection_schema", "composition_schema", "provenance"):
        expected = _pin(manifest[name], f"output_digests.{name}")
        actual = digest_bytes(candidate_bytes(result[name]))
        if expected != actual:
            raise RevisionMismatch(
                "candidate document does not match its output digest",
                diagnostics={
                    "candidate": name,
                    "expected_digest": expected,
                    "observed_digest": actual,
                },
            )
    projection = result["projection_schema"]
    composition = result["composition_schema"]
    # Reuse the strict dialect interpreter's whole-candidate parser, without
    # requiring an invented instance to validate its envelope or descriptors.
    _validate_candidate_structure(projection, composition=False)
    _validate_candidate_structure(composition, composition=True)
    if (
        canonical_json(projection["dialect"]) != canonical_json(composition["dialect"])
        or canonical_json(projection["source_shapes"])
        != canonical_json(composition["source_shapes"])
        or composition["required_namespaces"]
        != [shape["source_class"] for shape in projection["source_shapes"]]
    ):
        raise StructuralValidationFailed(
            "candidate pair shapes or namespaces do not agree"
        )


def synthesize_candidate(request: dict[str, Any]) -> dict[str, Any]:
    """Resolve the request and return a complete candidate pair, or raise a typed error.

    Request identities are caller asserted; freshness and authenticity are not
    established. Raw input bytes are checked against the request's independent
    pins during this call. No caller-provided pre-resolved input is accepted.
    Callers parsing request bytes must reject duplicate keys before this call.
    The complete canonical JSON output, including its newline, is capped at
    2,000,000 bytes. This operation does not grant admission or qualification.
    """
    resolved = _resolve_candidate_inputs(request)
    result = _synthesize_candidate_pair(resolved)
    if len(candidate_bytes(result)) > _MAX_CANDIDATE_PAIR_BYTES:
        _unknown("candidate_pair_exceeds_size_limit", context="candidate_output")
    return result


def _synthesize_candidate_pair(resolved: dict) -> dict:
    """Assemble an internally resolved pair; not a public pin-verification API.

    This low-level helper cannot re-verify raw-byte pins from parsed documents.
    A caller-mutated or fabricated ``resolved`` value is not verified input and
    can produce false provenance. The public operation resolves immediately
    before invoking this helper and never accepts such values from callers.
    """
    resolved = _mapping(resolved, "resolved")
    authority_in = _mapping(resolved.get("authority"), "authority")
    authority: dict[str, Any] = {
        "repository": _text(authority_in.get("repository"), "authority.repository"),
        "revision": _revision(authority_in.get("revision"), "authority.revision"),
        "repository_identity_basis": authority_in.get("repository_identity_basis"),
        "parser_scope": authority_in.get("parser_scope"),
    }
    if authority["repository_identity_basis"] != "caller_asserted":
        _unknown(
            "authority_repository_identity_not_caller_asserted", context="authority"
        )
    if authority["parser_scope"] != (
        "candidate_strict_preflight_legacy_parser_equivalence_bounded_aliases"
    ):
        _unknown("authority_parser_scope_not_supported", context="authority")
    selector_model = _selector_model(
        resolved.get("selector_model"), authority["revision"]
    )
    projection_record, projection_info = _profile(
        resolved.get("projection"), "projection"
    )
    composition_record, composition_info = _profile(
        resolved.get("composition"), "composition"
    )
    if composition_record.get("merge_strategy") != _NAMESPACE_STRATEGY:
        _unknown("unsupported_composition_strategy", context="composition.record")
    if composition_record.get("composes") != {
        "projection_profile": projection_info["ref"]
    }:
        raise InvalidProfile(
            "composition must name exactly the selected projection profile"
        )
    declarations = _mapping(
        projection_record.get("sources"), "projection.record.sources"
    )
    if not declarations:
        _unknown("no_declared_sources", context="projection.record.sources")
    classes = list(declarations)
    if any(type(cls) is not str or not cls.strip() for cls in classes):
        _unknown("invalid_source_class", context="projection.record.sources")
    source_order = resolved.get("source_order")
    if (
        type(source_order) is not list
        or not source_order
        or any(
            type(cls) is not str
            or not cls
            or cls != cls.strip()
            or any(ord(char) < 32 or ord(char) == 127 for char in cls)
            for cls in source_order
        )
        or len(set(source_order)) != len(source_order)
    ):
        _unknown("invalid_source_order", context="source_order")
    if source_order != classes:
        raise InvalidProfile(
            "resolver-verified source order must match profile declaration order exactly",
            diagnostics={"context": "source_order"},
        )

    operation = _coordinate(resolved.get("operation"), "operation")
    dialect = _coordinate(resolved.get("dialect"), "dialect")
    bindings = _coordinate(resolved.get("bindings"), "bindings")
    if dialect["ref"] != CANDIDATE_DIALECT_REF:
        _unknown("unsupported_candidate_dialect", context="dialect.ref")
    governance = None
    if "governance" in resolved:
        governance_in = _mapping(resolved["governance"], "governance")
        governance = {
            "repository": _text(
                governance_in.get("repository"), "governance.repository"
            ),
            "revision": _revision(governance_in.get("revision"), "governance.revision"),
            "repository_identity_basis": governance_in.get("repository_identity_basis"),
        }
        if governance["repository_identity_basis"] != "caller_asserted":
            _unknown(
                "governance_repository_identity_not_caller_asserted",
                context="governance",
            )
        if any(
            item["revision"] != governance["revision"]
            for item in (operation, dialect, bindings)
        ):
            raise RevisionMismatch(
                "operation, dialect and bindings must share the governance revision"
            )
        if "parser_scope" in governance_in:
            governance["parser_scope"] = _text(
                governance_in["parser_scope"], "governance.parser_scope"
            )
    compiler_in = _mapping(resolved.get("compiler"), "compiler")
    compiler = {
        "repository": _text(compiler_in.get("repository"), "compiler.repository"),
        "revision": _revision(compiler_in.get("revision"), "compiler.revision"),
        "executable_digest": _pin(
            compiler_in.get("executable_digest"), "compiler.executable_digest"
        ),
        "verification_basis": compiler_in.get("verification_basis"),
    }
    if compiler["verification_basis"] != "caller_asserted_not_independently_verified":
        _unknown("compiler_identity_not_caller_asserted", context="compiler")
    compiler["executable_digest_basis"] = "caller_asserted_not_independently_verified"

    sources = resolved.get("sources")
    if type(sources) is not list or not sources:
        _unknown("resolved_sources_missing", context="sources")
    if any(type(source) is not dict for source in sources):
        _unknown("resolved_source_not_mapping", context="sources")
    resolved_classes = [source.get("source_class") for source in sources]
    if resolved_classes != classes:
        raise InvalidProfile(
            "resolved source classes must match profile declaration order exactly"
        )
    if source_order != resolved_classes:
        raise InvalidProfile(
            "resolver-verified source order must match resolved sources"
        )
    # reference_closure (pending admission) executes as closure-expanded selectors; the
    # declared selectors stay the provenance identity. Unchanged for every other profile.
    execution = closure_execution_selectors(
        {
            cls: list(source.get("selectors") or [])
            for cls, source in zip(classes, sources, strict=True)
        },
        {
            cls: source.get("document")
            for cls, source in zip(classes, sources, strict=True)
        },
        projection_info["ref"],
    )
    shapes: list[dict] = []
    source_provenance: list[dict] = []
    selected_payloads: dict[str, Any] = {}
    trace: list[dict] = []
    dropped: list[dict] = []
    seen_refs: set[str] = set()
    for index, source in enumerate(sources):
        cls = classes[index]
        ref = _text(source.get("source_ref"), f"sources[{index}].source_ref")
        if ref in seen_refs:
            raise AmbiguousSemantics(
                "multiple source classes resolve to the same source ref"
            )
        seen_refs.add(ref)
        path = _relative_path(
            source.get("source_path"), f"sources[{index}].source_path"
        )
        revision = _revision(
            source.get("source_revision"), f"sources[{index}].source_revision"
        )
        if revision != authority["revision"]:
            raise RevisionMismatch(
                "resolved source revision differs from authority revision"
            )
        source_digest = _pin(
            source.get("source_digest"), f"sources[{index}].source_digest"
        )
        declaration = _mapping(declarations[cls], f"projection.record.sources.{cls}")
        if set(declaration) != {"selectors"}:
            _unknown(
                "unsupported_source_declaration",
                context=f"projection.record.sources.{cls}",
            )
        selectors = source.get("selectors")
        applicability = source.get("applicability")
        if (
            type(selectors) is not list
            or not selectors
            or any(type(selector) is not str or not selector for selector in selectors)
            or selectors != declaration["selectors"]
        ):
            _unknown("selectors_missing_or_mismatch", context=f"sources[{index}]")
        if (
            type(applicability) is not list
            or any(type(item) is not str for item in applicability)
            or any(selector not in applicability for selector in selectors)
        ):
            _unknown("grammar_selector_coverage_missing", context=f"sources[{index}]")
        coordinate = _coordinate(
            source.get("grammar_coordinate"), f"sources[{index}].grammar_coordinate"
        )
        if "document" not in source or "grammar" not in source:
            _unknown("source_document_or_grammar_missing", context=f"sources[{index}]")
        document, grammar = source["document"], source["grammar"]
        # The projection core uses the engine's masks, validates coverage, and
        # sanitizes unresolved-selection errors.  Exactly one call per source.
        descriptor = project_selected_grammar(document, execution[cls], grammar)
        selected, coverage = select_records(document, execution[cls])
        selected_payloads[cls] = selected
        try:
            selected_digest = digest(selected)
        except (TypeError, ValueError, OverflowError, RecursionError, UnicodeError):
            _unknown(
                "selected_payload_canonicalization_failed", context=f"sources[{index}]"
            )
        this_trace, this_dropped = _constraint_traces(
            source_class=cls,
            source_ref=ref,
            source_grammar=grammar,
            descriptor=descriptor,
            shape_index=index,
        )
        shapes.append(
            {"source_class": cls, "source_ref": ref, "descriptor": deepcopy(descriptor)}
        )
        trace.extend(this_trace)
        dropped.extend(this_dropped)
        source_provenance.append(
            {
                "source_class": cls,
                "source_ref": ref,
                "source_path": path,
                "source_revision": revision,
                "source_digest": source_digest,
                "source_digest_basis": "raw_git_blob_bytes",
                "selectors": list(selectors),
                "grammar_coordinate": coordinate,
                "applicability": list(applicability),
                "applicability_basis": "resolved_selected_selector_coverage",
                "selected_payload_digest": selected_digest,
                "selected_payload_digest_basis": "canonical_json_utf8_no_newline",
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
            }
        )

    projection_schema = {
        "document_kind": "projection_schema_candidate",
        "canonical": False,
        "admission": "not_granted",
        "schema_id": projection_info["schema_id"],
        "dialect": deepcopy(resolved["dialect"]),
        "source_shapes": deepcopy(shapes),
    }
    composition_schema = {
        "document_kind": "composition_schema_candidate",
        "canonical": False,
        "admission": "not_granted",
        "schema_id": composition_info["schema_id"],
        "dialect": deepcopy(resolved["dialect"]),
        "source_shapes": deepcopy(shapes),
        "required_namespaces": list(classes),
    }
    # This is only an instance and dialect-conformance check.  It does not
    # establish exact selection, source authenticity, conflicts or acceptance.
    try:
        for shape in shapes:
            validate_candidate_projection(
                projection_schema,
                selected_payloads[shape["source_class"]],
                source_class=shape["source_class"],
                source_ref=shape["source_ref"],
            )
        validate_candidate_composition(composition_schema, selected_payloads)
    except StructuralValidationFailed:
        _unknown("selected_payload_does_not_conform_to_candidate", context="candidate")
    result: dict[str, Any] = {
        "status": "candidate",
        "canonical": False,
        "admission": "not_granted",
        "projection_schema": projection_schema,
        "composition_schema": composition_schema,
        "provenance": {
            "canonical": False,
            "admission": "not_granted",
            "authority": authority,
            "projection_profile": projection_info,
            "composition_profile": composition_info,
            "selector_model": selector_model,
            "selector_model_verification_basis": "resolver_verified_not_reread_or_reauthenticated_by_synthesis",
            "source_order": list(source_order),
            "source_order_verification_basis": "resolver_verified_not_reauthenticated_by_synthesis",
            "operation": operation,
            "dialect": dialect,
            "bindings": bindings,
            **({"governance": governance} if governance is not None else {}),
            "compiler": compiler,
            "sources": source_provenance,
            "constraint_traces": trace,
            "dropped_constraints": dropped,
            "pin_verification_basis": "resolved_input_resolver_not_reverified_by_synthesis",
            "legacy_protocol_safety": "unsafe_until_independent_compatibility_is_proven",
            "validation_scope": "candidate_dialect_and_selected_payload_instances_only",
            "not_evaluated": [
                "selection_equivalence",
                "forbidden_criteria",
                "identity_conflicts",
                "source_coverage_qualification",
                "independent_consumer_replay",
                "legacy_compatibility",
                "admission",
            ],
        },
        "output_digests": {
            "digest_basis": "canonical_json_utf8_sorted_keys_with_newline",
            "projection_schema": digest_bytes(candidate_bytes(projection_schema)),
            "composition_schema": digest_bytes(candidate_bytes(composition_schema)),
        },
    }
    result["output_digests"]["provenance"] = digest_bytes(
        candidate_bytes(result["provenance"])
    )
    verify_candidate_pair(result)
    return result
