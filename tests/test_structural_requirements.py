"""The ``l9.structural-requirements-ir/v1`` document check gives the Foundation's verdicts (ADR-0018).

Every vendored fixture is the Foundation candidate's own file. Its reference suite accepts each
positive specimen and refuses each negative case under exactly the rule the case names, so agreeing
with the names is agreeing with the reference validator.
"""

from __future__ import annotations

import copy
import json

import pytest
import structural_requirements_support as support
import yaml

from l9_semantic_compiler.engine.canonical import digest
from l9_semantic_compiler.engine.errors import InvalidSpec, UnknownSemanticOperator
from l9_semantic_compiler.passes import structural_requirements as checked
from l9_semantic_compiler.passes.enforcing_json_schema import (
    enforced_constraints,
    lower_structural_requirements,
)
from l9_semantic_compiler.passes.structural_requirements import (
    document_violations,
    pattern_problem,
    require_document,
    require_implemented_grammar,
    structural_requirements_digest,
)

_BLOBS = {
    "contracts.yaml": "786fd5603fdd221bc2d0b1cc2592a9be81cb05f4",
    "json_schema_2020_12_v2.binding.yaml": "48abc750ef10d2dc5c758f2d1c77125278845ac8",
    "structural_requirements_ir.schema.yaml": "64c11895883a590fbf67d74581bb9b4f0e287820",
    "negative/parcel_manifest.negatives.yaml": "ba5dbda2afaf638457a5b7e21e6ea0a297f51a76",
    "negative/references.negatives.yaml": "4ea1c24c035dec9b92f378d3876df65f25b9c753",
    "negative/text.negatives.yaml": "88f565c32b65ce04b7e047290271c0bb20c66f3f",
    "positive/notice_target.yaml": "151ed5c6c3ba3cac06754323e8eb6900b121b701",
    "positive/outline.yaml": "c5da5e8548416c00e7dd7c1ba6b65b6b5b68029c",
    "positive/parcel_manifest.yaml": "2ee3cd128e0b871e8a1744ed0c98bd054f649c72",
    "positive/reading_series.yaml": "292b19e4e6a3c1e597ed9b1ad552a7f3d19314fb",
    "rendering/notice_target.schema.json": "0ea75ff2e63c179c260d00f04a5946affc2d8444",
}


@pytest.fixture(scope="module")
def schema() -> dict:
    return yaml.safe_load(support.SCHEMA_PATH.read_text())


def _cases() -> list:
    cases = []
    for path in sorted((support.FIXTURES / "negative").glob("*.yaml")):
        group = yaml.safe_load(path.read_text())
        for case in group["cases"]:
            if "text" in case:
                continue  # judged as text, before a document exists: _text_cases
            document = case.get("document", group["document"])
            cases.append(pytest.param(document, case, id=case["id"]))
    return cases


def _text_cases() -> list:
    path = support.FIXTURES / "negative/text.negatives.yaml"
    return [
        pytest.param(case, id=case["id"])
        for case in yaml.safe_load(path.read_text())["cases"]
    ]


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
        for path in support.FIXTURES.rglob("*.*")
    }
    assert found == _BLOBS
    # The admitted catalog holds the carried @2 (v3.63.0; its bytes are those of v3.67.0).
    assert support.git_blob(support.candidate_catalog()) == (
        "aaf3167ace1351e204aefafa20e81d6bfdd35e0e"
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


@pytest.mark.parametrize("case", _text_cases())
def test_a_text_with_two_readings_is_refused_before_it_is_a_document(case):
    path = support.FIXTURES / "positive/parcel_manifest.yaml"
    raw = path.read_bytes()
    old, new = case["text"]["replace"].encode(), case["text"]["by"].encode()
    assert raw.count(old) >= 1
    with pytest.raises(InvalidSpec) as refused:
        checked.read_document("case", raw.replace(old, new, 1))
    (entry,) = refused.value.diagnostics["violations"]
    assert entry["rule"] == case["violates"]
    assert case["names"] in entry["message"]


def test_a_byte_order_mark_and_json_are_read_as_the_candidate_states():
    raw = (support.FIXTURES / "positive/parcel_manifest.yaml").read_bytes()
    with pytest.raises(InvalidSpec) as refused:
        checked.read_document("case", b"\xef\xbb\xbf" + raw)
    assert "byte order mark" in str(refused.value.diagnostics)
    document = support.specimen("parcel_manifest")
    as_json = json.dumps(document).encode()
    assert checked.read_document("case.json", as_json) == document
    twice = as_json.replace(b'{"schema"', b'{"schema": "x", "schema"', 1)
    with pytest.raises(InvalidSpec) as refused:
        checked.read_document("case.json", twice)
    (entry,) = refused.value.diagnostics["violations"]
    assert "stated twice" in entry["message"]


def test_the_rendering_is_the_one_the_foundation_recorded():
    """rendering/notice_target.schema.json is the Foundation's own rendering of its specimen."""
    binding = yaml.safe_load(support.BINDING_PATH.read_text())[0]
    found = lower_structural_requirements(support.specimen("notice_target"), binding)
    recorded = support.FIXTURES / "rendering/notice_target.schema.json"
    assert found == json.loads(recorded.read_text())


def test_a_bound_is_observed_by_its_value_and_not_by_how_it_is_written():
    binding = yaml.safe_load(support.BINDING_PATH.read_text())[0]
    written = {"type": "integer", "minimum": 5.0, "maximum": 9}
    same = {"type": "integer", "minimum": 5, "maximum": 9}
    other = {"type": "integer", "minimum": 5.5, "maximum": 9}
    assert enforced_constraints(written, binding) == enforced_constraints(same, binding)
    assert enforced_constraints(other, binding) != enforced_constraints(same, binding)
    assert enforced_constraints({"const": True}, binding) == {"const": True}


def test_every_rule_of_the_candidate_schema_has_a_falsifying_case(schema):
    covered = {case.values[1]["violates"] for case in _cases()}
    covered |= {case.values[0]["violates"] for case in _text_cases()}
    assert set(schema["semantic_rules"]) <= covered


def _reword(section: dict, name: str, old: str, new: str) -> None:
    assert old in section[name]
    section[name] = section[name].replace(old, new)


@pytest.mark.parametrize(
    ("part", "damage"),
    [
        (
            "grammar.constraints",
            lambda g: g["grammar"]["constraints"].update(multiple_of="x"),
        ),
        ("grammar.node_kinds", lambda g: g["grammar"]["node_kinds"].pop("not")),
        ("grammar.formats", lambda g: g["grammar"]["formats"].update(uuid="x")),
        (
            "grammar.semantic_types",
            lambda g: g["grammar"]["semantic_types"]["array"]["constraints"].pop(),
        ),
        ("semantic_rules", lambda g: g["semantic_rules"].append("a_new_rule")),
        ("unresolved_reasons", lambda g: g["unresolved_reasons"].pop("lexical_form")),
        # Every name stays; only what it means changes.
        (
            "grammar.node_kinds",
            lambda g: _reword(
                g["grammar"]["node_kinds"], "const", "equals", "does not equal"
            ),
        ),
        (
            "grammar.constraints",
            lambda g: _reword(
                g["grammar"]["constraints"],
                "minimum",
                "greater than or",
                "less than or",
            ),
        ),
        (
            "grammar.json_equality",
            lambda g: _reword(
                g["grammar"], "json_equality", "1 equals 1.0", "1 is not 1.0"
            ),
        ),
        (
            "pattern_dialect",
            lambda g: _reword(
                g["pattern_dialect"], "end_of_input", "never before", "also before"
            ),
        ),
        (
            "normalization",
            lambda g: _reword(
                g["normalization"], "rule", "sorts required", "keeps required"
            ),
        ),
        (
            "enforcement.max_depth",
            lambda g: _reword(g["enforcement"], "max_depth", "256", "64"),
        ),
        ("properties", lambda g: g["properties"]["unresolved"].update(min_items=1)),
        # The four texts of finding F-237-2, each accepted while only names were compared.
        (
            "grammar.constraints",
            lambda g: _reword(
                g["grammar"]["constraints"],
                "max_length",
                "Unicode code points",
                "UTF-8 bytes",
            ),
        ),
        (
            "grammar.node_kinds",
            lambda g: _reword(
                g["grammar"]["node_kinds"], "one_of", "exactly one", "an odd number of"
            ),
        ),
        (
            "normalization",
            lambda g: _reword(
                g["normalization"], "rule", "keeps a one_of", "flattens a one_of"
            ),
        ),
        (
            "enforcement.max_depth",
            lambda g: _reword(g["enforcement"], "max_depth", "256 levels", "4 levels"),
        ),
        # A section this compiler has never read is not skipped.
        ("grammar.dependencies", lambda g: g["grammar"].update(dependencies="x")),
        ("units", lambda g: g.update(units="x")),
    ],
)
def test_a_grammar_this_compiler_does_not_implement_is_refused(schema, part, damage):
    require_implemented_grammar(schema)
    other = copy.deepcopy(schema)
    damage(other)
    with pytest.raises(UnknownSemanticOperator) as refusal:
        require_implemented_grammar(other)
    assert refusal.value.diagnostics["differing_parts"] == [part]


def test_a_section_that_decides_nothing_here_may_change(schema):
    other = copy.deepcopy(schema)
    other["purpose"] = "Said in other words."
    other["enforcement"]["semantic_rules"] = "a-solver/v1"
    require_implemented_grammar(other)


def test_the_tables_are_the_pinned_grammar(schema):
    """The pins fix the text; this fixes that the tables of the check are that text's names."""
    grammar = schema["grammar"]
    types = grammar["semantic_types"]
    assert {t: tuple(e["constraints"]) for t, e in types.items()} == (
        checked.TYPE_CONSTRAINTS
    )
    stated = {t: tuple(e.get("always_stated", ())) for t, e in types.items()}
    assert {t: names for t, names in stated.items() if names} == checked.ALWAYS_STATED
    assert set(grammar["node_kinds"]) == set(checked.NODE_KINDS)
    assert set(grammar["constraints"]) == {
        name for names in checked.TYPE_CONSTRAINTS.values() for name in names
    }
    assert set(grammar["formats"]) == set(checked.FORMATS)
    assert set(schema["unresolved_reasons"]) == set(checked.UNRESOLVED_REASONS)
    rules = {v for name, v in vars(checked).items() if name.startswith("R_")}
    assert set(schema["semantic_rules"]) == rules
    assert (
        f"deeper than {checked.MAX_DEPTH} levels" in schema["enforcement"]["max_depth"]
    )
    assert f"more than {checked.MAX_NODES} " in schema["enforcement"]["max_nodes"]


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


# --- places where Python's own reading is wider than the text -----------------------------------


@pytest.mark.parametrize("where", ["source", "supporting"])
@pytest.mark.parametrize("field", ["revision", "digest"])
def test_a_coordinate_is_matched_to_the_very_end(schema, where, field):
    """``$`` in Python also matches before a final line feed, so the digest passed with one."""
    document = support.specimen("parcel_manifest")
    contract = document["contract"]
    if where == "supporting":
        contract["supporting"] = [dict(contract["source"])]
    source = contract["source"] if where == "source" else contract["supporting"][0]
    source[field] += "\n"
    document[support.DIGEST] = structural_requirements_digest(document)
    (violation,) = document_violations(document, schema)
    assert violation[0].startswith("contract_source_names_artifact_locator")
    assert violation[1].endswith(field)


@pytest.mark.parametrize(
    "pattern", ["[!-&&]", "[!-||]", "[~-~~]", "[%-&&]", r"[a\||]", "[&&]", "[a-c--]"]
)
def test_a_class_holds_none_of_the_four_pairs_anywhere(pattern):
    """The text excludes the pairs; the check looked only where a member begins."""
    assert checked.pattern_problem(pattern) is not None


@pytest.mark.parametrize("pattern", ["[!-&a&]", r"[a\-\-]", "[a&b|c~d-]", "[^|a|]"])
def test_a_class_without_a_pair_is_in_the_dialect(pattern):
    assert checked.pattern_problem(pattern) is None


@pytest.mark.parametrize("suffix", [".yaml", ".json"])
def test_the_key_a_document_states_twice_is_named(suffix):
    text = b'{"root": {"phase": 1, "phase": 2}}'
    with pytest.raises(InvalidSpec) as refusal:
        checked.read_document(f"document{suffix}", text)
    (entry,) = refusal.value.diagnostics["violations"]
    assert (entry["rule"], entry["message"]) == (
        checked.R_TEXT,
        "key 'phase' is stated twice",
    )
