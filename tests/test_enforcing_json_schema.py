"""``l9.binding/json-schema-2020-12@2``: what the rendered schema enforces, and what is noticed (ADR-0018)."""

from __future__ import annotations

import copy
import json
from collections import Counter

import pytest
import structural_requirements_support as support
import yaml
from jsonschema import Draft202012Validator

from l9_semantic_compiler.engine.errors import (
    InvalidTargetBinding,
    LoweringUnavailable,
    SemanticDivergence,
    StructuralValidationFailed,
    TargetObservationFailed,
)
from l9_semantic_compiler.engine.models import ArtifactPlan, ArtifactSpec
from l9_semantic_compiler.passes import enforcement_witness
from l9_semantic_compiler.passes import enforcing_json_schema as enforcing
from l9_semantic_compiler.passes.enforcement_witness import witness_enforcement
from l9_semantic_compiler.passes.equivalence import compare_observations
from l9_semantic_compiler.passes.observe import (
    ENFORCING_BINDING_ABSENT,
    project_artifact_plan,
)
from l9_semantic_compiler.passes.structural import structurally_validate
from l9_semantic_compiler.passes.structural_requirements import (
    structural_requirements_digest,
)

BINDING = yaml.safe_load(support.BINDING_PATH.read_text())[0]
SCHEMA = yaml.safe_load(support.SCHEMA_PATH.read_text())


def complete(name: str) -> dict:
    """A specimen whose unresolved entries are taken out, so that it can be rendered."""
    document = support.specimen(name)
    document["unresolved"] = []
    document[support.DIGEST] = structural_requirements_digest(document)
    return document


def _plan(content: bytes) -> ArtifactPlan:
    spec = ArtifactSpec(
        "schema",
        "contract.schema.json",
        enforcing.ENFORCING_JSON_SCHEMA_TARGET,
        "d",
        content,
    )
    return ArtifactPlan("l9.artifact-plan/v1", (spec,))


def _verify(document: dict, schema: dict, *, binding: dict | None = BINDING) -> dict:
    """The engine's comparison: a fresh rendering of the source against the observed keywords."""
    fresh = enforcing.lower_structural_requirements(document, BINDING)
    expected = {"schema": enforcing.enforced_constraints(fresh, BINDING)}
    observed = project_artifact_plan(
        _plan(support.as_bytes(schema)), enforcing_binding=binding
    )
    return compare_observations({"$artifact_expectations": expected}, observed)


# --- rendering ---------------------------------------------------------------------------------


def test_the_specimens_use_every_construct_the_binding_maps():
    keywords = {
        keyword
        for name in support.SPECIMENS
        for _, node in support.schema_nodes(
            enforcing.lower_structural_requirements(complete(name), BINDING)
        )
        for keyword in node
    }
    assert set(BINDING["maps"].values()) <= keywords
    grammar = SCHEMA["grammar"]
    kinds = set(grammar["node_kinds"]) - {"type"}
    assert set(BINDING["maps"]) == {
        *(set(grammar["constraints"]) | kinds),
        *("then", "else", "definitions"),
    }


@pytest.mark.parametrize("name", support.SPECIMENS)
def test_a_rendering_states_keywords_only(name):
    document = complete(name)
    rendered = enforcing.lower_structural_requirements(document, BINDING)
    allowed = {
        *BINDING["maps"].values(),
        *(k for entry in BINDING["semantic_type_map"].values() for k in entry),
    }
    for path, node in support.schema_nodes(rendered):
        extra = set(node) - allowed
        assert extra == (set() if path else {"$schema", "$id", "$comment"})
    assert rendered["$comment"] == f"{support.BINDING} {document[support.DIGEST]}"
    assert rendered["$id"] == document["contract"]["ref"]
    assert "format" not in json.dumps(rendered)
    assert _verify(document, rendered)["result"] == "PASS"


def test_one_source_has_one_rendering_whatever_its_order():
    document = complete("parcel_manifest")
    other = {key: document[key] for key in reversed(list(document))}
    other["root"] = {"all_of": list(reversed(document["root"]["all_of"]))}
    first, second = (
        enforcing.render_enforcing_json_schema(
            enforcing.lower_structural_requirements(source, BINDING)
        )
        for source in (document, other)
    )
    assert first == second


def test_an_end_of_input_anchor_refuses_a_final_line_feed():
    assert enforcing.render_pattern(r"^[$a]\$$") == r"^[$a]\$(?![\s\S])"
    rendered = enforcing.lower_structural_requirements(
        complete("parcel_manifest"), BINDING
    )
    schema = {"$ref": "#/$defs/x", "$defs": {"x": rendered["allOf"][0]}}
    seal = schema["$defs"]["x"]["properties"]["seal"]
    judge = Draft202012Validator(seal)
    assert judge.is_valid("A" * 12)
    assert not judge.is_valid("A" * 12 + "\n")


def test_a_relative_contract_ref_is_not_made_an_id():
    document = complete("outline")
    document["contract"]["ref"] = "example.contract/outline@1"
    assert "$id" not in enforcing.lower_structural_requirements(document, BINDING)


@pytest.mark.parametrize("name", ["outline", "reading_series"])
def test_an_unresolved_source_is_refused_and_every_entry_is_named(name):
    document = support.specimen(name)
    with pytest.raises(LoweringUnavailable) as refusal:
        enforcing.lower_structural_requirements(document, BINDING)
    assert refusal.value.diagnostics["unresolved"] == document["unresolved"]


@pytest.mark.parametrize(
    ("field", "damage"),
    [
        ("maps", lambda b: b["maps"].pop("unique_items")),
        ("maps", lambda b: b["maps"].update(multiple_of="multipleOf")),
        ("format_map", lambda b: b["format_map"].clear()),
        ("semantic_type_map", lambda b: b["semantic_type_map"].pop("null")),
        ("successor_of", lambda b: b.pop("successor_of")),
        ("schema_ref", lambda b: b.update(schema_ref="l9.schema/law-ir@1")),
        ("value_rendering", lambda b: b["value_rendering"].update(pattern="$")),
        # The rendered keywords would be the same; what the entry says of them is not.
        ("observation", lambda b: b["observation"]["ignored"].append("minLength")),
        ("rules", lambda b: b["rules"].pop()),
        ("document", lambda b: b["document"].update(order="Any order.")),
        ("exceptions", lambda b: b.update(exceptions=["x"])),
    ],
)
def test_a_binding_this_compiler_does_not_render_is_refused(field, damage):
    enforcing.require_enforcing_binding(BINDING)
    other = copy.deepcopy(BINDING)
    damage(other)
    with pytest.raises(InvalidTargetBinding) as refusal:
        enforcing.require_enforcing_binding(other)
    assert refusal.value.diagnostics["differing_parts"] == [field]


# --- structure and observation -----------------------------------------------------------------


@pytest.mark.parametrize(
    "content",
    [
        b"[]",
        b"{}",
        b'{"$schema": "https://json-schema.org/draft/2020-12/schema", "minLength": -1}',
        b'{"$schema": "https://json-schema.org/draft/2020-12/schema", "$ref": "urn:other"}',
        b'{"$schema": "https://json-schema.org/draft/2020-12/schema", "$ref": "#/$defs/x"}',
        # The second minLength wins in one reader and the first in another.
        b'{"$schema": "https://json-schema.org/draft/2020-12/schema", "minLength": 9, "minLength": 0}',
    ],
)
def test_a_schema_that_is_not_valid_and_local_is_refused(content):
    with pytest.raises(StructuralValidationFailed):
        structurally_validate(_plan(content))
    with pytest.raises(TargetObservationFailed):
        project_artifact_plan(_plan(content), enforcing_binding=BINDING)


def test_annotations_are_ignored_and_property_names_are_not_keywords():
    document = complete("outline")
    named = {"type": "object", "additional_properties": False, "required": ["title"]}
    named["properties"] = {"title": {"type": "string"}, "$comment": {"type": "null"}}
    document["definitions"]["leaf"] = named
    rendered = enforcing.lower_structural_requirements(document, BINDING)
    annotated = copy.deepcopy(rendered)
    annotated["description"] = annotated["$comment"] = "says something else"
    annotated["$defs"]["leaf"] |= {"title": "Leaf", "default": {}, "examples": [1]}
    assert _verify(document, annotated)["result"] == "PASS"
    del annotated["$defs"]["leaf"]["properties"]["title"]
    with pytest.raises(SemanticDivergence):
        _verify(document, annotated)


def test_without_the_binding_the_observation_is_undecided():
    document = complete("outline")
    rendered = enforcing.lower_structural_requirements(document, BINDING)
    report = _verify(document, rendered, binding=None)
    assert report["result"] == "UNRESOLVED"
    assert report["skipped_artifacts"][0]["reason"] == ENFORCING_BINDING_ABSENT


# --- falsification -----------------------------------------------------------------------------


def test_intact_source_metadata_does_not_hide_a_weakened_schema():
    """The reported attack: the source copy and the digest stay, the constraints go."""
    document = complete("parcel_manifest")
    rendered = enforcing.lower_structural_requirements(document, BINDING)
    hollow = {k: rendered[k] for k in ("$schema", "$id", "$comment")}
    hollow |= {"type": "object", "x-l9-source": document}
    Draft202012Validator.check_schema(hollow)
    with pytest.raises(SemanticDivergence):
        _verify(document, hollow)
    # Beside every enforcing keyword the copy is still an unmapped keyword.
    with pytest.raises(SemanticDivergence) as refusal:
        _verify(document, {**rendered, "x-l9-source": document})
    assert refusal.value.first_divergence["path"] == "$.x-l9-source"


def sweep_damaged_schemas(name: str) -> None:
    """Every damaged rendering of one specimen diverges, unless its meaning is unchanged."""
    document = complete(name)
    rendered = enforcing.lower_structural_requirements(document, BINDING)
    seen: Counter = Counter()
    neutral: set[str] = set()
    for kind, keyword, schema in support.damaged(rendered):
        for identity in ("$schema", "$id", "$comment"):
            assert schema[identity] == rendered[identity]
        try:
            _verify(document, schema)
        except SemanticDivergence as exc:
            assert exc.first_divergence["path"].startswith("$")
            seen[kind, keyword] += 1
        else:
            # Only taking out a keyword that 2020-12 defaults to the same meaning passes.
            assert kind == "delete"
            assert keyword in ("additionalProperties", "properties", "required")
            fresh = enforcing.enforced_constraints(rendered, BINDING)
            assert enforcing.enforced_constraints(schema, BINDING) == fresh
            neutral.add(keyword)
    kinds = Counter(kind for kind, _ in seen)
    assert min(kinds.values()) >= 5, kinds
    used = {k for _, node in support.schema_nodes(rendered) for k in node}
    used -= {"$schema", "$id", "$comment", "$defs"}
    assert {k for kind, k in seen if kind == "delete"} | neutral == used
    assert {k for kind, k in seen if kind == "weaken"} | neutral == used


def test_every_deleted_weakened_or_added_keyword_diverges():
    """One specimen here; the others are swept in ``test_enforcing_json_schema_sweep.py``."""
    sweep_damaged_schemas("outline")


# --- the producer self-check -------------------------------------------------------------------


def check(document: dict, schema: dict, binding: dict = BINDING) -> dict:
    return witness_enforcement(document, support.as_bytes(schema), binding)


def test_the_self_check_witnesses_every_construct_of_a_complete_contract():
    document = complete("parcel_manifest")
    rendered = enforcing.lower_structural_requirements(document, BINDING)
    report = check(document, rendered)
    assert report["role"] == "producer_self_check"
    assert report["independent_conformance"] == "not_claimed"
    assert report["result"] == "PASS"
    assert report["not_witnessed"] == []
    assert report["witnessed"] == {"in_document": 73, "at_shape": 5, "alone": 1}
    # What the grammar itself lets through is named, not counted as enforced.
    assert "$.root.all_of[1].when additional_properties" in report["constrains_nothing"]
    assert check(document, rendered) == report


def test_a_construct_without_a_deciding_instance_is_not_called_proven():
    """The two alternatives exclude each other, so "exactly one" and "at least one" agree."""
    document = complete("outline")
    rendered = enforcing.lower_structural_requirements(document, BINDING)
    report = check(document, rendered)
    assert report["result"] == "INCOMPLETE"
    assert report["not_witnessed"] == [
        {
            "construct": "$.definitions.node one_of exclusivity",
            "reason": "no_deciding_instance",
        }
    ]


@pytest.mark.parametrize(
    ("construct", "keyword"),
    [("max_length", "maxItems"), ("exclusive_minimum", "minimum")],
)
def test_the_self_check_catches_a_fault_both_renderings_share(construct, keyword):
    """A wrong map reaches the rendering and the reference alike, so equality cannot see it."""
    binding = copy.deepcopy(BINDING)
    binding["maps"][construct] = keyword
    document = complete("parcel_manifest")
    rendered = enforcing.lower_structural_requirements(document, binding)
    with pytest.raises(SemanticDivergence) as refusal:
        check(document, rendered, binding)
    assert refusal.value.first_divergence["kind"] == "enforcement_mismatch"


def test_the_self_check_judges_by_the_document_not_by_its_normal_form(monkeypatch):
    """The rendering, its reference and the constructs all start from the normal form."""
    real = enforcing.normal_form

    def lossy(document: dict) -> dict:
        out = real(document)
        out["root"] = {"all_of": out["root"]["all_of"][:1]}
        return out

    monkeypatch.setattr(enforcing, "normal_form", lossy)
    monkeypatch.setattr(enforcement_witness, "normal_form", lossy)
    document = complete("parcel_manifest")
    rendered = enforcing.lower_structural_requirements(document, BINDING)
    assert _verify(document, rendered)["result"] == "PASS"
    with pytest.raises(SemanticDivergence) as refusal:
        check(document, rendered)
    assert refusal.value.first_divergence["kind"] == "normal_form_mismatch"


def test_the_self_check_reads_patterns_apart_from_the_renderer(monkeypatch):
    """A renderer that leaves ``$`` as it is accepts a final line feed; equality cannot see it."""
    monkeypatch.setattr(enforcing, "render_pattern", lambda text: text)
    document = complete("parcel_manifest")
    rendered = enforcing.lower_structural_requirements(document, BINDING)
    assert _verify(document, rendered)["result"] == "PASS"
    with pytest.raises(SemanticDivergence) as refusal:
        check(document, rendered)
    assert refusal.value.first_divergence["instance"] is not None


# --- the self-check's work is bounded (all cases: tests/test_json_schema_2_bounds.py) ----------


def test_an_instance_past_the_size_bound_is_never_built():
    """``min_items: 1000000000`` ended in INTERNAL_FAILURE."""
    document = support.specimen("parcel_manifest")
    document["root"] = {"type": "array", "items": {"type": "null"}, "min_items": 10**9}
    document["definitions"] = {}
    report = check(document, enforcing.lower_structural_requirements(document, BINDING))
    assert report["result"] == "INCOMPLETE"
    assert report["not_witnessed"] == [
        {"construct": "$.root min_items", "reason": "instance_over_size_bound"}
    ]
    assert report["work_budget"]["spent"] < report["work_budget"]["steps"] // 100


def test_an_unreachable_construct_is_still_covered_by_the_keyword_comparison():
    document = support.specimen("parcel_manifest")
    items = {"type": "array", "items": {"type": "null"}, "min_items": 10**9}
    document["root"], document["definitions"] = items, {}
    rendered = enforcing.lower_structural_requirements(document, BINDING)
    for change in ({"minItems": 10**9 - 1}, {"minItems": 0}):
        with pytest.raises(SemanticDivergence):
            _verify(document, {**rendered, **change})


def test_the_report_does_not_depend_on_what_was_checked_before():
    """The work is counted, not timed, and a cached match costs what the first one did."""
    document = complete("parcel_manifest")
    rendered = enforcing.lower_structural_requirements(document, BINDING)
    first = check(document, rendered)
    other = complete("outline")
    check(other, enforcing.lower_structural_requirements(other, BINDING))
    assert check(document, rendered) == first


def test_a_shape_rendered_as_true_is_a_divergence():
    """It used to end in a raw ``TypeError`` when no instance showed it first."""
    document = complete("parcel_manifest")
    document["root"] = {
        "type": "object",
        "properties": {"f0": {"type": "null"}, "f1": {"type": "integer"}},
        "required": [],
        "additional_properties": False,
    }
    document["definitions"] = {}
    rendered = enforcing.lower_structural_requirements(document, BINDING)
    rendered["properties"]["f1"] = True
    with pytest.raises(SemanticDivergence, match="states nothing at"):
        check(document, rendered)


# --- reading a schema back -----------------------------------------------------------------------


@pytest.mark.parametrize("levels", [0, 1, 15, 16, 17, 40, 250])
@pytest.mark.parametrize(
    "holds_a_schema",
    [
        *(
            lambda s, k=k: {k: s}
            for k in ("items", "additionalProperties", "propertyNames", "not")
        ),
        lambda s: {"if": s, "then": {}, "else": {}},
        lambda s: {"if": {}, "then": s},
        lambda s: {"if": {}, "else": s},
        lambda s: {"properties": {"a": {}, "b": s}},
        *(lambda s, k=k: {k: [{}, s]} for k in ("allOf", "anyOf", "oneOf")),
    ],
)
def test_a_broken_schema_is_found_at_any_depth(holds_a_schema, levels):
    """A deep schema is judged in layers; the layers must hide nothing."""

    def content(leaf: dict) -> bytes:
        for _ in range(levels):
            leaf = holds_a_schema(leaf)
        return json.dumps({**leaf, "$schema": BINDING["schema_uri"]}).encode()

    assert enforcing.parse_enforcing_schema(content({"minLength": 1}))
    with pytest.raises(ValueError, match="violates the 2020-12 meta-schema"):
        enforcing.parse_enforcing_schema(content({"minLength": -1}))


def test_a_definition_is_judged_too_and_a_long_schema_is_read():
    schema = {"$schema": BINDING["schema_uri"], "$defs": {"a": {"minLength": -1}}}
    with pytest.raises(ValueError, match="violates the 2020-12 meta-schema"):
        enforcing.parse_enforcing_schema(json.dumps(schema).encode())
    schema["$defs"]["a"]["minLength"] = 1
    # The rendering of a valid document can pass the byte limit of a catalog.
    content = json.dumps(schema).encode() + b" " * (5 * 2**20)
    assert enforcing.parse_enforcing_schema(content) == schema


@pytest.mark.parametrize(
    "text",
    ['{"minLength": 1, "minLength": 2}', '{"minimum": NaN}', '{"minimum": -Infinity}'],
)
def test_text_that_two_readers_read_differently_is_no_schema(text):
    content = text.replace("{", '{"$schema": "%s", ' % BINDING["schema_uri"], 1)
    with pytest.raises(ValueError, match="repeated|not JSON"):
        enforcing.parse_enforcing_schema(content.encode())
