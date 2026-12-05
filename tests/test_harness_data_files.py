"""G1-C: the closure names the declared product data files its conformance harness reads.

A product harness may read product files outside its harness root (State's driver reads files at
``Path(__file__).parents[2]``). l9-conformance lays out only the harness root unless the closure
names those files, so every case errored in setup (W4-STATE G1). The closure's ``driver_factory``
now carries an optional ``data_files: [{path, sha256}]``. The contract is agreed with l9-conformance
@42dcd69a (harness.py ``_bind_data_files``/``lay_out``):

* ``path`` is product-relative, contained, outside ``harness_root``, and reached through no symlink;
* ``sha256`` is ``sha256:<64 lowercase hex>`` of the raw bytes, on the same basis as ``suite_files``;
* entries are sorted and unique, and the field is omitted when there are none.

Ruling (c), part (a): entries come only from admitted product declarations. Today that is
``conformance.harness_surface_ref``, resolved through RepositorySpec ``source_surfaces``
(``product_file_resolution``). No admitted declaration names any other file a harness reads, so
the compiler records the typed unknown ``harness_data_files_undeclared`` instead of inferring
inputs from driver source.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import tarfile
from pathlib import Path

import pytest
import yaml
from workflow_calculus_overlay import overlay_calculus_ref

from l9_semantic_compiler.cli import main
from l9_semantic_compiler.passes.driver_factory import (
    DATA_FILES_UNDECLARED,
    declared_harness_data_files,
)

ROOT = Path(__file__).resolve().parents[1]
SPECIMEN = ROOT / "tests/specimens/l9-state-354a177"
REVISION = "354a177e0fa7e3e50d7954df00ea9b5f796fccf7"
SURFACE = "contracts/STATE_HARNESS_SURFACE.yaml"
HARNESS_ROOT = "src/l9_state_conformance_harness"


def _sha256(raw: bytes) -> str:
    return "sha256:" + hashlib.sha256(raw).hexdigest()


def _declarations():
    topology = yaml.safe_load((SPECIMEN / "product-topology.yaml").read_text())
    repository = yaml.safe_load((SPECIMEN / "repository-spec.yaml").read_text())
    return topology, repository


# --- (ii) emitter level: independent of Stage 1 ------------------------------------------------


def test_the_declared_harness_surface_is_the_one_data_file():
    topology, repository = _declarations()
    entries, unknowns = declared_harness_data_files(
        topology, repository, SPECIMEN, HARNESS_ROOT
    )
    assert entries == [
        {"path": SURFACE, "sha256": _sha256((SPECIMEN / SURFACE).read_bytes())}
    ]
    assert [u["code"] for u in unknowns] == [DATA_FILES_UNDECLARED]


def test_a_declared_file_inside_the_harness_root_is_not_a_data_file():
    # The harness root is already bound file by file; a data file is only what lies outside it.
    topology, repository = _declarations()
    entries, _ = declared_harness_data_files(
        topology, repository, SPECIMEN, "contracts"
    )
    assert entries == []


def test_no_harness_surface_declaration_yields_no_entries():
    topology, repository = _declarations()
    del topology["conformance"]["harness_surface_ref"]
    entries, unknowns = declared_harness_data_files(
        topology, repository, SPECIMEN, HARNESS_ROOT
    )
    assert entries == []
    assert [u["code"] for u in unknowns] == [DATA_FILES_UNDECLARED]


def test_a_digest_mismatch_yields_no_entry():
    # The admitted resolution refuses a mismatched digest; the emitter never binds those bytes.
    topology, repository = _declarations()
    topology["conformance"]["harness_surface_ref"]["digest"] = "sha256:" + "0" * 64
    entries, _ = declared_harness_data_files(
        topology, repository, SPECIMEN, HARNESS_ROOT
    )
    assert entries == []


def test_entries_are_sorted_unique_and_carry_only_path_and_sha256():
    topology, repository = _declarations()
    entries, _ = declared_harness_data_files(
        topology, repository, SPECIMEN, HARNESS_ROOT
    )
    assert entries == sorted(
        {e["path"]: e for e in entries}.values(), key=lambda e: e["path"]
    )
    for entry in entries:
        assert set(entry) == {"path", "sha256"}
        assert not entry["path"].startswith("/") and ".." not in entry["path"].split(
            "/"
        )
        assert not entry["path"].startswith(HARNESS_ROOT + "/")


def test_the_unknown_names_no_inferred_input():
    topology, repository = _declarations()
    _, unknowns = declared_harness_data_files(
        topology, repository, SPECIMEN, HARNESS_ROOT
    )
    (unknown,) = unknowns
    assert unknown["code"] == DATA_FILES_UNDECLARED
    # Only declared coordinates are named; nothing is read out of the driver's source.
    assert unknown["declared"] == [SURFACE]
    assert "product-topology.yaml" not in json.dumps(unknown)
    assert "STATE_HARNESS_CONTRACTS" not in json.dumps(unknown)


# --- (i) birth-closure on a temporary overlaid copy ------------------------------------------


def _prepared(tmp_path: Path) -> Path:
    root = tmp_path / "l9-state-354a177"
    shutil.copytree(SPECIMEN, root)
    shutil.copytree(
        ROOT / "authority/admitted/.github", root / "authority/admitted/.github"
    )
    with tarfile.open(root / "source.tar.gz") as tar:
        tar.extractall(root, filter="data")
    (root / "tests").mkdir(exist_ok=True)
    lock = yaml.safe_load((ROOT / "semantics.lock.yaml").read_text())
    authority = {
        k: lock["authority"][k]
        for k in ("repository", "baseline_revision", "current_global_sources")
    }
    revisions = {
        s["source_revision"]
        for s in authority["current_global_sources"].values()
        if s.get("source_revision")
    }
    (revision,) = revisions
    authority["effective_revision"] = f"Quantum-L9/.github@{revision}"
    (root / "semantics.lock.yaml").write_text(
        yaml.safe_dump(
            {"schema": lock["schema"], "authority": authority}, sort_keys=False
        )
    )
    # G10: the real l9-state@354a177 refuses at Stage 1 (no workflow.calculus_ref, gap G10-P);
    # this temporary copy carries the shared admitted overlay so the closure stage is reached.
    overlay_calculus_ref(root / "workflow-spec.yaml")
    return root


@pytest.fixture(scope="module")
def built(tmp_path_factory) -> tuple[Path, Path]:
    base = tmp_path_factory.mktemp("g1c")
    root = _prepared(base)
    out = base / "out"
    code = main(
        [
            "birth-closure",
            "--output-dir",
            str(out),
            "--source-root",
            str(root),
            "--source-revision",
            REVISION,
        ]
    )
    assert code == 0
    return root, out


def test_the_state_closure_names_its_declared_data_file(built):
    root, out = built
    closure = json.loads((out / "conformance/closure.json").read_text())
    factory = closure["driver_factory"]
    assert factory["harness_root"] == HARNESS_ROOT
    assert factory["data_files"] == [
        {"path": SURFACE, "sha256": _sha256((root / SURFACE).read_bytes())}
    ]


def test_the_state_requirements_record_the_undeclared_data_files_unknown(built):
    _, out = built
    requirements = json.loads((out / "birth-requirements.json").read_text())
    codes = [u["code"] for u in requirements["conformance"]["unknowns"]]
    assert codes == [DATA_FILES_UNDECLARED]


def test_no_declared_data_files_leaves_the_closure_factory_byte_identical():
    from l9_semantic_compiler.product.birth_closure import (
        _driver_factory_with_data_files,
        _json_bytes,
    )

    topology, repository = _declarations()
    factory = {
        "digest": "sha256:" + "a" * 64,
        "driver": "l9_state_conformance_harness.driver:create_driver",
        "harness_root": "contracts",  # the declared surface lies inside it: no data file
        "import_root": "src",
        "module_path": "src/l9_state_conformance_harness/driver.py",
    }
    requirements = {"conformance": {}}
    emitted = _driver_factory_with_data_files(
        factory, topology, repository, SPECIMEN, requirements
    )
    assert "data_files" not in emitted
    assert _json_bytes({"driver_factory": emitted}) == _json_bytes(
        {"driver_factory": factory}
    )
