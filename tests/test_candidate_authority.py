"""Candidate-only authority parsing and object-store hardening regressions."""

from __future__ import annotations

import hashlib
import os
import zlib
from dataclasses import replace
from pathlib import Path

import pytest
import yaml
from test_projection import GAR, REPOSITORY, Authority

from l9_semantic_compiler.engine import candidate_authority as candidate
from l9_semantic_compiler.engine.candidate_authority import (
    CandidateCanonicalAuthority,
    safe_candidate_blob_at,
    strict_candidate_preflight,
)
from l9_semantic_compiler.engine.errors import (
    InvalidSpec,
    RevisionMismatch,
    SemanticCompilerError,
    UnresolvedReference,
)
from l9_semantic_compiler.engine.registry import (
    CanonicalAuthority,
    _GitObjectStore,
    _sibling,
)
from l9_semantic_compiler.passes.projection import _require_selector_language


@pytest.mark.parametrize(
    ("path", "raw"),
    [
        ("x.yaml", b"a: 1\na: 2\n"),
        ("x.yaml", b"outer: {a: 1, a: 2}\n"),
        ("x.yaml", b"outer: {a: 1, '\\x61': 2}\n".replace(b"'\\x61'", b'"\\x61"')),
        ("x.yaml", b"outer: {true: 1, 'true': 2}\n"),
        ("x.yaml", b"outer: {1: a, '1': b}\n"),
        ("x.yaml", b"outer: {[a, b]: value}\n"),
        ("x.json", b'{"a":1,"a":2}'),
        ("x.json", b'{"a":{"x":1,"x":2}}'),
        ("x.json", b'{"a":1,"\\u0061":2}'),
    ],
)
def test_duplicate_or_nonstring_semantic_keys_are_rejected(path, raw):
    with pytest.raises(InvalidSpec):
        strict_candidate_preflight(path, raw)


def test_valid_alias_is_preserved_and_matches_legacy():
    raw = b"base: &x {name: example, list: [a, b]}\nfirst: *x\nsecond: *x\n"
    parsed = strict_candidate_preflight("input.yaml", raw)
    assert parsed == yaml.safe_load(raw)
    assert parsed["base"] is parsed["first"] is parsed["second"]
    # A quoted literal is not a YAML merge directive.
    assert strict_candidate_preflight("input.yaml", b'"<<": literal\n') == {
        "<<": "literal"
    }


def test_merges_cycles_and_alias_expansion_fail_before_construction(monkeypatch):
    constructed = []
    monkeypatch.setattr(yaml, "safe_load", lambda *_: constructed.append(True))
    bomb = "a0: &a0 [x]\n" + "".join(
        f"a{i}: &a{i} [" + ", ".join([f"*a{i - 1}"] * 10) + "]\n" for i in range(1, 8)
    )
    merge_bomb = "a0: &a0 {base: value}\n" + "".join(
        f"a{i}: &a{i} {{<<: [" + ", ".join([f"*a{i - 1}"] * 10) + "]}\n"
        for i in range(1, 8)
    )
    for text in (bomb, merge_bomb, "a: &x [*x]\n", "a: &x {self: *x}\n"):
        with pytest.raises(InvalidSpec):
            strict_candidate_preflight("bomb.yaml", text.encode())
    assert constructed == []


def test_preflight_bounds_bytes_nodes_depth_and_aliases(monkeypatch):
    monkeypatch.setattr(candidate, "MAX_DOCUMENT_BYTES", 40)
    with pytest.raises(InvalidSpec, match="byte limit"):
        strict_candidate_preflight("x.yaml", b"a: " + b"a" * 40)
    monkeypatch.setattr(candidate, "MAX_DOCUMENT_BYTES", 10_000)
    monkeypatch.setattr(candidate, "MAX_DEPTH", 3)
    for path, raw in (("x.yaml", b"a: [[[x]]]\n"), ("x.json", b'{"a":[[[1]]]}')):
        with pytest.raises(InvalidSpec, match="depth"):
            strict_candidate_preflight(path, raw)
    monkeypatch.setattr(candidate, "MAX_DEPTH", 96)
    monkeypatch.setattr(candidate, "MAX_ALIASES", 1)
    with pytest.raises(InvalidSpec, match="alias limit"):
        strict_candidate_preflight("x.yaml", b"a: &a x\nb: *a\nc: *a\n")
    monkeypatch.setattr(candidate, "MAX_EVENTS", 5)
    for path, raw in (("x.yaml", b"a: [1, 2, 3]\n"), ("x.json", b"[1,2,3,4,5,6]")):
        with pytest.raises(InvalidSpec, match="limit"):
            strict_candidate_preflight(path, raw)


def test_expanded_alias_depth_is_bounded_even_when_syntax_is_shallow(monkeypatch):
    monkeypatch.setattr(candidate, "MAX_DEPTH", 5)
    raw = b"a: &a [x]\nb: &b [*a]\nc: &c [*b]\nd: &d [*c]\ne: [*d]\n"
    with pytest.raises(InvalidSpec, match="depth"):
        strict_candidate_preflight("x.yaml", raw)


@pytest.fixture
def object_db(tmp_path):
    root = tmp_path / "repository"
    (root / ".git/objects").mkdir(parents=True)

    def put(kind, content):
        raw = kind + b" " + str(len(content)).encode() + b"\0" + content
        oid = hashlib.sha1(raw, usedforsecurity=False).hexdigest()
        target = root / ".git/objects" / oid[:2] / oid[2:]
        target.parent.mkdir(exist_ok=True)
        target.write_bytes(zlib.compress(raw))
        return oid

    def entry(mode, name, oid):
        return mode + b" " + name + b"\0" + bytes.fromhex(oid)

    return root, _GitObjectStore(root), put, entry


def test_safe_blob_reads_verified_bytes_and_refuses_dirty_fallback(object_db):
    root, store, put, entry = object_db
    blob = put(b"blob", b"pinned")
    inner = put(b"tree", entry(b"100644", b"file.yaml", blob))
    tree = put(b"tree", entry(b"40000", b"dir", inner))
    assert safe_candidate_blob_at(store, tree, "dir/file.yaml") == b"pinned"
    (root / "missing.yaml").write_text("dirty")
    with pytest.raises(UnresolvedReference, match="absent"):
        safe_candidate_blob_at(store, tree, "missing.yaml")
    loose = root / ".git/objects" / blob[:2] / blob[2:]
    loose.write_bytes(zlib.compress(b"blob 6\0tamper"))
    with pytest.raises(RevisionMismatch):
        safe_candidate_blob_at(store, tree, "dir/file.yaml")


@pytest.mark.parametrize(
    "mode", [b"100644", b"100755", b"120000", b"160000", b"040001"]
)
def test_unsafe_intermediate_mode_rejected_even_if_object_is_a_tree(object_db, mode):
    _, store, put, entry = object_db
    blob = put(b"blob", b"content")
    inner = put(b"tree", entry(b"100644", b"f", blob))
    tree = put(b"tree", entry(mode, b"d", inner))
    # Demonstrates the legacy reader's missing intermediate-mode check.
    assert store.blob_at(tree, "d/f") == b"content"
    with pytest.raises(UnresolvedReference, match="intermediate"):
        safe_candidate_blob_at(store, tree, "d/f")


@pytest.mark.parametrize("mode", [b"120000", b"160000", b"40000", b"100664"])
def test_unsafe_leaf_modes_rejected(object_db, mode):
    _, store, put, entry = object_db
    blob = put(b"blob", b"content")
    tree = put(b"tree", entry(mode, b"file", blob))
    with pytest.raises(UnresolvedReference, match="regular"):
        safe_candidate_blob_at(store, tree, "file")


def test_alternate_directory_mode_and_executable_file_are_allowed(object_db):
    _, store, put, entry = object_db
    blob = put(b"blob", b"executable")
    inner = put(b"tree", entry(b"100755", b"f", blob))
    tree = put(b"tree", entry(b"040000", b"d", inner))
    assert safe_candidate_blob_at(store, tree, "d/f") == b"executable"


def test_ambiguous_and_malformed_git_trees_rejected(object_db):
    _, store, put, entry = object_db
    blob = put(b"blob", b"content")
    for content in (
        entry(b"100644", b"f", blob) + entry(b"100755", b"f", blob),
        entry(b"100644", b"f", blob) + entry(b"100644", b"other", blob) * 2,
        b"100644 f\0" + b"\x00" * 19,
        entry(b"100644", b"bad/name", blob),
        entry(b"abc", b"f", blob),
    ):
        tree = put(b"tree", content)
        with pytest.raises(UnresolvedReference):
            safe_candidate_blob_at(store, tree, "f")


def test_tree_and_leaf_objects_have_expected_types(object_db):
    _, store, put, entry = object_db
    blob = put(b"blob", b"content")
    bad_intermediate = put(b"tree", entry(b"40000", b"d", blob))
    with pytest.raises(UnresolvedReference, match="non-tree"):
        safe_candidate_blob_at(store, bad_intermediate, "d/f")
    child_tree = put(b"tree", b"")
    bad_leaf = put(b"tree", entry(b"100644", b"f", child_tree))
    with pytest.raises(UnresolvedReference, match="does not name a blob"):
        safe_candidate_blob_at(store, bad_leaf, "f")


@pytest.mark.parametrize(
    "path", ["./x", "a//x", "a/../x", "/a", "a/./x", "a/", "", "a\\x", "a:x", "a\n"]
)
def test_raw_path_spelling_rejected_before_traversal(object_db, path):
    _, store, put, _ = object_db
    tree = put(b"tree", b"")
    with pytest.raises(UnresolvedReference, match="non-normalized"):
        safe_candidate_blob_at(store, tree, path)


def _open(authority):
    return CandidateCanonicalAuthority(
        authority.root, authority.revision, repository=REPOSITORY
    )


@pytest.fixture
def authority(tmp_path):
    return Authority(tmp_path / "authority")


def test_candidate_preserves_v1_values_raw_digests_and_selector_behavior(authority):
    hardened = _open(authority)
    legacy = authority.open()
    profile = hardened.resolve_profile(GAR)
    assert profile.record == legacy.resolve_profile(GAR).record
    assert (
        _require_selector_language(hardened).digest
        == _require_selector_language(legacy).digest
    )
    source = hardened.resolve_source(profile.catalog, "authority_model")
    old = legacy.resolve_source(legacy.resolve_profile(GAR).catalog, "authority_model")
    assert source.document.document == old.document.document
    assert source.document.digest == old.document.digest
    raw = (authority.root / source.document.path).read_bytes()
    assert source.document.digest == "sha256:" + hashlib.sha256(raw).hexdigest()
    assert hardened.load(source.document.path) is source.document


@pytest.mark.parametrize(
    "file,selected_source",
    [
        ("generic_compiler_manifest.yaml", False),
        ("compiler_contract.yaml", False),
        ("projection_artifact.schema.yaml", False),
        ("selector_model.yaml", False),
        ("canonical_sources.yaml", False),
        ("projection_profiles.yaml", False),
        ("authority_model.yaml", True),
    ],
)
def test_every_consumed_authority_blob_is_preflighted(authority, file, selected_source):
    path = authority.root / "semantics" / file
    path.write_text(path.read_text() + "\nattack: {nested: 1, nested: 2}\n")
    authority.commit("nested duplicate attack")
    legacy = authority.open()  # Legacy behavior is intentionally unchanged.
    assert legacy.load("semantics/" + file).document["attack"]["nested"] == 2
    with pytest.raises(InvalidSpec, match="duplicate"):
        hardened = _open(authority)
        if selected_source:
            hardened.resolve_source(
                hardened.resolve_profile(GAR).catalog, "authority_model"
            )


@pytest.mark.parametrize(
    "unsafe",
    [
        "./compiler_contract.yaml",
        "x//compiler_contract.yaml",
        "../compiler_contract.yaml",
    ],
)
@pytest.mark.parametrize(
    "field", ["manifest", "registry", "profiles", "catalogs", "source"]
)
def test_declared_raw_paths_checked_before_sibling_normalization(
    authority, unsafe, field, monkeypatch
):
    calls = []

    def tracked(base, name):
        calls.append(name)
        return _sibling(base, name)

    # The inherited registry call sites resolve _sibling in the registry module.
    monkeypatch.setattr("l9_semantic_compiler.engine.registry._sibling", tracked)
    if field == "manifest":
        authority.edit(
            "generic_compiler_manifest.yaml",
            lambda d: d["requires"]["contracts"].__setitem__(0, unsafe),
        )
    elif field == "registry":
        authority.edit(
            "compiler_contract.yaml",
            lambda d: d["inputs"]["canonical_sources"].__setitem__("registry", unsafe),
        )
    elif field in ("profiles", "catalogs"):
        authority.edit(
            "compiler_contract.yaml",
            lambda d: d["inputs"][field].__setitem__(0, unsafe),
        )
    else:
        authority.edit(
            "projection_profiles.yaml",
            lambda d: d["source_classes"]["authority_model"].__setitem__(
                "canonical_artifact", unsafe
            ),
        )
    with pytest.raises(UnresolvedReference, match="non-normalized"):
        _open(authority)
    assert unsafe not in calls


def test_manifest_unconsumed_requires_are_also_checked(authority):
    authority.edit(
        "generic_compiler_manifest.yaml",
        lambda d: d["requires"]["semantic_catalogs"].__setitem__(
            0, "./vocabulary.yaml"
        ),
    )
    with pytest.raises(UnresolvedReference, match="non-normalized"):
        _open(authority)


def test_resolve_source_checks_postload_raw_path_and_untrusted_catalog(authority):
    hardened = _open(authority)
    catalog = hardened.resolve_profile(GAR).catalog
    other = authority.open().resolve_profile(GAR).catalog
    with pytest.raises(UnresolvedReference, match="not loaded"):
        hardened.resolve_source(other, "authority_model")
    catalog.document["source_classes"]["authority_model"]["canonical_artifact"] = (
        "./authority_model.yaml"
    )
    with pytest.raises(UnresolvedReference, match="non-normalized"):
        hardened.resolve_source(catalog, "authority_model")


def test_preflight_legacy_representation_disagreement_is_rejected(
    authority, monkeypatch
):
    load = candidate.load_document_bytes

    def altered(path, raw):
        original = load(path, raw)
        return replace(original, document={**original.document, "injected": True})

    monkeypatch.setattr(candidate, "load_document_bytes", altered)
    with pytest.raises(RevisionMismatch, match="interpretations differ"):
        _open(authority)


def test_candidate_manifest_is_preflighted_even_before_other_loads(authority):
    path = authority.root / "semantics/generic_compiler_manifest.yaml"
    path.write_text(path.read_text() + "\ncanonical: false\n")
    authority.commit("duplicate manifest canonical")
    with pytest.raises(InvalidSpec, match="duplicate"):
        _open(authority)


def test_no_legacy_v1_loader_change_for_duplicate_source(authority):
    path = authority.root / "semantics/authority_model.yaml"
    path.write_text(path.read_text() + "\nlegacy_fixture: {x: 1, x: 2}\n")
    authority.commit("duplicate source")
    legacy = authority.open()
    assert isinstance(legacy, CanonicalAuthority)
    loaded = legacy.load("semantics/authority_model.yaml")
    assert loaded.document["legacy_fixture"]["x"] == 2
    with pytest.raises(InvalidSpec):
        _open(authority).load("semantics/authority_model.yaml")


# Optional integration: the real Quantum-L9/.github candidate is not vendored.
# Point L9_CANDIDATE_AUTHORITY_ROOT at any Git checkout that contains commit
# 290bcd90 (a shallow fetch of that commit suffices). Removal trigger: a vendored
# or CI-provisioned candidate object store makes this unconditional.
_REAL_CANDIDATE_ROOT_ENV = "L9_CANDIDATE_AUTHORITY_ROOT"


def test_real_pinned_candidate_if_available():
    configured = os.environ.get(_REAL_CANDIDATE_ROOT_ENV)
    if not configured:
        pytest.skip(f"{_REAL_CANDIDATE_ROOT_ENV} not set; real candidate not vendored")
    root = Path(configured)
    revision = "290bcd90378577392640cea9c6053c178423f0da"
    if not (root / ".git").exists():
        pytest.skip("real candidate Git object store unavailable")
    try:
        _GitObjectStore(root).commit_tree(revision)
    except SemanticCompilerError:
        pytest.skip("pinned real candidate commit unavailable")
    hardened = CandidateCanonicalAuthority(root, revision, repository=REPOSITORY)
    legacy = CanonicalAuthority(root, revision, repository=REPOSITORY)
    profile = hardened.resolve_profile("l9.projection/authority-resolution@1")
    old_profile = legacy.resolve_profile(profile.ref)
    assert profile.digest == old_profile.digest
    assert (
        _require_selector_language(hardened).digest
        == _require_selector_language(legacy).digest
    )
    for cls in ("invariants", "contracts", "authority_model", "artifact_model"):
        source = hardened.resolve_source(profile.catalog, cls)
        old = legacy.resolve_source(old_profile.catalog, cls)
        assert source.document.digest == old.document.digest
        assert source.document.document == old.document.document
    model = hardened.resolve_source(
        profile.catalog, "authority_model"
    ).document.document
    assert (
        model["admission_rules"]["global_requirements"]
        is model["global_admission_rules"]["requirements"]
    )
    assert (
        model["fixture_admission"]["inherits_global_requirements"]
        is model["global_admission_rules"]["requirements"]
    )
