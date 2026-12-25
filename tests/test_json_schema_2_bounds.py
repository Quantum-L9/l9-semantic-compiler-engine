"""The bounds of ``l9.binding/json-schema-2020-12@2``: depth, size and the work of the check (ADR-0018).

A valid document may state any bound, any pattern of the dialect and 256 levels. All of them compile,
from any caller, and what the self-check cannot reach within its budget is named with a reason.
"""

from __future__ import annotations

import itertools
import json
import signal
from pathlib import Path

import pytest
import structural_requirements_support as support
import yaml

from l9_semantic_compiler.cli import main
from l9_semantic_compiler.engine.compiler import CompilationRequest, SemanticCompiler
from l9_semantic_compiler.engine.errors import SemanticDivergence
from l9_semantic_compiler.engine.models import (
    ArtifactPlan,
    ArtifactSpec,
    CompilationFailure,
)
from l9_semantic_compiler.engine.registry import SemanticRegistry
from l9_semantic_compiler.engine.structural_candidate import structural_candidate
from l9_semantic_compiler.passes import enforcement_witness
from l9_semantic_compiler.passes import enforcing_json_schema as enforcing
from l9_semantic_compiler.passes.enforcement_witness import witness_enforcement
from l9_semantic_compiler.passes.equivalence import compare_observations
from l9_semantic_compiler.passes.observe import project_artifact_plan
from l9_semantic_compiler.passes.structural_requirements import (
    document_violations,
    structural_requirements_digest,
)

BINDING = yaml.safe_load(support.BINDING_PATH.read_text())[0]
SCHEMA = yaml.safe_load(support.SCHEMA_PATH.read_text())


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


def check(document: dict, schema: dict) -> dict:
    return witness_enforcement(document, support.as_bytes(schema), BINDING)


# --- the self-check's work is bounded ----------------------------------------------------------

_HUGE = 10**9
_TEXT = {"type": "string"}
_REASONS = {
    "no_deciding_instance",
    "instance_over_size_bound",
    "work_budget_spent",
    "pattern_work_unbounded",
    "nesting_over_validator_depth",
}


def _fields(count: int) -> dict:
    bounded = {"type": "integer", "minimum": 0, "maximum": 9}
    names = [f"f{index}" for index in range(count)]
    return {
        "type": "object",
        "additional_properties": False,
        "required": names,
        "properties": dict.fromkeys(names, bounded),
    }


def _nested_not(levels: int) -> dict:
    shape: dict = {"type": "integer"}
    for _ in range(levels):
        shape = {"not": shape}
    return shape


_EXPENSIVE = {
    "min_items": {"type": "array", "items": _TEXT, "min_items": _HUGE},
    "largest min_items": {"type": "array", "items": _TEXT, "min_items": 2**53 - 1},
    "unique items": {
        "type": "array",
        "items": _fields(3),
        "unique_items": True,
        "max_items": _HUGE,
    },
    "many unique items": {
        "type": "array",
        "items": _fields(3),
        "unique_items": True,
        "min_items": 9_000,
    },
    "min_length": {"type": "string", "min_length": _HUGE},
    "min_length and pattern": {**_TEXT, "min_length": _HUGE, "pattern": "^a+$"},
    "min_properties": {
        "type": "object",
        "properties": {},
        "required": [],
        "additional_properties": {"type": "null"},
        "min_properties": _HUGE,
    },
    "long texts in long lists": {
        "type": "array",
        "items": {"type": "string", "min_length": 12_000},
        "min_items": 11_000,
    },
    "200 bounded fields": _fields(200),
    "2000 bounded fields": _fields(2_000),
    "nested loops": {**_TEXT, "max_length": 60, "pattern": "^(?:a+)+$"},
    "ambiguous alternatives": {**_TEXT, "max_length": 60, "pattern": "^(?:a|a)*b$"},
    "words in a counted group": {**_TEXT, "pattern": "^(?:[a-z]+ ?){30,}$"},
    "loop in a counted group": {**_TEXT, "pattern": "^(?:[a-z]+){25}$"},
    "six loops": {**_TEXT, "max_length": 900, "pattern": "^a*a*a*a*a*a*b$"},
    "nested counts": {**_TEXT, "pattern": "^(?:a{60000}){60000}$"},
    "80 negations": _nested_not(80),
    "40 alternatives": {
        "one_of": [{**_fields(2), "min_properties": n} for n in range(1, 41)]
    },
    "enum of 40000 literals": {"enum": list(range(40_000))},
}


@pytest.fixture
def stopped_after_a_minute():
    """These documents used to run for minutes or for ever; a regression must not hang the suite."""

    def stop(*_: object) -> None:
        raise TimeoutError("the self-check is not bounded")

    before = signal.signal(signal.SIGALRM, stop)
    signal.alarm(60)
    yield
    signal.alarm(0)
    signal.signal(signal.SIGALRM, before)


@pytest.mark.parametrize("name", list(_EXPENSIVE))
def test_a_valid_document_never_outgrows_the_self_check(
    stopped_after_a_minute, monkeypatch, name
):
    """A bound is any interoperable integer and a pattern any dialect text: all are compiled."""
    support.small_budget(monkeypatch)
    document = support.specimen("parcel_manifest")
    document["root"], document["definitions"] = _EXPENSIVE[name], {}
    document[support.DIGEST] = structural_requirements_digest(document)
    assert document_violations(document, SCHEMA) == []
    rendered = enforcing.lower_structural_requirements(document, BINDING)
    assert _verify(document, rendered)["result"] == "PASS"
    report = check(document, rendered)
    budget = report["work_budget"]
    assert 0 < budget["spent"] <= budget["steps"] + budget["steps_per_construct"]
    assert report["result"] == ("INCOMPLETE" if report["not_witnessed"] else "PASS")
    assert {entry["reason"] for entry in report["not_witnessed"]} <= _REASONS


@pytest.mark.parametrize(
    ("name", "construct", "reason"),
    [
        ("min_items", "$.root min_items", "instance_over_size_bound"),
        ("min_length", "$.root min_length", "instance_over_size_bound"),
        ("nested loops", "$.root pattern", None),
        ("words in a counted group", "$.root pattern", None),
        ("loop in a counted group", "$.root pattern", "work_budget_spent"),
        ("2000 bounded fields", "$.root required[f1999]", "work_budget_spent"),
    ],
)
def test_what_the_budget_does_not_reach_is_named_with_its_reason(
    stopped_after_a_minute, monkeypatch, name, construct, reason
):
    support.small_budget(monkeypatch)
    document = support.specimen("parcel_manifest")
    document["root"], document["definitions"] = _EXPENSIVE[name], {}
    report = check(document, enforcing.lower_structural_requirements(document, BINDING))
    found = {e["construct"]: e["reason"] for e in report["not_witnessed"]}
    assert found.get(construct) == reason


def test_a_wide_object_is_witnessed_field_by_field():
    """200 bounded fields took 23 s and left 1121 constructs open."""
    document = support.specimen("parcel_manifest")
    document["root"], document["definitions"] = _fields(200), {}
    report = check(document, enforcing.lower_structural_requirements(document, BINDING))
    assert report["not_witnessed"] == []
    assert sum(report["witnessed"].values()) == 200 * 6 + 2


def _texts(count: int, required: int) -> dict:
    names = [f"f{index}" for index in range(count)]
    return {
        "type": "object",
        "additional_properties": False,
        "required": names[:required],
        "properties": dict.fromkeys(names, {"type": "string"}),
    }


def _of(root: dict, definitions: dict) -> tuple[dict, dict]:
    document = support.specimen("parcel_manifest")
    document["root"], document["definitions"] = root, definitions
    return document, enforcing.lower_structural_requirements(document, BINDING)


def test_a_required_name_both_renderings_lose_is_refused_on_80_fields():
    """The audited case: 111 constructs were judged, 251 were not, and the loss passed."""
    document, rendered = _of(_texts(80, 40), {})
    whole = check(document, rendered)
    assert (whole["result"], whole["not_witnessed"]) == ("PASS", [])
    assert whole["coverage"] == {
        "constructs": 202,
        "witnessed": 202,
        "whole_contract": True,
    }
    for name in rendered["required"]:
        required = [other for other in rendered["required"] if other != name]
        with pytest.raises(SemanticDivergence):
            check(document, {**rendered, "required": required})


def test_a_required_name_lost_in_a_definition_or_a_wide_object_is_refused():
    text = {"type": "string", "min_length": 1, "max_length": 64}
    fields = [f"f{index}" for index in range(12)]
    part = {**_texts(12, 12), "properties": dict.fromkeys(fields, text)}
    names = [f"d{index}" for index in range(20)]
    root = {
        **_texts(0, 0),
        "required": names,
        "properties": {name: {"definition": name} for name in names},
    }
    document, rendered = _of(root, dict.fromkeys(names, part))
    assert check(document, rendered)["not_witnessed"] == []
    rendered["$defs"]["d13"] = {**rendered["$defs"]["d13"], "required": fields[1:]}
    with pytest.raises(SemanticDivergence):
        check(document, rendered)

    document, rendered = _of(_texts(300, 150), {})
    assert check(document, rendered)["coverage"]["whole_contract"]
    rendered["required"].remove("f149")
    with pytest.raises(SemanticDivergence):
        check(document, rendered)


def test_a_report_that_leaves_constructs_open_says_so(monkeypatch):
    support.small_budget(monkeypatch)
    report = check(*_of(_fields(2_000), {}))
    coverage = report["coverage"]
    assert coverage["whole_contract"] is False
    assert coverage["constructs"] == 2_000 * 6 + 2
    assert coverage["constructs"] - coverage["witnessed"] == len(
        report["not_witnessed"]
    )


def test_the_matching_walk_agrees_with_the_matcher_it_measures():
    """The count bounds the work of ``re`` only if the walk explores what ``re`` explores."""
    pieces = [
        "a",
        "b",
        "[ab]",
        "(?:a|b)",
        "(?:a|)",
        "(?=a)",
        "(?!b)",
        "(?:(?:a?b){0,3})",
    ]
    counts = ["", "*", "+?", "{2}", "{1,3}"]
    atoms = [
        p + c for p in pieces for c in (counts if p[:3] not in ("(?=", "(?!") else [""])
    ]
    texts = ["", "a", "ab", "ba", "aabb", "abab", "a\n"]
    for left, right in itertools.product(atoms, repeat=2):
        for pattern in (f"^{left}{right}$", f"{left}{right}"):
            group = enforcement_witness._parsed(pattern)
            judge = enforcement_witness._judge(pattern)
            for text in texts:
                walk = enforcement_witness._Matching(text)
                found = any(walk.walk(group, start) for start in range(len(text) + 1))
                assert found is (judge.search(text) is not None), (pattern, text)


@pytest.fixture(scope="module")
def store(tmp_path_factory) -> tuple[Path, str]:
    root = tmp_path_factory.mktemp("candidate-authority")
    return root, support.commit_candidate(root, support.candidate_files())


def _compile(store, request: dict):
    root, revision = store
    candidate = structural_candidate(
        gate=support.GATE, authority_root=root, candidate_revision=revision
    )
    return SemanticCompiler(structural_candidate=candidate).compile_outcome(
        CompilationRequest.from_dict(request), registry=SemanticRegistry()
    )


# --- a document as deep as the text allows --------------------------------------------------
_LEAF = {"type": "integer", "minimum": 0}
_NESTINGS = {
    "not": lambda inner: {"not": inner},
    "items": lambda inner: {"type": "array", "items": inner},
    # Two kinds in turn: a composition inside one of its own kind is flattened.
    "any_of": lambda inner: {
        "any_of": [{"all_of": [inner, {"not": {"const": 7}}]}, {"type": "null"}]
    },
    "one_of": lambda inner: {"one_of": [{"type": "null"}, inner]},
    "when": lambda inner: {"when": {"type": "null"}, "then": _LEAF, "else": inner},
    "properties": lambda inner: {
        "type": "object",
        "properties": {"n": inner},
        "required": ["n"],
        "additional_properties": False,
    },
    "property_names": lambda inner: {
        "type": "object",
        "properties": {},
        "required": [],
        "additional_properties": {"type": "null"},
        "property_names": {"any_of": [{"type": "string"}, inner]},
    },
}


def _levels(value) -> int:
    if not isinstance(value, (dict, list)):
        return 0
    children = value.values() if isinstance(value, dict) else value
    return 1 + max(map(_levels, children), default=0)


def _deepest(nesting: str, over: int = 0) -> dict:
    """A document of 256 levels, the maximum of the text, or of *over* levels more."""
    document = support.specimen("parcel_manifest")
    document["definitions"] = {}
    wrap, shape = _NESTINGS[nesting], _LEAF
    while 1 + _levels(wrap(shape)) <= 256 + over:
        shape = wrap(shape)
    while 1 + _levels(shape) < 256 + over:
        shape = {"not": shape}
    document["root"] = shape
    document[support.DIGEST] = structural_requirements_digest(document)
    return document


def _from_a_deep_caller(function, frames: int = 700):
    return function() if frames == 0 else _from_a_deep_caller(function, frames - 1)


def _at(tmp_path: Path, text: str) -> dict:
    source = tmp_path / "document.yaml"
    source.write_text(text)
    return support.request(source, tmp_path / "out")


@pytest.mark.parametrize("nesting", list(_NESTINGS))
def test_a_document_as_deep_as_the_text_allows_is_compiled(
    tmp_path, store, monkeypatch, nesting
):
    support.small_budget(monkeypatch)
    document = _deepest(nesting)
    assert _levels(document) == 256
    request = _at(tmp_path, json.dumps(document))
    result = _from_a_deep_caller(lambda: _compile(store, request))
    assert not isinstance(result, CompilationFailure), result.diagnostic_coordinates
    assert (result.status, result.equivalence_result) == ("succeeded", "PASS")


@pytest.mark.parametrize("nesting", list(_NESTINGS))
def test_one_level_more_is_refused_by_its_rule(tmp_path, store, nesting):
    request = _at(tmp_path, json.dumps(_deepest(nesting, over=1)))
    outcome = _from_a_deep_caller(lambda: _compile(store, request))
    assert outcome.failing_pass_ref == "P0.parsing"
    assert [v["rule"] for v in outcome.diagnostic_coordinates["violations"]] == [
        "the_document_nests_at_most_max_depth_levels"
    ]


def test_the_deepest_document_through_the_command_line(
    tmp_path, capsys, monkeypatch, store
):
    support.small_budget(monkeypatch)
    root, revision = store
    request = _at(tmp_path, json.dumps(_deepest("any_of")))
    path = tmp_path / "request.yaml"
    path.write_text(yaml.safe_dump(request))
    code = main(
        [
            *("compile", str(path)),
            *("--pending-admission-gate", support.GATE),
            *("--candidate-authority-root", str(root)),
            *("--candidate-authority-revision", revision),
        ]
    )
    report = yaml.safe_load(capsys.readouterr().out)
    assert (code, report["status"]) == (0, "succeeded")


def _wide(count: int) -> dict:
    """An object with more fields than the budgeted search reaches."""
    names = [f"f{index}" for index in range(count)]
    root = {
        "type": "object",
        "additional_properties": False,
        "required": names,
        "properties": dict.fromkeys(names, _TEXT),
    }
    return {**support.specimen("parcel_manifest"), "root": root, "definitions": {}}


@pytest.mark.parametrize(
    ("damage", "kind"),
    [
        (lambda s: s["required"].remove("f9"), "required_not_rendered"),
        (lambda s: s.pop("required"), "required_not_rendered"),
        (
            lambda s: s.pop("additionalProperties"),
            "additional_properties_not_rendered",
        ),
    ],
    ids=["one_required_field", "every_required_field", "closure"],
)
def test_a_wide_object_never_loses_a_field_or_its_closure_unnoticed(
    monkeypatch, damage, kind
):
    """The search ends INCOMPLETE here, so these two are compared before it and without its budget."""
    support.small_budget(monkeypatch)
    document = _wide(800)
    schema = enforcing.lower_structural_requirements(document, BINDING)
    assert check(document, schema)["result"] == "INCOMPLETE"
    damage(schema)
    with pytest.raises(SemanticDivergence) as refused:
        check(document, schema)
    assert refused.value.first_divergence["kind"] == kind
