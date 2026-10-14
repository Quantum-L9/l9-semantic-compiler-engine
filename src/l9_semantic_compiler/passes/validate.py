from __future__ import annotations

import re
from typing import Any

from ..engine.errors import InvalidProfile, InvalidSpec, UnsatisfiedPrecondition

# Interpreter for the canonical ``l9.schema-definition/v1`` dialect used by Quantum-L9/.github
# schema artifacts (ProductTopology, projection artifact, composed projection, compiler receipt).
_SEMANTIC_DIGEST = re.compile(r"^sha256:[0-9a-f]{64}$")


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


SEED_SCHEMAS = {
    "l9.product-topology/v1",
    "l9.repository-semantics/v1",
    "l9.workflow-spec/v1",
}


def validate_seed(document: dict) -> None:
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
        for k in (
            "workflow",
            "inputs",
            "preconditions",
            "passes",
            "outputs",
            "receipts",
        ):
            if k not in document:
                raise InvalidSpec(f"WorkflowSpec missing {k}")
        ordinals = [p["ordinal"] for p in document["passes"]]
        if ordinals != sorted(ordinals):
            raise InvalidSpec("workflow pass order is not monotonic")
    elif schema == "l9.semantic-spec/v1":
        if not document.get("id"):
            raise InvalidSpec("SemanticSpec.id required")
        if not document.get("revision"):
            raise InvalidSpec("SemanticSpec.revision required")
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
