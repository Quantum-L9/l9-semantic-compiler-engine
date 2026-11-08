"""DEFECTS S3 and S4: dispatch by pinned envelope identity, never payload fields.

Fixtures are synthetic and controlled; they reuse the names of the seven source
classes that a whole-document ``$`` selection is required for, not their real
content. An independent oracle (written without importing compiler code)
cross-checks every verdict (DOD-09).
"""

from __future__ import annotations

from copy import deepcopy

import pytest

from l9_semantic_compiler.engine.errors import (
    RevisionMismatch,
    StructuralValidationFailed,
    UnknownSemanticOperator,
)
from l9_semantic_compiler.engine.selectors import select_records
from l9_semantic_compiler.passes.projection import (
    COMPOSED_ARTIFACT_SCHEMA,
    PROJECTION_ARTIFACT_SCHEMA,
    envelope_digest,
    projection_ref,
)
from l9_semantic_compiler.passes.schema_candidate_dispatch import (
    validate_composed_artifact,
    validate_projection_artifact,
)
from l9_semantic_compiler.passes.schema_candidate_synthesis import (
    _synthesize_candidate_pair,
)
from test_schema_candidate_synthesis import _coord, _repin_profile, _resolved

SCHEMA_LIKE = [
    "strategic_plan_graph_schema",
    "affected_strategic_closure_schema",
    "strategic_planning_episode_schema",
    "strategic_plan_revision_candidate_schema",
    "strategic_plan_metacognitive_analysis_schema",
]
REGISTRY_LIKE = {"actor_registry": "actors", "surface_registry": "surfaces"}


def _schema_like_document(cls: str, own_schema="l9.schema-definition/v1") -> dict:
    return {
        "schema": own_schema,
        "artifact_id": f"l9.schema/{cls}@1",
        "type": "object",
        "required": ["node_id"],
        "properties": {"node_id": {"type": "string"}},
    }


SCHEMA_LIKE_GRAMMAR = {
    "type": "object",
    "additional_properties": False,
    "required": ["schema", "artifact_id", "type", "required", "properties"],
    "fields": {
        "schema": {"type": "string"},
        "artifact_id": {"type": "string"},
        "type": {"type": "string"},
        "required": {"type": "string_list"},
        "properties": {
            "type": "object",
            "additional_properties": False,
            "fields": {
                "node_id": {
                    "type": "object",
                    "additional_properties": False,
                    "required": ["type"],
                    "fields": {"type": {"type": "string"}},
                }
            },
        },
    },
}


def _registry_document(cls: str) -> dict:
    collection = REGISTRY_LIKE[cls]
    return {
        "schema": f"l9.{cls.replace('_', '-')}/v1",
        "artifact_id": f"l9.{cls.replace('_', '-')}/global@1",
        collection: [{"id": "first", "kind": "agent"}, {"id": "second"}],
    }


def _registry_grammar(cls: str) -> dict:
    return {
        "type": "object",
        "additional_properties": False,
        "required": ["schema", "artifact_id", REGISTRY_LIKE[cls]],
        "fields": {
            "schema": {"type": "string"},
            "artifact_id": {"type": "string"},
            REGISTRY_LIKE[cls]: {
                "type": "array",
                "items": {
                    "type": "object",
                    "additional_properties": False,
                    "required": ["id"],
                    "fields": {"id": {"type": "string"}, "kind": {"type": "string"}},
                },
            },
        },
    }


def _resolved_with(specs: list[tuple[str, dict, dict, list[str]]]) -> dict:
    """A resolved request whose sources are exactly *specs* (class, doc, grammar, selectors)."""
    resolved = _resolved()
    sources = []
    for index, (cls, document, grammar, selectors) in enumerate(specs):
        sources.append(
            {
                "source_class": cls,
                "source_ref": f"l9.source/{cls.replace('_', '-')}@1",
                "source_path": f"semantics/{cls}.yaml",
                "source_revision": "a" * 40,
                "source_digest": "sha256:" + f"{index + 1:x}" * 64,
                "document": deepcopy(document),
                "selectors": list(selectors),
                "grammar": deepcopy(grammar),
                "grammar_coordinate": _coord(
                    f"l9.grammar/{cls.replace('_', '-')}@1", revision="c" * 40
                ),
                "applicability": list(selectors),
            }
        )
    resolved["sources"] = sources
    resolved["source_order"] = [cls for cls, *_ in specs]
    resolved["projection"]["record"]["sources"] = {
        cls: {"selectors": list(selectors)} for cls, _, _, selectors in specs
    }
    _repin_profile(resolved, "projection")
    return resolved


def _whole_document_specs(own_schema="l9.schema-definition/v1"):
    specs = [
        (cls, _schema_like_document(cls, own_schema), SCHEMA_LIKE_GRAMMAR, ["$"])
        for cls in SCHEMA_LIKE
    ]
    specs += [
        (cls, _registry_document(cls), _registry_grammar(cls), ["$"])
        for cls in REGISTRY_LIKE
    ]
    return specs


def _source(pair, cls):
    return next(s for s in pair["provenance"]["sources"] if s["source_class"] == cls)


def _artifact(pair, cls, payload, **override):
    source = _source(pair, cls)
    profile = pair["provenance"]["projection_profile"]
    artifact = {
        "schema": PROJECTION_ARTIFACT_SCHEMA,
        "source_ref": source["source_ref"],
        "source_digest": source["source_digest"],
        "projection_profile_ref": profile["ref"],
        "projection_profile_digest": profile["digest"],
        "payload": deepcopy(payload),
        "generated_by": {"compiler": "l9-semantic-compiler", "version": "test"},
    }
    artifact.update(override)
    artifact["projection_digest"] = envelope_digest(artifact, "projection_digest")
    return artifact


def _composed(pair, payload, refs=None):
    profile = pair["provenance"]["composition_profile"]
    projection = pair["provenance"]["projection_profile"]["ref"]
    refs = refs or [
        projection_ref(projection, s["source_ref"])
        for s in pair["provenance"]["sources"]
    ]
    composed = {
        "schema": COMPOSED_ARTIFACT_SCHEMA,
        "composition_profile": {"ref": profile["ref"], "digest": profile["digest"]},
        "components": [
            {"projection_ref": ref, "projection_digest": "sha256:" + "e" * 64}
            for ref in refs
        ],
        "payload": deepcopy(payload),
    }
    composed["composition_digest"] = envelope_digest(composed, "composition_digest")
    return composed


@pytest.fixture(scope="module")
def whole():
    resolved = _resolved_with(_whole_document_specs())
    return resolved, _synthesize_candidate_pair(resolved)


def _payload(resolved, cls):
    source = next(s for s in resolved["sources"] if s["source_class"] == cls)
    payload, _ = select_records(source["document"], source["selectors"])
    return payload


# --- S3: whole-document selection keeps source content; identity is the envelope


@pytest.mark.parametrize("cls", SCHEMA_LIKE + list(REGISTRY_LIKE))
def test_whole_document_selection_preserves_every_field_including_schema(whole, cls):
    resolved, pair = whole
    payload = _payload(resolved, cls)
    document = next(s for s in resolved["sources"] if s["source_class"] == cls)[
        "document"
    ]
    assert payload == document
    assert payload["schema"] == document["schema"]
    report = validate_projection_artifact(pair, _artifact(pair, cls, payload))
    assert report["source_class"] == cls
    assert report["schema_id"] == pair["projection_schema"]["schema_id"]


@pytest.mark.parametrize("cls", SCHEMA_LIKE)
def test_embedded_schema_keywords_are_data_and_never_executed(whole, cls):
    resolved, pair = whole
    payload = _payload(resolved, cls)
    # The source declares required: [node_id], but node_id is absent from the
    # payload root. Were the embedded keywords executed, this would fail.
    assert "node_id" not in payload
    assert payload["required"] == ["node_id"]
    assert payload["type"] == "object"
    validate_projection_artifact(pair, _artifact(pair, cls, payload))


def test_changing_the_sources_own_schema_field_does_not_change_dispatch():
    one = _synthesize_candidate_pair(_resolved_with(_whole_document_specs()))
    two = _synthesize_candidate_pair(
        _resolved_with(_whole_document_specs(own_schema="l9.something-else/v9"))
    )
    assert (
        one["projection_schema"]["schema_id"] == two["projection_schema"]["schema_id"]
    )
    for pair, own in ((one, "l9.schema-definition/v1"), (two, "l9.something-else/v9")):
        cls = SCHEMA_LIKE[0]
        payload = _schema_like_document(cls, own)
        report = validate_projection_artifact(pair, _artifact(pair, cls, payload))
        assert report["schema_id"] == pair["projection_schema"]["schema_id"]


@pytest.mark.parametrize(
    ("override", "error"),
    [
        ({"schema": "l9.projection-artifact/v2"}, UnknownSemanticOperator),
        ({"projection_profile_digest": "sha256:" + "0" * 64}, RevisionMismatch),
        ({"projection_profile_ref": "l9.projection/other@1"}, RevisionMismatch),
        ({"source_ref": "l9.source/unpinned@1"}, UnknownSemanticOperator),
        ({"source_digest": "sha256:" + "0" * 64}, RevisionMismatch),
    ],
    ids=[
        "envelope-schema",
        "profile-digest",
        "profile-ref",
        "source-ref",
        "source-digest",
    ],
)
def test_unknown_or_mismatched_envelope_identity_fails_closed(whole, override, error):
    resolved, pair = whole
    cls = SCHEMA_LIKE[0]
    with pytest.raises(error):
        validate_projection_artifact(
            pair, _artifact(pair, cls, _payload(resolved, cls), **override)
        )


def test_tampered_envelope_digest_fails_closed(whole):
    resolved, pair = whole
    artifact = _artifact(pair, SCHEMA_LIKE[0], _payload(resolved, SCHEMA_LIKE[0]))
    artifact["payload"]["artifact_id"] = "tampered"
    with pytest.raises(RevisionMismatch):
        validate_projection_artifact(pair, artifact)


@pytest.mark.parametrize("cls", SCHEMA_LIKE + list(REGISTRY_LIKE))
def test_removing_the_sources_schema_field_does_not_resolve_the_collision(whole, cls):
    resolved, pair = whole
    payload = _payload(resolved, cls)
    del payload["schema"]
    with pytest.raises(StructuralValidationFailed):
        validate_projection_artifact(pair, _artifact(pair, cls, payload))


# --- S4: source-specific shapes, never a union ------------------------------

AUTHORITY_MODEL = {
    "authority_classes": {
        "canonical": {"meaning": "authoritative", "implicit_derivation_allowed": False}
    }
}
ARTIFACT_MODEL = {"authority_classes": ["canonical", "derived"]}
AUTHORITY_GRAMMAR = {
    "type": "object",
    "additional_properties": False,
    "required": ["authority_classes"],
    "fields": {
        "authority_classes": {
            "type": "object",
            "additional_properties": False,
            "fields": {
                "canonical": {
                    "type": "object",
                    "additional_properties": False,
                    "required": ["meaning"],
                    "fields": {
                        "meaning": {"type": "string"},
                        "implicit_derivation_allowed": {"type": "boolean"},
                    },
                }
            },
        }
    },
}
ARTIFACT_GRAMMAR = {
    "type": "object",
    "additional_properties": False,
    "required": ["authority_classes"],
    "fields": {"authority_classes": {"type": "string_list", "min_items": 1}},
}


@pytest.fixture(scope="module")
def same_name():
    resolved = _resolved_with(
        [
            ("authority_model", AUTHORITY_MODEL, AUTHORITY_GRAMMAR, ["$"]),
            ("artifact_model", ARTIFACT_MODEL, ARTIFACT_GRAMMAR, ["$"]),
        ]
    )
    return resolved, _synthesize_candidate_pair(resolved)


def test_each_source_passes_its_own_schema(same_name):
    _, pair = same_name
    for cls, payload in (
        ("authority_model", AUTHORITY_MODEL),
        ("artifact_model", ARTIFACT_MODEL),
    ):
        assert (
            validate_projection_artifact(pair, _artifact(pair, cls, payload))[
                "source_class"
            ]
            == cls
        )


def test_shapes_stay_separate_never_a_union(same_name):
    _, pair = same_name
    shapes = {s["source_class"]: s for s in pair["projection_schema"]["source_shapes"]}
    assert set(shapes) == {"authority_model", "artifact_model"}
    a = shapes["authority_model"]["descriptor"]["fields"]["authority_classes"]
    b = shapes["artifact_model"]["descriptor"]["fields"]["authority_classes"]
    assert a["type"] == "object" and b["type"] == "string_list"


@pytest.mark.parametrize(
    ("claimed", "payload"),
    [("artifact_model", AUTHORITY_MODEL), ("authority_model", ARTIFACT_MODEL)],
)
def test_wrong_source_specific_schema_fails(same_name, claimed, payload):
    _, pair = same_name
    with pytest.raises(StructuralValidationFailed):
        validate_projection_artifact(pair, _artifact(pair, claimed, payload))


def test_swapping_claimed_identity_without_its_digest_fails(same_name):
    _, pair = same_name
    other = _source(pair, "artifact_model")
    artifact = _artifact(
        pair, "authority_model", AUTHORITY_MODEL, source_ref=other["source_ref"]
    )
    with pytest.raises(RevisionMismatch):
        validate_projection_artifact(pair, artifact)


def test_composition_validates_each_namespace_by_its_own_shape(same_name):
    _, pair = same_name
    payload = {"authority_model": AUTHORITY_MODEL, "artifact_model": ARTIFACT_MODEL}
    report = validate_composed_artifact(pair, _composed(pair, payload))
    assert report["namespaces"] == ["authority_model", "artifact_model"]
    swapped = {"authority_model": ARTIFACT_MODEL, "artifact_model": AUTHORITY_MODEL}
    with pytest.raises(StructuralValidationFailed):
        validate_composed_artifact(pair, _composed(pair, swapped))


def _refs(pair):
    projection = pair["provenance"]["projection_profile"]["ref"]
    return [
        projection_ref(projection, s["source_ref"])
        for s in pair["provenance"]["sources"]
    ]


@pytest.mark.parametrize("case", ["omitted", "duplicated", "unexpected"])
def test_omitted_duplicated_or_unexpected_components_fail(same_name, case):
    _, pair = same_name
    payload = {"authority_model": AUTHORITY_MODEL, "artifact_model": ARTIFACT_MODEL}
    refs = _refs(pair)
    refs = {
        "omitted": refs[:1],
        "duplicated": refs + refs[:1],
        "unexpected": refs + ["l9.projection/other@1#l9.source/x@1"],
    }[case]
    with pytest.raises(StructuralValidationFailed):
        validate_composed_artifact(pair, _composed(pair, payload, refs))


@pytest.mark.parametrize("case", ["omitted", "unexpected"])
def test_omitted_or_unexpected_namespaces_fail(same_name, case):
    _, pair = same_name
    payload = {"authority_model": AUTHORITY_MODEL, "artifact_model": ARTIFACT_MODEL}
    if case == "omitted":
        del payload["artifact_model"]
    else:
        payload["extra_model"] = {}
    with pytest.raises(StructuralValidationFailed):
        validate_composed_artifact(pair, _composed(pair, payload))


# --- DOD-09: an independent oracle agrees with every verdict ------------------


def _oracle(value, d) -> bool:
    """Independent reading of the candidate dialect; imports no compiler code."""
    t = d["type"]
    checks = {
        "object": lambda v: isinstance(v, dict),
        "array": lambda v: isinstance(v, list),
        "string_list": lambda v: (
            isinstance(v, list) and all(isinstance(i, str) for i in v)
        ),
        "string": lambda v: isinstance(v, str),
        "boolean": lambda v: isinstance(v, bool),
        "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
        "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
        "null": lambda v: v is None,
    }
    if not checks[t](value):
        return False
    if "const" in d and value != d["const"]:
        return False
    if "enum" in d and value not in d["enum"]:
        return False
    if t in ("array", "string_list") and len(value) < d.get("min_items", 0):
        return False
    if t == "array":
        return all(_oracle(item, d["items"]) for item in value)
    if t == "object":
        if any(key not in value for key in d.get("required", [])):
            return False
        for key, child in value.items():
            if key in d["fields"]:
                if not _oracle(child, d["fields"][key]):
                    return False
            elif not d["additional_properties"]:
                return False
    return True


def _mutations(payload):
    yield "valid", payload
    if isinstance(payload, dict) and payload:
        first = next(iter(payload))
        under = deepcopy(payload)
        del under[first]
        yield "underconstrained-missing-field", under
        over = deepcopy(payload)
        over["unexpected_extra_field"] = "x"
        yield "overconstrained-extra-field", over
        malformed = deepcopy(payload)
        malformed[first] = 12345
        yield "malformed-type", malformed


@pytest.mark.parametrize("cls", SCHEMA_LIKE + list(REGISTRY_LIKE))
def test_independent_oracle_agrees_with_dispatch(whole, cls):
    resolved, pair = whole
    shape = next(
        s
        for s in pair["projection_schema"]["source_shapes"]
        if s["source_class"] == cls
    )
    for name, payload in _mutations(_payload(resolved, cls)):
        expected = _oracle(payload, shape["descriptor"])
        try:
            validate_projection_artifact(pair, _artifact(pair, cls, payload))
            observed = True
        except StructuralValidationFailed:
            observed = False
        assert observed == expected, (cls, name)
        assert expected == (name == "valid"), (cls, name)


def test_independent_oracle_rejects_a_source_swapped_payload(same_name):
    _, pair = same_name
    shapes = {
        s["source_class"]: s["descriptor"]
        for s in pair["projection_schema"]["source_shapes"]
    }
    assert _oracle(AUTHORITY_MODEL, shapes["authority_model"])
    assert not _oracle(AUTHORITY_MODEL, shapes["artifact_model"])
    assert not _oracle(ARTIFACT_MODEL, shapes["authority_model"])


# --- Review fixes: malformed provenance and incomplete components fail closed --


def _redigested(pair):
    from l9_semantic_compiler.engine.canonical import digest_bytes
    from l9_semantic_compiler.passes.schema_candidate_synthesis import (
        candidate_bytes,
    )

    for name in ("projection_schema", "composition_schema", "provenance"):
        pair["output_digests"][name] = digest_bytes(candidate_bytes(pair[name]))
    return pair


@pytest.mark.parametrize(
    "mutate",
    [
        lambda p: p["provenance"].pop("sources"),
        lambda p: p["provenance"].__setitem__("sources", []),
        lambda p: p["provenance"]["sources"][0].pop("source_digest"),
        lambda p: p["provenance"]["sources"][0].__setitem__("source_digest", "x"),
        lambda p: p["provenance"].pop("projection_profile"),
        lambda p: p["provenance"]["composition_profile"].__setitem__("digest", 1),
    ],
    ids=[
        "no-sources",
        "empty-sources",
        "source-without-digest",
        "malformed-source-digest",
        "no-projection-profile",
        "malformed-composition-digest",
    ],
)
def test_self_consistent_pair_with_malformed_provenance_fails_typed(same_name, mutate):
    resolved, pair = same_name
    tampered = deepcopy(pair)
    mutate(tampered)
    _redigested(tampered)
    payload = {"authority_model": AUTHORITY_MODEL, "artifact_model": ARTIFACT_MODEL}
    with pytest.raises(UnknownSemanticOperator):
        validate_projection_artifact(
            tampered, _artifact(pair, "authority_model", AUTHORITY_MODEL)
        )
    with pytest.raises(UnknownSemanticOperator):
        validate_composed_artifact(tampered, _composed(pair, payload))


@pytest.mark.parametrize(
    "component",
    [
        lambda ref: {"projection_ref": ref},
        lambda ref: {"projection_ref": ref, "projection_digest": "not-a-digest"},
        lambda ref: {
            "projection_ref": ref,
            "projection_digest": "sha256:" + "e" * 64,
            "x": 1,
        },
    ],
    ids=["missing-digest", "malformed-digest", "extra-field"],
)
def test_composed_components_must_bind_exact_projection_digests(same_name, component):
    _, pair = same_name
    payload = {"authority_model": AUTHORITY_MODEL, "artifact_model": ARTIFACT_MODEL}
    composed = _composed(pair, payload)
    composed["components"] = [
        component(c["projection_ref"]) for c in composed["components"]
    ]
    composed["composition_digest"] = envelope_digest(composed, "composition_digest")
    with pytest.raises(UnknownSemanticOperator):
        validate_composed_artifact(pair, composed)
