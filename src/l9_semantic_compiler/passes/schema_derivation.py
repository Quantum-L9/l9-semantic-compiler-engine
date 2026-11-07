"""Derive v1 projection and composition payload schemas from selected canonical data.

A profile pair whose declared output schemas are not defined at an authority
revision cannot reach a PASS receipt: its ``payload_schema`` criterion stays
``unresolved``. This pass writes the two missing ``l9.schema-definition/v1``
documents in the form the existing hand-authored ones use, by observing the
exact payloads the profile selects at that revision:

* Every object records the keys present in all observations as ``required``.
* A string that is a single token (no whitespace) and identical across all
  observations becomes ``type: string`` plus ``const``; prose stays
  ``type: string``. Blank strings are unconstrained (v1 ``string`` rejects them).
* Booleans identical across observations become ``type: boolean`` plus
  ``const``; varying ones ``type: boolean``. Numbers and null identical across
  observations become ``const``; varying numbers are unconstrained, because the
  v1 interpreter has no numeric type.
* An ``id`` field of array items becomes an ``enum`` of the observed ids, in
  source order, so membership is exact.
* Arrays carry ``min_items`` equal to the smallest observed length, when that
  is at least one. Lists of non-empty strings become ``string_list``; lists
  mixing non-empty strings and mappings become ``unknown_list``.
* Values whose observations disagree in kind are left unconstrained (``any``).
* An array observed only empty gets no item shape: nothing can be derived from
  zero observations.

The documents are deterministic for a given authority revision and profile
pair. They are derived evidence for an owner to register, not authority: this
pass never edits a repository, registers a schema, or admits anything.
"""

from __future__ import annotations

import re
from typing import Any

from ..engine.canonical import digest
from ..engine.errors import InvalidProfile, UnknownSemanticOperator
from ..engine.registry import CanonicalAuthority
from ..engine.selectors import select_records
from .projection import SELECTOR_MODEL_REF, resolve_projection_profile

DERIVATION_REF = "l9.schema-derivation/selected-payload@1"
SCHEMA_DEFINITION = "l9.schema-definition/v1"
MAX_DEPTH = 8
MAX_WORK = 2_000_000
_NAMESPACE_PLACEMENT = "source_class_namespace"
_PROFILE_REF = re.compile(r"l9\.projection/([a-z0-9][a-z0-9-]*)@([1-9][0-9]*)\Z")
_UNCONSTRAINED: dict[str, Any] = {"type": "any"}


class _Budget:
    def __init__(self) -> None:
        self.spent = 0

    def charge(self, amount: int = 1) -> None:
        self.spent += amount
        if self.spent > MAX_WORK:
            raise UnknownSemanticOperator(
                "schema derivation exceeds its work budget",
                diagnostics={"reason": "derivation_work_budget_exceeded"},
            )


def _kind(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, (int, float)):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "array"
    if isinstance(value, dict):
        return "object"
    raise UnknownSemanticOperator(
        "selected payload holds a value the v1 schema language cannot describe",
        diagnostics={
            "reason": "unsupported_selected_value",
            "type": type(value).__name__,
        },
    )


def _token(value: str) -> bool:
    return bool(value) and not any(character.isspace() for character in value)


def _all_equal(values: list[Any]) -> bool:
    first = digest(values[0])
    return all(digest(value) == first for value in values[1:])


def _derive(values: list[Any], depth: int, budget: _Budget, *, identity: bool) -> dict:
    budget.charge(len(values))
    kinds = {_kind(value) for value in values}
    if len(kinds) != 1:
        return dict(_UNCONSTRAINED)
    kind = kinds.pop()
    if kind == "object":
        return _derive_object(values, depth, budget)
    if kind == "array":
        return _derive_array(values, depth, budget)
    if kind == "string":
        if not all(value.strip() for value in values):
            # The v1 ``string`` type rejects blank strings.
            return dict(_UNCONSTRAINED)
        if identity and len(set(values)) > 1:
            return {"type": "string", "enum": list(dict.fromkeys(values))}
        if _all_equal(values) and _token(values[0]):
            return {"type": "string", "const": values[0]}
        return {"type": "string"}
    if kind == "boolean":
        if _all_equal(values):
            return {"type": "boolean", "const": values[0]}
        return {"type": "boolean"}
    # Numbers and null: the v1 interpreter has no numeric type.
    return {"const": values[0]} if _all_equal(values) else dict(_UNCONSTRAINED)


def _derive_object(values: list[dict], depth: int, budget: _Budget) -> dict:
    keys: list[str] = []
    for value in values:
        for key in value:
            if not isinstance(key, str):
                raise UnknownSemanticOperator(
                    "selected payload holds a non-string mapping key",
                    diagnostics={"reason": "non_string_mapping_key"},
                )
            if key not in keys:
                keys.append(key)
    descriptor: dict[str, Any] = {"type": "object"}
    required = [key for key in keys if all(key in value for value in values)]
    if required:
        descriptor["required"] = required
    if depth >= MAX_DEPTH or not keys:
        return descriptor
    descriptor["properties"] = {
        key: _derive(
            [value[key] for value in values if key in value],
            depth + 1,
            budget,
            identity=False,
        )
        for key in keys
    }
    return descriptor


def _derive_array(values: list[list], depth: int, budget: _Budget) -> dict:
    shortest = min(len(value) for value in values)
    items = [item for value in values for item in value]
    strings = [isinstance(item, str) and bool(item.strip()) for item in items]
    mappings = [isinstance(item, dict) for item in items]
    if items and all(strings):
        descriptor: dict[str, Any] = {"type": "string_list"}
    elif (
        any(strings)
        and any(mappings)
        and all(
            text or mapping for text, mapping in zip(strings, mappings, strict=True)
        )
    ):
        descriptor = {"type": "unknown_list"}
    else:
        descriptor = {"type": "array"}
    if shortest:
        descriptor["min_items"] = shortest
    if descriptor["type"] == "array" and items and depth < MAX_DEPTH:
        if all(isinstance(item, dict) for item in items):
            item_descriptor = _derive_object(items, depth + 1, budget)
            ids = [item.get("id") for item in items]
            properties = item_descriptor.get("properties", {})
            if (
                "id" in properties
                and all(isinstance(value, str) for value in ids)
                and len(set(ids)) > 1
            ):
                properties["id"] = _derive(ids, depth + 2, budget, identity=True)
            descriptor["items"] = item_descriptor
    return descriptor


def _profile_name(projection_ref: str) -> tuple[str, str]:
    match = _PROFILE_REF.fullmatch(projection_ref)
    if match is None:
        raise InvalidProfile(
            "schema derivation needs an exact l9.projection/<name>@<version> ref",
            diagnostics={"profile_ref": projection_ref},
        )
    return match.group(1), match.group(2)


def _output_schema(record: dict[str, Any], ref: str) -> str:
    schema = (record.get("output") or {}).get("schema")
    if not isinstance(schema, str) or not schema.strip():
        raise InvalidProfile(
            "profile declares no output schema to derive",
            diagnostics={"profile_ref": ref},
        )
    return schema


def derive_schema_pair(
    authority: CanonicalAuthority, projection_ref: str, composition_ref: str
) -> dict[str, Any]:
    """Return the derived projection and composition schema documents.

    ``projection`` is ``None``, with ``projection_blocker`` explaining why, when
    no v1 projection schema can be satisfied (see the dispatch note below).
    Raises a typed compiler error when the profiles are not a supported
    namespaced pair or the selected data cannot be described.
    """
    name, version = _profile_name(projection_ref)
    projection = resolve_projection_profile(authority, projection_ref)
    composition = authority.resolve_profile(composition_ref)
    if composition.record.get("composes") != {"projection_profile": projection_ref}:
        raise InvalidProfile(
            "composition profile must compose exactly the projection profile",
            diagnostics={"composition_ref": composition_ref},
        )
    strategy = composition.record.get("merge_strategy") or {}
    if strategy.get("placement") != _NAMESPACE_PLACEMENT:
        raise UnknownSemanticOperator(
            "schema derivation supports only source-class namespaced compositions",
            diagnostics={"composition_ref": composition_ref},
        )
    projection_schema_id = _output_schema(projection.record, projection_ref)
    composition_schema_id = _output_schema(composition.record, composition_ref)

    budget = _Budget()
    payloads: dict[str, dict] = {}
    sources: list[dict[str, str]] = []
    schema_collisions: list[dict[str, Any]] = []
    for source_class, declaration in projection.record["sources"].items():
        source = authority.resolve_source(projection.catalog, source_class)
        payload, _coverage = select_records(
            source.document.document, declaration["selectors"]
        )
        if not isinstance(payload, dict):
            raise UnknownSemanticOperator(
                "selected payload is not a mapping",
                diagnostics={"source_class": source_class},
            )
        if "schema" in payload:
            schema_collisions.append(
                {"source_class": source_class, "selected_schema": payload["schema"]}
            )
        payloads[source_class] = payload
        sources.append(
            {
                "source_class": source_class,
                "source_ref": source.ref,
                "source_path": source.document.path,
                "source_digest": source.document.digest,
            }
        )

    union: dict[str, list[Any]] = {}
    for payload in payloads.values():
        for key, value in payload.items():
            union.setdefault(key, []).append(value)
    projection_properties: dict[str, Any] = {"schema": {"const": projection_schema_id}}
    for key, values in union.items():
        projection_properties[key] = _derive(values, 1, budget, identity=False)

    composition_properties: dict[str, Any] = {
        "schema": {"const": composition_schema_id}
    }
    for source_class, payload in payloads.items():
        composition_properties[source_class] = _derive_object([payload], 1, budget)

    model = authority.compiler_catalog(SELECTOR_MODEL_REF)
    derivation = {
        "method": DERIVATION_REF,
        "basis": "selected_payload_observation_at_authority_revision",
        "authority_repository": authority.repository,
        "authority_revision": authority.revision,
        "projection_profile": {"ref": projection.ref, "digest": projection.digest},
        "composition_profile": {"ref": composition.ref, "digest": composition.digest},
        "selector_model": model.coordinate(),
        "sources": sources,
    }
    snake = name.replace("-", "_")
    owner = authority.repository
    projection_document: dict[str, Any] | None = {
        "schema": SCHEMA_DEFINITION,
        "canonical": True,
        "authority": {
            "owner": owner,
            "authority_class": "canonical",
            "scope": f"l9_global_{snake}_projection_payload_schema",
        },
        "artifact_id": f"l9.schema/{name}-projection@{version}",
        "canonical_source": {
            "format": "yaml",
            "artifact": f"{snake}_projection.schema.yaml",
        },
        "governed_by": {"projection_profile_ref": projection.ref},
        "purpose": (
            f"Typed per-source payload of {projection.ref}, derived from the payloads "
            "its selectors produce at the recorded authority revision. Exact selected "
            "membership is independently governed by selector equivalence; the schema "
            "adds no authority."
        ),
        "derivation": derivation,
        "type": "object",
        "properties": projection_properties,
    }
    composition_document = {
        "schema": SCHEMA_DEFINITION,
        "canonical": True,
        "authority": {
            "owner": owner,
            "authority_class": "canonical",
            "scope": f"l9_global_{snake}_composed_payload_schema",
        },
        "artifact_id": f"l9.schema/{name}-composition@{version}",
        "canonical_source": {
            "format": "yaml",
            "artifact": f"{snake}_composition.schema.yaml",
        },
        "governed_by": {
            "composition_profile_ref": composition.ref,
            "projection_profile_ref": projection.ref,
        },
        "purpose": (
            f"Exact {len(payloads)}-source composition of {projection.ref}. Each "
            "required namespace preserves its source-class identity and the "
            "constraints derived from its selected payload."
        ),
        "derivation": derivation,
        "type": "object",
        "required": list(payloads),
        "properties": composition_properties,
    }
    projection_blocker = None
    if schema_collisions:
        # The v1 dispatcher finds a payload schema by properties.schema.const,
        # and the same const is then checked against the payload's own schema
        # field. A source selected whole carries its own schema field, so no v1
        # projection schema can be both found and satisfied. Splitting lookup
        # (properties) from validation (fields) would be the legacy-marker
        # masquerade, so the projection schema is withheld instead.
        projection_document = None
        projection_blocker = {
            "code": "projection_schema_unsatisfiable_in_v1_dispatch",
            "reason": (
                "the profile selects a source's top-level schema field, which the "
                "v1 payload-schema dispatch key (properties.schema.const = output "
                "schema id) must also match"
            ),
            "output_schema": projection_schema_id,
            "colliding_sources": schema_collisions,
        }
    return {
        "projection": projection_document,
        "projection_blocker": projection_blocker,
        "composition": composition_document,
        "projection_schema_id": projection_schema_id,
        "composition_schema_id": composition_schema_id,
        "projection_registered": authority.schema_defining(projection_schema_id)
        is not None,
        "composition_registered": authority.schema_defining(composition_schema_id)
        is not None,
    }
