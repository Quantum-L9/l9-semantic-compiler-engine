"""A lock says of a conformance profile what the pinned release's ledger says (docs/adr/0035).

``tests/fixtures/authority`` holds two exact files: the ledger of the pinned ``Quantum-L9/.github`` revision and
``l9.fixture-profile/core@2`` as Quantum-L9/l9-conformance@26b2621 distributes it. The profiles of
``tests/test_per_class_conformance.py`` share their ids with admitted ones and have other bytes.
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import pytest
import yaml
from test_authority_pin_move_v3_47 import _semantics_blobs
from test_per_class_conformance import (
    CLASSES,
    CONFORMANCE,
    PROFILE_FILES,
    PROFILES,
    _rebind_topology,
    _sha,
)
from test_product import (
    _CANONICAL_AUTHORITY_REVISION,
    _CANONICAL_GIT_OBJECTS,
    _PROFILE_LEDGER,
    _derived_state,
    _lock_failures,
)

from l9_semantic_compiler.engine.errors import RevisionMismatch, UnresolvedReference
from l9_semantic_compiler.product import compiler
from l9_semantic_compiler.product.compiler import compile_product, generate_product_lock

CORE = "l9.fixture-profile/core@2"
CORE_FILE = _PROFILE_LEDGER.with_name("fixture-profile-core-2.yaml")


def _owner(root: Path, raw: bytes) -> tuple[Path, str]:
    """A git repository of the conformance owner that distributes core@2 with the bytes *raw*."""
    catalog = root / "l9_conformance/catalog"
    catalog.mkdir(parents=True)
    (catalog / CORE_FILE.name).write_bytes(raw)
    row = {
        "id": CORE,
        "path": f"catalog/{CORE_FILE.name}",
        "digest": _sha(raw),
        "conformance_class": "core",
    }
    (catalog / "INDEX.yaml").write_text(yaml.safe_dump({"profiles": [row]}))

    def git(*arguments: str) -> str:
        identity = ["-c", "user.name=t", "-c", "user.email=t@t"]
        return subprocess.run(
            ["git", *identity, *arguments],
            cwd=root,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()

    git("init", "-q")
    git("add", ".")
    git("commit", "-q", "--no-gpg-sign", "-m", "catalog")
    return root, git("rev-parse", "HEAD")


def _locked(
    tmp_path: Path, raw: bytes | None = None, **store: Any
) -> tuple[dict[str, Any], dict[str, Any]]:
    """The inputs of a product that binds core@2, and the binding its derived lock holds."""
    args = _derived_state(tmp_path, generate=False, **store)
    _rebind_topology(
        args["topology_path"],
        args["repository_path"],
        lambda t: t["conformance"].update(
            profile_refs=[CORE], required_classes=["core"]
        ),
    )
    root, revision = _owner(tmp_path / "owner", raw or CORE_FILE.read_bytes())
    generate_product_lock(
        topology_path=args["topology_path"],
        repository_path=args["repository_path"],
        workflow_path=args["workflow_path"],
        authority_root=args["authority_root"],
        authority_revision=_CANONICAL_AUTHORITY_REVISION,
        lock_path=args["authority_lock_path"],
        conformance_root=root,
        conformance_revision=revision,
    )
    lock = yaml.safe_load(Path(args["authority_lock_path"]).read_text())
    (binding,) = lock["resolved_product_closure"]["conformance_profiles"]
    return args, binding


def _edit(args: dict[str, Any], **values: str) -> None:
    path = Path(args["authority_lock_path"])
    lock = yaml.safe_load(path.read_text())
    lock["resolved_product_closure"]["conformance_profiles"][0].update(values)
    path.write_text(yaml.safe_dump(lock))


def _resolved(args: dict[str, Any]) -> dict[str, Any]:
    manifest = compile_product(**args).product_manifest
    (binding,) = manifest["conformance"]["resolved_profile_bindings"]
    return binding


def test_the_record_is_the_ledger_of_the_pinned_release():
    blob, admitted = compiler._admitted_profiles()
    at_pin = _semantics_blobs(_CANONICAL_GIT_OBJECTS, _CANONICAL_AUTHORITY_REVISION)
    raw = _PROFILE_LEDGER.read_bytes()
    assert blob == at_pin[_PROFILE_LEDGER.name] == compiler._git_blob_sha(raw)
    rows = yaml.safe_load(raw)["source_classes"]["conformance_profiles"]
    assert admitted == {r["id"]: r["digest"] for r in rows["admitted_profiles"]}


def test_a_profile_the_ledger_holds_is_admitted(tmp_path):
    args, binding = _locked(tmp_path)
    assert binding["authority_status"] == "admitted"
    assert _lock_failures(args) == []
    assert _resolved(args)["authority_status"] == "admitted"


def test_the_same_profile_with_other_bytes_is_a_candidate(tmp_path):
    args, binding = _locked(tmp_path, CORE_FILE.read_bytes() + b"\n")
    assert binding["authority_status"] == "candidate_not_admitted"
    assert _lock_failures(args) == []
    admitted = compiler._admitted_profiles()[1]
    for cls in CLASSES:
        other = _sha((CONFORMANCE / PROFILE_FILES[cls]).read_bytes())
        assert admitted[PROFILES[cls]] != other


def test_a_claim_the_ledger_does_not_hold_is_refused(tmp_path):
    args, _ = _locked(tmp_path, CORE_FILE.read_bytes() + b"\n")
    _edit(args, authority_status="admitted")
    assert "conformance_profiles_coordinates" in _lock_failures(args)
    gate = compile_product(**args).product_manifest["resolved_manifest_gate"]
    assert gate["conformance_profile_coordinate_bound"] is False


@pytest.mark.parametrize("status", ["ADMITTED", "accepted", "candidate"])
def test_no_other_status_is_read(status, tmp_path):
    args, _ = _locked(tmp_path)
    _edit(args, authority_status=status)
    assert "conformance_profiles_coordinates" in _lock_failures(args)


def test_a_lock_that_says_less_than_the_ledger_stays_valid(tmp_path):
    """Every lock derived before this change says ``candidate_not_admitted``."""
    args, _ = _locked(tmp_path)
    _edit(args, authority_status="candidate_not_admitted")
    assert _lock_failures(args) == []
    assert _resolved(args)["authority_status"] == "candidate_not_admitted"


def test_a_lock_of_another_revision_admits_nothing(tmp_path):
    """The ledger is that of the pinned release; an older lock keeps the status it could state."""
    args, _ = _locked(tmp_path)
    lock = yaml.safe_load(Path(args["authority_lock_path"]).read_text())
    bindings = lock["resolved_product_closure"]["conformance_profiles"]

    def checked(revision: str | None) -> compiler._ProfileBindings:
        return compiler._profile_bindings(
            bindings,
            lock_root=Path(args["authority_lock_path"]).parent,
            topology_profiles=[CORE],
            topology_classes=["core"],
            source_revision=revision,
        )

    assert checked(_CANONICAL_AUTHORITY_REVISION).coordinate_bound
    for other in (None, *compiler._HISTORICAL_REPLAY_CATALOG_PINS):
        found = checked(other)
        assert not found.coordinate_bound
        assert found.resolved[0]["authority_status"] == "candidate_not_admitted"


def test_a_missing_or_forged_ledger_writes_no_lock(tmp_path):
    name = _PROFILE_LEDGER.name
    with pytest.raises(UnresolvedReference):
        _locked(tmp_path / "missing", omit=(name,))
    raw = _PROFILE_LEDGER.read_bytes().replace(b"4a8bd5aa", b"00000000")
    with pytest.raises((RevisionMismatch, UnresolvedReference)):
        _locked(tmp_path / "forged", forge={name: raw})
    assert not list(tmp_path.rglob("conformance/fixture-profile-core-2.yaml"))


def test_a_product_without_a_profile_reads_no_ledger(tmp_path):
    args = _derived_state(tmp_path, omit=(_PROFILE_LEDGER.name,))
    assert _lock_failures(args) == []
