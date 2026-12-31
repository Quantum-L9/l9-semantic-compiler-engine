"""Source-class dispatch: the successor payload-validation protocol.

The legacy v1 path locates a payload schema by its ``properties.schema.const``
marker and evaluates one union grammar over every source class. A whole-source
``$`` selection carries the source's own top-level ``schema`` field, so the
selected data collides with the output-schema identity marker, and two sources
with one field name (``authority_model.authority_classes`` and
``artifact_model.authority_classes``) are judged by one merged rule.

A profile opts into this protocol explicitly::

    payload_validation:
      protocol: l9.payload-validation/source-class-dispatch@1

and then every validator is chosen only from verified, pinned authority::

    OutputSchema = F(verified profile, verified source class, pinned authority)

never ``F(payload["schema"])``. The output schema is the registered schema whose
own declared ``schema_id`` equals the profile's ``output.schema``; it binds the
exact profile it governs and one strict descriptor per source class. Every
payload field, a root ``schema`` included, is ordinary source data.

The v1 envelope, digest and subject conventions are untouched: an artifact
produced under this protocol is an ordinary ``l9.projection-artifact/v1`` whose
profile declares the protocol. A compiler that does not realize the protocol
refuses the profile's unknown field, so it rejects the artifact instead of
reading it as legacy v1. Profiles that do not declare the protocol keep the
legacy behaviour byte-for-byte.
"""

from __future__ import annotations

import ast
import re
from collections.abc import Mapping
from dataclasses import dataclass
from importlib import resources
from pathlib import Path
from typing import Any, Literal

from ..engine.errors import (
    InvalidProfile,
    LoweringUnavailable,
    RevisionMismatch,
    SemanticCompilerError,
    StructuralValidationFailed,
    UnknownSemanticOperator,
    UnresolvedReference,
)
from ..engine.registry import CanonicalAuthority, CanonicalDocument
from .declared_sources import _entries, _entry_file
from .enforcing_json_schema import (
    lower_structural_requirements,
    require_enforcing_binding,
)
from .schema_candidate_v2 import (
    CANDIDATE_DIALECT_REF,
    validate_candidate_descriptor,
    validate_descriptor_payload,
)
from .structural_requirements import (
    DIGEST_FIELD,
    STRUCTURAL_REQUIREMENTS_SCHEMA,
    read_document,
    require_document,
    require_implemented_grammar,
)

PAYLOAD_VALIDATION_FIELD = "payload_validation"
SOURCE_CLASS_DISPATCH = "l9.payload-validation/source-class-dispatch@1"
REGISTERED_SCHEMA_DOCUMENT = "l9.source-class-payload-schema/v1"
SUPPORTED_DESCRIPTOR_DIALECTS = frozenset({CANDIDATE_DIALECT_REF})
DISPATCH_BASIS = "verified_profile_output_schema_and_verified_source_class"

Kind = Literal["projection", "composition"]
_DOCUMENT_KIND = {
    "projection": "projection_payload_schema",
    "composition": "composition_payload_schema",
}
_GOVERNED_BY = {
    "projection": "projection_profile_ref",
    "composition": "composition_profile_ref",
}
_REQUIRED_KEYS = frozenset(
    {
        "schema",
        "artifact_id",
        "authority",
        "schema_id",
        "document_kind",
        PAYLOAD_VALIDATION_FIELD,
        "descriptor_dialect",
        "governed_by",
        "source_shapes",
    }
)
_OPTIONAL_KEYS = frozenset(
    {"canonical", "purpose", "canonical_source", "derivation", "admission"}
)
# The legacy union grammar. A registered successor schema that carries it could be
# located or evaluated by a v1 interpreter as one grammar over every source class.
_LEGACY_GRAMMAR_KEYS = frozenset(
    {"type", "properties", "fields", "required", "items", "const", "enum"}
)


def _text(value: Any) -> bool:
    return type(value) is str and bool(value.strip())


def _unknown(message: str, reason: str, **details: Any) -> UnknownSemanticOperator:
    return UnknownSemanticOperator(
        message,
        diagnostics={"criterion": "payload_schema", "reason": reason, **details},
    )


def declared_protocol(record: dict[str, Any], profile_ref: str) -> str | None:
    """The payload-validation protocol a profile declares, or ``None`` for legacy v1.

    A declaration this compiler does not realize fails closed; it is never read as
    the legacy protocol. The protocol requires an explicit output schema.
    """
    if PAYLOAD_VALIDATION_FIELD not in record:
        return None
    value = record[PAYLOAD_VALIDATION_FIELD]
    if (
        type(value) is not dict
        or set(value) != {"protocol"}
        or value["protocol"] != SOURCE_CLASS_DISPATCH
    ):
        raise _unknown(
            "profile declares a payload-validation protocol this compiler does not realize",
            "unsupported_payload_validation_protocol",
            profile_ref=profile_ref,
            declared=value,
            supported=[SOURCE_CLASS_DISPATCH],
        )
    output = record.get("output")
    if type(output) is not dict or not _text(output.get("schema")):
        raise InvalidProfile(
            "source-class dispatch requires an explicit output schema",
            diagnostics={"criterion": "payload_schema", "profile_ref": profile_ref},
        )
    return SOURCE_CLASS_DISPATCH


@dataclass(frozen=True)
class RegisteredSchema:
    """A registered output schema with one strict descriptor per source class."""

    schema_id: str
    kind: Kind
    governing_profile_ref: str
    document: CanonicalDocument
    shapes: dict[str, dict[str, Any]]
    order: tuple[str, ...]

    def coordinate(self) -> dict[str, str]:
        return {**self.document.coordinate(), "schema_id": self.schema_id}

    def for_source_class(self, source_class: str, source_ref: str) -> dict[str, Any]:
        """The descriptor of one verified source class; never a union of classes."""
        shape = self.shapes.get(source_class)
        if shape is None or shape["source_ref"] != source_ref:
            raise StructuralValidationFailed(
                "verified source identity is not a source class of the registered schema",
                diagnostics={
                    "criterion": "payload_schema",
                    "reason": "source_identity_mismatch",
                    "schema": self.schema_id,
                    "source_class": source_class,
                    "source_ref": source_ref,
                },
            )
        return shape["descriptor"]


def _parse_registered(
    doc: CanonicalDocument, schema_id: str, kind: Kind
) -> RegisteredSchema:
    document = doc.document
    if type(document) is not dict:
        raise _unknown(
            "registered schema is not a mapping",
            "registered_schema_malformed",
            schema=schema_id,
        )
    keys = set(document)
    legacy = sorted(keys & _LEGACY_GRAMMAR_KEYS)
    if legacy:
        raise _unknown(
            "registered successor schema carries a legacy union grammar",
            "legacy_grammar_in_successor_schema",
            schema=schema_id,
            keys=legacy,
        )
    missing = sorted(_REQUIRED_KEYS - keys)
    unexpected = sorted(keys - _REQUIRED_KEYS - _OPTIONAL_KEYS)
    if missing or unexpected:
        raise _unknown(
            "registered schema declares fields this compiler cannot realize",
            "registered_schema_fields_unsupported",
            schema=schema_id,
            missing=missing,
            unexpected=unexpected,
        )
    if document["schema"] != REGISTERED_SCHEMA_DOCUMENT:
        raise _unknown(
            "registered schema document type is not supported",
            "registered_schema_document_unsupported",
            schema=schema_id,
            document_schema=document["schema"],
        )
    if document[PAYLOAD_VALIDATION_FIELD] != {"protocol": SOURCE_CLASS_DISPATCH}:
        raise _unknown(
            "registered schema does not declare source-class dispatch",
            "registered_schema_protocol_mismatch",
            schema=schema_id,
        )
    if document["descriptor_dialect"] not in SUPPORTED_DESCRIPTOR_DIALECTS:
        raise _unknown(
            "registered schema names an unsupported descriptor dialect",
            "unsupported_descriptor_dialect",
            schema=schema_id,
            dialect=document["descriptor_dialect"],
        )
    if document["document_kind"] != _DOCUMENT_KIND[kind]:
        raise InvalidProfile(
            "registered schema is not a schema of the expected kind",
            diagnostics={
                "criterion": "payload_schema",
                "reason": "registered_schema_kind_mismatch",
                "schema": schema_id,
                "expected": _DOCUMENT_KIND[kind],
                "observed": document["document_kind"],
            },
        )
    governed = document["governed_by"]
    field = _GOVERNED_BY[kind]
    if (
        type(governed) is not dict
        or set(governed) != {field}
        or not _text(governed[field])
    ):
        raise _unknown(
            "registered schema must govern exactly one profile",
            "registered_schema_governance_malformed",
            schema=schema_id,
        )
    shapes_in = document["source_shapes"]
    if type(shapes_in) is not list or not shapes_in:
        raise _unknown(
            "registered schema declares no source shapes",
            "source_shapes_not_nonempty_list",
            schema=schema_id,
        )
    shapes: dict[str, dict[str, Any]] = {}
    refs: set[str] = set()
    for index, shape in enumerate(shapes_in):
        if (
            type(shape) is not dict
            or set(shape) != {"source_class", "source_ref", "descriptor"}
            or not _text(shape["source_class"])
            or not _text(shape["source_ref"])
        ):
            raise _unknown(
                "registered source shape is malformed",
                "malformed_source_shape",
                schema=schema_id,
                index=index,
            )
        if shape["source_class"] in shapes or shape["source_ref"] in refs:
            raise _unknown(
                "registered schema names a source class or source more than once",
                "duplicate_source_shape",
                schema=schema_id,
                index=index,
            )
        validate_candidate_descriptor(shape["descriptor"])
        shapes[shape["source_class"]] = shape
        refs.add(shape["source_ref"])
    return RegisteredSchema(
        schema_id=schema_id,
        kind=kind,
        governing_profile_ref=governed[field],
        document=doc,
        shapes=shapes,
        order=tuple(shapes),
    )


def resolve_registered_schema(
    authority: CanonicalAuthority,
    schema_ref: str,
    *,
    kind: Kind,
    profile_ref: str,
) -> RegisteredSchema:
    """Resolve the output schema a verified profile names, from pinned authority only.

    Resolution is by the schema's own declared identity. The schema must govern
    exactly *profile_ref*, so one profile's schema cannot validate another's output.
    """
    doc = authority.registered_schema(schema_ref)
    if doc is None:
        raise UnresolvedReference(
            "no artifact schema at the governing revision declares the profile's output schema",
            diagnostics={
                "criterion": "payload_schema",
                "schema": schema_ref,
                "revision": authority.revision,
            },
        )
    owner = (
        (doc.document.get("authority") or {}) if isinstance(doc.document, dict) else {}
    ).get("owner")
    if owner != authority.repository:
        raise RevisionMismatch(
            "registered schema owner disagrees with the declared authority repository",
            diagnostics={
                "criterion": "payload_schema",
                "schema": schema_ref,
                "observed_owner": owner,
            },
        )
    registered = _parse_registered(doc, schema_ref, kind)
    if registered.governing_profile_ref != profile_ref:
        raise InvalidProfile(
            "registered schema governs a different profile",
            diagnostics={
                "criterion": "payload_schema",
                "reason": "registered_schema_profile_mismatch",
                "schema": schema_ref,
                "profile_ref": profile_ref,
                "governed_profile_ref": registered.governing_profile_ref,
            },
        )
    return registered


def verify_profile_source_membership(
    registered: RegisteredSchema, declared_classes: list[str]
) -> None:
    """The schema covers exactly the profile's declared source classes, in order."""
    if list(registered.order) != list(declared_classes):
        raise InvalidProfile(
            "registered schema source classes differ from the profile's declared classes",
            diagnostics={
                "criterion": "payload_schema",
                "reason": "source_class_coverage_mismatch",
                "schema": registered.schema_id,
                "declared": list(declared_classes),
                "registered": list(registered.order),
            },
        )


def validate_projection_payload(
    payload: Any,
    *,
    schema: RegisteredSchema,
    source_class: str,
    source_ref: str,
) -> dict[str, Any]:
    """Validate one selected payload against its verified source class's descriptor.

    *schema*, *source_class* and *source_ref* must come from verified authority;
    nothing in *payload* participates in choosing the descriptor.
    """
    if schema.kind != "projection":
        raise InvalidProfile(
            "a composition schema cannot validate a projection payload",
            diagnostics={"criterion": "payload_schema", "schema": schema.schema_id},
        )
    validate_descriptor_payload(
        schema.for_source_class(source_class, source_ref), payload
    )
    return {
        "status": "pass",
        "protocol": SOURCE_CLASS_DISPATCH,
        "schema": schema.schema_id,
        "schema_artifact": schema.coordinate(),
        "source_class": source_class,
        "source_ref": source_ref,
        "dispatch_basis": DISPATCH_BASIS,
    }


def validate_composition_payload(
    payload: Any,
    *,
    schema: RegisteredSchema,
    namespaces: list[tuple[str, str]],
) -> dict[str, Any]:
    """Validate a composed payload: exact source-class namespaces, each by its own shape.

    *namespaces* is the verified, ordered ``(source_class, source_ref)`` coverage of
    the composed projection profile.
    """
    if schema.kind != "composition":
        raise InvalidProfile(
            "a projection schema cannot validate a composed payload",
            diagnostics={"criterion": "payload_schema", "schema": schema.schema_id},
        )
    verify_profile_source_membership(schema, [cls for cls, _ in namespaces])
    if type(payload) is not dict or set(payload) != set(schema.order):
        raise StructuralValidationFailed(
            "composed payload namespaces are not exactly the declared source classes",
            diagnostics={
                "criterion": "payload_schema",
                "reason": "composition_namespace_mismatch",
                "expected": list(schema.order),
                "observed": sorted(payload) if type(payload) is dict else None,
            },
        )
    for source_class, source_ref in namespaces:
        validate_descriptor_payload(
            schema.for_source_class(source_class, source_ref), payload[source_class]
        )
    return {
        "status": "pass",
        "protocol": SOURCE_CLASS_DISPATCH,
        "schema": schema.schema_id,
        "schema_artifact": schema.coordinate(),
        "namespaces": list(schema.order),
        "dispatch_basis": DISPATCH_BASIS,
    }


def registered_schema_documents(
    pair: dict[str, Any],
    *,
    owner: str,
    projection_artifact_id: str,
    composition_artifact_id: str,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Render a verified candidate pair as a projection/composition registration pair.

    The source-specific descriptors are carried unchanged; no field of the selected
    data, a ``schema`` field included, becomes an output-identity marker. Rendering
    is not admission: the documents are proposals until the owning authority
    registers them.
    """
    # Imported here: candidate synthesis depends on the projection pass, which
    # depends on this module.
    from .schema_candidate_synthesis import verify_candidate_pair

    verify_candidate_pair(pair)
    provenance = pair["provenance"]
    profiles = {
        "projection": provenance["projection_profile"]["ref"],
        "composition": provenance["composition_profile"]["ref"],
    }
    rendered = []
    for kind, artifact_id in (
        ("projection", projection_artifact_id),
        ("composition", composition_artifact_id),
    ):
        candidate = pair[f"{kind}_schema"]
        rendered.append(
            {
                "schema": REGISTERED_SCHEMA_DOCUMENT,
                "artifact_id": artifact_id,
                "authority": {"owner": owner},
                "schema_id": candidate["schema_id"],
                "document_kind": _DOCUMENT_KIND[kind],
                PAYLOAD_VALIDATION_FIELD: {"protocol": SOURCE_CLASS_DISPATCH},
                "descriptor_dialect": candidate["dialect"]["ref"],
                "governed_by": {_GOVERNED_BY[kind]: profiles[kind]},
                "source_shapes": [
                    {
                        "source_class": shape["source_class"],
                        "source_ref": shape["source_ref"],
                        "descriptor": shape["descriptor"],
                    }
                    for shape in candidate["source_shapes"]
                ],
                "derivation": {
                    "method": "l9.schema-candidate-synthesis",
                    "candidate_digest": pair["output_digests"][f"{kind}_schema"],
                },
                "admission": "not_granted",
            }
        )
    return rendered[0], rendered[1]


# ─────────────────────────────────────────────────────────────────────────────
# Request contracts of generated Gate handlers
# (l9.binding/python-gate-node maps.action_request_contract)
#
# The schema of a request is the one ``l9.binding/json-schema-2020-12@2`` renders from the product's
# declared structural requirements, so a generated node and ``compile`` enforce the same keywords. The
# two judges below are copied, as ``ast`` nodes, into the generated ``request_contracts`` module
# (docs/adr/0039): a node gains no dependency for them.
# ─────────────────────────────────────────────────────────────────────────────

_NOT_DECLARED = (
    "no authoritative source of the RepositorySpec states the structure of the contract"
)
_DECLARED_TWICE = "several authoritative sources state the structure of the contract"


def _structure_documents(
    repository: Mapping[str, Any], repo_root: Path
) -> tuple[dict[str, dict[str, Any]], list[str]]:
    """contract ref -> path -> document, for each declared source that is one; and the unreadable paths."""
    found: dict[str, dict[str, Any]] = {}
    unreadable: list[str] = []
    for entry in _entries(repository):
        if not isinstance(entry, Mapping):
            continue
        try:
            path, raw = _entry_file(entry, str(entry.get("coordinate")), repo_root)
        except UnresolvedReference:
            continue  # a directory or an absent file states no contract
        if STRUCTURAL_REQUIREMENTS_SCHEMA.encode() not in raw:
            continue
        try:
            document = read_document(path, raw)
        except SemanticCompilerError:
            unreadable.append(path)
            continue
        if (
            not isinstance(document, dict)
            or document.get("schema") != STRUCTURAL_REQUIREMENTS_SCHEMA
        ):
            continue
        contract = document.get("contract")
        ref = contract.get("ref") if isinstance(contract, dict) else None
        if isinstance(ref, str):
            found.setdefault(ref, {})[path] = document
        else:
            unreadable.append(path)
    return found, unreadable


def request_schemas(
    ir: Mapping[str, Any],
    *,
    repository: Mapping[str, Any],
    repo_root: Path,
    grammar: Mapping[str, Any] | None,
    binding: Mapping[str, Any] | None,
) -> dict[str, dict[str, Any]]:
    """The enforcing schema of each generable action's request contract, keyed by action.

    *grammar* and *binding* are the pinned ``l9.schema/structural-requirements-ir@1`` and
    ``l9.binding/json-schema-2020-12@2``. An action whose request schema cannot be generated is refused
    with its reason: a handler that let every request pass would not be the one the target binding maps.
    """
    actions = [
        a
        for a in ir["interfaces"]["actions"]
        if a["behavior"]["disposition"] == "generable"
    ]
    if not actions:
        return {}
    if grammar is None or binding is None:
        raise LoweringUnavailable(
            "the authority carries no grammar or no binding for the schema of a request contract",
            diagnostics={
                "grammar": grammar is not None,
                "binding": binding is not None,
            },
        )
    require_implemented_grammar(grammar)
    require_enforcing_binding(binding)
    documents, unreadable = _structure_documents(repository, repo_root)
    schemas: dict[str, dict[str, Any]] = {}
    refused: list[dict[str, Any]] = []
    for action in actions:
        ref = action["request_contract_ref"]
        declared = documents.get(ref, {})
        problem: dict[str, Any] = {}
        if len(declared) != 1:
            problem = {"reason": _DECLARED_TWICE if declared else _NOT_DECLARED}
        else:
            ((_, document),) = declared.items()
            try:
                require_document(document, grammar)
                schemas[action["action_ref"]] = {
                    "contract_ref": ref,
                    "contract_digest": document[DIGEST_FIELD],
                    "schema": lower_structural_requirements(document, binding),
                }
                continue
            except SemanticCompilerError as exc:
                problem = {"reason": str(exc), "details": exc.diagnostics}
        refused.append(
            {
                "action_ref": action["action_ref"],
                "request_contract_ref": ref,
                "sources": sorted(declared),
                **problem,
            }
        )
    if refused:
        raise LoweringUnavailable(
            "the request contract of a generated action has no schema this compiler can generate, "
            "so its handler could not refuse what the contract refuses",
            diagnostics={"actions": refused, "unreadable_sources": unreadable},
        )
    return schemas


def _comparable(value: Any) -> Any:
    """A hashable stand-in that is equal exactly for equal JSON values: 1 is 1.0 and is not true."""
    if isinstance(value, list):
        return ("array", tuple([_comparable(item) for item in value]))
    if isinstance(value, dict):
        members = [(name, _comparable(item)) for name, item in value.items()]
        return ("object", frozenset(members))
    return (isinstance(value, bool), value)


def _accepts(
    schema: Mapping[str, Any], value: Any, definitions: Mapping[str, Any]
) -> bool:
    """Whether a JSON value satisfies a schema, for the keywords of json-schema-2020-12@2."""
    if "$ref" in schema:
        name = schema["$ref"].rpartition("/")[2]
        return _accepts(definitions[name], value, definitions)
    if "const" in schema:
        return bool(_comparable(value) == _comparable(schema["const"]))
    if "enum" in schema:
        return _comparable(value) in [_comparable(member) for member in schema["enum"]]
    if "not" in schema:
        return not _accepts(schema["not"], value, definitions)
    if "if" in schema:
        branch = "then" if _accepts(schema["if"], value, definitions) else "else"
        return branch not in schema or _accepts(schema[branch], value, definitions)
    for keyword in ("allOf", "anyOf", "oneOf"):
        if keyword in schema:
            verdicts = [_accepts(m, value, definitions) for m in schema[keyword]]
            if keyword == "allOf":
                return all(verdicts)
            return any(verdicts) if keyword == "anyOf" else verdicts.count(True) == 1
    kind = schema.get("type")
    if kind == "string":
        if not isinstance(value, str):
            return False
        if len(value) < schema.get("minLength", 0):
            return False
        if len(value) > schema.get("maxLength", len(value)):
            return False
        pattern = schema.get("pattern")
        return pattern is None or re.search(pattern, value) is not None
    if kind in ("integer", "number"):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return False
        if kind == "integer" and isinstance(value, float) and not value.is_integer():
            return False
        return bool(
            value >= schema.get("minimum", value)
            and value <= schema.get("maximum", value)
            and ("exclusiveMinimum" not in schema or value > schema["exclusiveMinimum"])
            and ("exclusiveMaximum" not in schema or value < schema["exclusiveMaximum"])
        )
    if kind == "array":
        if not isinstance(value, list):
            return False
        if len(value) < schema.get("minItems", 0):
            return False
        if len(value) > schema.get("maxItems", len(value)):
            return False
        for item in value:
            if not _accepts(schema.get("items", {}), item, definitions):
                return False
        if not schema.get("uniqueItems", False):
            return True
        return len({_comparable(item): None for item in value}) == len(value)
    if kind == "object":
        if not isinstance(value, dict):
            return False
        if len(value) < schema.get("minProperties", 0):
            return False
        if len(value) > schema.get("maxProperties", len(value)):
            return False
        for name in schema.get("required", []):
            if name not in value:
                return False
        properties = schema.get("properties", {})
        additional = schema.get("additionalProperties", True)
        for name, item in value.items():
            if not _accepts(schema.get("propertyNames", {}), name, definitions):
                return False
            if name in properties:
                if not _accepts(properties[name], item, definitions):
                    return False
            elif additional is False:
                return False
            elif additional is not True and not _accepts(additional, item, definitions):
                return False
        return True
    if kind == "boolean":
        return isinstance(value, bool)
    if kind == "null":
        return value is None
    return kind is None


def request_judges() -> list[ast.stmt]:
    """:func:`_comparable` and :func:`_accepts` as ``ast`` nodes, for the generated module."""
    source = resources.files(__package__).joinpath("payload_validation.py")
    wanted = (_comparable.__name__, _accepts.__name__)
    found = {
        node.name: node
        for node in ast.parse(source.read_text("utf-8")).body
        if isinstance(node, ast.FunctionDef)
    }
    return [found[name] for name in wanted]
