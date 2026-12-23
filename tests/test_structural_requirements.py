"""The ``l9.structural-requirements-ir/v1`` document check gives the Foundation's verdicts (ADR-0018).

Every vendored fixture is the Foundation candidate's own file. Its reference suite accepts each
positive specimen and refuses each negative case under exactly the rule the case names, so agreeing
with the names is agreeing with the reference validator.
"""

from __future__ import annotations

import copy

import pytest
import structural_requirements_support as support
import yaml

from l9_semantic_compiler.engine.canonical import digest
from l9_semantic_compiler.engine.errors import InvalidSpec, UnknownSemanticOperator
from l9_semantic_compiler.passes.structural_requirements import (
    document_violations,
    pattern_problem,
    require_document,
    require_implemented_grammar,
    structural_requirements_digest,
)

_BLOBS = {
    "contracts.yaml": "ac49d68888c3ab9d83274359b6c1baa2a6c305c6",
    "json_schema_2020_12_v2.binding.yaml": "8be1be0488b51276ad2b1473d751676e4ae64b05",
    "structural_requirements_ir.schema.yaml": "016946d8154333d6ffcc4cf7c943fb4bb8d6435d",
    "negative/parcel_manifest.negatives.yaml": "7c3bc9df3e0235401c91d53746ad986825525c1f",
    "negative/references.negatives.yaml": "4ea1c24c035dec9b92f378d3876df65f25b9c753",
    "positive/outline.yaml": "c5da5e8548416c00e7dd7c1ba6b65b6b5b68029c",
    "positive/parcel_manifest.yaml": "2ee3cd128e0b871e8a1744ed0c98bd054f649c72",
    "positive/reading_series.yaml": "292b19e4e6a3c1e597ed9b1ad552a7f3d19314fb",
}


@pytest.fixture(scope="module")
def schema() -> dict:
    return yaml.safe_load(support.SCHEMA_PATH.read_text())


def _cases() -> list:
    cases = []
    for path in sorted((support.FIXTURES / "negative").glob("*.yaml")):
        group = yaml.safe_load(path.read_text())
        for case in group["cases"]:
            document = case.get("document", group["document"])
            cases.append(pytest.param(document, case, id=case["id"]))
    return cases


def _apply(document: dict, mutations: list[dict]) -> dict:
    document = copy.deepcopy(document)
    for mutation in mutations:
        *parents, last = mutation["path"]
        node = document
        for key in parents:
            node = node[key]
        if mutation["op"] == "set":
            node[last] = mutation["value"]
        elif mutation["op"] == "delete":
            del node[last]
        elif mutation["op"] == "append":
            node[last].append(mutation["value"])
        else:
            assert mutation["op"] == "wrap"
            for _ in range(mutation["times"]):
                node[last] = {"op": mutation["with"], "args": [node[last]]}
    return document


def test_the_fixtures_are_the_foundation_candidate_bytes():
    found = {
        str(path.relative_to(support.FIXTURES)): support.git_blob(path.read_bytes())
        for path in support.FIXTURES.rglob("*.yaml")
    }
    assert found == _BLOBS
    # The whole candidate catalog: the admitted one plus @2, so @1 is unchanged in it.
    assert support.git_blob(support.candidate_catalog()) == (
        "26536264b06379afa578e903b28b8a174ba98e9f"
    )


@pytest.mark.parametrize("name", support.SPECIMENS)
def test_a_specimen_is_accepted_and_cites_its_contract(schema, name):
    document = support.specimen(name)
    assert document_violations(document, schema) == []
    source = document["contract"]["source"]
    contracts = yaml.safe_load((support.FIXTURES / "contracts.yaml").read_text())
    record = [c for c in contracts["contracts"] if c["id"] == source["locator"]]
    assert [digest(entry) for entry in record] == [source["digest"]]


@pytest.mark.parametrize(("name", "case"), _cases())
def test_a_falsifying_case_is_refused_under_exactly_its_rule(schema, name, case):
    document = _apply(support.specimen(name), case["mutation"])
    not_digestible = {
        "the_document_nests_at_most_max_depth_levels",
        "the_document_holds_at_most_max_nodes_nodes",
        "every_value_in_the_document_is_a_json_value_with_string_keys_and_encodable_text",
    }
    if case.get("redigest", True) and case["violates"] not in not_digestible:
        document[support.DIGEST] = structural_requirements_digest(document)
    assert {rule for rule, _, _ in document_violations(document, schema)} == {
        case["violates"]
    }
    with pytest.raises(InvalidSpec) as refusal:
        require_document(document, schema)
    reported = refusal.value.diagnostics["violations"]
    assert {entry["rule"] for entry in reported} == {case["violates"]}


def test_every_rule_of_the_candidate_schema_has_a_falsifying_case(schema):
    covered = {case.values[1]["violates"] for case in _cases()}
    assert set(schema["semantic_rules"]) <= covered


@pytest.mark.parametrize(
    ("section", "damage"),
    [
        ("constraints", lambda g: g["grammar"]["constraints"].update(multiple_of="x")),
        ("node_kinds", lambda g: g["grammar"]["node_kinds"].pop("not")),
        ("formats", lambda g: g["grammar"]["formats"].update(uuid="x")),
        (
            "semantic_types",
            lambda g: g["grammar"]["semantic_types"]["array"]["constraints"].pop(),
        ),
        (
            "always_stated",
            lambda g: g["grammar"]["semantic_types"]["object"]["always_stated"].pop(),
        ),
        ("semantic_rules", lambda g: g["semantic_rules"].append("a_new_rule")),
        ("unresolved_reasons", lambda g: g["unresolved_reasons"].pop("lexical_form")),
    ],
)
def test_a_grammar_this_compiler_does_not_implement_is_refused(schema, section, damage):
    require_implemented_grammar(schema)
    other = copy.deepcopy(schema)
    damage(other)
    with pytest.raises(UnknownSemanticOperator) as refusal:
        require_implemented_grammar(other)
    assert section in refusal.value.diagnostics["differing_sections"]


@pytest.mark.parametrize(
    ("text", "inside"),
    [
        ("^[a-z]{2,3}(?:-[0-9]+)?$", True),
        (r"^(?!/)[\x41-\u005A\-/]\/\.$", True),
        ("(?:^|/)a$", True),
        ("[a-z-9]", True),
        (r"^\w$", False),
        ("a.b", False),
        ("(?<=a)b", False),
        ("a{70000}", False),
        ("[a&&b]", False),
        ("(" * 5000 + ")" * 5000, False),
    ],
)
def test_the_pattern_dialect_boundary(text, inside):
    assert (pattern_problem(text) is None) is inside
