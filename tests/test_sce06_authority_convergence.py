"""SCE-06 (CONSTELLATION-ADVANCE): the authority-convergence harness and the replay-bytes move.

Two v0.23.0 preparations that do not depend on CA11 (the admission of the G8 profiles,
Quantum-L9/.github#416), so the canonical pin itself does not move here (no bare SHA swap):

* ``tools/authority_convergence.py`` verifies a candidate ``.github`` revision for a pin move. It
  is exercised against synthetic ``.github`` git repositories built from the vendored admitted
  catalogs, with positive witnesses (unchanged, blob-only change, semantic change) and negative
  witnesses (missing file, wrong ``artifact_id``, not ``canonical: true``, unparseable bytes,
  unknown revision). Against the real ``.github`` it reports that a move from 88f6f96c to
  c4037484 (v3.58.0) or a30491ef (v3.60.0) changes exactly ``binding_catalog.yaml`` and
  ``technology_capabilities.yaml``; that run is evidence in the PR, not a test, because CI holds
  no ``.github`` object database.
* ``replay_bytes`` names the move of those two catalogs' 88f6f96c bytes from
  ``authority/admitted/.github/`` to ``authority/replay/88f6f96c/``, so the lock coherent at
  88f6f96c stays replayable once the pin moves (the v3.48 -> v3.55 pattern). The bytes move in the
  same change as the pin, never before it: one vendored copy per pinned blob.
"""

from __future__ import annotations

import hashlib
import importlib.util
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from l9_semantic_compiler.engine import solver_profile
from l9_semantic_compiler.engine.canonical import digest
from l9_semantic_compiler.engine.errors import UnresolvedReference
from l9_semantic_compiler.engine.loader import load_document_bytes
from l9_semantic_compiler.engine.solver_profile import (
    COMPILATION_PROFILES,
    SOLVER_CATALOG,
    SOLVER_PROFILE_CATALOG_PINS,
)
from l9_semantic_compiler.passes.pattern_port_obligations import (
    PATTERN_CATALOG,
    PATTERN_DERIVATION_CATALOG_PINS,
)
from l9_semantic_compiler.product.compiler import (
    _BINDING_CATALOG,
    _CANONICAL_AUTHORITY_REVISION,
    _CANONICAL_CATALOG_PINS,
    _HISTORICAL_REPLAY_CATALOG_PINS,
    _TECHNOLOGY_CAPABILITIES_CATALOG,
    _catalog_pins_for_revision,
    _git_blob_sha,
)

_ROOT = Path(__file__).resolve().parents[1]
_SPEC = importlib.util.spec_from_file_location(
    "authority_convergence", _ROOT / "tools" / "authority_convergence.py"
)
assert _SPEC is not None and _SPEC.loader is not None
convergence = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = convergence
_SPEC.loader.exec_module(convergence)

_ADMITTED = _ROOT / "authority" / "admitted" / ".github"
_PACKAGED = _ROOT / convergence.CONFORMANCE_DIR
_REVISION_88F6F96C = "88f6f96c2c1d7b61d7be3ede05df603f2174110b"
_REPLAY_88F6F96C = _ROOT / "authority" / "replay" / "88f6f96c"
_REPLAY_KEYS = (_BINDING_CATALOG, _TECHNOLOGY_CAPABILITIES_CATALOG)

_GIT_ENV = {
    **os.environ,
    "GIT_AUTHOR_NAME": "sce06",
    "GIT_AUTHOR_EMAIL": "sce06@example.invalid",
    "GIT_COMMITTER_NAME": "sce06",
    "GIT_COMMITTER_EMAIL": "sce06@example.invalid",
    "GIT_AUTHOR_DATE": "2026-12-14T00:00:00Z",
    "GIT_COMMITTER_DATE": "2026-12-14T00:00:00Z",
    "GIT_CONFIG_NOSYSTEM": "1",
    "HOME": "/nonexistent",
}


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        text=True,
        env=_GIT_ENV,
    ).stdout.strip()


@pytest.fixture
def authority(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """A ``.github`` git repository whose first commit carries every pinned catalog unchanged.

    The admitted selector model is pinned by hash and not vendored, so a stand-in takes its place.
    """
    repo = tmp_path / "dotgithub"
    (repo / "semantics").mkdir(parents=True)
    _git(repo, "init", "--quiet")
    for name in convergence.catalog_pins()[0]:
        shutil.copyfile(_ADMITTED / name, repo / "semantics" / name)
    for name in convergence.packaged_schema_pins():
        shutil.copyfile(_PACKAGED / name, repo / "semantics" / name)
    admission = convergence.MEMBERSHIP_CLOSURE_ADMISSION
    model = admission["selector_model"]
    raw = f"artifact_id: {model['ref']}\ncanonical: true\n".encode()
    (repo / model["path"]).write_bytes(raw)
    pinned = {**model, "digest": f"sha256:{hashlib.sha256(raw).hexdigest()}"}
    monkeypatch.setattr(
        convergence,
        "MEMBERSHIP_CLOSURE_ADMISSION",
        {**admission, "selector_model": pinned},
    )

    def commit(message: str) -> str:
        _git(repo, "add", "--all", "semantics")
        _git(repo, "commit", "--quiet", "--allow-empty", "-m", message)
        return _git(repo, "rev-parse", "HEAD")

    base = commit("pinned catalogs")
    return repo, base, commit


def _document(raw: bytes, name: str):
    return load_document_bytes(f"semantics/{name}", raw).document


def test_vendored_admitted_catalogs_are_the_pinned_blobs():
    # The fixture's premise: the vendored catalogs are exactly the bytes the pins name.
    for name, (
        _artifact_id,
        blob_sha,
        semantic_digest,
    ) in _CANONICAL_CATALOG_PINS.items():
        raw = (_ADMITTED / name).read_bytes()
        assert _git_blob_sha(raw) == blob_sha, name
        assert digest(_document(raw, name)) == semantic_digest, name


def test_unchanged_revision_is_convergent_with_no_overrides(authority):
    repo, base, _ = authority
    report = convergence.convergence_report(repo, base)
    # v2: every pinned source is reported, not only _CANONICAL_CATALOG_PINS (docs/adr/0015).
    assert report["schema"] == "l9.semantic-compiler.authority-convergence/v2"
    assert report["current_revision"] == _CANONICAL_AUTHORITY_REVISION
    assert report["target_revision"] == base
    assert set(report["keys"]) == {
        *_CANONICAL_CATALOG_PINS,
        *PATTERN_DERIVATION_CATALOG_PINS,
    }
    assert {k["status"] for k in report["keys"].values()} == {"unchanged"}
    assert report["changed"] == [] and report["refused"] == []
    assert report["convergent"] is True
    assert report["replay_overrides"] == {_CANONICAL_AUTHORITY_REVISION: {}}
    assert report["admission"] == "not_evaluated_here"
    assert convergence.main(["--authority-root", str(repo), "--revision", base]) == 0


def test_semantic_change_names_new_coordinates_and_replays_the_current_ones(authority):
    repo, _, commit = authority
    path = repo / "semantics" / _BINDING_CATALOG
    document = yaml.safe_load(path.read_bytes())
    document["sce06_probe"] = "additive"
    raw = yaml.safe_dump(document, sort_keys=True).encode()
    path.write_bytes(raw)
    target = commit("additive binding catalog change")

    report = convergence.convergence_report(repo, target)
    key = report["keys"][_BINDING_CATALOG]
    assert key["status"] == "changed"
    assert key["target"] == {
        "artifact_id": _CANONICAL_CATALOG_PINS[_BINDING_CATALOG][0],
        "blob_sha": _git_blob_sha(raw),
        "semantic_digest": digest(_document(raw, _BINDING_CATALOG)),
    }
    assert (
        key["target"]["semantic_digest"] != _CANONICAL_CATALOG_PINS[_BINDING_CATALOG][2]
    )
    assert report["changed"] == [_BINDING_CATALOG]
    assert report["convergent"] is True
    # Exactly the changed key is replayed, at exactly its current coordinates.
    assert report["replay_overrides"] == {
        _CANONICAL_AUTHORITY_REVISION: {
            _BINDING_CATALOG: list(_CANONICAL_CATALOG_PINS[_BINDING_CATALOG])
        }
    }
    others = {
        n: k["status"] for n, k in report["keys"].items() if n != _BINDING_CATALOG
    }
    assert set(others.values()) == {"unchanged"}


def test_blob_only_change_is_a_pin_change_with_the_same_semantic_digest(authority):
    # A comment changes the git blob the pin names, so the pin must move, yet the document is the
    # same: the harness reports both facts rather than hiding either.
    repo, _, commit = authority
    path = repo / "semantics" / _TECHNOLOGY_CAPABILITIES_CATALOG
    path.write_bytes(path.read_bytes() + b"\n# sce06 trailing comment\n")
    target = commit("comment only")

    key = convergence.convergence_report(repo, target)["keys"][
        _TECHNOLOGY_CAPABILITIES_CATALOG
    ]
    assert key["status"] == "changed"
    assert (
        key["target"]["blob_sha"]
        != _CANONICAL_CATALOG_PINS[_TECHNOLOGY_CAPABILITIES_CATALOG][1]
    )
    assert (
        key["target"]["semantic_digest"]
        == _CANONICAL_CATALOG_PINS[_TECHNOLOGY_CAPABILITIES_CATALOG][2]
    )


def test_missing_catalog_refuses_the_move(authority):
    repo, _, commit = authority
    (repo / "semantics" / _BINDING_CATALOG).unlink()
    target = commit("binding catalog removed")

    report = convergence.convergence_report(repo, target)
    assert report["keys"][_BINDING_CATALOG]["status"] == "missing"
    assert report["refused"] == [_BINDING_CATALOG]
    assert report["convergent"] is False
    assert report["replay_overrides"] == {_CANONICAL_AUTHORITY_REVISION: {}}
    assert convergence.main(["--authority-root", str(repo), "--revision", target]) == 2


@pytest.mark.parametrize(
    ("mutation", "reason"),
    [
        (
            lambda doc: doc.__setitem__("artifact_id", "l9.binding-catalog/other@1"),
            "artifact_id",
        ),
        (lambda doc: doc.__setitem__("canonical", False), "not canonical: true"),
    ],
    ids=["wrong-artifact-id", "not-canonical"],
)
def test_invalid_catalog_refuses_the_move(authority, mutation, reason):
    repo, _, commit = authority
    path = repo / "semantics" / _BINDING_CATALOG
    document = yaml.safe_load(path.read_bytes())
    mutation(document)
    path.write_bytes(yaml.safe_dump(document, sort_keys=True).encode())
    target = commit("invalid binding catalog")

    report = convergence.convergence_report(repo, target)
    key = report["keys"][_BINDING_CATALOG]
    assert key["status"] == "invalid"
    assert reason in key["reason"]
    assert "target" not in key
    assert report["refused"] == [_BINDING_CATALOG]
    assert report["changed"] == []
    assert report["convergent"] is False


def test_unparseable_catalog_refuses_the_move(authority):
    repo, _, commit = authority
    (repo / "semantics" / _TECHNOLOGY_CAPABILITIES_CATALOG).write_bytes(
        b"artifact_id: [unclosed\n"
    )
    target = commit("unparseable catalog")

    report = convergence.convergence_report(repo, target)
    key = report["keys"][_TECHNOLOGY_CAPABILITIES_CATALOG]
    assert key["status"] == "invalid"
    assert key["reason"].startswith("unparseable")
    assert report["convergent"] is False


def test_unknown_revision_is_refused(authority, capsys):
    repo, _, _ = authority
    assert (
        convergence.main(["--authority-root", str(repo), "--revision", "0" * 40]) == 2
    )
    assert '"refused"' in capsys.readouterr().out


def test_the_88f6f96c_bytes_of_both_moving_keys_have_exactly_one_home_until_the_move():
    # The repository keeps one vendored copy per pinned blob (test_authority_pin_move_v3_47
    # _catalog_bytes): the current pin's bytes live under authority/admitted/.github/ and move to
    # authority/replay/<rev8>/ in the same change as the pin move, never before it. This holds
    # before the move (88f6f96c is canonical) and, with the replay dir present, after it.
    pins = _catalog_pins_for_revision(_REVISION_88F6F96C)
    assert pins is not None
    for name in _REPLAY_KEYS:
        artifact_id, blob_sha, semantic_digest = pins[name]
        homes = [
            path
            for path in (_ADMITTED / name, _REPLAY_88F6F96C / name)
            if path.is_file() and _git_blob_sha(path.read_bytes()) == blob_sha
        ]
        assert len(homes) == 1, (name, homes)
        if _CANONICAL_AUTHORITY_REVISION == _REVISION_88F6F96C:
            assert homes == [_ADMITTED / name]  # not moved before the pin moves
        document = _document(homes[0].read_bytes(), name)
        assert document["artifact_id"] == artifact_id
        assert digest(document) == semantic_digest, name


def test_replay_bytes_name_the_move_of_exactly_the_changed_keys(authority):
    repo, base, commit = authority
    assert convergence.convergence_report(repo, base)["replay_bytes"] == {}
    for name in _REPLAY_KEYS:
        path = repo / "semantics" / name
        path.write_bytes(path.read_bytes() + b"\n# sce06 probe\n")
    target = commit("both moving keys change")

    report = convergence.convergence_report(repo, target)
    rev8 = _CANONICAL_AUTHORITY_REVISION[:8]
    assert report["changed"] == sorted(_REPLAY_KEYS)
    assert report["replay_bytes"] == {
        name: {
            "from": f"authority/admitted/.github/{name}",
            "to": f"authority/replay/{rev8}/{name}",
        }
        for name in _REPLAY_KEYS
    }
    # Every source named is the vendored copy of the coordinates the override preserves.
    for name, move in report["replay_bytes"].items():
        raw = (_ROOT / move["from"]).read_bytes()
        override = report["replay_overrides"][_CANONICAL_AUTHORITY_REVISION][name]
        assert [_git_blob_sha(raw), digest(_document(raw, name))] == override[1:]


# ── every pinned source (SCE-BEHAVIORAL-REALIZATION-01 C1, docs/adr/0015) ─────────────────────


def test_every_source_of_the_self_host_lock_is_a_convergence_key(authority):
    # A lock source no pin table covers would go stale unseen, as four bare blob ids did.
    repo, base, _ = authority
    report = convergence.convergence_report(repo, base)
    lock = yaml.safe_load((_ROOT / "semantics.lock.yaml").read_text())
    sources = lock["authority"]["current_global_sources"]
    assert set(sources) == set(report["keys"]) == set(report["pin_tables"])
    for name, key in report["keys"].items():
        assert sources[name]["blob_sha"] == key["current"]["blob_sha"], name
        assert sources[name]["semantic_digest"] == key["current"]["semantic_digest"]
        if "sha256" in key["current"]:
            assert sources[name]["sha256"] == key["current"]["sha256"], name


@pytest.mark.parametrize(
    ("name", "table", "pins"),
    [
        (
            COMPILATION_PROFILES,
            convergence.SOLVER_TABLE,
            SOLVER_PROFILE_CATALOG_PINS,
        ),
        (SOLVER_CATALOG, convergence.SOLVER_TABLE, SOLVER_PROFILE_CATALOG_PINS),
        (PATTERN_CATALOG, convergence.PATTERN_TABLE, PATTERN_DERIVATION_CATALOG_PINS),
    ],
)
def test_a_changed_stage_or_pattern_catalog_names_its_table_and_all_coordinates(
    authority, name, table, pins
):
    repo, _, commit = authority
    path = repo / "semantics" / name
    raw = path.read_bytes() + b"\n# c1 probe\n"
    path.write_bytes(raw)
    report = convergence.convergence_report(repo, commit("one catalog changes"))
    key = report["keys"][name]
    assert key["status"] == "changed" and report["changed"] == [name]
    assert report["pin_tables"][name] == table
    assert key["target"] == {
        "artifact_id": pins[name][0],
        "blob_sha": _git_blob_sha(raw),
        "semantic_digest": pins[name][2],
        "sha256": hashlib.sha256(raw).hexdigest(),
    }
    (loader_pins,) = report["loader_replay_pins"].values()
    replays_other_bytes = table == convergence.SOLVER_TABLE
    # The pattern loader holds one set of bytes. The stage loader has replay pins for others.
    assert report["no_replay_route"] == ({} if replays_other_bytes else {name: table})
    assert (table in report["replay_revisions_to_add"]) == replays_other_bytes
    held = {name: list(pins[name])} if replays_other_bytes else {}
    assert loader_pins == {_CANONICAL_AUTHORITY_REVISION: held}
    assert report["replay_overrides"] == {
        _CANONICAL_AUTHORITY_REVISION: {n: pin[:3] for n, pin in held.items()}
    }
    assert set(report["replay_bytes"]) == set(held)


def test_the_advised_pins_replay_a_lock_whose_stage_catalog_changed(
    authority, monkeypatch, tmp_path
):
    """The whole advice, applied: the prior lock keeps its bytes and the loader reads them."""
    repo, _, commit = authority
    path = repo / "semantics" / COMPILATION_PROFILES
    path.write_bytes(path.read_bytes() + b"\n# c1 probe\n")
    target = commit("the stage profiles change")
    report = convergence.convergence_report(repo, target)
    lock = yaml.safe_load((_ROOT / "semantics.lock.yaml").read_text())
    monkeypatch.setattr(solver_profile, "SOLVER_PROFILE_AUTHORITY_REVISION", target)
    moved = {
        **solver_profile.SOLVER_PROFILE_CATALOG_PINS,
        COMPILATION_PROFILES: tuple(
            report["keys"][COMPILATION_PROFILES]["target"].values()
        ),
    }
    monkeypatch.setattr(solver_profile, "SOLVER_PROFILE_CATALOG_PINS", moved)
    advised = report["replay_revisions_to_add"][convergence.SOLVER_TABLE]
    monkeypatch.setattr(
        solver_profile,
        "SOLVER_PROFILE_REPLAY_REVISIONS",
        solver_profile.SOLVER_PROFILE_REPLAY_REVISIONS | {advised},
    )
    with pytest.raises(UnresolvedReference):
        solver_profile.load_pinned_catalogs(lock, _ROOT)
    pins = report["loader_replay_pins"][convergence.SOLVER_REPLAY_TABLE]
    monkeypatch.setattr(
        solver_profile,
        "SOLVER_PROFILE_REPLAY_CATALOG_PINS",
        {
            **solver_profile.SOLVER_PROFILE_REPLAY_CATALOG_PINS,
            **{r: {n: tuple(p) for n, p in held.items()} for r, held in pins.items()},
        },
    )
    profiles, catalog = solver_profile.load_pinned_catalogs(lock, _ROOT)
    assert profiles and catalog


def test_a_replay_override_has_the_shape_its_table_holds(authority):
    repo, _, commit = authority
    for name in _REPLAY_KEYS:
        path = repo / "semantics" / name
        path.write_bytes(path.read_bytes() + b"\n# c1 probe\n")
    report = convergence.convergence_report(repo, commit("canonical catalogs change"))
    overrides = report["replay_overrides"][_CANONICAL_AUTHORITY_REVISION]
    assert set(overrides) == set(_REPLAY_KEYS) and report["no_replay_route"] == {}
    for name, entry in overrides.items():
        assert tuple(entry) == _CANONICAL_CATALOG_PINS[name]


def test_the_advised_revision_keeps_an_existing_lock_loading_after_a_move(
    authority, monkeypatch
):
    repo, _, commit = authority
    (repo / "semantics" / "unrelated.yaml").write_bytes(b"canonical: false\n")
    target = commit("a move that changes neither stage nor pattern catalog")
    advised = convergence.convergence_report(repo, target)["replay_revisions_to_add"]
    assert advised == {
        convergence.SOLVER_TABLE: _CANONICAL_AUTHORITY_REVISION,
        convergence.PATTERN_TABLE: _CANONICAL_AUTHORITY_REVISION,
    }
    lock = yaml.safe_load((_ROOT / "semantics.lock.yaml").read_text())
    monkeypatch.setattr(solver_profile, "SOLVER_PROFILE_AUTHORITY_REVISION", target)
    with pytest.raises(UnresolvedReference):
        solver_profile.load_pinned_catalogs(lock, _ROOT)
    monkeypatch.setattr(
        solver_profile,
        "SOLVER_PROFILE_REPLAY_REVISIONS",
        solver_profile.SOLVER_PROFILE_REPLAY_REVISIONS
        | {advised[convergence.SOLVER_TABLE]},
    )
    profiles, catalog = solver_profile.load_pinned_catalogs(lock, _ROOT)
    assert profiles and catalog


def test_a_target_without_the_admitted_selector_model_is_refused(authority):
    repo, base, commit = authority
    name = "selector_model_v2.yaml"
    path = repo / "semantics" / name
    pinned = convergence.convergence_report(repo, base)["admitted_operations"][name]
    assert pinned["status"] == "unchanged"
    path.write_bytes(path.read_bytes() + b"\n# c1 probe\n")
    changed = convergence.convergence_report(repo, commit("the selector model changes"))
    assert changed["admitted_operations"][name]["status"] == "changed"
    assert changed["refused"] == []
    path.unlink()
    target = commit("the selector model is gone")
    report = convergence.convergence_report(repo, target)
    assert report["refused"] == [name] and report["convergent"] is False
    argv = ["--authority-root", str(repo), "--revision", target]
    assert convergence.main(argv) == 2


def test_a_changed_packaged_schema_needs_a_successor_binding_and_is_no_pin_change(
    authority,
):
    repo, _, commit = authority
    path = repo / "semantics" / "fixture_ir.schema.yaml"
    path.write_bytes(path.read_bytes() + b"\n# c1 probe\n")
    report = convergence.convergence_report(repo, commit("a packaged schema changes"))
    assert report["packaged_schemas"]["fixture_ir.schema.yaml"]["status"] == "changed"
    assert report["packaged_schemas"]["fixture_ir.schema.yaml"]["record"].endswith(
        "/BINDING.yaml"
    )
    assert report["successor_binding_required"] == ["fixture_ir.schema.yaml"]
    assert report["changed"] == [] and report["replay_bytes"] == {}
    assert report["convergent"] is True


def test_a_removed_packaged_schema_refuses_the_move(authority):
    repo, _, commit = authority
    (repo / "semantics" / "harness_surface_v2.schema.yaml").unlink()
    report = convergence.convergence_report(repo, commit("a packaged schema removed"))
    assert report["refused"] == ["harness_surface_v2.schema.yaml"]
    assert report["convergent"] is False


def test_a_first_pin_reports_its_coordinates_and_the_revisions_that_never_pinned_it(
    authority,
):
    repo, _, commit = authority
    name = "c1_probe.schema.yaml"
    raw = b"artifact_id: l9.schema/c1-probe@1\ncanonical: true\n"
    (repo / "semantics" / name).write_bytes(raw)
    target = commit("a new schema")
    # Nothing is volunteered: a file the compiler does not pin is reported only when named.
    assert convergence.convergence_report(repo, target)["first_pins"] == {}
    report = convergence.convergence_report(repo, target, [name])
    assert report["first_pins"][name] == {
        "status": "first_pin",
        "target": {
            "artifact_id": "l9.schema/c1-probe@1",
            "blob_sha": _git_blob_sha(raw),
            "semantic_digest": digest(_document(raw, name)),
            "sha256": hashlib.sha256(raw).hexdigest(),
        },
    }
    assert report["replay_unpinned"] == {
        revision: [name]
        for revision in (
            _CANONICAL_AUTHORITY_REVISION,
            *_HISTORICAL_REPLAY_CATALOG_PINS,
        )
    }
    assert report["changed"] == [] and report["convergent"] is True
    argv = ["--authority-root", str(repo), "--revision", target]
    assert convergence.main([*argv, "--first-pin", name]) == 0
    assert convergence.main([*argv, "--first-pin", "absent.yaml"]) == 2
    # A catalog that is already pinned is never a first pin.
    assert convergence.main([*argv, "--first-pin", _BINDING_CATALOG]) == 2


def test_the_assumed_bundle_is_compared_and_never_decides_the_move(authority):
    repo, base, commit = authority
    before = convergence.convergence_report(repo, base)["assumed_bundle"]
    assert {entry["status"] for entry in before.values()} == {"absent"}
    bundle = _ROOT / convergence.BUNDLE_DIR
    shutil.copyfile(
        bundle / "workflow_calculus.yaml", repo / "semantics/workflow_calculus.yaml"
    )
    (repo / "semantics/workflow_spec.schema.yaml").write_bytes(b"other: bytes\n")
    report = convergence.convergence_report(repo, commit("two bundle files appear"))
    statuses = {name: e["status"] for name, e in report["assumed_bundle"].items()}
    assert statuses["workflow_calculus.yaml"] == "byte_identical"
    assert statuses["workflow_spec.schema.yaml"] == "differs"
    assert report["convergent"] is True
