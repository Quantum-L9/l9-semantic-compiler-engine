from __future__ import annotations

import functools
import hashlib
import re
from importlib import resources
from typing import Any

import yaml

from ..engine.canonical import digest
from ..engine.errors import (
    InvalidProfile,
    InvalidSpec,
    RevisionMismatch,
    UnsatisfiedPrecondition,
)
from .conformance import REPOSITORY_STRUCTURE_REALIZED

# Interpreter for the canonical ``l9.schema-definition/v1`` dialect used by Quantum-L9/.github
# schema artifacts (ProductTopology, projection artifact, composed projection, compiler receipt).
_SEMANTIC_DIGEST = re.compile(r"^sha256:[0-9a-f]{64}$")

# A ProductManifest may be a compilation subject only as the proof-carrying realization it claims
# to be (l9.schema/product-manifest@1 `required`, resolved_manifest_gate rule; ADR-008). Compiling
# it lowers it, so the gate is a precondition here, never a flag the subject may assert for itself.
PRODUCT_MANIFEST_SCHEMA = "l9.product-manifest/v1"
_PRODUCT_MANIFEST_REQUIRED = (
    "product",
    "source_topology",
    "authority",
    "identity",
    "requirements",
    "capabilities",
    "architecture",
    "ports",
    "adapters",
    "relationships",
    "technology",
    "bindings",
    "providers",
    "admission",
    "lifecycle",
    "conformance",
    "compiler",
    "provenance",
    "unresolved",
    "manifest_digest",
)


def _validate_product_manifest_subject(document: dict) -> None:
    """Admit a ProductManifest as compilation subject only when exact, consistent and resolved.

    Structural shape and the exact digest the manifest declares for itself are checked first, so a
    hand-edited manifest (a gate flipped to true, an unresolved entry removed) is rejected as a digest
    mismatch rather than believed. The source topology the manifest names must agree with its own
    provenance. Only then is the resolved-manifest gate read, and an unresolved manifest fails as an
    unsatisfied precondition before any binding is composed or artifact rendered.
    """
    for key in _PRODUCT_MANIFEST_REQUIRED:
        if key not in document:
            raise InvalidSpec(f"ProductManifest missing {key}")
    product = document["product"]
    if not isinstance(product, dict) or not all(
        isinstance(product.get(field), str) and product[field].strip()
        for field in ("id", "kind", "archetype_ref")
    ):
        raise InvalidSpec("ProductManifest product requires id, kind and archetype_ref")
    source_topology = document["source_topology"]
    if (
        not isinstance(source_topology, dict)
        or not isinstance(source_topology.get("ref"), str)
        or not source_topology["ref"].strip()
        or not _symbolic_type_valid(source_topology.get("digest"), "semantic_digest")
    ):
        raise InvalidSpec("ProductManifest source_topology requires ref and digest")
    declared_digest = document["manifest_digest"]
    content_digest = digest(
        {key: value for key, value in document.items() if key != "manifest_digest"}
    )
    if declared_digest != content_digest:
        raise RevisionMismatch(
            "ProductManifest content does not match its manifest_digest",
            diagnostics={
                "declared_manifest_digest": declared_digest,
                "content_digest": content_digest,
            },
        )
    provenance = document["provenance"]
    if not isinstance(provenance, dict) or provenance.get(
        "product_topology_digest"
    ) != source_topology.get("digest"):
        raise RevisionMismatch(
            "ProductManifest source_topology digest disagrees with its provenance",
            diagnostics={
                "source_topology_digest": source_topology.get("digest"),
                "provenance_product_topology_digest": (
                    provenance.get("product_topology_digest")
                    if isinstance(provenance, dict)
                    else None
                ),
            },
        )
    gate = document.get("resolved_manifest_gate")
    unresolved = document["unresolved"]
    if (
        not isinstance(gate, dict)
        or not gate
        or not all(isinstance(value, bool) for value in gate.values())
        or not isinstance(unresolved, list)
    ):
        raise InvalidSpec(
            "ProductManifest requires a boolean resolved_manifest_gate and an unresolved list"
        )
    # W2-3: the realization gate is post-build evidence (POST_BUILD_GATES); a projection lowered
    # from the manifest does not wait on the roots the build realizes. Only that gate and its own
    # unresolved entry are set aside; every other gate and entry refuses exactly as before.
    realization = f"resolved_manifest_gate:{REPOSITORY_STRUCTURE_REALIZED}"
    failed = sorted(
        name
        for name, passed in gate.items()
        if passed is not True and name != REPOSITORY_STRUCTURE_REALIZED
    )
    unresolved = [entry for entry in unresolved if entry != realization]
    if failed or unresolved:
        raise UnsatisfiedPrecondition(
            "resolved_product_manifest",
            diagnostics={
                "product": product["id"],
                "manifest_digest": declared_digest,
                "failed_gates": failed,
                "unresolved": list(unresolved),
            },
        )


def _symbolic_type_valid(value: Any, type_name: str) -> bool:
    scalar_strings = {
        "string",
        "semantic_ref",
        "semantic_ref_or_explicit_unknown",
        "semantic_ref_or_string",
        "semantic_ref_or_unknown",
        "product_kind_or_explicit_unknown",
        "identity_unknown_policy",
        "consumption_model",
        "deployment_model",
    }
    string_lists = {
        "semantic_ref_list",
        "string_list",
        "semantic_or_string_list",
        "semantic_ref_or_string_list",
    }
    mapping_lists = {
        "identity_binding_list",
        "capability_binding_list",
        "capability_requirement_list",
        "interface_entry_list",
        "port_binding_list",
        "adapter_requirement_list",
        "product_relationship_list",
        "binding_requirement_list",
        "provider_requirement_list",
        "receipt_requirement_list",
    }
    mixed_lists = {
        "semantic_ref_or_inline_constraint_list",
        "semantic_ref_or_inline_objective_list",
    }
    if type_name in scalar_strings:
        return isinstance(value, str) and bool(value.strip())
    if type_name == "semantic_digest":
        return isinstance(value, str) and bool(_SEMANTIC_DIGEST.match(value))
    if type_name == "any":
        return True
    if type_name == "array":
        return isinstance(value, list)
    if type_name == "boolean":
        return isinstance(value, bool)
    if type_name == "object" or type_name == "identity_dimension_declaration":
        return isinstance(value, dict)
    if type_name in {"semantic_ref_or_null", "authority_class_or_none"}:
        return value is None or (isinstance(value, str) and bool(value.strip()))
    if type_name in string_lists:
        return isinstance(value, list) and all(
            isinstance(item, str) and bool(item.strip()) for item in value
        )
    if type_name in mapping_lists:
        return isinstance(value, list) and all(isinstance(item, dict) for item in value)
    if type_name in mixed_lists:
        return isinstance(value, list) and all(
            (isinstance(item, str) and bool(item.strip())) or isinstance(item, dict)
            for item in value
        )
    if type_name == "unknown_list":
        return isinstance(value, list) and all(
            (isinstance(item, str) and bool(item.strip())) or isinstance(item, dict)
            for item in value
        )
    return False


def schema_violations(value: Any, descriptor: Any, path: str = "$") -> list[str]:
    """Return the first violation of *value* against a canonical schema descriptor, if any."""
    if isinstance(descriptor, str):
        return (
            []
            if _symbolic_type_valid(value, descriptor)
            else [f"{path}: expected {descriptor}"]
        )
    if not isinstance(descriptor, dict):
        return [f"{path}: schema descriptor is not a mapping"]
    if "const" in descriptor and value != descriptor["const"]:
        return [f"{path}: expected const {descriptor['const']!r}"]
    if "enum" in descriptor and value not in (descriptor["enum"] or []):
        return [f"{path}: value not in declared enum"]
    declared_type = descriptor.get("type")
    if declared_type and not _symbolic_type_valid(value, str(declared_type)):
        return [f"{path}: expected {declared_type}"]
    if declared_type == "object":
        for required in descriptor.get("required", []) or []:
            if required not in value:
                return [f"{path}.{required}: required field missing"]
        fields = descriptor.get("fields")
        if fields is None:
            fields = descriptor.get("properties", {})
        fields = fields or {}
        if not isinstance(fields, dict):
            return [f"{path}: schema fields are not a mapping"]
        required_fields = set(descriptor.get("required", []) or [])
        for key, child in fields.items():
            if key in value:
                if value[key] is None and key not in required_fields:
                    continue
                found = schema_violations(value[key], child, f"{path}.{key}")
                if found:
                    return found
    if declared_type == "array":
        minimum = descriptor.get("min_items")
        if isinstance(minimum, int) and len(value) < minimum:
            return [f"{path}: fewer than {minimum} items"]
        items = descriptor.get("items")
        if isinstance(items, dict):
            for index, item in enumerate(value):
                item_path = f"{path}[{index}]"
                if "type" not in items and "required" in items:
                    if not isinstance(item, dict):
                        return [f"{item_path}: expected object"]
                    for required in items.get("required", []) or []:
                        if required not in item:
                            return [f"{item_path}.{required}: required field missing"]
                    continue
                found = schema_violations(item, items, item_path)
                if found:
                    return found
    return []


def validate_schema_node(value: Any, descriptor: Any) -> bool:
    return not schema_violations(value, descriptor)


# The admitted WorkflowSpec schema (W4-STATE G10). Stage 1 validates every WorkflowSpec against
# it rather than a hand-kept key list. The packaged file is a byte-exact copy of
# authority/admitted/semantic-compiler-foundation/semantics/workflow_spec.schema.yaml (asserted by
# tests/test_workflow_spec_seed_schema.py), bound here by sha256 so altered bytes refuse to load.
# SCE-REPIN (ADR-046:81, operator ruling SCEREL-D1): both copies are byte-exact to the admitted
# Quantum-L9/.github semantics/workflow_spec.schema.yaml at the current pin, which keeps
# ``workflow.calculus_ref`` required; when declared it must resolve (``_validate_calculus_ref``).
WORKFLOW_SPEC_SCHEMA_REF = "l9.schema/workflow-spec@1"
_WORKFLOW_SPEC_SCHEMA_RESOURCE = "workflow_spec.schema.yaml"
_WORKFLOW_SPEC_SCHEMA_SHA256 = (
    "8c0f35b045078eea4d4b8ff9758f6ed0fa468b84d5e00aa179a98526a22ca36b"
)
# The workflow calculus a declared ``workflow.calculus_ref`` resolves against: a byte-exact copy of
# authority/admitted/semantic-compiler-foundation/semantics/workflow_calculus.yaml, packaged and
# loaded through importlib.resources so an installed wheel never reads the source tree.
_WORKFLOW_CALCULUS_RESOURCE = "workflow_calculus.yaml"
_WORKFLOW_CALCULUS_SHA256 = (
    "87d8b04d3eec849cf553090744cc892b1567a13dbc03d864219665d8f2e9e9eb"
)
_BLANK_RULE = "blank_or_omitted_values_must_not_be_silently_defaulted"
CALCULUS_REF_FIELD = "workflow.calculus_ref"
CALCULUS_REF_RULE = "calculus_ref_must_resolve"


@functools.cache
def workflow_spec_schema() -> dict[str, Any]:
    """The admitted ``l9.schema/workflow-spec@1`` descriptor, digest-verified."""
    raw = (
        resources.files("l9_semantic_compiler")
        / "resources"
        / _WORKFLOW_SPEC_SCHEMA_RESOURCE
    ).read_bytes()
    if hashlib.sha256(raw).hexdigest() != _WORKFLOW_SPEC_SCHEMA_SHA256:
        raise InvalidSpec(
            f"packaged {WORKFLOW_SPEC_SCHEMA_REF} bytes do not match their binding",
            diagnostics={"schema_ref": WORKFLOW_SPEC_SCHEMA_REF},
        )
    schema = yaml.safe_load(raw)
    if schema.get("artifact_id") != WORKFLOW_SPEC_SCHEMA_REF:
        raise InvalidSpec(
            f"packaged schema is not {WORKFLOW_SPEC_SCHEMA_REF}",
            diagnostics={"schema_ref": WORKFLOW_SPEC_SCHEMA_REF},
        )
    return schema


@functools.cache
def workflow_calculus() -> dict[str, Any]:
    """The packaged workflow calculus document, digest-verified (wheel-safe resource load)."""
    raw = (
        resources.files("l9_semantic_compiler")
        / "resources"
        / _WORKFLOW_CALCULUS_RESOURCE
    ).read_bytes()
    if hashlib.sha256(raw).hexdigest() != _WORKFLOW_CALCULUS_SHA256:
        raise InvalidSpec(
            "packaged workflow calculus bytes do not match their binding",
            diagnostics={"resource": _WORKFLOW_CALCULUS_RESOURCE},
        )
    document = yaml.safe_load(raw)
    if not isinstance(document, dict) or not isinstance(
        document.get("artifact_id"), str
    ):
        raise InvalidSpec(
            "packaged workflow calculus declares no artifact_id",
            diagnostics={"resource": _WORKFLOW_CALCULUS_RESOURCE},
        )
    return document


def _is_blank(value: Any) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def _required_problem(
    value: Any, descriptor: Any, path: str
) -> tuple[str, str, str] | None:
    """The first omitted or blank required field as ``(field, problem, rule)``, else None.

    Walks every object the descriptor declares ``required`` for, at any depth reached through
    ``properties``. A required field that is absent is ``required field missing``; one that is
    present but null or blank is refused under the schema's rule against silently defaulting a
    blank or omitted value, never treated as present.
    """
    if not isinstance(descriptor, dict) or not isinstance(value, dict):
        return None
    for key in descriptor.get("required", []) or []:
        field = f"{path}.{key}" if path else key
        if key not in value:
            return field, "required field missing", "required"
        if _is_blank(value[key]):
            return field, "required field is blank", _BLANK_RULE
    for key, child in (descriptor.get("properties") or {}).items():
        if key in value:
            found = _required_problem(
                value[key], child, f"{path}.{key}" if path else key
            )
            if found:
                return found
    return None


def _validate_workflow_spec(document: dict) -> None:
    schema = workflow_spec_schema()
    problem = _required_problem(document, schema, "")
    if problem is None:
        violations = schema_violations(document, schema)
        if violations:
            where, _, detail = violations[0].partition(": ")
            problem = (where.removeprefix("$.").removeprefix("$"), detail, "type")
    if problem is not None:
        field, detail, rule = problem
        raise InvalidSpec(
            f"WorkflowSpec {field}: {detail} ({WORKFLOW_SPEC_SCHEMA_REF})",
            diagnostics={
                "schema_ref": WORKFLOW_SPEC_SCHEMA_REF,
                "field": field,
                "rule": rule,
            },
        )
    _validate_calculus_ref(document)


def _validate_calculus_ref(document: dict) -> None:
    """A declared ``workflow.calculus_ref`` must be non-blank and resolve; an absent one passes.

    Absence is not defaulted here: the compiler reports it as not declared
    (``product.compiler.compile_product``). A blank value is refused under the schema's rule
    against silently defaulting blank values; any other value that is not the ``artifact_id`` of
    the packaged workflow calculus is refused under ``calculus_ref_must_resolve``.
    """
    workflow = document.get("workflow")
    if not isinstance(workflow, dict) or "calculus_ref" not in workflow:
        return
    value = workflow["calculus_ref"]
    if _is_blank(value):
        detail, rule = "declared value is blank", _BLANK_RULE
    elif value != workflow_calculus()["artifact_id"]:
        detail, rule = (
            f"{value!r} does not resolve to an admitted workflow calculus",
            CALCULUS_REF_RULE,
        )
    else:
        return
    raise InvalidSpec(
        f"WorkflowSpec {CALCULUS_REF_FIELD}: {detail} ({WORKFLOW_SPEC_SCHEMA_REF})",
        diagnostics={
            "schema_ref": WORKFLOW_SPEC_SCHEMA_REF,
            "field": CALCULUS_REF_FIELD,
            "rule": rule,
        },
    )


def _pass_ordinals(passes: list) -> list[int | float]:
    """Every pass's ``ordinal`` in declaration order, or a typed refusal naming the pass.

    The ordering comparison in ``validate_seed`` needs mutually comparable numbers. A pass that is
    not a mapping, a pass without an ``ordinal``, and an ``ordinal`` that is not a number (a
    boolean, a NaN, a string, null, a container) are each refused as ``InvalidSpec`` here rather
    than escaping as a bare ``TypeError`` or ``KeyError``. Fractional ordinals are numbers and
    pass. Uniqueness is not judged here.
    """
    ordinals: list[int | float] = []
    for index, entry in enumerate(passes):
        field = f"passes[{index}]"
        if not isinstance(entry, dict):
            detail, rule = "expected object", "type"
        elif "ordinal" not in entry:
            field, detail, rule = (
                f"{field}.ordinal",
                "required field missing",
                "required",
            )
        else:
            ordinal = entry["ordinal"]
            if (
                not isinstance(ordinal, bool)
                and isinstance(ordinal, (int, float))
                and ordinal == ordinal
            ):
                ordinals.append(ordinal)
                continue
            field, detail, rule = f"{field}.ordinal", "expected number", "type"
        raise InvalidSpec(
            f"WorkflowSpec {field}: {detail}",
            diagnostics={"field": field, "rule": rule},
        )
    return ordinals


SEED_SCHEMAS = {
    "l9.product-topology/v1",
    "l9.repository-semantics/v1",
    "l9.workflow-spec/v1",
}


def _require_mapping(value: Any, field: str) -> None:
    if not isinstance(value, dict):
        raise InvalidSpec(
            f"{field or 'semantic spec document'}: expected object",
            diagnostics={"field": field, "rule": "type"},
        )


def validate_seed(document: dict) -> None:
    _require_mapping(document, "")
    schema = document.get("schema")
    if schema == "l9.product-topology/v1":
        for k in (
            "product",
            "identity",
            "purpose",
            "boundary",
            "requirements",
            "capabilities",
            "consumption",
            "deployment",
            "contracts",
            "architecture",
            "relationships",
            "admission",
            "lifecycle",
            "conformance",
            "provenance",
            "unknowns",
        ):
            if k not in document:
                raise InvalidSpec(f"ProductTopology missing {k}")
        for section in ("capabilities", "relationships"):
            _require_mapping(document[section], section)
        if "requires" not in document["capabilities"]:
            raise InvalidSpec("ProductTopology capabilities.requires missing")
        if "products" not in document["relationships"]:
            raise InvalidSpec("ProductTopology relationships.products missing")
    elif schema == "l9.repository-semantics/v1":
        for k in (
            "repository",
            "product_binding",
            "ownership",
            "authority_order",
            "repository_structure",
            "projection_compilation",
        ):
            if k not in document:
                raise InvalidSpec(f"RepositorySpec missing {k}")
    elif schema == "l9.workflow-spec/v1":
        _validate_workflow_spec(document)
        ordinals = _pass_ordinals(document["passes"])
        if ordinals != sorted(ordinals):
            raise InvalidSpec("workflow pass order is not monotonic")
    elif schema == "l9.semantic-spec/v1":
        if not document.get("id"):
            raise InvalidSpec("SemanticSpec.id required")
        if not document.get("revision"):
            raise InvalidSpec("SemanticSpec.revision required")
    elif schema == PRODUCT_MANIFEST_SCHEMA:
        _validate_product_manifest_subject(document)
    else:
        raise InvalidSpec(f"unsupported semantic spec schema: {schema}")


def validate_profile(profile: dict) -> None:
    for k in ("ref", "revision", "digest"):
        if not profile.get(k):
            raise InvalidProfile(f"compilation profile missing {k}")


def check_preconditions(request: dict) -> None:
    if not request.get("authorized", False):
        raise UnsatisfiedPrecondition("invocation_authorized")
    if not request.get("outputs"):
        raise UnsatisfiedPrecondition("requested_outputs_declared")
    for out in request["outputs"]:
        if not out.get("id"):
            raise UnsatisfiedPrecondition("requested_output_identity")
        if not out.get("path"):
            raise UnsatisfiedPrecondition("requested_output_path")
        if not out.get("target_ir_contract"):
            raise UnsatisfiedPrecondition(
                "target_ir_contract_declared_for_every_output"
            )
        if not out.get("binding_chain"):
            raise UnsatisfiedPrecondition(
                "explicit_binding_chain_declared_for_every_lowered_output"
            )
