"""A04b: the canonical Quantum-L9/.github pin moved dcd9d009 -> acbd296b.

The compiler admits v3.46.0 (acbd296b) as ``_CANONICAL_AUTHORITY_REVISION``. Four consumed
catalogs change bytes at that revision (binding_catalog.yaml, product_topology.schema.yaml,
repository_registry.yaml, technology_capabilities.yaml); the other pinned catalogs are byte-identical
to the prior pin dcd9d009. The dcd9d009 bytes the move overwrites are preserved verbatim under
``authority/replay/dcd9d009/``, and a lock pinned to dcd9d009 still resolves only through that
historical-replay path, never as current authority.

Every assertion below is computed from the committed bytes or the pinned coordinates; no digest,
revision or blob is invented.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from test_product import _derived_state, _edit_derived_lock, _lock_failures

from l9_semantic_compiler.engine.canonical import digest
from l9_semantic_compiler.engine.errors import RevisionMismatch
from l9_semantic_compiler.engine.loader import load_document_bytes
from l9_semantic_compiler.product.compiler import (
    _CANONICAL_AUTHORITY_REVISION,
    _CANONICAL_CATALOG_PINS,
    _HISTORICAL_REPLAY_CATALOG_PINS,
    _catalog_pins_for_revision,
    _git_blob_sha,
    _pinned_catalog,
    generate_product_lock,
)

_ADMITTED = Path("authority/admitted/.github")
_REPLAY = Path("authority/replay/dcd9d009")
_ADMITTED_REV = "bd9cf6641f8cd11837c5abce220381539e862227"
_REPLAY_REV = "dcd9d0092740756c19ac681d399bd438409bdc52"
_CHANGED = (
    "binding_catalog.yaml",
    "product_topology.schema.yaml",
    "repository_registry.yaml",
    "technology_capabilities.yaml",
    # v3.64.0 (docs/adr/0022) changes these two for the first time since dcd9d009.
    "authority_model.yaml",
    "product_kinds.yaml",
)


# ── Known good ────────────────────────────────────────────────────────────────

REALIZATION_GAP = "resolved_manifest_gate:repository_structure_realized"  # W2-3


def test_v3_46_0_is_the_canonical_pin():
    assert _CANONICAL_AUTHORITY_REVISION == _ADMITTED_REV


def test_every_admitted_catalog_binds_at_the_new_pin():
    for name, (_, blob_sha, semantic_digest) in _CANONICAL_CATALOG_PINS.items():
        raw = (_ADMITTED / name).read_bytes()
        document = load_document_bytes(name, raw).document
        assert _git_blob_sha(raw) == blob_sha, name
        assert digest(document) == semantic_digest, name


def test_the_replay_preserves_exactly_the_changed_catalogs_at_dcd9d009():
    overrides = _HISTORICAL_REPLAY_CATALOG_PINS[_REPLAY_REV]
    assert {p.name for p in _REPLAY.iterdir() if p.is_file()} == set(overrides)
    assert set(overrides) == set(_CHANGED)
    for name, (_, blob_sha, semantic_digest) in overrides.items():
        raw = (_REPLAY / name).read_bytes()
        document = load_document_bytes(name, raw).document
        assert _git_blob_sha(raw) == blob_sha, name
        assert digest(document) == semantic_digest, name


def test_historical_replay_overrides_only_the_changed_catalogs():
    pins = _catalog_pins_for_revision(_REPLAY_REV)
    assert pins is not None
    # A catalog byte-identical at both revisions keeps the current coordinate.
    for name in ("node_archetypes.yaml", "dependency_archetypes.yaml"):
        assert pins[name] == _CANONICAL_CATALOG_PINS[name], name
    # A catalog whose bytes moved resolves at the historical coordinate.
    assert (
        pins["binding_catalog.yaml"]
        == _HISTORICAL_REPLAY_CATALOG_PINS[_REPLAY_REV]["binding_catalog.yaml"]
    )
    assert (
        pins["binding_catalog.yaml"] != _CANONICAL_CATALOG_PINS["binding_catalog.yaml"]
    )


def test_a_historical_lock_resolves_through_the_replay(tmp_path):
    # A lock whose source_revision is dcd9d009 still pins through the historical replay.
    root = tmp_path / "replay"
    root.mkdir()
    for name in _CHANGED:
        (root / name).write_bytes((_REPLAY / name).read_bytes())
    lock = {
        "authority": {
            "current_global_sources": {
                name: {
                    "blob_sha": _HISTORICAL_REPLAY_CATALOG_PINS[_REPLAY_REV][name][1],
                    "semantic_digest": _HISTORICAL_REPLAY_CATALOG_PINS[_REPLAY_REV][
                        name
                    ][2],
                    "source_revision": _REPLAY_REV,
                    "path": str(root / name),
                }
                for name in _CHANGED
            }
        }
    }
    for name in _CHANGED:
        assert _pinned_catalog(lock, root, name) is not None, name


# ── Known bad ─────────────────────────────────────────────────────────────────


def _pin_with(name: str, **overrides) -> dict | None:
    _, blob_sha, semantic_digest = _CANONICAL_CATALOG_PINS[name]
    lock = {
        "authority": {
            "current_global_sources": {
                name: {
                    "blob_sha": blob_sha,
                    "semantic_digest": semantic_digest,
                    "source_revision": _ADMITTED_REV,
                    "path": str(_ADMITTED / name),
                    **overrides,
                }
            }
        }
    }
    return _pinned_catalog(lock, Path("."), name)


def test_wrong_blob_sha_does_not_bind():
    assert _pin_with("binding_catalog.yaml", blob_sha="0" * 40) is None


def test_wrong_semantic_digest_does_not_bind():
    assert (
        _pin_with("binding_catalog.yaml", semantic_digest="sha256:" + "0" * 64) is None
    )


def test_an_unknown_revision_does_not_bind():
    assert _catalog_pins_for_revision("f" * 40) is None


def test_stale_dcd9d009_pin_is_refused(tmp_path):
    args = _derived_state(tmp_path)
    with pytest.raises(RevisionMismatch):
        generate_product_lock(
            topology_path=args["topology_path"],
            repository_path=args["repository_path"],
            workflow_path=args["workflow_path"],
            authority_root=args["authority_root"],
            authority_revision=_REPLAY_REV,
            lock_path=args["authority_lock_path"],
        )


def test_mixed_revisions_are_refused(tmp_path):
    args = _derived_state(tmp_path)
    _edit_derived_lock(
        args,
        lambda lock: lock["authority"]["current_global_sources"][
            "product_kinds.yaml"
        ].update(source_revision=_REPLAY_REV),
    )
    failures = _lock_failures(args)
    assert "source_revision:product_kinds.yaml" in failures


# ── Auditor findings (PR #79 audit at 91b0435) ───────────────────────────────
# compiler.py states that a historical replay resolves "never as current authority and never mixed
# with the current revision". The per-catalog source_revision guard removed from _pinned_catalog was
# what enforced that on paths that do not run verify_product_lock (implementation_authority,
# compile_product without authority_root). Builder: do not edit, move or delete these tests.


def _audit_implementation_lock(tmp_path: Path, revisions: dict[str, str]) -> Path:
    import yaml

    from l9_semantic_compiler.product.compiler import (
        _IMPLEMENTATION_AUTHORITY_CATALOGS,
    )

    sources = {}
    for name in _IMPLEMENTATION_AUTHORITY_CATALOGS:
        revision = revisions[name]
        overrides = _HISTORICAL_REPLAY_CATALOG_PINS[_REPLAY_REV]
        if revision == _REPLAY_REV and name in overrides:
            _, blob_sha, semantic_digest = overrides[name]
            origin = _REPLAY / name
        else:
            _, blob_sha, semantic_digest = _CANONICAL_CATALOG_PINS[name]
            origin = _ADMITTED / name
        (tmp_path / name).write_bytes(origin.read_bytes())
        sources[name] = {
            "blob_sha": blob_sha,
            "semantic_digest": semantic_digest,
            "source_revision": revision,
            "path": name,
        }
    lock_path = tmp_path / "semantics.lock.yaml"
    lock_path.write_text(
        yaml.safe_dump({"authority": {"current_global_sources": sources}})
    )
    return lock_path


def test_audit_historical_lock_is_never_current_implementation_authority(tmp_path):
    from l9_semantic_compiler.engine.errors import SemanticCompilerError
    from l9_semantic_compiler.product.compiler import (
        _IMPLEMENTATION_AUTHORITY_CATALOGS,
        implementation_authority,
    )

    lock_path = _audit_implementation_lock(
        tmp_path, {name: _REPLAY_REV for name in _IMPLEMENTATION_AUTHORITY_CATALOGS}
    )
    try:
        authority = implementation_authority(lock_path)
    except SemanticCompilerError:
        return
    # Resolving dcd9d009 bytes and reporting them as the acbd296b authority is the defect.
    assert authority.revision != _ADMITTED_REV


def test_audit_mixed_revision_lock_does_not_resolve_implementation_authority(
    tmp_path,
):
    from l9_semantic_compiler.engine.errors import SemanticCompilerError
    from l9_semantic_compiler.product.compiler import implementation_authority

    lock_path = _audit_implementation_lock(
        tmp_path,
        {
            "binding_catalog.yaml": _REPLAY_REV,
            "implementation_ir.schema.yaml": _ADMITTED_REV,
            "technology_capabilities.yaml": _ADMITTED_REV,
        },
    )
    with pytest.raises(SemanticCompilerError):
        implementation_authority(lock_path)


# ── Auditor findings (PR #79 audit at d18cfb6) ───────────────────────────────
# compile_product without authority_root labels the manifest with the lock's own
# effective_revision. A lock coherent at dcd9d009 (every source the replay bytes) that still
# declares baseline/effective revision acbd296b resolves and is reported as current authority.
# Builder: do not edit, move or delete this test.


def test_audit_historical_lock_is_never_reported_as_current_by_compile_product(
    tmp_path,
):
    import yaml

    from l9_semantic_compiler.product.compiler import compile_product

    args = _derived_state(tmp_path)
    lock_path = Path(args["authority_lock_path"])
    lock = yaml.safe_load(lock_path.read_text())
    overrides = _HISTORICAL_REPLAY_CATALOG_PINS[_REPLAY_REV]
    for name, source in lock["authority"]["current_global_sources"].items():
        source["source_revision"] = _REPLAY_REV
        if name in overrides:
            (lock_path.parent / source["path"]).write_bytes(
                (_REPLAY / name).read_bytes()
            )
            source["blob_sha"] = overrides[name][1]
            source["semantic_digest"] = overrides[name][2]
    assert lock["authority"]["baseline_revision"] == _ADMITTED_REV
    lock_path.write_text(yaml.safe_dump(lock, sort_keys=True))

    build = compile_product(**{k: v for k, v in args.items() if k != "authority_root"})
    label = build.product_manifest["authority"]["authority_revision"]
    # Resolving dcd9d009 bytes under an acbd296b label is the defect.
    assert not (build.resolved and label.endswith("@" + _ADMITTED_REV)), label


# ── Auditor findings (PR #79 audit at 780a24d) ───────────────────────────────
# _revision_label_problem judges a label only when it equals a known revision exactly, so a label
# that still names the current revision in another spelling (abbreviated, upper case, padded) is
# "not judged" and a dcd9d009 replay is reported under it. Builder: do not edit, move or delete.


def _audit_names_current(label: str) -> bool:
    claimed = label.rpartition("@")[2].strip().lower()
    return len(claimed) >= 7 and _ADMITTED_REV.startswith(claimed)


@pytest.mark.parametrize(
    "spelling",
    [_ADMITTED_REV[:8], _ADMITTED_REV.upper(), _ADMITTED_REV + " "],
    ids=["abbreviated", "upper_case", "padded"],
)
def test_audit_historical_lock_under_a_respelled_current_label_is_not_current(
    tmp_path, spelling
):
    import yaml

    from l9_semantic_compiler.product.compiler import compile_product

    args = _derived_state(tmp_path)
    lock_path = Path(args["authority_lock_path"])
    lock = yaml.safe_load(lock_path.read_text())
    overrides = _HISTORICAL_REPLAY_CATALOG_PINS[_REPLAY_REV]
    for name, source in lock["authority"]["current_global_sources"].items():
        source["source_revision"] = _REPLAY_REV
        if name in overrides:
            (lock_path.parent / source["path"]).write_bytes(
                (_REPLAY / name).read_bytes()
            )
            source["blob_sha"] = overrides[name][1]
            source["semantic_digest"] = overrides[name][2]
    lock["authority"]["effective_revision"] = "Quantum-L9/.github@" + spelling
    lock["authority"]["baseline_revision"] = spelling
    lock_path.write_text(yaml.safe_dump(lock, sort_keys=True))

    build = compile_product(**{k: v for k, v in args.items() if k != "authority_root"})
    label = str(build.product_manifest["authority"]["authority_revision"])
    # dcd9d009 bytes reported under any spelling of the acbd296b revision is the defect.
    assert not (build.resolved and _audit_names_current(label)), label


# ── Auditor findings (PR #79 audit at 9389155) ───────────────────────────────
# (1) git resolves a 4-character prefix of a commit id; acbd and acbd29 resolve to acbd296b in
# Quantum-L9/.github, so a 4-6 character abbreviation still names the current revision.
# (2) Owner acceptance (ii): a mixed-revision lock is refused. Under a label naming an unpinned
# revision, compile_product (no authority_root) resolves a mixed lock whose historical catalog it
# does not consume. Builder: do not edit, move or delete these tests.


def _audit_lock_with(tmp_path, historical: list[str] | None, label: str) -> dict:
    import yaml

    args = _derived_state(tmp_path)
    lock_path = Path(args["authority_lock_path"])
    lock = yaml.safe_load(lock_path.read_text())
    sources = lock["authority"]["current_global_sources"]
    overrides = _HISTORICAL_REPLAY_CATALOG_PINS[_REPLAY_REV]
    for name in sources if historical is None else historical:
        source = sources[name]
        source["source_revision"] = _REPLAY_REV
        if name in overrides:
            (lock_path.parent / source["path"]).write_bytes(
                (_REPLAY / name).read_bytes()
            )
            source["blob_sha"] = overrides[name][1]
            source["semantic_digest"] = overrides[name][2]
    lock["authority"]["effective_revision"] = "Quantum-L9/.github@" + label
    lock["authority"]["baseline_revision"] = label
    lock_path.write_text(yaml.safe_dump(lock, sort_keys=True))
    return {k: v for k, v in args.items() if k != "authority_root"}


@pytest.mark.parametrize("length", [4, 6], ids=["four", "six"])
def test_audit_short_abbreviation_of_current_is_still_judged(tmp_path, length):
    from l9_semantic_compiler.product.compiler import compile_product

    build = compile_product(**_audit_lock_with(tmp_path, None, _ADMITTED_REV[:length]))
    label = str(build.product_manifest["authority"]["authority_revision"])
    claimed = label.rpartition("@")[2].strip().lower()
    assert not (build.resolved and _ADMITTED_REV.startswith(claimed)), label


def test_audit_mixed_lock_under_an_unpinned_label_is_refused(tmp_path):
    from l9_semantic_compiler.product.compiler import compile_product

    unpinned = "31b4f4f699becb1437b4804c308650bbad60c00e"
    build = compile_product(
        **_audit_lock_with(tmp_path, ["binding_catalog.yaml"], unpinned)
    )
    assert build.resolved is False


# ── Auditor findings (PR #79 audit at 7a5b991) ───────────────────────────────
# CTO rule A' (3): a label naming no pinned revision is accepted only over bytes coherent at
# acbd296b, and the manifest's authority revision is acbd296b derived from the bytes, never from
# the label. (4): the root semantics.lock.yaml and the l9-state _specimen_args fixture resolve as
# acbd296b from their bytes. Builder: do not edit, move or delete these tests.

_AUDIT_CURRENT_LABEL = "Quantum-L9/.github@" + _ADMITTED_REV


def test_audit_specimen_args_reports_the_bytes_revision(tmp_path):
    from test_acceptance_l9_state import _specimen_args

    from l9_semantic_compiler.product.compiler import compile_product

    build = compile_product(**_specimen_args(tmp_path))
    assert build.unresolved == (REALIZATION_GAP,), build.unresolved  # W2-3
    authority = build.product_manifest["authority"]
    assert authority["authority_revision"] == _AUDIT_CURRENT_LABEL, authority


@pytest.mark.parametrize(
    "label",
    [
        "31b4f4f699becb1437b4804c308650bbad60c00e",
        _ADMITTED_REV[:4],
        "l9-semantic-compiler-product-closure@1",
    ],
    ids=["unpinned", "short", "non_revision"],
)
def test_audit_unjudged_label_over_current_bytes_reports_the_bytes(tmp_path, label):
    from l9_semantic_compiler.product.compiler import compile_product

    args = _audit_lock_with(tmp_path, [], label)
    build = compile_product(**args)
    assert build.unresolved == (REALIZATION_GAP,), build.unresolved  # W2-3
    authority = build.product_manifest["authority"]
    assert authority["authority_revision"] == _AUDIT_CURRENT_LABEL, authority


def test_audit_root_lock_reports_the_bytes_revision():
    import yaml

    from l9_semantic_compiler.product.compiler import _byte_authority_revision

    lock = yaml.safe_load(Path("semantics.lock.yaml").read_text())
    label = lock["authority"]["effective_revision"]
    assert _byte_authority_revision(lock, label) == _AUDIT_CURRENT_LABEL, label
