"""Observe the payloads a profile pair selects; never turn observations into law.

An observed source instance is not a definition of all valid future instances.
This pass therefore keeps two things apart:

* **Observed structural facts**: per field path, the JSON kinds seen, how many
  enclosing records carried the path, observed array lengths and the number of
  distinct scalar values. They are reported with ``normative: false`` and are
  never written as ``required``, ``const``, ``enum`` or ``min_items``.
* **Governing constraints**: these come only from a versioned, applicable
  source-field grammar, through the separately pinned candidate operation
  (``passes.schema_candidate_synthesis.synthesize_candidate``), which records
  provenance for every emitted constraint.

``observe_profile_pair`` returns the observation report together with a typed
``unresolved`` list: one entry per source class and selected field path for
which no governing grammar was supplied. It never emits a schema document, so
no unrestricted fallback schema can be produced.
"""

from __future__ import annotations

from typing import Any

from ..engine.errors import InvalidProfile, UnknownSemanticOperator
from ..engine.registry import CanonicalAuthority
from ..engine.selectors import select_records
from .projection import SELECTOR_MODEL_REF, resolve_projection_profile

OBSERVATION_REF = "l9.schema-observation/selected-payload@1"
MAX_DEPTH = 32
MAX_WORK = 2_000_000
_NAMESPACE_PLACEMENT = "source_class_namespace"
UNRESOLVED_REASON = "governing_source_field_grammar_not_supplied"


class _Budget:
    def __init__(self) -> None:
        self.spent = 0

    def charge(self, amount: int = 1) -> None:
        self.spent += amount
        if self.spent > MAX_WORK:
            raise UnknownSemanticOperator(
                "payload observation exceeds its work budget",
                diagnostics={"reason": "observation_work_budget_exceeded"},
            )


def _kind(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "array"
    if isinstance(value, dict):
        return "object"
    raise UnknownSemanticOperator(
        "selected payload holds a value outside JSON",
        diagnostics={"reason": "unsupported_selected_value"},
    )


class _Observer:
    """Accumulate structural facts per field path; values are counted, not kept."""

    def __init__(self, budget: _Budget) -> None:
        self.budget = budget
        self.paths: dict[str, dict[str, Any]] = {}

    def _entry(self, path: str) -> dict[str, Any]:
        return self.paths.setdefault(
            path,
            {"kinds": set(), "occurrences": 0, "lengths": [], "distinct": set()},
        )

    def visit(self, value: Any, path: str, depth: int) -> None:
        self.budget.charge()
        if depth > MAX_DEPTH:
            raise UnknownSemanticOperator(
                "selected payload exceeds the observation depth limit",
                diagnostics={
                    "reason": "observation_depth_limit_exceeded",
                    "path": path,
                },
            )
        entry = self._entry(path)
        kind = _kind(value)
        entry["kinds"].add(kind)
        entry["occurrences"] += 1
        if kind == "object":
            for key, child in value.items():
                if not isinstance(key, str):
                    raise UnknownSemanticOperator(
                        "selected payload holds a non-string key",
                        diagnostics={"reason": "non_string_mapping_key", "path": path},
                    )
                self.visit(child, f"{path}.{key}", depth + 1)
        elif kind == "array":
            entry["lengths"].append(len(value))
            for item in value:
                self.visit(item, f"{path}[]", depth + 1)
        else:
            entry["distinct"].add((kind, repr(value)))

    def report(self) -> list[dict[str, Any]]:
        facts = []
        for path in sorted(self.paths):
            entry = self.paths[path]
            fact: dict[str, Any] = {
                "path": path,
                "kinds_observed": sorted(entry["kinds"]),
                "occurrences": entry["occurrences"],
            }
            if entry["lengths"]:
                fact["array_lengths_observed"] = {
                    "min": min(entry["lengths"]),
                    "max": max(entry["lengths"]),
                }
            if entry["distinct"]:
                fact["distinct_scalar_values_observed"] = len(entry["distinct"])
            facts.append(fact)
        return facts


def _output_schema(record: dict[str, Any], ref: str) -> str:
    schema = (record.get("output") or {}).get("schema")
    if not isinstance(schema, str) or not schema.strip():
        raise InvalidProfile(
            "profile declares no output schema",
            diagnostics={"profile_ref": ref},
        )
    return schema


def observe_profile_pair(
    authority: CanonicalAuthority, projection_ref: str, composition_ref: str
) -> dict[str, Any]:
    """Return non-normative observations and the unresolved governing inputs.

    Raises a typed compiler error when the profiles are not a supported
    namespaced pair or a selected payload cannot be observed.
    """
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
            "only source-class namespaced compositions are supported",
            diagnostics={"composition_ref": composition_ref},
        )
    budget = _Budget()
    sources: list[dict[str, Any]] = []
    unresolved: list[dict[str, str]] = []
    for source_class, declaration in projection.record["sources"].items():
        source = authority.resolve_source(projection.catalog, source_class)
        payload, coverage = select_records(
            source.document.document, declaration["selectors"]
        )
        observer = _Observer(budget)
        observer.visit(payload, "$", 0)
        sources.append(
            {
                "source_class": source_class,
                "source_ref": source.ref,
                "source_path": source.document.path,
                "source_digest": source.document.digest,
                "selectors": list(declaration["selectors"]),
                "selection_coverage": [
                    {"selector": item["selector"], "status": item["status"]}
                    for item in coverage
                ],
                "observed_facts": observer.report(),
            }
        )
        field_paths = (
            [f"$.{key}" for key in payload] if isinstance(payload, dict) else ["$"]
        )
        unresolved.extend(
            {
                "source_class": source_class,
                "field_path": field_path,
                "reason": UNRESOLVED_REASON,
            }
            for field_path in field_paths
        )
    return {
        "report_kind": "selected_payload_observations",
        "method": OBSERVATION_REF,
        "normative": False,
        "admission": "not_granted",
        "authority": {
            "repository": authority.repository,
            "repository_identity_basis": "caller_asserted",
            "revision": authority.revision,
        },
        "projection_profile": {"ref": projection.ref, "digest": projection.digest},
        "composition_profile": {"ref": composition.ref, "digest": composition.digest},
        "output_schemas": {
            "projection": _output_schema(projection.record, projection_ref),
            "composition": _output_schema(composition.record, composition_ref),
        },
        "selector_model": authority.compiler_catalog(SELECTOR_MODEL_REF).coordinate(),
        "sources": sources,
        "normative_constraints": [],
        "unresolved": unresolved,
    }
