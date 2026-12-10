"""SCE-REPIN: the canonical Quantum-L9/.github pin moved 575ed15e (v3.48.0) -> 88f6f96c (v3.55.0).

88f6f96c is .github main at #349, the commit that admits v3.55.0 (ADR-046), the cumulative additive
successor to v3.48.0 covering v3.49.0-v3.55.0; its semantics/ tree is the approved tree 4ab86c40.
These tests prove the move offline, from the real git objects of both revisions (commit -> root
tree -> semantics/ tree, each verified against its own object id), mirroring the v3.47 pin move:

* the new pin: _CANONICAL_AUTHORITY_REVISION is 88f6f96c and its semantics/ tree is 4ab86c40;
  every pinned catalog's admitted bytes are the blob its pin names, that blob is the one 88f6f96c
  names, and its semantic digest matches; the self-host lock binds every revision-bound catalog at
  that one revision; mixed, stale and unknown revisions are refused.
* the delta: of the consumed catalogs only binding_catalog.yaml changes bytes, and the change is
  additive (every 575ed15e binding is carried unchanged).
* the replays: 575ed15e, 95015fcb and acbd296b override exactly binding_catalog.yaml with the
  575ed15e bytes preserved under authority/replay/575ed15e/ (test_authority_pin_move_v3_48).
* the WorkflowSpec reconcile (ADR-046:81): both compiler copies of workflow_spec.schema.yaml are the
  blob 88f6f96c names, so workflow.calculus_ref is required again.
* the workflow bindings (ADR-046:73, 82; Quantum-L9/.github#323): 88f6f96c does not carry them,
  so they stay a typed Unknown assumed through the admitted_bundle patch, never claimed admitted.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest
import yaml
from test_authority_pin_move_v3_47 import _semantics_blobs
from test_authority_pin_move_v3_48 import _PIN_GIT_OBJECTS as _V3_48_GIT_OBJECTS
from test_product import (
    _CANONICAL_GIT_OBJECTS,
    _derived_state,
    _edit_derived_lock,
    _lock_failures,
)

from l9_semantic_compiler.engine.canonical import digest
from l9_semantic_compiler.engine.errors import InvalidSpec, RevisionMismatch
from l9_semantic_compiler.engine.loader import load_document_bytes
from l9_semantic_compiler.passes import validate
from l9_semantic_compiler.product.compiler import (
    _CANONICAL_AUTHORITY_REVISION,
    _CANONICAL_CATALOG_PINS,
    _HISTORICAL_REPLAY_CATALOG_PINS,
    _catalog_pins_for_revision,
    _git_blob_sha,
    _lock_source_revision,
    _pinned_catalog,
    generate_product_lock,
)

_PIN = "88f6f96c2c1d7b61d7be3ede05df603f2174110b"
_APPROVED_SEMANTICS_TREE = "4ab86c409d815ff912b5c2d5ceb8bea290281dd2"
_PRIOR = "575ed15e534530ae9f94af3b50fbdd37a12535dc"
_V3_47 = "95015fcb19fa5125073d38b1f706088676853598"
_ACBD = "acbd296b0714d83000e4262c737e4aa34ace32d3"
_DCD9 = "dcd9d0092740756c19ac681d399bd438409bdc52"
_ADMITTED = Path("authority/admitted/.github")
_REPLAY_ROOT = Path("authority/replay")
_BUNDLE = Path("authority/admitted/semantic-compiler-foundation")
_WORKFLOW_SPEC = "workflow_spec.schema.yaml"
_WORKFLOW_SPEC_COPIES = (
    _BUNDLE / "semantics" / _WORKFLOW_SPEC,
    Path("src/l9_semantic_compiler/resources") / _WORKFLOW_SPEC,
)
_WORKFLOW_BINDINGS = (
    "l9.binding/workflow-spec-to-semantic-compiler-plan@1",
    "l9.binding/workflow-stage-context@1",
)


def _root_tree(objects: dict, revision: str) -> str:
    from test_authority_pin_move_v3_47 import _object, _tree

    kind, body = _object(objects, revision)
    assert kind == "commit"
    return _tree(objects, body.decode().splitlines()[0].removeprefix("tree "))[
        "semantics"
    ]


# ── the new pin, by bytes ─────────────────────────────────────────────────────


def test_88f6f96c_is_the_canonical_pin():
    assert _CANONICAL_AUTHORITY_REVISION == _PIN
    assert _PIN in _CANONICAL_GIT_OBJECTS
    assert _PIN not in _HISTORICAL_REPLAY_CATALOG_PINS
    assert _catalog_pins_for_revision(_PIN) is _CANONICAL_CATALOG_PINS


def test_the_pin_names_the_approved_semantics_tree():
    assert _root_tree(_CANONICAL_GIT_OBJECTS, _PIN) == _APPROVED_SEMANTICS_TREE


def test_every_pinned_catalog_is_the_blob_88f6f96c_names():
    at_pin = _semantics_blobs(_CANONICAL_GIT_OBJECTS, _PIN)
    for name, (
        artifact_id,
        blob_sha,
        semantic_digest,
    ) in _CANONICAL_CATALOG_PINS.items():
        raw = (_ADMITTED / name).read_bytes()
        assert _git_blob_sha(raw) == blob_sha, name
        assert at_pin[name] == blob_sha, name
        document = load_document_bytes(name, raw).document
        assert digest(document) == semantic_digest, name
        assert document["artifact_id"] == artifact_id, name


def test_every_vendored_catalog_with_a_source_revision_is_the_88f6f96c_blob():
    at_pin = _semantics_blobs(_CANONICAL_GIT_OBJECTS, _PIN)
    lock = yaml.safe_load(Path("semantics.lock.yaml").read_text())
    bound = 0
    for name, source in lock["authority"]["current_global_sources"].items():
        if "source_revision" not in source:
            continue
        bound += 1
        assert source["source_revision"] == _PIN, name
        raw = Path(source["path"]).read_bytes()
        assert _git_blob_sha(raw) == source["blob_sha"] == at_pin[name], name
        if "sha256" in source:
            assert hashlib.sha256(raw).hexdigest() == source["sha256"], name
    assert bound == 11


def test_the_self_host_lock_binds_every_consumed_catalog_at_the_one_new_revision():
    lock = yaml.safe_load(Path("semantics.lock.yaml").read_text())
    sources = lock["authority"]["current_global_sources"]
    for name, (_, blob_sha, semantic_digest) in _CANONICAL_CATALOG_PINS.items():
        assert sources[name]["source_revision"] == _PIN, name
        assert sources[name]["blob_sha"] == blob_sha, name
        assert sources[name]["semantic_digest"] == semantic_digest, name
    assert _lock_source_revision(lock) == _PIN
    for name in _CANONICAL_CATALOG_PINS:
        assert _pinned_catalog(lock, Path("."), name) is not None, name


def test_a_derived_lock_is_generated_at_the_new_pin(tmp_path):
    args = _derived_state(tmp_path)
    lock = yaml.safe_load(Path(args["authority_lock_path"]).read_text())
    assert lock["authority"]["baseline_revision"] == _PIN
    assert lock["authority"]["effective_revision"] == f"Quantum-L9/.github@{_PIN}"
    assert _lock_source_revision(lock) == _PIN
    sources = lock["authority"]["current_global_sources"]
    assert (
        sources["binding_catalog.yaml"]["blob_sha"]
        == _CANONICAL_CATALOG_PINS["binding_catalog.yaml"][1]
    )


# ── the 575ed15e -> 88f6f96c delta ───────────────────────────────────────────


def test_88f6f96c_changes_exactly_binding_catalog_of_the_consumed_catalogs():
    at_pin = _semantics_blobs(_CANONICAL_GIT_OBJECTS, _PIN)
    at_prior = _semantics_blobs(_V3_48_GIT_OBJECTS, _PRIOR)
    changed = {
        name for name in _CANONICAL_CATALOG_PINS if at_pin[name] != at_prior[name]
    }
    assert changed == {"binding_catalog.yaml"}


def test_the_binding_catalog_change_is_additive():
    (_, prior_blob, _) = _HISTORICAL_REPLAY_CATALOG_PINS[_PRIOR]["binding_catalog.yaml"]
    prior = load_document_bytes(
        "binding_catalog.yaml",
        (_REPLAY_ROOT / "575ed15e" / "binding_catalog.yaml").read_bytes(),
    ).document
    current = load_document_bytes(
        "binding_catalog.yaml", (_ADMITTED / "binding_catalog.yaml").read_bytes()
    ).document
    assert (
        _git_blob_sha((_REPLAY_ROOT / "575ed15e" / "binding_catalog.yaml").read_bytes())
        == prior_blob
    )
    prior_ids = {b["id"]: b for b in prior["bindings"]}
    current_ids = {b["id"]: b for b in current["bindings"]}
    assert set(prior_ids) < set(current_ids)
    for binding_id, binding in prior_ids.items():
        assert current_ids[binding_id] == binding, binding_id
    assert "l9.binding/python-dependency-package@1" in set(current_ids) - set(prior_ids)


# ── known bad: mixed, stale and unknown revisions ────────────────────────────


def test_a_lock_mixing_the_new_pin_and_575ed15e_has_no_revision():
    lock = yaml.safe_load(Path("semantics.lock.yaml").read_text())
    lock["authority"]["current_global_sources"]["product_kinds.yaml"][
        "source_revision"
    ] = _PRIOR
    assert _lock_source_revision(lock) is None


def test_a_derived_lock_with_one_catalog_at_575ed15e_is_refused(tmp_path):
    args = _derived_state(tmp_path)
    _edit_derived_lock(
        args,
        lambda lock: lock["authority"]["current_global_sources"][
            "binding_catalog.yaml"
        ].update(source_revision=_PRIOR),
    )
    assert "source_revision:binding_catalog.yaml" in _lock_failures(args)


def test_the_575ed15e_binding_catalog_under_the_new_pin_is_refused():
    lock = yaml.safe_load(Path("semantics.lock.yaml").read_text())
    _, blob_sha, semantic_digest = _HISTORICAL_REPLAY_CATALOG_PINS[_PRIOR][
        "binding_catalog.yaml"
    ]
    lock["authority"]["current_global_sources"]["binding_catalog.yaml"].update(
        path=str(_REPLAY_ROOT / "575ed15e" / "binding_catalog.yaml"),
        blob_sha=blob_sha,
        semantic_digest=semantic_digest,
    )
    assert _pinned_catalog(lock, Path("."), "binding_catalog.yaml") is None


@pytest.mark.parametrize("stale", [_PRIOR, _V3_47, _ACBD, _DCD9])
def test_a_stale_revision_is_refused_as_the_authority_to_derive_a_lock_at(
    tmp_path, stale
):
    args = _derived_state(tmp_path)
    with pytest.raises(RevisionMismatch):
        generate_product_lock(
            topology_path=args["topology_path"],
            repository_path=args["repository_path"],
            workflow_path=args["workflow_path"],
            authority_root=args["authority_root"],
            authority_revision=stale,
            lock_path=args["authority_lock_path"],
        )


def test_an_unknown_revision_has_no_pins():
    assert _catalog_pins_for_revision("f" * 40) is None


def test_the_replay_table_names_exactly_the_prior_pins():
    assert set(_HISTORICAL_REPLAY_CATALOG_PINS) == {_DCD9, _ACBD, _V3_47, _PRIOR}


# ── the WorkflowSpec reconcile (ADR-046:81) ──────────────────────────────────


def test_both_workflow_spec_copies_are_the_admitted_88f6f96c_bytes():
    admitted_blob = _semantics_blobs(_CANONICAL_GIT_OBJECTS, _PIN)[_WORKFLOW_SPEC]
    for copy in _WORKFLOW_SPEC_COPIES:
        raw = copy.read_bytes()
        assert _git_blob_sha(raw) == admitted_blob, copy
        assert (
            hashlib.sha256(raw).hexdigest()
            == "547e6e3bc1438c46da6dc57848c8c6d111989148b83721f16fb9aa22f941b644"
        ), copy


def test_the_admitted_workflow_spec_requires_calculus_ref():
    validate.workflow_spec_schema.cache_clear()
    schema = validate.workflow_spec_schema()
    assert "calculus_ref" in schema["properties"]["workflow"]["required"]


def test_a_workflow_spec_omitting_calculus_ref_is_refused_at_stage_1():
    validate.workflow_spec_schema.cache_clear()
    document = yaml.safe_load(Path("workflow-spec.yaml").read_text())
    validate._validate_workflow_spec(document)
    del document["workflow"]["calculus_ref"]
    with pytest.raises(InvalidSpec) as refused:
        validate._validate_workflow_spec(document)
    assert refused.value.diagnostics["field"] == "workflow.calculus_ref"


# ── the workflow bindings stay a typed Unknown (ADR-046:73, 82; #323) ────────


def test_the_admitted_binding_catalog_does_not_carry_the_workflow_bindings():
    current = load_document_bytes(
        "binding_catalog.yaml", (_ADMITTED / "binding_catalog.yaml").read_bytes()
    ).document
    ids = {b["id"] for b in current["bindings"]}
    assert ids.isdisjoint(_WORKFLOW_BINDINGS)


def test_the_workflow_bindings_remain_assumed_through_the_bundle_patch_not_admitted():
    lock = yaml.safe_load(Path("semantics.lock.yaml").read_text())
    assert lock["authority"]["mode"] == "assumed_admitted_bundle"
    coordinates = lock["resolved_semantic_compiler_coordinates"]
    assert tuple(coordinates["workflow_projection_bindings"]) == _WORKFLOW_BINDINGS
    patch = (_BUNDLE / "patches" / "binding_catalog.patch").read_text()
    for binding_id in _WORKFLOW_BINDINGS:
        assert f"- id: {binding_id}" in patch, binding_id
    note = lock["authority"]["current_global_sources"]["binding_catalog.yaml"][
        "admission_note"
    ]
    assert "Quantum-L9/.github#323" in note
