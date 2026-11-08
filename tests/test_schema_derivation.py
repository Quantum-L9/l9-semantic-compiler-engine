"""Derivation of v1 projection/composition payload schemas from selected data.

The end-to-end tests derive a schema pair for a profile pair whose output
schemas are undeclared, register the derived documents at a new authority
revision, and run the real project and compose operations to a PASS receipt.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from l9_semantic_compiler.cli import main
from l9_semantic_compiler.engine.errors import (
    InvalidProfile,
    SemanticCompilerError,
    UnknownSemanticOperator,
)
from l9_semantic_compiler.passes import schema_derivation
from l9_semantic_compiler.passes.schema_derivation import derive_schema_pair
from l9_semantic_compiler.passes.validate import schema_violations
from test_projection import REPOSITORY, Authority, _compose, _project

PROFILE = "l9.projection/witness-derived@1"
COMPOSITION = "l9.compose/witness-derived@1"
PROJECTION_SCHEMA = "l9.projection.witness-derived/v1"
COMPOSED_SCHEMA = "l9.composed-projection.witness-derived/v1"
SOURCES = {
    "lifecycle": {"selectors": ["$.artifact_id", "$.lifecycles.harvest_packet"]},
    "architecture_patterns": {"selectors": ["$.artifact_id", "$.patterns"]},
    "invariants": {"selectors": ["$.artifact_id", "$.invariants"]},
}
MERGE = {
    "placement": "source_class_namespace",
    "source_coverage": "exact",
    "duplicate_source": "conflict",
    "semantic_identity_collision": "require_equivalence",
}


def _admit_pair(authority, *, sources=None, merge=None, composes=PROFILE):
    def projections(doc):
        doc["projection_profiles"].append(
            {
                "id": PROFILE,
                "class": "consumer",
                "consumer": "witness",
                "purpose": "derived-schema witness",
                "sources": sources or SOURCES,
                "output": {"schema": PROJECTION_SCHEMA},
            }
        )

    def compositions(doc):
        doc["profiles"].append(
            {
                "id": COMPOSITION,
                "purpose": "derived-schema witness view",
                "accepts": ["projection_artifact"],
                "composes": {"projection_profile": composes},
                "merge_strategy": dict(merge or MERGE),
                "conflict_result": "invalid",
                "output": {"schema": COMPOSED_SCHEMA},
            }
        )

    authority.edit("projection_profiles.yaml", projections)
    authority.edit("composition_profiles.yaml", compositions)


def _derive_cli(authority, out: Path, capsys) -> tuple[int, dict]:
    code = main(
        [
            "schema-derive",
            "--authority-root",
            str(authority.root),
            "--revision",
            authority.revision,
            "--repository",
            REPOSITORY,
            "--profile",
            PROFILE,
            "--composition-profile",
            COMPOSITION,
            "--output-dir",
            str(out),
        ]
    )
    # Success prints JSON; a typed failure prints the shared YAML failure record.
    return code, yaml.safe_load(capsys.readouterr().out)


def _register(authority, directory: Path) -> None:
    names = []
    for path in sorted(directory.glob("*.schema.yaml")):
        (authority.root / "semantics" / path.name).write_bytes(path.read_bytes())
        names.append(path.name)
    authority.edit(
        "generic_compiler_manifest.yaml",
        lambda d: d["requires"]["artifact_schemas"].extend(names),
    )


@pytest.fixture
def authority(tmp_path):
    return Authority(tmp_path / "authority")


def test_undeclared_output_schemas_keep_project_and_compose_unknown(
    authority, tmp_path
):
    _admit_pair(authority)
    projected = _project(authority, PROFILE, tmp_path / "out")
    assert {entry.result for entry in projected.artifacts} == {"unknown"}
    assert all(
        "payload_schema" in entry.unresolved_criteria for entry in projected.artifacts
    )


def test_derived_pair_registers_and_reaches_pass_in_project_and_compose(
    authority, tmp_path, capsys
):
    _admit_pair(authority)
    code, report = _derive_cli(authority, tmp_path / "derived", capsys)
    assert code == 0
    assert report["status"] == "derived"
    assert [s["kind"] for s in report["schemas"]] == ["projection", "composition"]
    assert not any(s["already_registered"] for s in report["schemas"])
    _register(authority, tmp_path / "derived")

    projected = _project(authority, PROFILE, tmp_path / "out")
    assert {entry.result for entry in projected.artifacts} == {"pass"}
    assert all(not entry.unresolved_criteria for entry in projected.artifacts)
    composed = _compose(
        authority,
        [entry.path for entry in projected.artifacts],
        tmp_path / "out",
        profile=COMPOSITION,
    )
    assert [entry.result for entry in composed.artifacts] == ["pass"]


def test_derivation_is_byte_deterministic_and_never_overwrites(
    authority, tmp_path, capsys
):
    _admit_pair(authority)
    assert _derive_cli(authority, tmp_path / "one", capsys)[0] == 0
    assert _derive_cli(authority, tmp_path / "two", capsys)[0] == 0
    for path in (tmp_path / "one").iterdir():
        assert path.read_bytes() == (tmp_path / "two" / path.name).read_bytes()
    before = {p.name: p.read_bytes() for p in (tmp_path / "one").iterdir()}
    code, report = _derive_cli(authority, tmp_path / "one", capsys)
    assert code == 2
    assert "OUTPUT_PATH_FORBIDDEN" in str(report["typed_failure"])
    assert {p.name: p.read_bytes() for p in (tmp_path / "one").iterdir()} == before


def test_derived_constraints_are_load_bearing_after_a_source_change(
    authority, tmp_path, capsys
):
    _admit_pair(authority)
    _derive_cli(authority, tmp_path / "derived", capsys)
    _register(authority, tmp_path / "derived")

    def drop_invariant(doc):
        doc["invariants"].pop()

    authority.edit("invariants.yaml", drop_invariant)
    with pytest.raises(SemanticCompilerError) as caught:
        _project(authority, PROFILE, tmp_path / "out")
    assert caught.value.code == "STRUCTURAL_VALIDATION_FAILED"
    assert caught.value.diagnostics["criterion"] == "payload_schema"


def test_derived_documents_carry_provenance_and_canonical_registration_shape(
    authority,
):
    _admit_pair(authority)
    result = derive_schema_pair(authority.open(), PROFILE, COMPOSITION)
    projection, composition = result["projection"], result["composition"]
    assert projection["schema"] == composition["schema"] == "l9.schema-definition/v1"
    assert projection["properties"]["schema"] == {"const": PROJECTION_SCHEMA}
    assert composition["properties"]["schema"] == {"const": COMPOSED_SCHEMA}
    assert composition["required"] == list(SOURCES)
    assert projection["artifact_id"] == "l9.schema/witness-derived-projection@1"
    assert (
        projection["canonical_source"]["artifact"]
        == "witness_derived_projection.schema.yaml"
    )
    derivation = projection["derivation"]
    assert derivation["method"] == schema_derivation.DERIVATION_REF
    assert derivation["authority_revision"] == authority.revision
    assert [s["source_class"] for s in derivation["sources"]] == list(SOURCES)
    assert composition["derivation"] == derivation


def test_whole_document_selection_withholds_only_the_projection_schema(
    authority, tmp_path, capsys
):
    _admit_pair(authority, sources={"invariants": {"selectors": ["$"]}})
    code, report = _derive_cli(authority, tmp_path / "derived", capsys)
    assert code == 3
    assert report["status"] == "partial"
    assert [s["kind"] for s in report["schemas"]] == ["composition"]
    withheld = report["withheld"][0]
    assert withheld["code"] == "projection_schema_unsatisfiable_in_v1_dispatch"
    assert withheld["colliding_sources"][0]["source_class"] == "invariants"
    assert [p.name for p in (tmp_path / "derived").iterdir()] == [
        "witness_derived_composition.schema.yaml"
    ]


def test_pair_must_be_exactly_namespaced(authority):
    _admit_pair(authority, composes="l9.projection/gar-architecture-observer@1")
    with pytest.raises(InvalidProfile):
        derive_schema_pair(authority.open(), PROFILE, COMPOSITION)


def test_non_namespaced_composition_is_unsupported(tmp_path):
    authority = Authority(tmp_path / "authority")
    _admit_pair(authority, merge={"placement": "deep_merge"})
    with pytest.raises(UnknownSemanticOperator):
        derive_schema_pair(authority.open(), PROFILE, COMPOSITION)


# --- Derivation rules --------------------------------------------------------


def _rule(values, *, identity=False):
    return schema_derivation._derive(
        values, 1, schema_derivation._Budget(), identity=identity
    )


@pytest.mark.parametrize(
    ("values", "expected"),
    [
        (["global"], {"type": "string", "const": "global"}),
        (
            ["Quantum-L9/.github", "Quantum-L9/.github"],
            {"type": "string", "const": "Quantum-L9/.github"},
        ),
        (["Prose with spaces."], {"type": "string"}),
        (["a", "b"], {"type": "string"}),
        ([""], {"type": "any"}),
        ([True], {"type": "boolean", "const": True}),
        ([True, False], {"type": "boolean"}),
        ([3], {"const": 3}),
        ([3, 4], {"type": "any"}),
        ([None], {"const": None}),
        (["x", 1], {"type": "any"}),
    ],
)
def test_scalar_rules(values, expected):
    assert _rule(values) == expected


def test_identity_strings_become_an_exact_enum_in_source_order():
    assert _rule(["b", "a", "b"], identity=True) == {
        "type": "string",
        "enum": ["b", "a"],
    }


def test_array_rules():
    assert _rule([["x", "y"], ["z"]]) == {"type": "string_list", "min_items": 1}
    assert _rule([["x", {"k": 1}]]) == {"type": "unknown_list", "min_items": 2}
    assert _rule([[]]) == {"type": "array"}
    records = [{"id": "one", "scope": "global"}, {"id": "two", "scope": "global"}]
    assert _rule([records]) == {
        "type": "array",
        "min_items": 2,
        "items": {
            "type": "object",
            "required": ["id", "scope"],
            "properties": {
                "id": {"type": "string", "enum": ["one", "two"]},
                "scope": {"type": "string", "const": "global"},
            },
        },
    }


def test_object_rules_require_only_keys_present_in_every_observation():
    descriptor = _rule([{"a": "x", "b": "y"}, {"a": "x"}])
    assert descriptor["required"] == ["a"]
    assert set(descriptor["properties"]) == {"a", "b"}


def test_depth_limit_stops_at_a_typed_object(monkeypatch):
    monkeypatch.setattr(schema_derivation, "MAX_DEPTH", 2)
    descriptor = _rule([{"a": {"b": {"c": "d"}}}])
    assert descriptor["properties"]["a"] == {"type": "object", "required": ["b"]}


def test_work_budget_fails_closed(monkeypatch):
    monkeypatch.setattr(schema_derivation, "MAX_WORK", 3)
    with pytest.raises(UnknownSemanticOperator):
        _rule([[{"a": "x"}, {"a": "y"}, {"a": "z"}]])


@pytest.mark.parametrize(
    "value",
    [{"a": "x", "n": [1, 2], "flag": False}, [{"id": "a"}, {"id": "b"}], ["t"]],
)
def test_every_derived_descriptor_accepts_its_own_observation(value):
    assert schema_violations(value, _rule([value])) == []


# --- Optional real-authority control -----------------------------------------
#
# The real Quantum-L9/.github candidate is not vendored. Point
# L9_CANDIDATE_AUTHORITY_ROOT at a Git checkout containing commit 290bcd90 (a
# shallow fetch of that commit suffices). The three hand-authored registered
# pairs there are the control: the derived schema must accept the real payloads
# and carry every registered constraint, except item shapes of arrays that are
# empty at that revision (nothing can be derived from zero observations).

_REAL_ROOT_ENV = "L9_CANDIDATE_AUTHORITY_ROOT"
_REAL_REVISION = "290bcd90378577392640cea9c6053c178423f0da"
_CONSTRAINT_KEYS = ("type", "const", "enum", "required", "min_items")


def _constraints(node, path, found):
    if not isinstance(node, dict):
        return
    for key in _CONSTRAINT_KEYS:
        if key in node:
            found[(path, key)] = node[key]
    children = node.get("properties") or node.get("fields") or {}
    for name, child in children.items():
        _constraints(child, f"{path}.{name}", found)
    if isinstance(node.get("items"), dict):
        _constraints(node["items"], f"{path}[]", found)


def _carried(key, registered, derived, derived_const):
    if key == "enum" and len(registered) == 1 and derived_const == registered[0]:
        return True
    if derived is None:
        return False
    if key == "required":
        return set(registered) <= set(derived)
    if key == "min_items":
        return derived >= registered
    if key == "enum":
        return set(derived) <= set(registered)
    if key == "type" and registered == "array" and derived == "string_list":
        return True
    return derived == registered


@pytest.mark.parametrize(
    "name", ["authority-resolution", "pr-audit", "architecture-intelligence"]
)
def test_real_registered_pairs_are_reproduced_as_the_control(name):
    import os

    from l9_semantic_compiler.engine.registry import CanonicalAuthority
    from l9_semantic_compiler.engine.selectors import select_records

    root = os.environ.get(_REAL_ROOT_ENV)
    if not root:
        pytest.skip(f"{_REAL_ROOT_ENV} not set; real candidate not vendored")
    authority = CanonicalAuthority(root, _REAL_REVISION, repository=REPOSITORY)
    projection_ref = f"l9.projection/{name}@1"
    result = derive_schema_pair(authority, projection_ref, f"l9.compose/{name}@1")
    projection = authority.resolve_profile(projection_ref)
    payloads = {}
    for source_class, declaration in projection.record["sources"].items():
        source = authority.resolve_source(projection.catalog, source_class)
        payloads[source_class], _ = select_records(
            source.document.document, declaration["selectors"]
        )
    empty_arrays = {
        f"$.{key}[]"
        for payload in payloads.values()
        for key, value in payload.items()
        if value == []
    } | {
        f"$.{cls}.{key}[]"
        for cls, payload in payloads.items()
        for key, value in payload.items()
        if value == []
    }
    for kind, instances in (
        ("projection", list(payloads.values())),
        ("composition", [payloads]),
    ):
        derived = result[kind]
        registered = authority.schema_defining(result[f"{kind}_schema_id"]).document
        for instance in instances:
            assert schema_violations(instance, derived) == []
        expected, observed = {}, {}
        _constraints(registered, "$", expected)
        _constraints(derived, "$", observed)
        missing = [
            (path, key)
            for (path, key), value in expected.items()
            if not _carried(
                key, value, observed.get((path, key)), observed.get((path, "const"))
            )
            and path not in empty_arrays
        ]
        assert missing == [], (kind, missing)
