"""DEFECT S1: observed values never become normative schema constraints.

``schema-derive`` reports observed structural facts only and returns a typed
UNKNOWN for every source class and field path that lacks a governing grammar.
Normative constraints come only from the governed candidate operation, which
the second half of this module exercises: observations alone never create
``const``, ``enum``, ``required`` or ``min_items``, while constraints a
governing grammar declares are preserved when they still apply.
"""

from __future__ import annotations

import json

import pytest
import yaml
from test_candidate_grammar_openness import _descriptor, _one_source
from test_projection import REPOSITORY, Authority

from l9_semantic_compiler.cli import main
from l9_semantic_compiler.engine.errors import (
    InvalidProfile,
    UnknownSemanticOperator,
)
from l9_semantic_compiler.passes import schema_derivation
from l9_semantic_compiler.passes.schema_candidate_synthesis import (
    _synthesize_candidate_pair,
)
from l9_semantic_compiler.passes.schema_derivation import observe_profile_pair

PROFILE = "l9.projection/witness-observed@1"
COMPOSITION = "l9.compose/witness-observed@1"
SOURCES = {
    "lifecycle": {"selectors": ["$.artifact_id", "$.lifecycles.harvest_packet"]},
    "invariants": {"selectors": ["$.artifact_id", "$.invariants"]},
}
MERGE = {
    "placement": "source_class_namespace",
    "source_coverage": "exact",
    "duplicate_source": "conflict",
    "semantic_identity_collision": "require_equivalence",
}
NORMATIVE_KEYS = {"required", "const", "enum", "min_items", "additional_properties"}


def _admit_pair(authority, *, merge=None, composes=PROFILE):
    def projections(doc):
        doc["projection_profiles"].append(
            {
                "id": PROFILE,
                "class": "consumer",
                "consumer": "witness",
                "purpose": "observation witness",
                "sources": SOURCES,
                "output": {"schema": "l9.projection.witness-observed/v1"},
            }
        )

    def compositions(doc):
        doc["profiles"].append(
            {
                "id": COMPOSITION,
                "purpose": "observation witness view",
                "accepts": ["projection_artifact"],
                "composes": {"projection_profile": composes},
                "merge_strategy": dict(merge or MERGE),
                "conflict_result": "invalid",
                "output": {"schema": "l9.composed-projection.witness-observed/v1"},
            }
        )

    authority.edit("projection_profiles.yaml", projections)
    authority.edit("composition_profiles.yaml", compositions)


@pytest.fixture
def authority(tmp_path):
    authority = Authority(tmp_path / "authority")
    _admit_pair(authority)
    return authority


def _keys(value):
    if isinstance(value, dict):
        for key, child in value.items():
            yield key
            yield from _keys(child)
    elif isinstance(value, list):
        for child in value:
            yield from _keys(child)


# --- Observation is never normative -----------------------------------------


def test_observation_report_holds_no_normative_constraint(authority):
    report = observe_profile_pair(authority.open(), PROFILE, COMPOSITION)
    assert report["normative"] is False
    assert report["normative_constraints"] == []
    assert not NORMATIVE_KEYS & set(_keys(report["sources"]))
    facts = {
        fact["path"]: fact
        for source in report["sources"]
        if source["source_class"] == "invariants"
        for fact in source["observed_facts"]
    }
    assert facts["$.invariants"]["kinds_observed"] == ["array"]
    assert facts["$.invariants[].id"]["distinct_scalar_values_observed"] >= 2


def test_every_selected_field_is_reported_unresolved_by_source_class(authority):
    report = observe_profile_pair(authority.open(), PROFILE, COMPOSITION)
    unresolved = {(u["source_class"], u["field_path"]) for u in report["unresolved"]}
    assert ("invariants", "$.invariants") in unresolved
    assert ("invariants", "$.artifact_id") in unresolved
    assert ("lifecycle", "$.lifecycles") in unresolved
    assert {u["reason"] for u in report["unresolved"]} == {
        schema_derivation.UNRESOLVED_REASON
    }


def _cli(authority, capsys, *extra):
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
            *extra,
        ]
    )
    return code, yaml.safe_load(capsys.readouterr().out)


def test_cli_is_typed_unknown_and_emits_no_schema(authority, capsys, tmp_path):
    out = tmp_path / "observations.json"
    code, report = _cli(authority, capsys, "--observations-out", str(out))
    assert code == 3
    assert report["status"] == "unknown"
    assert report["schemas_emitted"] == []
    assert report["unresolved"]
    assert json.loads(out.read_text())["normative"] is False
    # Only the requested report is written; no schema file appears.
    assert sorted(p.name for p in tmp_path.iterdir()) == [
        "authority",
        "observations.json",
    ]


def test_observation_report_is_deterministic_and_never_overwritten(
    authority, capsys, tmp_path
):
    one, two = tmp_path / "one.json", tmp_path / "two.json"
    assert _cli(authority, capsys, "--observations-out", str(one))[0] == 3
    assert _cli(authority, capsys, "--observations-out", str(two))[0] == 3
    assert one.read_bytes() == two.read_bytes()
    before = one.read_bytes()
    code, failure = _cli(authority, capsys, "--observations-out", str(one))
    assert code == 2
    assert "OUTPUT_PATH_FORBIDDEN" in str(failure["typed_failure"])
    assert one.read_bytes() == before


def test_pair_must_compose_exactly_its_projection(tmp_path):
    authority = Authority(tmp_path / "authority")
    _admit_pair(authority, composes="l9.projection/gar-architecture-observer@1")
    with pytest.raises(InvalidProfile):
        observe_profile_pair(authority.open(), PROFILE, COMPOSITION)


def test_non_namespaced_composition_is_unsupported(tmp_path):
    authority = Authority(tmp_path / "authority")
    _admit_pair(authority, merge={"placement": "deep_merge"})
    with pytest.raises(UnknownSemanticOperator):
        observe_profile_pair(authority.open(), PROFILE, COMPOSITION)


def test_observation_work_budget_fails_closed(authority, monkeypatch):
    monkeypatch.setattr(schema_derivation, "MAX_WORK", 3)
    with pytest.raises(UnknownSemanticOperator):
        observe_profile_pair(authority.open(), PROFILE, COMPOSITION)


# --- Governed synthesis: observation never strengthens a constraint ----------

RECORDS = {
    "records": [
        {"id": "A", "status": "current", "tags": ["x", "y", "z"]},
        {"id": "B", "status": "current", "tags": ["x", "y", "z"]},
    ]
}


def _record_grammar(**item_extra):
    item = {
        "type": "object",
        "additional_properties": False,
        "fields": {
            "id": {"type": "string"},
            "status": {"type": "string"},
            "tags": {"type": "string_list"},
        },
    }
    item.update(item_extra)
    return {
        "type": "object",
        "additional_properties": False,
        "fields": {"records": {"type": "array", "items": item}},
    }


def _item(result):
    return _descriptor(result)["fields"]["records"]["items"]


def test_identical_observed_values_do_not_become_const():
    result = _synthesize_candidate_pair(_one_source(RECORDS, _record_grammar()))
    assert "const" not in _item(result)["fields"]["status"]


def test_observed_ids_do_not_become_a_closed_enum():
    result = _synthesize_candidate_pair(_one_source(RECORDS, _record_grammar()))
    assert "enum" not in _item(result)["fields"]["id"]


def test_field_present_in_every_record_is_not_made_required():
    result = _synthesize_candidate_pair(_one_source(RECORDS, _record_grammar()))
    assert "required" not in _item(result)


def test_observed_cardinality_does_not_become_min_items():
    result = _synthesize_candidate_pair(_one_source(RECORDS, _record_grammar()))
    assert "min_items" not in _descriptor(result)["fields"]["records"]
    assert "min_items" not in _item(result)["fields"]["tags"]


def test_filtered_subset_does_not_inherit_collection_min_items():
    grammar = _record_grammar()
    grammar["fields"]["records"]["min_items"] = 2
    result = _synthesize_candidate_pair(
        _one_source(RECORDS, grammar, ['$.records[?(@.id=="A")]'])
    )
    assert "min_items" not in _descriptor(result)["fields"]["records"]
    dropped = result["provenance"]["dropped_constraints"]
    assert [d["constraint"] for d in dropped] == ["min_items"]


def test_governing_const_enum_and_required_are_preserved_with_provenance():
    grammar = _record_grammar(required=["id", "status"])
    fields = grammar["fields"]["records"]["items"]["fields"]
    fields["status"]["const"] = "current"
    fields["id"]["enum"] = ["A", "B", "C"]
    result = _synthesize_candidate_pair(_one_source(RECORDS, grammar))
    item = _item(result)
    assert item["required"] == ["id", "status"]
    assert item["fields"]["status"]["const"] == "current"
    assert item["fields"]["id"]["enum"] == ["A", "B", "C"]
    traced = {t["constraint"] for t in result["provenance"]["constraint_traces"]}
    assert {"required", "const", "enum"} <= traced
    assert all(
        t["grammar_constraint_path"].startswith("/grammar")
        for t in result["provenance"]["constraint_traces"]
    )


def test_missing_governing_grammar_for_a_selected_field_is_unknown():
    grammar = _record_grammar()
    del grammar["fields"]["records"]["items"]["fields"]["status"]
    with pytest.raises(UnknownSemanticOperator) as caught:
        _synthesize_candidate_pair(_one_source(RECORDS, grammar))
    assert "status" in json.dumps(caught.value.diagnostics)


# --- Review fixes: the observation writer is exclusive and typed --------------


def test_dangling_symlink_target_is_refused_and_never_followed(
    authority, capsys, tmp_path
):
    link = tmp_path / "observations.json"
    link.symlink_to(tmp_path / "elsewhere.json")
    code, failure = _cli(authority, capsys, "--observations-out", str(link))
    assert code == 2
    assert "OUTPUT_PATH_FORBIDDEN" in str(failure["typed_failure"])
    assert not (tmp_path / "elsewhere.json").exists()


@pytest.mark.parametrize("case", ["missing-directory", "directory-target"])
def test_unwritable_observation_target_is_a_typed_failure(
    authority, capsys, tmp_path, case
):
    target = tmp_path / "absent" / "observations.json"
    if case == "directory-target":
        target = tmp_path / "a-directory"
        target.mkdir()
    code, failure = _cli(authority, capsys, "--observations-out", str(target))
    assert code == 2
    assert "OUTPUT_PATH_FORBIDDEN" in str(failure["typed_failure"])
