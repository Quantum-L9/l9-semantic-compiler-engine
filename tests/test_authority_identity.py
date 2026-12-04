"""Authority identity regressions.

The typed identity binds the repository, the exact revision, the replay mode and
the sha256 of every document the authority loaded, computed from the git object
store bytes. Fixtures are real git repositories built the same way as
``test_candidate_authority.py``; no digest, revision or owner is invented.
"""

from __future__ import annotations

import hashlib

import pytest
from test_projection import REPOSITORY, Authority

from l9_semantic_compiler.engine.candidate_authority import (
    CandidateCanonicalAuthority,
)
from l9_semantic_compiler.engine.canonical import canonical_json, digest
from l9_semantic_compiler.engine.errors import InvalidRequest, UnresolvedReference
from l9_semantic_compiler.engine.registry import (
    AuthorityIdentity,
    CanonicalAuthority,
)

AUTHORITIES = [CanonicalAuthority, CandidateCanonicalAuthority]


@pytest.fixture
def authority(tmp_path):
    return Authority(tmp_path / "authority")


def _changed(sha256_digest: str) -> str:
    """Return a definitely different sha256 digest by flipping the last hex char."""
    return sha256_digest[:-1] + ("0" if sha256_digest[-1] != "0" else "1")


def _open(cls, authority, revision, *, mode, expected_identity=None):
    return cls(
        authority.root,
        revision,
        repository=REPOSITORY,
        mode=mode,
        expected_identity=expected_identity,
    )


@pytest.mark.parametrize("cls", AUTHORITIES)
def test_current_and_historical_revisions_load_exact_identities(cls, authority):
    historical_rev = authority.revision
    authority.edit("authority_model.yaml", lambda d: d.update({"note": "advanced"}))
    current_rev = authority.revision

    current = _open(cls, authority, current_rev, mode="current")
    historical = _open(cls, authority, historical_rev, mode="historical_replay")

    assert current.identity.repository == REPOSITORY
    assert current.identity.revision == current_rev
    assert current.identity.mode == "current"
    assert historical.identity.repository == REPOSITORY
    assert historical.identity.revision == historical_rev
    assert historical.identity.mode == "historical_replay"
    assert current.identity != historical.identity

    # Each revision loads with its exact, caller-declared identity.
    reopened_current = _open(
        cls,
        authority,
        current_rev,
        mode="current",
        expected_identity=current.identity,
    )
    reopened_historical = _open(
        cls,
        authority,
        historical_rev,
        mode="historical_replay",
        expected_identity=historical.identity,
    )
    assert reopened_current.identity == current.identity
    assert reopened_historical.identity == historical.identity


def test_identity_binds_every_loaded_document(authority):
    opened = _open(CanonicalAuthority, authority, authority.revision, mode="current")
    loaded = [
        opened.manifest,
        opened.source_registry,
        *opened.profile_catalogs,
        *opened.contracts.values(),
        *opened.artifact_schemas.values(),
        *opened.compiler_catalogs.values(),
    ]
    by_path = {doc.path: doc.digest for doc in loaded}
    assert opened.identity.document_digests == by_path
    assert opened.identity.documents == tuple(sorted(by_path.items()))
    # The manifest digest is computed from the committed bytes, never invented.
    raw = (authority.root / "semantics/generic_compiler_manifest.yaml").read_bytes()
    assert by_path["semantics/generic_compiler_manifest.yaml"] == (
        "sha256:" + hashlib.sha256(raw).hexdigest()
    )


@pytest.mark.parametrize("cls", AUTHORITIES)
def test_mismatched_revision_is_refused(cls, authority):
    expected = AuthorityIdentity(REPOSITORY, "f" * 40, "current", ())
    with pytest.raises(InvalidRequest) as caught:
        _open(
            cls,
            authority,
            authority.revision,
            mode="current",
            expected_identity=expected,
        )
    assert caught.value.diagnostics["revision"] == {
        "expected": "f" * 40,
        "observed": authority.revision,
    }


@pytest.mark.parametrize("cls", AUTHORITIES)
def test_mismatched_mode_is_refused(cls, authority):
    expected = AuthorityIdentity(
        REPOSITORY, authority.revision, "historical_replay", ()
    )
    with pytest.raises(InvalidRequest) as caught:
        _open(
            cls,
            authority,
            authority.revision,
            mode="current",
            expected_identity=expected,
        )
    assert caught.value.diagnostics["mode"] == {
        "expected": "historical_replay",
        "observed": "current",
    }


@pytest.mark.parametrize("cls", AUTHORITIES)
def test_mismatched_repository_is_refused(cls, authority):
    expected = AuthorityIdentity(
        "Quantum-L9/elsewhere", authority.revision, "current", ()
    )
    with pytest.raises(InvalidRequest) as caught:
        _open(
            cls,
            authority,
            authority.revision,
            mode="current",
            expected_identity=expected,
        )
    assert caught.value.diagnostics["repository"] == {
        "expected": "Quantum-L9/elsewhere",
        "observed": REPOSITORY,
    }


@pytest.mark.parametrize("cls", AUTHORITIES)
def test_changed_document_digest_is_refused(cls, authority):
    observed = _open(cls, authority, authority.revision, mode="current")
    path = observed.identity.documents[0][0]
    declared = dict(observed.identity.documents)
    declared[path] = _changed(declared[path])
    expected = AuthorityIdentity(
        REPOSITORY, authority.revision, "current", tuple(sorted(declared.items()))
    )
    with pytest.raises(InvalidRequest) as caught:
        _open(
            cls,
            authority,
            authority.revision,
            mode="current",
            expected_identity=expected,
        )
    assert caught.value.diagnostics["document"] == path
    assert caught.value.diagnostics["expected_digest"] == declared[path]
    assert (
        caught.value.diagnostics["observed_digest"]
        == observed.identity.document_digests[path]
    )


@pytest.mark.parametrize("cls", AUTHORITIES)
def test_declared_document_not_loaded_is_refused(cls, authority):
    expected = AuthorityIdentity(
        REPOSITORY,
        authority.revision,
        "current",
        (("semantics/not_loaded.yaml", "sha256:" + "0" * 64),),
    )
    with pytest.raises(UnresolvedReference) as caught:
        _open(
            cls,
            authority,
            authority.revision,
            mode="current",
            expected_identity=expected,
        )
    assert caught.value.diagnostics["document"] == "semantics/not_loaded.yaml"


@pytest.mark.parametrize("cls", AUTHORITIES)
def test_invalid_mode_is_refused(cls, authority):
    with pytest.raises(InvalidRequest) as caught:
        cls(
            authority.root,
            authority.revision,
            repository=REPOSITORY,
            mode="future",
        )
    assert caught.value.diagnostics["mode"] == "future"


@pytest.mark.parametrize("cls", AUTHORITIES)
def test_replaying_historical_revision_twice_yields_byte_identical_identities(
    cls, authority
):
    historical_rev = authority.revision
    authority.edit("authority_model.yaml", lambda d: d.update({"note": "advanced"}))
    first = _open(cls, authority, historical_rev, mode="historical_replay")
    second = _open(cls, authority, historical_rev, mode="historical_replay")
    assert first.identity == second.identity
    assert canonical_json(first.identity) == canonical_json(second.identity)
    assert digest(first.identity) == digest(second.identity)


def test_candidate_and_legacy_identities_agree(authority):
    legacy = _open(CanonicalAuthority, authority, authority.revision, mode="current")
    hardened = _open(
        CandidateCanonicalAuthority, authority, authority.revision, mode="current"
    )
    assert legacy.identity == hardened.identity


@pytest.mark.parametrize("cls", AUTHORITIES)
def test_expected_identity_without_documents_is_refused(cls, authority):
    observed = _open(cls, authority, authority.revision, mode="current")
    expected = {
        "repository": REPOSITORY,
        "revision": authority.revision,
        "mode": "current",
    }
    with pytest.raises(InvalidRequest) as caught:
        _open(
            cls,
            authority,
            authority.revision,
            mode="current",
            expected_identity=expected,
        )
    assert caught.value.diagnostics["missing_documents"] == sorted(
        observed.identity.document_digests
    )


@pytest.mark.parametrize("cls", AUTHORITIES)
def test_partial_document_mapping_is_refused(cls, authority):
    observed = _open(cls, authority, authority.revision, mode="current")
    omitted = observed.identity.documents[0][0]
    expected = AuthorityIdentity(
        REPOSITORY,
        authority.revision,
        "current",
        tuple(item for item in observed.identity.documents if item[0] != omitted),
    )
    with pytest.raises(InvalidRequest) as caught:
        _open(
            cls,
            authority,
            authority.revision,
            mode="current",
            expected_identity=expected,
        )
    assert caught.value.diagnostics["missing_documents"] == [omitted]


@pytest.mark.parametrize("cls", AUTHORITIES)
def test_complete_mapping_with_extra_path_is_refused(cls, authority):
    observed = _open(cls, authority, authority.revision, mode="current")
    extra = ("semantics/not_loaded.yaml", "sha256:" + "0" * 64)
    expected = AuthorityIdentity(
        REPOSITORY,
        authority.revision,
        "current",
        tuple(sorted((*observed.identity.documents, extra))),
    )
    with pytest.raises(UnresolvedReference) as caught:
        _open(
            cls,
            authority,
            authority.revision,
            mode="current",
            expected_identity=expected,
        )
    assert caught.value.diagnostics["extra_documents"] == [extra[0]]
    assert caught.value.diagnostics["missing_documents"] == []


@pytest.mark.parametrize("cls", AUTHORITIES)
def test_complete_matching_identity_is_accepted(cls, authority):
    observed = _open(cls, authority, authority.revision, mode="current")
    again = _open(
        cls,
        authority,
        authority.revision,
        mode="current",
        expected_identity=observed.identity,
    )
    assert again.identity == observed.identity
