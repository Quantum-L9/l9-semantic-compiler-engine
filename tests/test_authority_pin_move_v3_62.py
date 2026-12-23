"""The canonical Quantum-L9/.github pin moved 88f6f96c (v3.55.0) -> 218057b0 (v3.62.0).

Operator ruling, campaign COG-SEMANTIC-REBIRTH-01, 2026-12-22 (docs/adr/0012): the pin moves to an
admitted Foundation revision at or after v3.58.0, overriding the earlier "pin stays" rulings
MC-A252 / MC-A276 for that campaign. 218057b0 is .github main at #434, the merge that carries the
owner's AdmissionDecisionPacket for Semantic Foundation v3.62.0
(docs/semantic-foundation/v3.62.0/admission-decision.json: decision ``admit``, candidate d16b0a6f,
owner record issue comment 7878942677); its semantics/ tree is the approved tree 1643885e. These
tests prove the move offline, from the real git objects of both revisions (commit -> root tree ->
semantics/ tree, each verified against its own object id), mirroring the earlier pin moves:

* the new pin: _CANONICAL_AUTHORITY_REVISION is 218057b0 and its semantics/ tree is 1643885e;
  every pinned catalog's admitted bytes are the blob its pin names, that blob is the one 218057b0
  names, and its semantic digest matches; the self-host lock binds every revision-bound catalog at
  that one revision; mixed, stale and unknown revisions are refused.
* the delta: of the catalogs 88f6f96c pinned, binding_catalog.yaml and technology_capabilities.yaml
  change bytes. The technology id ``gate-sdk`` is renamed ``gate-sdk-transport`` and nothing else in
  that catalog changes; the binding catalog follows the rename in python-gate-node@1 and adds one
  validation binding, with every other binding unchanged.
* the v2 contract: implementation_ir_v2.schema.yaml (l9.schema/implementation-ir@2, carrying the
  v3.58.0 composition-root disposition consumer_owned) is pinned for the first time and is a lock
  source exactly for a product kind whose target binding declares that it consumes
  l9.implementation-ir/v2.
* the replays: 88f6f96c, 575ed15e, 95015fcb and acbd296b override binding_catalog.yaml and
  technology_capabilities.yaml and never resolve the v2 contract (tests/test_authority_pin_move_v3_55,
  _v3_48, _v3_47).
* the WorkflowSpec copies and the two workflow bindings are unchanged by the move: the copies are
  still the admitted blob, and the bindings are still a typed Unknown assumed through the
  admitted_bundle patch (Quantum-L9/.github#323), never claimed admitted.
"""

from __future__ import annotations

import copy
import hashlib
from pathlib import Path

import pytest
import yaml
from test_authority_pin_move_v3_47 import _object, _semantics_blobs, _tree
from test_authority_pin_move_v3_55 import _PIN_GIT_OBJECTS as _V3_55_GIT_OBJECTS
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
from l9_semantic_compiler.passes.implementation import (
    CONSUMER_OWNED,
    IMPLEMENTATION_IR_V2_SCHEMA_ARTIFACT,
    ImplementationAuthority,
    binding_consumes_ir_v2,
)
from l9_semantic_compiler.passes.python_node import (
    REPLAY_TRANSPORT_TECHNOLOGIES,
    TRANSPORT_TECHNOLOGY,
)
from l9_semantic_compiler.product.compiler import (
    _CANONICAL_AUTHORITY_REVISION,
    _CANONICAL_CATALOG_PINS,
    _HISTORICAL_REPLAY_CATALOG_PINS,
    _REPLAY_UNPINNED_CATALOGS,
    _applicable_catalogs,
    _catalog_pins_for_revision,
    _git_blob_sha,
    _lock_source_revision,
    _pinned_catalog,
    generate_product_lock,
)

_PIN = "218057b03a76f7af51cf51f5cc647831b1de772e"
_APPROVED_SEMANTICS_TREE = "1643885ea5e6631ed9df2609b305f8ea23a5de87"
_PRIOR = "88f6f96c2c1d7b61d7be3ede05df603f2174110b"
_V3_48 = "575ed15e534530ae9f94af3b50fbdd37a12535dc"
_V3_47 = "95015fcb19fa5125073d38b1f706088676853598"
_ACBD = "acbd296b0714d83000e4262c737e4aa34ace32d3"
_DCD9 = "dcd9d0092740756c19ac681d399bd438409bdc52"
_ADMITTED = Path("authority/admitted/.github")
_REPLAY_ROOT = Path("authority/replay")
_BUNDLE = Path("authority/admitted/semantic-compiler-foundation")
_V2_SCHEMA = "implementation_ir_v2.schema.yaml"
_FIRST_PINNED_BY_ADR_0015 = {
    "compilation_profiles.yaml",
    "solver_catalog.yaml",
    "law_ir.schema.yaml",
    "port_obligation_ir.schema.yaml",
}
# Pinned before, in their own table; lock sources of a product since docs/adr/0017.
_LOCKABLE_SINCE_ADR_0017 = {"architecture_patterns.yaml", "derivation_profiles.yaml"}
_CHANGED = {"binding_catalog.yaml", "technology_capabilities.yaml"}
_WORKFLOW_SPEC = "workflow_spec.schema.yaml"
_WORKFLOW_SPEC_COPIES = (
    _BUNDLE / "semantics" / _WORKFLOW_SPEC,
    Path("src/l9_semantic_compiler/resources") / _WORKFLOW_SPEC,
)
_WORKFLOW_BINDINGS = (
    "l9.binding/workflow-spec-to-semantic-compiler-plan@1",
    "l9.binding/workflow-stage-context@1",
)


def _admitted(name: str) -> dict:
    return load_document_bytes(name, (_ADMITTED / name).read_bytes()).document


def _replayed(name: str) -> dict:
    return load_document_bytes(
        name, (_REPLAY_ROOT / "88f6f96c" / name).read_bytes()
    ).document


# ── the new pin, by bytes ─────────────────────────────────────────────────────


def test_218057b0_is_the_canonical_pin():
    assert _CANONICAL_AUTHORITY_REVISION == _PIN
    assert _PIN in _CANONICAL_GIT_OBJECTS
    assert _PIN not in _HISTORICAL_REPLAY_CATALOG_PINS
    assert _catalog_pins_for_revision(_PIN) is _CANONICAL_CATALOG_PINS


def test_the_pin_names_the_approved_semantics_tree():
    kind, body = _object(_CANONICAL_GIT_OBJECTS, _PIN)
    assert kind == "commit"
    root = body.decode().splitlines()[0].removeprefix("tree ")
    assert _tree(_CANONICAL_GIT_OBJECTS, root)["semantics"] == _APPROVED_SEMANTICS_TREE


def test_every_pinned_catalog_is_the_blob_218057b0_names():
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
        assert document["canonical"] is True, name


def test_every_vendored_catalog_with_a_source_revision_is_the_218057b0_blob():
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
    # The eleven catalogs bound at 88f6f96c, the v2 contract, and the four sources
    # docs/adr/0015 binds: the two stage-profile catalogs and the law-ir and port-obligation-ir
    # schemas.
    assert bound == 16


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
    for name in _CHANGED:
        assert sources[name]["blob_sha"] == _CANONICAL_CATALOG_PINS[name][1], name


# ── the 88f6f96c -> 218057b0 delta ───────────────────────────────────────────


def test_218057b0_changes_exactly_two_of_the_catalogs_88f6f96c_pinned():
    at_pin = _semantics_blobs(_CANONICAL_GIT_OBJECTS, _PIN)
    at_prior = _semantics_blobs(_V3_55_GIT_OBJECTS, _PRIOR)
    carried = set(_CANONICAL_CATALOG_PINS) - _REPLAY_UNPINNED_CATALOGS[_PRIOR]
    assert {name for name in carried if at_pin[name] != at_prior[name]} == _CHANGED
    assert set(_HISTORICAL_REPLAY_CATALOG_PINS[_PRIOR]) == _CHANGED


def test_the_technology_catalog_change_is_exactly_the_transport_id_rename():
    prior, current = (
        _replayed("technology_capabilities.yaml"),
        _admitted("technology_capabilities.yaml"),
    )
    renamed = copy.deepcopy(prior)
    hits = [t for t in renamed["technologies"] if t["id"] == "gate-sdk"]
    assert len(hits) == 1
    hits[0]["id"] = TRANSPORT_TECHNOLOGY
    assert renamed == current
    assert TRANSPORT_TECHNOLOGY == "gate-sdk-transport"
    assert REPLAY_TRANSPORT_TECHNOLOGIES == {"gate-sdk"}
    assert "gate-sdk" not in {t["id"] for t in current["technologies"]}


def test_the_binding_catalog_change_is_the_rename_plus_one_added_binding():
    prior, current = (
        _replayed("binding_catalog.yaml"),
        _admitted("binding_catalog.yaml"),
    )
    prior_ids = {b["id"]: b for b in prior["bindings"]}
    current_ids = {b["id"]: b for b in current["bindings"]}
    assert set(current_ids) - set(prior_ids) == {
        "l9.binding/validation/local-sat-law-ir@1"
    }
    assert set(prior_ids) < set(current_ids)
    changed = {i for i, b in prior_ids.items() if current_ids[i] != b}
    assert changed == {"l9.binding/python-gate-node@1"}
    renamed = copy.deepcopy(prior_ids["l9.binding/python-gate-node@1"])
    assert renamed["target"]["transport_technology"] == "gate-sdk"
    renamed["target"]["transport_technology"] = TRANSPORT_TECHNOLOGY
    assert renamed == current_ids["l9.binding/python-gate-node@1"]
    # Nothing outside ``bindings`` changes.
    assert {k: v for k, v in prior.items() if k != "bindings"} == {
        k: v for k, v in current.items() if k != "bindings"
    }


def test_every_target_binding_technology_is_registered_at_the_new_pin():
    technologies = {
        t["id"] for t in _admitted("technology_capabilities.yaml")["technologies"]
    }
    for binding in _admitted("binding_catalog.yaml")["bindings"]:
        if binding.get("class") != "target":
            continue
        target = binding.get("target") or {}
        for key in ("technology", "transport_technology"):
            if target.get(key) is not None:
                assert target[key] in technologies, (binding["id"], key)


# ── the v2 contract, first pinned here ───────────────────────────────────────


def test_the_v2_contract_is_pinned_and_admits_a_consumer_owned_root():
    artifact_id, blob_sha, _ = _CANONICAL_CATALOG_PINS[_V2_SCHEMA]
    assert artifact_id == IMPLEMENTATION_IR_V2_SCHEMA_ARTIFACT
    assert _semantics_blobs(_CANONICAL_GIT_OBJECTS, _PIN)[_V2_SCHEMA] == blob_sha
    # 88f6f96c carried a v2 schema too, at different bytes, without the disposition.
    assert _semantics_blobs(_V3_55_GIT_OBJECTS, _PRIOR)[_V2_SCHEMA] != blob_sha
    authority = ImplementationAuthority(
        revision=_PIN,
        schema=_admitted(_V2_SCHEMA),
        binding_catalog={},
        technology_catalog={},
    )
    assert authority.emits_v2 and authority.admits_consumer_owned_root
    root = authority.schema["properties"]["composition"]["properties"]["root"]
    assert CONSUMER_OWNED in root["properties"]["disposition"]["enum"]


def test_no_replay_revision_resolves_the_v2_contract():
    assert set(_REPLAY_UNPINNED_CATALOGS) == set(_HISTORICAL_REPLAY_CATALOG_PINS)
    for revision, unpinned in _REPLAY_UNPINNED_CATALOGS.items():
        # docs/adr/0015 pins four more sources for the first time at 218057b0, and docs/adr/0017
        # makes two already pinned ones lockable.
        assert unpinned == {
            _V2_SCHEMA,
            *_FIRST_PINNED_BY_ADR_0015,
            *_LOCKABLE_SINCE_ADR_0017,
        }, revision
        assert unpinned.isdisjoint(_catalog_pins_for_revision(revision)), revision


def test_the_v2_contract_is_a_lock_source_exactly_where_a_binding_consumes_v2():
    kinds, bindings = _admitted("product_kinds.yaml"), _admitted("binding_catalog.yaml")
    consuming = {
        (b.get("applies_to") or {}).get("product_kind")
        for b in bindings["bindings"]
        if b.get("class") == "target" and binding_consumes_ir_v2(b)
    }
    assert consuming == {"dependency"}
    for kind, archetype in (("node", "node_archetypes.yaml"), ("dependency", None)):
        applicable = set(
            _applicable_catalogs({"product": {"kind": kind}}, kinds, bindings)
        )
        assert (_V2_SCHEMA in applicable) is (kind in consuming), kind
        if archetype:
            assert archetype in applicable
    # Without the binding catalog nothing declares a v2 consumer, so v2 is never applicable.
    assert _V2_SCHEMA not in _applicable_catalogs(
        {"product": {"kind": "dependency"}}, kinds
    )


def test_a_node_derived_lock_carries_no_v2_contract(tmp_path):
    args = _derived_state(tmp_path)
    lock = yaml.safe_load(Path(args["authority_lock_path"]).read_text())
    assert _V2_SCHEMA not in lock["authority"]["current_global_sources"]
    assert _lock_failures(args) == []


def test_a_node_derived_lock_naming_the_v2_contract_is_refused(tmp_path):
    args = _derived_state(tmp_path)
    _, blob_sha, semantic_digest = _CANONICAL_CATALOG_PINS[_V2_SCHEMA]
    lock_dir = Path(args["authority_lock_path"]).parent
    sources = yaml.safe_load(Path(args["authority_lock_path"]).read_text())[
        "authority"
    ]["current_global_sources"]
    relative = str(Path(sources["binding_catalog.yaml"]["path"]).parent / _V2_SCHEMA)
    (lock_dir / relative).write_bytes((_ADMITTED / _V2_SCHEMA).read_bytes())
    _edit_derived_lock(
        args,
        lambda lock: lock["authority"]["current_global_sources"].update(
            {
                _V2_SCHEMA: {
                    "blob_sha": blob_sha,
                    "path": relative,
                    "semantic_digest": semantic_digest,
                    "source_revision": _PIN,
                }
            }
        ),
    )
    assert f"source_not_applicable:{_V2_SCHEMA}" in _lock_failures(args)


# ── known bad: mixed, stale and unknown revisions ────────────────────────────


def test_a_lock_mixing_the_new_pin_and_88f6f96c_has_no_revision():
    lock = yaml.safe_load(Path("semantics.lock.yaml").read_text())
    lock["authority"]["current_global_sources"]["product_kinds.yaml"][
        "source_revision"
    ] = _PRIOR
    assert _lock_source_revision(lock) is None


@pytest.mark.parametrize("stale", [_PRIOR, _V3_48, _V3_47, _ACBD, _DCD9])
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


def test_the_replay_table_names_exactly_the_prior_pins():
    assert set(_HISTORICAL_REPLAY_CATALOG_PINS) == {
        _DCD9,
        _ACBD,
        _V3_47,
        _V3_48,
        _PRIOR,
    }


# ── the WorkflowSpec copies (ADR-046:81) are unchanged by the move ───────────


def test_both_workflow_spec_copies_are_the_admitted_218057b0_bytes():
    admitted_blob = _semantics_blobs(_CANONICAL_GIT_OBJECTS, _PIN)[_WORKFLOW_SPEC]
    assert admitted_blob == _semantics_blobs(_V3_55_GIT_OBJECTS, _PRIOR)[_WORKFLOW_SPEC]
    for path in _WORKFLOW_SPEC_COPIES:
        raw = path.read_bytes()
        assert _git_blob_sha(raw) == admitted_blob, path
        assert (
            hashlib.sha256(raw).hexdigest()
            == "547e6e3bc1438c46da6dc57848c8c6d111989148b83721f16fb9aa22f941b644"
        ), path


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
    ids = {b["id"] for b in _admitted("binding_catalog.yaml")["bindings"]}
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
