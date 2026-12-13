"""A04b revision coherence: a historical replay is never current authority and never mixed.

``_pinned_catalog`` serves every lock-resolution path (product compilation without an authority
root, Stage 14 ``implementation_authority``, the kind and registry lookups). A catalog bound at the
current canonical revision resolves as current authority on its own; a catalog bound at a prior
(historical-replay) revision resolves only when every revision-bound source of the lock names that
same revision. ``implementation_authority`` is labelled with the revision its catalogs are bound at,
so a coherent historical lock is never reported as the current revision.

Every coordinate is read from the compiler's pin tables and every byte from the committed
``authority/admitted`` and ``authority/replay`` trees; nothing is invented.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from l9_semantic_compiler.engine.errors import SemanticCompilerError
from l9_semantic_compiler.product.compiler import (
    _CANONICAL_AUTHORITY_REVISION,
    _CANONICAL_CATALOG_PINS,
    _HISTORICAL_REPLAY_CATALOG_PINS,
    _IMPLEMENTATION_AUTHORITY_CATALOGS,
    _byte_authority_revision,
    _effective_authority_revision,
    _lock_source_revision,
    _pinned_catalog,
    _revision_label_problem,
    compile_product,
    declared_root_failures,
    implementation_authority,
)

_ROOT = Path(__file__).resolve().parents[1]
_ADMITTED = _ROOT / "authority/admitted/.github"
_REPLAY = _ROOT / "authority/replay/dcd9d009"
_REPLAY_REV = "dcd9d0092740756c19ac681d399bd438409bdc52"
_UNPINNED_SOURCE = {"path": "canonical_sources.yaml", "blob_sha": "0" * 40}

REALIZATION_GAP = "resolved_manifest_gate:repository_structure_realized"  # W2-3


def _source(tmp_path: Path, name: str, revision: str) -> dict:
    overrides = _HISTORICAL_REPLAY_CATALOG_PINS[_REPLAY_REV]
    if revision == _REPLAY_REV and name in overrides:
        _, blob_sha, semantic_digest = overrides[name]
        origin = _REPLAY / name
    else:
        _, blob_sha, semantic_digest = _CANONICAL_CATALOG_PINS[name]
        origin = _ADMITTED / name
    (tmp_path / name).write_bytes(origin.read_bytes())
    return {
        "blob_sha": blob_sha,
        "semantic_digest": semantic_digest,
        "source_revision": revision,
        "path": name,
    }


def _lock(tmp_path: Path, revisions: dict[str, str]) -> dict:
    sources = {name: _source(tmp_path, name, rev) for name, rev in revisions.items()}
    return {"authority": {"current_global_sources": sources}}


def _write(tmp_path: Path, lock: dict) -> Path:
    path = tmp_path / "semantics.lock.yaml"
    path.write_text(yaml.safe_dump(lock))
    return path


def _all(revision: str) -> dict[str, str]:
    return {name: revision for name in _CANONICAL_CATALOG_PINS}


# ── the lock's one revision ──────────────────────────────────────────────────


def test_coherent_lock_has_one_revision(tmp_path):
    assert _lock_source_revision(_lock(tmp_path, _all(_REPLAY_REV))) == _REPLAY_REV
    lock = _lock(tmp_path, _all(_CANONICAL_AUTHORITY_REVISION))
    assert _lock_source_revision(lock) == _CANONICAL_AUTHORITY_REVISION


def test_sources_without_a_revision_are_not_revision_bound(tmp_path):
    lock = _lock(tmp_path, _all(_REPLAY_REV))
    lock["authority"]["current_global_sources"]["canonical_sources.yaml"] = dict(
        _UNPINNED_SOURCE
    )
    assert _lock_source_revision(lock) == _REPLAY_REV


def test_mixed_lock_has_no_revision(tmp_path):
    revisions = _all(_CANONICAL_AUTHORITY_REVISION)
    revisions["binding_catalog.yaml"] = _REPLAY_REV
    assert _lock_source_revision(_lock(tmp_path, revisions)) is None


@pytest.mark.parametrize("bad", ["", 7, ["x"]])
def test_malformed_revision_leaves_the_lock_without_a_revision(tmp_path, bad):
    lock = _lock(tmp_path, _all(_REPLAY_REV))
    lock["authority"]["current_global_sources"]["binding_catalog.yaml"][
        "source_revision"
    ] = bad
    assert _lock_source_revision(lock) is None


@pytest.mark.parametrize(
    "lock",
    [{}, {"authority": None}, {"authority": {"current_global_sources": []}}],
    ids=["no_authority", "null_authority", "sources_not_a_mapping"],
)
def test_shapeless_lock_has_no_revision(lock):
    assert _lock_source_revision(lock) is None


# ── every resolution path: _pinned_catalog ───────────────────────────────────


def test_coherent_historical_lock_resolves_its_replay_catalogs(tmp_path):
    lock = _lock(tmp_path, _all(_REPLAY_REV))
    for name in _HISTORICAL_REPLAY_CATALOG_PINS[_REPLAY_REV]:
        assert _pinned_catalog(lock, tmp_path, name) is not None, name


@pytest.mark.parametrize(
    "historical", sorted(_HISTORICAL_REPLAY_CATALOG_PINS[_REPLAY_REV])
)
def test_historical_catalog_in_a_current_lock_never_resolves(tmp_path, historical):
    revisions = _all(_CANONICAL_AUTHORITY_REVISION)
    revisions[historical] = _REPLAY_REV
    lock = _lock(tmp_path, revisions)
    assert _pinned_catalog(lock, tmp_path, historical) is None
    # Its current siblings are current authority on their own bytes.
    for name in _CANONICAL_CATALOG_PINS:
        if name != historical:
            assert _pinned_catalog(lock, tmp_path, name) is not None, name


def test_historical_lock_with_one_current_catalog_resolves_no_historical_catalog(
    tmp_path,
):
    revisions = _all(_REPLAY_REV)
    revisions["product_kinds.yaml"] = _CANONICAL_AUTHORITY_REVISION
    lock = _lock(tmp_path, revisions)
    for name in _CANONICAL_CATALOG_PINS:
        if name != "product_kinds.yaml":
            assert _pinned_catalog(lock, tmp_path, name) is None, name


def test_unknown_revision_never_resolves_even_when_coherent(tmp_path):
    lock = _lock(tmp_path, _all(_CANONICAL_AUTHORITY_REVISION))
    for source in lock["authority"]["current_global_sources"].values():
        source["source_revision"] = "f" * 40
    for name in _CANONICAL_CATALOG_PINS:
        assert _pinned_catalog(lock, tmp_path, name) is None, name


# ── Stage 14: implementation_authority is labelled with its own revision ────


def test_current_lock_is_labelled_current(tmp_path):
    lock = _lock(tmp_path, _all(_CANONICAL_AUTHORITY_REVISION))
    authority = implementation_authority(_write(tmp_path, lock))
    assert authority.revision == _CANONICAL_AUTHORITY_REVISION


def test_coherent_historical_lock_is_labelled_with_its_own_revision(tmp_path):
    lock = _lock(tmp_path, _all(_REPLAY_REV))
    authority = implementation_authority(_write(tmp_path, lock))
    assert authority.revision == _REPLAY_REV
    assert authority.revision != _CANONICAL_AUTHORITY_REVISION


@pytest.mark.parametrize("historical", _IMPLEMENTATION_AUTHORITY_CATALOGS)
def test_any_mixed_implementation_catalog_is_refused(tmp_path, historical):
    revisions = _all(_CANONICAL_AUTHORITY_REVISION)
    revisions[historical] = _REPLAY_REV
    with pytest.raises(SemanticCompilerError):
        implementation_authority(_write(tmp_path, _lock(tmp_path, revisions)))


def test_historical_implementation_catalogs_in_a_current_lock_are_refused(tmp_path):
    # The three Stage 14 catalogs at the replay revision, every other catalog current.
    revisions = _all(_CANONICAL_AUTHORITY_REVISION)
    for name in _IMPLEMENTATION_AUTHORITY_CATALOGS:
        revisions[name] = _REPLAY_REV
    with pytest.raises(SemanticCompilerError):
        implementation_authority(_write(tmp_path, _lock(tmp_path, revisions)))


# ── revision labels: effective_revision / baseline_revision name the source revision ──


def _labelled(lock: dict, label_rev: str, baseline_rev: str | None) -> dict:
    lock["authority"]["effective_revision"] = _effective_authority_revision(label_rev)
    if baseline_rev is not None:
        lock["authority"]["baseline_revision"] = baseline_rev
    return lock


def test_coherent_labels_pass(tmp_path):
    for revision in (_CANONICAL_AUTHORITY_REVISION, _REPLAY_REV):
        lock = _labelled(_lock(tmp_path, _all(revision)), revision, revision)
        label = lock["authority"]["effective_revision"]
        assert _revision_label_problem(lock, label) is None


def test_historical_sources_under_a_current_label_are_refused(tmp_path):
    lock = _labelled(
        _lock(tmp_path, _all(_REPLAY_REV)),
        _CANONICAL_AUTHORITY_REVISION,
        _CANONICAL_AUTHORITY_REVISION,
    )
    label = lock["authority"]["effective_revision"]
    assert _revision_label_problem(lock, label) is not None


def test_label_disagreeing_with_baseline_is_refused(tmp_path):
    lock = _labelled(
        _lock(tmp_path, _all(_REPLAY_REV)), _REPLAY_REV, _CANONICAL_AUTHORITY_REVISION
    )
    problem = _revision_label_problem(lock, lock["authority"]["effective_revision"])
    assert problem is not None
    assert "baseline_revision" in problem


def test_label_over_a_mixed_lock_is_refused(tmp_path):
    revisions = _all(_CANONICAL_AUTHORITY_REVISION)
    revisions["binding_catalog.yaml"] = _REPLAY_REV
    lock = _labelled(
        _lock(tmp_path, revisions),
        _CANONICAL_AUTHORITY_REVISION,
        _CANONICAL_AUTHORITY_REVISION,
    )
    assert _revision_label_problem(lock, lock["authority"]["effective_revision"])


def test_non_revision_label_makes_no_revision_claim(tmp_path):
    lock = _lock(tmp_path, _all(_CANONICAL_AUTHORITY_REVISION))
    assert (
        _revision_label_problem(lock, "l9-semantic-compiler-product-closure@1") is None
    )
    assert _revision_label_problem(lock, None) is None


def test_label_with_no_pin_table_binds_no_bytes_and_is_not_judged(tmp_path):
    # A revision this compiler has no pins for (e.g. the root lock's assumed baseline) names no
    # catalog bytes; the catalogs still resolve only by their own coherent source revision.
    unpinned = "31b4f4f699becb1437b4804c308650bbad60c00e"
    lock = _labelled(
        _lock(tmp_path, _all(_CANONICAL_AUTHORITY_REVISION)), unpinned, unpinned
    )
    assert (
        _revision_label_problem(lock, lock["authority"]["effective_revision"]) is None
    )


def _historical_derived_args(
    tmp_path: Path,
    label_rev: str,
    baseline_rev: str,
    *,
    historical: tuple[str, ...] | None = None,
    with_root: bool = False,
):
    """A derived l9-state lock whose *historical* sources (default: all) are dcd9d009 replay bytes."""
    from test_product import _derived_state

    args = _derived_state(tmp_path)
    lock_path = Path(args["authority_lock_path"])
    lock = yaml.safe_load(lock_path.read_text())
    overrides = _HISTORICAL_REPLAY_CATALOG_PINS[_REPLAY_REV]
    for name, source in lock["authority"]["current_global_sources"].items():
        if historical is not None and name not in historical:
            continue
        source["source_revision"] = _REPLAY_REV
        if name in overrides:
            (lock_path.parent / source["path"]).write_bytes(
                (_REPLAY / name).read_bytes()
            )
            source["blob_sha"] = overrides[name][1]
            source["semantic_digest"] = overrides[name][2]
    _labelled(lock, label_rev, baseline_rev)
    lock_path.write_text(yaml.safe_dump(lock, sort_keys=True))
    if with_root:
        return args
    return {k: v for k, v in args.items() if k != "authority_root"}


@pytest.mark.parametrize(
    ("label_rev", "baseline_rev"),
    [
        (_CANONICAL_AUTHORITY_REVISION, _CANONICAL_AUTHORITY_REVISION),
        (_REPLAY_REV, _CANONICAL_AUTHORITY_REVISION),
        (_CANONICAL_AUTHORITY_REVISION, _REPLAY_REV),
    ],
    ids=["both_current", "baseline_current", "effective_current"],
)
def test_compile_product_refuses_a_mislabelled_historical_lock(
    tmp_path, label_rev, baseline_rev
):
    build = compile_product(
        **_historical_derived_args(tmp_path, label_rev, baseline_rev)
    )
    assert build.resolved is False
    assert build.product_manifest["authority"]["authority_revision"] is None
    assert any("revision label disagrees" in item for item in build.unresolved)


def test_compile_product_labels_a_coherent_historical_lock_with_its_own_revision(
    tmp_path,
):
    build = compile_product(
        **_historical_derived_args(tmp_path, _REPLAY_REV, _REPLAY_REV)
    )
    label = build.product_manifest["authority"]["authority_revision"]
    assert label == _effective_authority_revision(_REPLAY_REV)
    assert not any("revision label disagrees" in item for item in build.unresolved)


# ── CTO DIRECTIVE 79: the four acceptance proofs, one named test each ────────


def _current_label() -> str:
    return _effective_authority_revision(_CANONICAL_AUTHORITY_REVISION)


def _manifest_label(build) -> object:
    return build.product_manifest["authority"]["authority_revision"]


@pytest.mark.parametrize(
    ("label_rev", "baseline_rev"),
    [
        (_REPLAY_REV, _REPLAY_REV),
        (_CANONICAL_AUTHORITY_REVISION, _CANONICAL_AUTHORITY_REVISION),
        (_REPLAY_REV, _CANONICAL_AUTHORITY_REVISION),
        (_CANONICAL_AUTHORITY_REVISION, _REPLAY_REV),
    ],
    ids=[
        "labelled_replay",
        "labelled_current",
        "baseline_current",
        "effective_current",
    ],
)
def test_proof1_historical_replay_never_reports_as_current_on_any_path(
    tmp_path, label_rev, baseline_rev
):
    """(1) dcd9d009 bytes are never reported as acbd296b, whatever the lock's labels claim."""
    # Path A: compile_product without authority_root.
    build = compile_product(
        **_historical_derived_args(tmp_path / "a", label_rev, baseline_rev)
    )
    assert not (build.resolved and _manifest_label(build) == _current_label())
    assert _manifest_label(build) != _current_label()
    # Path B: compile_product with authority_root (verify_product_lock refuses the lock).
    build = compile_product(
        **_historical_derived_args(
            tmp_path / "b", label_rev, baseline_rev, with_root=True
        )
    )
    assert build.resolved is False
    assert not (build.resolved and _manifest_label(build) == _current_label())
    # Path C: Stage 14 implementation_authority, labelled with the lock's own revision.
    lock = _labelled(_lock(tmp_path, _all(_REPLAY_REV)), label_rev, baseline_rev)
    authority = implementation_authority(_write(tmp_path, lock))
    assert authority.revision == _REPLAY_REV != _CANONICAL_AUTHORITY_REVISION


def test_proof2_mixed_revision_lock_is_refused_on_every_path(tmp_path):
    """(2) One catalog at dcd9d009, the rest at acbd296b: no path resolves it as authority."""
    mixed = ("binding_catalog.yaml",)
    # Path A: compile_product without authority_root, labelled current.
    current = _CANONICAL_AUTHORITY_REVISION
    build = compile_product(
        **_historical_derived_args(tmp_path / "a", current, current, historical=mixed)
    )
    assert build.resolved is False
    assert _manifest_label(build) is None
    assert any("revision label disagrees" in item for item in build.unresolved)
    # Path B: compile_product with authority_root.
    build = compile_product(
        **_historical_derived_args(
            tmp_path / "b", current, current, historical=mixed, with_root=True
        )
    )
    assert build.resolved is False
    # Path C: implementation_authority.
    revisions = _all(current)
    revisions["binding_catalog.yaml"] = _REPLAY_REV
    with pytest.raises(SemanticCompilerError):
        implementation_authority(_write(tmp_path, _lock(tmp_path, revisions)))
    # The shared helper: the lock has no single revision.
    assert _lock_source_revision(_lock(tmp_path, revisions)) is None


def test_proof3_dcd9d009_historical_specimen_reproduces_byte_for_byte(tmp_path, capsys):
    """(3) The dcd9d009-pinned ec92985 specimen still compiles to its committed golden, unchanged."""
    from test_node_docs import _EC9, _GOLDEN, _bytes, _repo_contracts

    specimen_lock = yaml.safe_load((_EC9 / "semantics.lock.yaml").read_text())
    assert _lock_source_revision(specimen_lock) == _REPLAY_REV
    before = _bytes(_EC9)
    out = tmp_path / "out"
    assert _repo_contracts(_EC9, out) == 0
    capsys.readouterr()
    assert _bytes(out) == _bytes(_GOLDEN)
    assert _bytes(_EC9) == before


def test_proof3_l9_state_acceptance_compile_stays_resolved(tmp_path):
    """(3) The l9-state acceptance fixture (test_acceptance_l9_state) still resolves unchanged."""
    from test_acceptance_l9_state import _specimen_args

    build = compile_product(**_specimen_args(tmp_path))
    assert build.unresolved == (REALIZATION_GAP,), build.unresolved  # W2-3


def test_proof4_current_compilation_consumes_the_acbd296b_admitted_authority(tmp_path):
    """(4) A current lock resolves, is labelled acbd296b, and binds authority/admitted bytes."""
    from test_product import _derived_state

    from l9_semantic_compiler.product.compiler import _git_blob_sha

    args = _derived_state(tmp_path)
    build = compile_product(**args)
    assert build.unresolved == (REALIZATION_GAP,), build.unresolved  # W2-3
    assert _manifest_label(build) == _current_label()
    lock_path = Path(args["authority_lock_path"])
    lock = yaml.safe_load(lock_path.read_text())
    assert _lock_source_revision(lock) == _CANONICAL_AUTHORITY_REVISION
    assert lock["authority"]["baseline_revision"] == _CANONICAL_AUTHORITY_REVISION
    for name, source in lock["authority"]["current_global_sources"].items():
        _, blob_sha, semantic_digest = _CANONICAL_CATALOG_PINS[name]
        assert (source["blob_sha"], source["semantic_digest"]) == (
            blob_sha,
            semantic_digest,
        ), name
        consumed = (lock_path.parent / source["path"]).read_bytes()
        assert consumed == (_ADMITTED / name).read_bytes(), name
        assert _git_blob_sha(consumed) == blob_sha, name
        assert _pinned_catalog(lock, lock_path.parent, name) is not None, name


# ── respelled labels: an abbreviation or case/space variant still names the revision ──

_RESPELLINGS = {
    "abbreviated": lambda rev: rev[:8],
    "abbreviated_7": lambda rev: rev[:7],
    "abbreviated_4": lambda rev: rev[:4],
    "upper_case": str.upper,
    "padded": lambda rev: rev + " ",
    "leading_space": lambda rev: " " + rev,
}


@pytest.mark.parametrize("spell", sorted(_RESPELLINGS))
@pytest.mark.parametrize("field", ["effective_revision", "baseline_revision"])
def test_respelled_current_label_over_historical_sources_is_refused(
    tmp_path, spell, field
):
    respelled = _RESPELLINGS[spell](_CANONICAL_AUTHORITY_REVISION)
    lock = _labelled(_lock(tmp_path, _all(_REPLAY_REV)), _REPLAY_REV, _REPLAY_REV)
    label = lock["authority"]["effective_revision"]
    if field == "effective_revision":
        label = f"Quantum-L9/.github@{respelled}"
    else:
        lock["authority"]["baseline_revision"] = respelled
    assert _revision_label_problem(lock, label) is not None


@pytest.mark.parametrize("spell", sorted(_RESPELLINGS))
def test_any_label_over_current_bytes_is_accepted_and_reported_from_the_bytes(
    tmp_path, spell
):
    # CTO rule (A'): over bytes coherent at the current pin, a label is accepted; a label that
    # claims a pinned revision is reported as the bytes' revision in canonical form.
    respelled = _RESPELLINGS[spell](_CANONICAL_AUTHORITY_REVISION)
    lock = _lock(tmp_path, _all(_CANONICAL_AUTHORITY_REVISION))
    label = f"Quantum-L9/.github@{respelled}"
    assert _revision_label_problem(lock, label) is None
    # Whatever the spelling, the reported revision is the bytes' revision, never the label.
    reported = _byte_authority_revision(lock, label)
    assert reported == _effective_authority_revision(_CANONICAL_AUTHORITY_REVISION)


@pytest.mark.parametrize("spell", sorted(_RESPELLINGS))
def test_historical_lock_under_a_respelled_replay_label_is_refused(tmp_path, spell):
    # A historical lock resolves only under its own revision spelled canonically or as a
    # lowercase 7+ prefix; case and whitespace variants, and short abbreviations, are refused.
    respelled = _RESPELLINGS[spell](_REPLAY_REV)
    lock = _labelled(_lock(tmp_path, _all(_REPLAY_REV)), _REPLAY_REV, _REPLAY_REV)
    problem = _revision_label_problem(lock, f"Quantum-L9/.github@{respelled}")
    if spell in ("abbreviated", "abbreviated_7"):
        assert problem is None
    else:
        assert problem is not None


def test_respelled_repository_part_does_not_hide_the_claim(tmp_path):
    lock = _lock(tmp_path, _all(_REPLAY_REV))
    label = f"quantum-l9/.GITHUB@{_CANONICAL_AUTHORITY_REVISION}"
    assert _revision_label_problem(lock, label) is not None


@pytest.mark.parametrize("short", ["acb", "", "   "])
def test_too_short_to_name_a_revision_is_not_a_claim(tmp_path, short):
    lock = _lock(tmp_path, _all(_CANONICAL_AUTHORITY_REVISION))
    assert _revision_label_problem(lock, f"Quantum-L9/.github@{short}") is None


def test_compile_product_refuses_a_respelled_current_label_over_replay_bytes(tmp_path):
    args = _historical_derived_args(tmp_path, _REPLAY_REV, _REPLAY_REV)
    lock_path = Path(args["authority_lock_path"])
    lock = yaml.safe_load(lock_path.read_text())
    short = _CANONICAL_AUTHORITY_REVISION[:8]
    lock["authority"]["effective_revision"] = f"Quantum-L9/.github@{short}"
    lock["authority"]["baseline_revision"] = short
    lock_path.write_text(yaml.safe_dump(lock, sort_keys=True))
    build = compile_product(**args)
    assert build.resolved is False
    assert _manifest_label(build) is None
    assert any("revision label disagrees" in item for item in build.unresolved)


# ── coherence from the bytes: a mixed lock is refused whatever its label ────


@pytest.mark.parametrize(
    "label_rev",
    [
        _CANONICAL_AUTHORITY_REVISION,
        _REPLAY_REV,
        "31b4f4f699becb1437b4804c308650bbad60c00e",
    ],
    ids=["current_label", "replay_label", "unpinned_label"],
)
def test_mixed_lock_is_refused_whatever_its_label(tmp_path, label_rev):
    args = _historical_derived_args(
        tmp_path, label_rev, label_rev, historical=("binding_catalog.yaml",)
    )
    build = compile_product(**args)
    assert build.resolved is False
    assert any(
        "not bound at one pinned source revision" in item
        or "revision label disagrees" in item
        for item in build.unresolved
    )


def test_mixed_lock_under_unpinned_label_names_the_coherence_refusal(tmp_path):
    unpinned = "31b4f4f699becb1437b4804c308650bbad60c00e"
    args = _historical_derived_args(
        tmp_path, unpinned, unpinned, historical=("binding_catalog.yaml",)
    )
    build = compile_product(**args)
    assert build.resolved is False
    assert any(
        "not bound at one pinned source revision" in item for item in build.unresolved
    )


@pytest.mark.parametrize("length", [4, 5, 6])
def test_short_abbreviation_of_current_over_replay_bytes_is_refused(tmp_path, length):
    short = _CANONICAL_AUTHORITY_REVISION[:length]
    args = _historical_derived_args(tmp_path, _REPLAY_REV, _REPLAY_REV)
    lock_path = Path(args["authority_lock_path"])
    lock = yaml.safe_load(lock_path.read_text())
    lock["authority"]["effective_revision"] = f"Quantum-L9/.github@{short}"
    lock["authority"]["baseline_revision"] = short
    lock_path.write_text(yaml.safe_dump(lock, sort_keys=True))
    build = compile_product(**args)
    assert build.resolved is False
    assert _manifest_label(build) is None


# ── CTO DIRECTIVE 79: unpinned-label locks resolve because of their bytes ───


def _replay_the_bytes(lock: dict) -> dict:
    """The same lock with every revision-bound catalog moved to the dcd9d009 replay bytes."""
    import copy

    swapped = copy.deepcopy(lock)
    overrides = _HISTORICAL_REPLAY_CATALOG_PINS[_REPLAY_REV]
    for name, source in swapped["authority"]["current_global_sources"].items():
        if not isinstance(source, dict) or source.get("source_revision") is None:
            continue
        source["source_revision"] = _REPLAY_REV
        if name in overrides:
            source["blob_sha"] = overrides[name][1]
            source["semantic_digest"] = overrides[name][2]
    return swapped


def test_unpinned_label_locks_resolve_because_their_bytes_are_at_acbd296b(tmp_path):
    """Root semantics.lock.yaml and the l9-state `_specimen_args` lock: read, never modified.

    Both carry acbd296b catalogs under labels naming no pinned revision. They resolve because
    their bytes are coherent at the current pin: the bytes' revision is acbd296b, the label claims
    none, and the identical label over dcd9d009 bytes is refused.
    """
    from test_acceptance_l9_state import _specimen_args

    root_lock = yaml.safe_load((_ROOT / "semantics.lock.yaml").read_text())
    args = _specimen_args(tmp_path)
    fixture_lock = yaml.safe_load(Path(args["authority_lock_path"]).read_text())
    for lock in (root_lock, fixture_lock):
        label = lock["authority"]["effective_revision"]
        # The bytes, not the label, are at the current pin.
        assert _lock_source_revision(lock) == _CANONICAL_AUTHORITY_REVISION
        assert _CANONICAL_AUTHORITY_REVISION[:7] not in label
        assert _revision_label_problem(lock, label) is None
        # The same label over historical bytes is refused: the label alone grants nothing.
        assert _revision_label_problem(_replay_the_bytes(lock), label) is not None

    # Both compile with one gap, their unrealized declared roots (W2-3, a post-build gate).
    fixture_build = compile_product(**args)
    assert fixture_build.unresolved == (REALIZATION_GAP,), (
        fixture_build.unresolved
    )  # W2-3
    root_build = compile_product()
    # W2-3 (c2) + CNV-17 (admitted, f2e8d0a5): the self-host's roots are product-authored source
    # when committed and unmodified at HEAD; a root with an untracked or modified file stays
    # unprovenanced residual. The expectation is this checkout's own gate result.
    root_spec = yaml.safe_load((_ROOT / "repository-spec.yaml").read_text())
    expected_root_gaps = (
        (REALIZATION_GAP,) if declared_root_failures(root_spec, _ROOT) else ()
    )
    assert root_build.unresolved == expected_root_gaps, root_build.unresolved
    for build, lock in ((fixture_build, fixture_lock), (root_build, root_lock)):
        authority = build.product_manifest["authority"]
        # CTO ANSWER 79: every authority field carries the bytes' revision, never the label.
        assert _manifest_label(build) == _current_label()
        assert _manifest_label(build) == _effective_authority_revision(
            _lock_source_revision(lock)
        )
        assert authority["global_baseline_revision"] == _CANONICAL_AUTHORITY_REVISION
        assert build.product_manifest["provenance"]["authority_revision"] == (
            _current_label()
        )
        # The declared label survives only as non-authoritative provenance.
        assert (
            authority["declared_labels"]["effective_revision"]
            == lock["authority"]["effective_revision"]
        )


def test_declared_labels_are_absent_when_the_label_already_names_the_bytes(tmp_path):
    """A lock whose labels already name its bytes' revision carries no declared_labels."""
    from test_product import _derived_state

    args = _derived_state(tmp_path)
    build = compile_product(**{k: v for k, v in args.items() if k != "authority_root"})
    assert build.unresolved == (REALIZATION_GAP,), build.unresolved  # W2-3
    assert _manifest_label(build) == _current_label()
    assert "declared_labels" not in build.product_manifest["authority"]


def test_historical_lock_reports_its_own_revision_in_every_authority_field(tmp_path):
    args = _historical_derived_args(tmp_path, _REPLAY_REV[:7], _REPLAY_REV)
    build = compile_product(**args)
    authority = build.product_manifest["authority"]
    replay_label = _effective_authority_revision(_REPLAY_REV)
    assert authority["authority_revision"] == replay_label
    assert authority["global_baseline_revision"] == _REPLAY_REV
    assert build.product_manifest["provenance"]["authority_revision"] == replay_label
    # The abbreviation the lock declared is provenance only.
    assert authority["declared_labels"]["effective_revision"] == (
        f"Quantum-L9/.github@{_REPLAY_REV[:7]}"
    )
