"""Source-class dispatch (l9.payload-validation/source-class-dispatch@1).

The output schema of a projection is selected from the verified profile, the
verified source class and the pinned authority, never from a field of the
projected data. These tests build successor profiles over exact specimen bytes
of Quantum-L9/.github and select whole sources with ``$``, so every selected
payload carries its source's own top-level ``schema`` field, and two of the
sources (``authority_model`` and ``artifact_model``) both carry
``authority_classes`` with different shapes.
"""

from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

import pytest
import yaml

from l9_semantic_compiler.engine.canonical import digest, normalize
from l9_semantic_compiler.engine.compiler import (
    CompositionRequest,
    ProjectionRequest,
    SemanticCompiler,
    load_artifact_file,
)
from l9_semantic_compiler.engine.errors import SemanticCompilerError
from l9_semantic_compiler.engine.registry import CanonicalDocument
from l9_semantic_compiler.passes import projection as projection_pass
from l9_semantic_compiler.passes.payload_validation import (
    DISPATCH_BASIS,
    REGISTERED_SCHEMA_DOCUMENT,
    SOURCE_CLASS_DISPATCH,
    _parse_registered,
    registered_schema_documents,
    resolve_registered_schema,
    validate_composition_payload,
    validate_projection_payload,
)
from l9_semantic_compiler.passes.schema_candidate_synthesis import (
    _synthesize_candidate_pair,
)
from l9_semantic_compiler.passes.schema_candidate_v2 import CANDIDATE_DIALECT_REF
from test_projection import Authority
from test_schema_candidate_synthesis import _resolved

OWNER = "Quantum-L9/.github"
PROJECTION = "l9.projection/source-dispatch-fixture@2"
COMPOSITION = "l9.compose/source-dispatch-fixture@2"
PROJECTION_SCHEMA = "l9.projection.source-dispatch-fixture/v2"
COMPOSITION_SCHEMA = "l9.composed-projection.source-dispatch-fixture/v2"
PROTOCOL = {"protocol": SOURCE_CLASS_DISPATCH}
SOURCES = {
    "authority_model": ("l9.source/authority-model@1", "authority_model.yaml"),
    "artifact_model": ("l9.source/artifact-model@1", "artifact_model.yaml"),
    "invariants": ("l9.source/invariants@1", "invariants.yaml"),
}
NAMESPACED = {
    "placement": "source_class_namespace",
    "source_coverage": "exact",
    "duplicate_source": "conflict",
    "semantic_identity_collision": "require_equivalence",
}


# -- strict descriptors observed from exact source bytes (fixture construction only) --------


def _kind(value):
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
    assert isinstance(value, dict), type(value)
    return "object"


def _admitting(values):
    """A strict descriptor admitting every value in *values*, or None if inexpressible."""
    kinds = {_kind(v) for v in values}
    if kinds == {"integer", "number"}:
        kinds = {"number"}
    if len(kinds) != 1:
        return None
    (kind,) = kinds
    if kind == "object":
        keys = sorted({k for v in values for k in v})
        fields, open_ = {}, False
        for key in keys:
            child = _admitting([v[key] for v in values if key in v])
            if child is None:
                open_ = True
            else:
                fields[key] = child
        if not fields:
            return None
        required = [k for k in fields if all(k in v for v in values)]
        return {
            "type": "object",
            "additional_properties": open_,
            "required": required,
            "fields": fields,
        }
    if kind == "array":
        items = [i for v in values for i in v]
        if not items:
            return {"type": "array", "items": {"type": "null"}, "min_items": 0}
        if all(isinstance(i, str) for i in items):
            return {"type": "string_list"}
        child = _admitting(items)
        assert child is not None, "fixture source holds an inexpressible list"
        return {"type": "array", "items": child}
    return {"type": kind}


def _exact_descriptor(document):
    descriptor = _admitting([normalize(document)])
    assert descriptor["additional_properties"] is False
    # The source's own schema field is source data, pinned as a constant of its class.
    descriptor["fields"]["schema"] = {"type": "string", "const": document["schema"]}
    return descriptor


def _registered(kind, schema_id, profile_ref, shapes):
    return {
        "schema": REGISTERED_SCHEMA_DOCUMENT,
        "canonical": True,
        "artifact_id": f"l9.schema/source-dispatch-fixture-{kind}@2",
        "authority": {"owner": OWNER, "authority_class": "canonical"},
        "schema_id": schema_id,
        "document_kind": f"{kind}_payload_schema",
        "payload_validation": dict(PROTOCOL),
        "descriptor_dialect": CANDIDATE_DIALECT_REF,
        "governed_by": {f"{kind}_profile_ref": profile_ref},
        "source_shapes": shapes,
    }


class Successor:
    """The specimen authority extended with one successor profile pair and its schemas."""

    def __init__(self, root: Path):
        self.authority = Authority(root)
        semantics = root / "semantics"
        self.documents = {
            cls: yaml.safe_load((semantics / name).read_text())
            for cls, (_, name) in SOURCES.items()
        }
        shapes = [
            {
                "source_class": cls,
                "source_ref": ref,
                "descriptor": _exact_descriptor(self.documents[cls]),
            }
            for cls, (ref, _) in SOURCES.items()
        ]
        self.write_schema(
            "projection",
            _registered("projection", PROJECTION_SCHEMA, PROJECTION, shapes),
        )
        self.write_schema(
            "composition",
            _registered("composition", COMPOSITION_SCHEMA, COMPOSITION, shapes),
        )

        def manifest(doc):
            doc["requires"]["artifact_schemas"].extend(
                [
                    "source_dispatch_fixture_projection.schema.yaml",
                    "source_dispatch_fixture_composition.schema.yaml",
                ]
            )

        def profiles(doc):
            doc["projection_profiles"].append(
                {
                    "id": PROJECTION,
                    "class": "consumer",
                    "consumer": "source-dispatch-fixture",
                    "purpose": "Whole-source selection under source-class dispatch.",
                    "sources": {cls: {"selectors": ["$"]} for cls in SOURCES},
                    "output": {"schema": PROJECTION_SCHEMA},
                    "payload_validation": dict(PROTOCOL),
                }
            )

        def compositions(doc):
            doc["profiles"].append(
                {
                    "id": COMPOSITION,
                    "purpose": "Exact source-class namespaces of the fixture projection.",
                    "accepts": ["projection_artifact"],
                    "composes": {"projection_profile": PROJECTION},
                    "merge_strategy": dict(NAMESPACED),
                    "conflict_result": "invalid",
                    "output": {"schema": COMPOSITION_SCHEMA},
                    "payload_validation": dict(PROTOCOL),
                }
            )

        self.edit("generic_compiler_manifest.yaml", manifest, commit=False)
        self.edit("projection_profiles.yaml", profiles, commit=False)
        self.edit("composition_profiles.yaml", compositions)

    def write_schema(self, kind, document, *, commit=False):
        path = (
            self.authority.root
            / "semantics"
            / (f"source_dispatch_fixture_{kind}.schema.yaml")
        )
        path.write_text(yaml.safe_dump(document, sort_keys=False))
        if commit:
            self.authority.commit(f"edit {kind} schema")

    def edit(self, name, mutate, *, commit=True):
        path = self.authority.root / "semantics" / name
        document = yaml.safe_load(path.read_text())
        mutate(document)
        path.write_text(yaml.safe_dump(document, sort_keys=False))
        if commit:
            self.authority.commit(f"edit {name}")

    def edit_profile(self, catalog, key, profile_id, mutate):
        def apply(doc):
            for record in doc[key]:
                if record.get("id") == profile_id:
                    mutate(record)

        self.edit(catalog, apply)

    def edit_schema(self, kind, mutate):
        path = (
            self.authority.root
            / "semantics"
            / (f"source_dispatch_fixture_{kind}.schema.yaml")
        )
        document = yaml.safe_load(path.read_text())
        mutate(document)
        self.write_schema(kind, document, commit=True)

    def open(self):
        return self.authority.open()

    def project(self, out):
        return SemanticCompiler().project(
            ProjectionRequest.from_dict(
                self.authority.projection_request(PROJECTION, out)
            )
        )

    def compose(self, components, out):
        return SemanticCompiler().compose(
            CompositionRequest.from_dict(
                self.authority.composition_request(components, out, profile=COMPOSITION)
            )
        )


@pytest.fixture
def successor(tmp_path):
    return Successor(tmp_path / "authority")


def _fails(code, fn, *args, **kwargs):
    with pytest.raises(SemanticCompilerError) as caught:
        fn(*args, **kwargs)
    assert caught.value.code == code, (
        caught.value.code,
        str(caught.value),
        caught.value.diagnostics,
    )
    return caught.value


def _by_class(result):
    refs = {ref: cls for cls, (ref, _) in SOURCES.items()}
    return {refs[load_artifact_file(e.path)["source_ref"]]: e for e in result.artifacts}


def _schema(successor, kind="projection"):
    return resolve_registered_schema(
        successor.open(),
        PROJECTION_SCHEMA if kind == "projection" else COMPOSITION_SCHEMA,
        kind=kind,
        profile_ref=PROJECTION if kind == "projection" else COMPOSITION,
    )


# -- full field preservation and correct dispatch --------------------------------------------


def test_whole_source_selection_preserves_every_field_including_source_schema(
    successor, tmp_path
):
    result = successor.project(tmp_path / "out")
    assert result.status == "succeeded" and result.result == "pass"
    emitted = _by_class(result)
    assert set(emitted) == set(SOURCES)
    for cls, entry in emitted.items():
        artifact = load_artifact_file(entry.path)
        source = normalize(successor.documents[cls])
        assert artifact["payload"] == source
        assert artifact["payload"]["schema"] == successor.documents[cls]["schema"]
        assert artifact["schema"] == projection_pass.PROJECTION_ARTIFACT_SCHEMA
        criteria = entry.receipt.verification_basis["criteria"]
        assert criteria["selection_equivalence"]["status"] == "pass"
        payload_schema = criteria["payload_schema"]
        assert payload_schema["status"] == "pass"
        assert payload_schema["protocol"] == SOURCE_CLASS_DISPATCH
        assert payload_schema["schema"] == PROJECTION_SCHEMA
        assert payload_schema["source_class"] == cls
        assert payload_schema["source_ref"] == SOURCES[cls][0]
        assert payload_schema["dispatch_basis"] == DISPATCH_BASIS
        assert entry.receipt.verification_basis["coverage"] == "complete"


def test_output_schema_is_never_resolved_from_the_payload_schema_field(
    successor, tmp_path
):
    # A decoy legacy schema keyed by the payload's own schema value, declaring a
    # constraint the payload violates. Payload-keyed dispatch would select it.
    decoy = {
        "schema": "l9.schema-definition/v1",
        "canonical": True,
        "artifact_id": "l9.schema/payload-keyed-decoy@1",
        "authority": {"owner": OWNER},
        "type": "object",
        "required": ["__decoy_required__"],
        "properties": {"schema": {"const": "l9.authority-model/v1"}},
    }
    root = successor.authority.root / "semantics"
    (root / "payload_keyed_decoy.schema.yaml").write_text(yaml.safe_dump(decoy))
    successor.edit(
        "generic_compiler_manifest.yaml",
        lambda d: d["requires"]["artifact_schemas"].append(
            "payload_keyed_decoy.schema.yaml"
        ),
    )
    authority = successor.open()
    assert authority.schema_defining("l9.authority-model/v1") is not None
    emitted = _by_class(successor.project(tmp_path / "out"))
    artifact = load_artifact_file(emitted["authority_model"].path)
    report = projection_pass.verify_projection_artifact(authority, artifact)
    criterion = report["criteria"]["payload_schema"]
    assert criterion["status"] == "pass"
    assert criterion["schema"] == PROJECTION_SCHEMA
    assert (
        criterion["schema_artifact"]["ref"]
        == "l9.schema/source-dispatch-fixture-projection@2"
    )


def test_payload_schema_value_is_data_validated_by_its_source_class(successor):
    schema = _schema(successor)
    payload = normalize(successor.documents["authority_model"])
    ok = validate_projection_payload(
        payload,
        schema=schema,
        source_class="authority_model",
        source_ref=SOURCES["authority_model"][0],
    )
    assert ok["schema"] == PROJECTION_SCHEMA
    # Writing the output schema identity into the data does not select anything:
    # it is just a wrong value for this source's schema field.
    forged = dict(payload, schema=PROJECTION_SCHEMA)
    error = _fails(
        "STRUCTURAL_VALIDATION_FAILED",
        validate_projection_payload,
        forged,
        schema=schema,
        source_class="authority_model",
        source_ref=SOURCES["authority_model"][0],
    )
    assert error.diagnostics["reason"] == "const_mismatch"
    assert error.diagnostics["path"] == "payload/schema"


def test_legacy_profiles_keep_legacy_payload_schema_criterion(successor, tmp_path):
    result = successor.authority
    out = tmp_path / "legacy"
    emitted = SemanticCompiler().project(
        ProjectionRequest.from_dict(
            result.projection_request("l9.projection/gar-architecture-observer@1", out)
        )
    )
    for entry in emitted.artifacts:
        criterion = entry.receipt.verification_basis["criteria"]["payload_schema"]
        assert "protocol" not in criterion
        assert "dispatch_basis" not in criterion


# -- source isolation ---------------------------------------------------------------------------


def test_same_field_name_in_two_sources_selects_two_validators(successor):
    authority_classes = successor.documents["authority_model"]["authority_classes"]
    artifact_classes = successor.documents["artifact_model"]["authority_classes"]
    assert set(authority_classes) & set(artifact_classes)
    schema = _schema(successor)
    for cls in ("authority_model", "artifact_model"):
        validate_projection_payload(
            normalize(successor.documents[cls]),
            schema=schema,
            source_class=cls,
            source_ref=SOURCES[cls][0],
        )
    # Swap only the colliding field: each payload is rejected by its own class.
    swapped = normalize(successor.documents["artifact_model"])
    swapped["authority_classes"] = normalize(authority_classes)
    _fails(
        "STRUCTURAL_VALIDATION_FAILED",
        validate_projection_payload,
        swapped,
        schema=schema,
        source_class="artifact_model",
        source_ref=SOURCES["artifact_model"][0],
    )


@pytest.mark.parametrize(
    ("payload_class", "claimed_class", "claimed_ref_class"),
    [
        ("authority_model", "artifact_model", "artifact_model"),
        ("artifact_model", "authority_model", "authority_model"),
        ("authority_model", "authority_model", "artifact_model"),
    ],
)
def test_cross_source_payload_or_identity_swaps_are_rejected(
    successor, payload_class, claimed_class, claimed_ref_class
):
    error = _fails(
        "STRUCTURAL_VALIDATION_FAILED",
        validate_projection_payload,
        normalize(successor.documents[payload_class]),
        schema=_schema(successor),
        source_class=claimed_class,
        source_ref=SOURCES[claimed_ref_class][0],
    )
    if claimed_ref_class != claimed_class:
        assert error.diagnostics["reason"] == "source_identity_mismatch"


def test_artifact_with_swapped_source_identity_fails_verification(successor, tmp_path):
    emitted = _by_class(successor.project(tmp_path / "out"))
    path = emitted["authority_model"].path
    artifact = load_artifact_file(path)
    artifact["source_ref"] = SOURCES["artifact_model"][0]
    artifact["projection_digest"] = projection_pass.envelope_digest(
        artifact, "projection_digest"
    )
    with pytest.raises(SemanticCompilerError):
        projection_pass.verify_projection_artifact(successor.open(), artifact)


# -- tamper rejection -----------------------------------------------------------------------------


def _request(successor, out):
    return successor.authority.projection_request(PROJECTION, out)


def test_wrong_profile_or_source_digest_fails_closed(successor, tmp_path):
    request = _request(successor, tmp_path / "a")
    request["projection_profile"]["digest"] = "sha256:" + "0" * 64
    _fails(
        "REVISION_MISMATCH",
        SemanticCompiler().project,
        ProjectionRequest.from_dict(request),
    )
    request = _request(successor, tmp_path / "b")
    request["sources"][0]["digest"] = "sha256:" + "0" * 64
    _fails(
        "REVISION_MISMATCH",
        SemanticCompiler().project,
        ProjectionRequest.from_dict(request),
    )


def test_unregistered_output_schema_identity_fails_closed(successor, tmp_path):
    successor.edit_profile(
        "projection_profiles.yaml",
        "projection_profiles",
        PROJECTION,
        lambda r: r["output"].update(schema="l9.projection.not-registered/v2"),
    )
    _fails("UNRESOLVED_REFERENCE", successor.project, tmp_path / "out")


@pytest.mark.parametrize(
    ("mutate", "code"),
    [
        (
            lambda d: d["governed_by"].update(
                projection_profile_ref="l9.projection/other@2"
            ),
            "INVALID_PROFILE",
        ),
        (
            lambda d: d.update(schema_id="l9.projection.other/v2"),
            "UNRESOLVED_REFERENCE",
        ),
        (lambda d: d.pop("payload_validation"), "UNKNOWN_SEMANTIC_OPERATOR"),
        (
            lambda d: d.update(payload_validation={"protocol": "l9.other@1"}),
            "UNKNOWN_SEMANTIC_OPERATOR",
        ),
        (
            lambda d: d.update(properties={"schema": {"const": PROJECTION_SCHEMA}}),
            "UNKNOWN_SEMANTIC_OPERATOR",
        ),
        (
            lambda d: d.update(document_kind="composition_payload_schema"),
            "INVALID_PROFILE",
        ),
        (
            lambda d: d.update(descriptor_dialect="l9.schema-dialect/other@1"),
            "UNKNOWN_SEMANTIC_OPERATOR",
        ),
        (lambda d: d["source_shapes"].pop(), "INVALID_PROFILE"),
        (
            lambda d: d["source_shapes"][0].update(source_ref="l9.source/vocabulary@1"),
            "STRUCTURAL_VALIDATION_FAILED",
        ),
        (lambda d: d["authority"].update(owner="someone/else"), "REVISION_MISMATCH"),
    ],
)
def test_wrong_registered_schema_identity_fails_closed(
    successor, tmp_path, mutate, code
):
    successor.edit_schema("projection", mutate)
    _fails(code, successor.project, tmp_path / "out")


def test_altered_payload_fails_closed(successor, tmp_path):
    emitted = _by_class(successor.project(tmp_path / "out"))
    artifact = load_artifact_file(emitted["artifact_model"].path)
    artifact["payload"]["authority_classes"]["canonical"]["authoritative"] = False
    artifact["projection_digest"] = projection_pass.envelope_digest(
        artifact, "projection_digest"
    )
    _fails(
        "SEMANTIC_DIVERGENCE",
        projection_pass.verify_projection_artifact,
        successor.open(),
        artifact,
    )


def _receipt(entry):
    return load_artifact_file(entry.receipt_path)


def _reseal(receipt):
    receipt.pop("receipt_digest", None)
    receipt["receipt_identity"] = "pending"
    receipt["receipt_identity"] = (
        "l9.receipt-instance/" + digest(receipt).split(":", 1)[1]
    )
    receipt["receipt_digest"] = digest(receipt)
    return receipt


def test_receipt_binds_the_independently_reresolved_schema(successor, tmp_path):
    emitted = _by_class(successor.project(tmp_path / "out"))
    entry = emitted["invariants"]
    artifact = load_artifact_file(entry.path)
    authority = successor.open()
    ok = projection_pass.verify_projection_receipt(authority, artifact, _receipt(entry))
    assert ok["status"] == "pass"

    altered = _receipt(entry)
    altered["result"] = "unknown"
    _fails(
        "INVALID_REQUEST",
        projection_pass.verify_projection_receipt,
        authority,
        artifact,
        altered,
    )

    for mutate in (
        lambda r: r["verification_basis"]["criteria"]["payload_schema"].update(
            schema="l9.projection.forged/v2"
        ),
        lambda r: r["verification_basis"]["criteria"]["payload_schema"].update(
            source_class="authority_model"
        ),
        lambda r: r["output"].update(digest="sha256:" + "1" * 64),
        lambda r: r["profile"].update(digest="sha256:" + "2" * 64),
    ):
        forged = _receipt(entry)
        mutate(forged)
        _fails(
            "REVISION_MISMATCH",
            projection_pass.verify_projection_receipt,
            authority,
            artifact,
            _reseal(forged),
        )


# -- composition -----------------------------------------------------------------------------------


def test_full_payloads_compose_under_exact_source_class_namespaces(successor, tmp_path):
    projected = successor.project(tmp_path / "out")
    paths = [e.path for e in projected.artifacts]
    result = successor.compose(paths, tmp_path / "composed")
    assert result.result == "pass"
    (entry,) = result.artifacts
    composed = load_artifact_file(entry.path)
    # Canonical JSON orders mapping keys; namespace coverage is exact, not ordered.
    assert set(composed["payload"]) == set(SOURCES)
    for cls in SOURCES:
        assert composed["payload"][cls] == normalize(successor.documents[cls])
    criterion = entry.receipt.verification_basis["criteria"]["payload_schema"]
    assert criterion["status"] == "pass"
    assert criterion["schema"] == COMPOSITION_SCHEMA
    assert criterion["namespaces"] == list(SOURCES)
    components = [load_artifact_file(p) for p in paths]
    ok = projection_pass.verify_composed_receipt(
        successor.open(), composed, components, _receipt(entry)
    )
    assert ok["status"] == "pass"


def test_composition_namespace_violations_fail_closed(successor):
    schema = _schema(successor, "composition")
    namespaces = [(cls, ref) for cls, (ref, _) in SOURCES.items()]
    payload = {cls: normalize(doc) for cls, doc in successor.documents.items()}
    validate_composition_payload(payload, schema=schema, namespaces=namespaces)
    missing = dict(payload)
    missing.pop("invariants")
    _fails(
        "STRUCTURAL_VALIDATION_FAILED",
        validate_composition_payload,
        missing,
        schema=schema,
        namespaces=namespaces,
    )
    extra = dict(payload, vocabulary={})
    _fails(
        "STRUCTURAL_VALIDATION_FAILED",
        validate_composition_payload,
        extra,
        schema=schema,
        namespaces=namespaces,
    )
    swapped = dict(payload)
    swapped["authority_model"], swapped["artifact_model"] = (
        payload["artifact_model"],
        payload["authority_model"],
    )
    _fails(
        "STRUCTURAL_VALIDATION_FAILED",
        validate_composition_payload,
        swapped,
        schema=schema,
        namespaces=namespaces,
    )


def test_composition_protocol_must_match_the_composed_projection(successor, tmp_path):
    successor.edit_profile(
        "composition_profiles.yaml",
        "profiles",
        COMPOSITION,
        lambda r: r.pop("payload_validation"),
    )
    _fails(
        "INVALID_PROFILE",
        projection_pass.resolve_composition_profile,
        successor.open(),
        COMPOSITION,
    )


def test_successor_composition_requires_namespaced_merge(successor):
    def deep_merge(record):
        record.pop("composes")
        record["merge_strategy"] = {
            "mappings": "deep_merge_if_disjoint",
            "sequences": "preserve_source_order",
            "scalar_collision": "conflict",
            "semantic_identity_collision": "require_equivalence",
        }

    successor.edit_profile(
        "composition_profiles.yaml", "profiles", COMPOSITION, deep_merge
    )
    _fails(
        "INVALID_PROFILE",
        projection_pass.resolve_composition_profile,
        successor.open(),
        COMPOSITION,
    )


def test_legacy_composition_rejects_successor_components(successor, tmp_path):
    projected = successor.project(tmp_path / "out")
    _fails(
        "INVALID_PROFILE",
        lambda: SemanticCompiler().compose(
            CompositionRequest.from_dict(
                successor.authority.composition_request(
                    [e.path for e in projected.artifacts], tmp_path / "c"
                )
            )
        ),
    )


# -- version boundary ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "declared",
    [
        {"protocol": "l9.payload-validation/source-class-dispatch@2"},
        {"protocol": SOURCE_CLASS_DISPATCH, "extra": True},
        "source-class-dispatch",
        None,
    ],
)
def test_unsupported_protocol_declarations_fail_closed(successor, declared):
    successor.edit_profile(
        "projection_profiles.yaml",
        "projection_profiles",
        PROJECTION,
        lambda r: r.update(payload_validation=declared),
    )
    _fails(
        "UNKNOWN_SEMANTIC_OPERATOR",
        projection_pass.resolve_projection_profile,
        successor.open(),
        PROJECTION,
    )


def test_protocol_requires_an_explicit_output_schema(successor):
    successor.edit_profile(
        "projection_profiles.yaml",
        "projection_profiles",
        PROJECTION,
        lambda r: r.pop("output"),
    )
    _fails(
        "INVALID_PROFILE",
        projection_pass.resolve_projection_profile,
        successor.open(),
        PROJECTION,
    )


def test_registered_successor_schema_is_invisible_to_the_legacy_resolver(successor):
    authority = successor.open()
    assert authority.schema_defining(PROJECTION_SCHEMA) is None
    assert authority.schema_defining(COMPOSITION_SCHEMA) is None
    assert authority.registered_schema(PROJECTION_SCHEMA) is not None


# -- determinism ------------------------------------------------------------------------------------


def test_two_isolated_runs_are_byte_identical(successor, tmp_path):
    runs = []
    for name in ("left", "right"):
        projected = successor.project(tmp_path / name)
        composed = successor.compose(
            [e.path for e in projected.artifacts], tmp_path / f"{name}-composed"
        )
        files = {}
        for base in (tmp_path / name, tmp_path / f"{name}-composed"):
            for path in sorted(base.rglob("*.json")):
                files[str(path.relative_to(base))] = path.read_bytes()
        assert any("receipts" in key for key in files)
        runs.append(files)
        assert composed.result == "pass"
    assert runs[0] == runs[1]


# -- schema synthesis: registrations rendered from a verified candidate pair ----------------------


def test_rendered_registrations_carry_source_shapes_without_identity_marker():
    pair = _synthesize_candidate_pair(_resolved())
    projection, composition = registered_schema_documents(
        pair,
        owner=OWNER,
        projection_artifact_id="l9.schema/synthetic-projection@2",
        composition_artifact_id="l9.schema/synthetic-composition@2",
    )
    for document, kind in ((projection, "projection"), (composition, "composition")):
        assert "properties" not in document and "type" not in document
        assert document["payload_validation"] == PROTOCOL
        assert document["document_kind"] == f"{kind}_payload_schema"
        assert document["source_shapes"] == pair[f"{kind}_schema"]["source_shapes"]
        assert document["admission"] == "not_granted"
    loaded = SimpleDoc(projection)
    registered = _parse_registered(loaded, projection["schema_id"], "projection")
    sources = {s["source_class"]: s for s in _resolved()["sources"]}
    for cls in registered.order:
        source = sources[cls]
        payload = json.loads(json.dumps(deepcopy(source["document"])))
        if source["selectors"] == ["$"]:
            # The source's own schema field survives and is validated as data.
            assert "schema" in payload
            validate_projection_payload(
                normalize(payload),
                schema=registered,
                source_class=cls,
                source_ref=source["source_ref"],
            )


class SimpleDoc(CanonicalDocument):
    def __init__(self, document):
        object.__setattr__(self, "path", "semantics/rendered.schema.yaml")
        object.__setattr__(self, "artifact_id", document["artifact_id"])
        object.__setattr__(
            self, "loaded", type("Loaded", (), {"document": document, "digest": ""})()
        )
