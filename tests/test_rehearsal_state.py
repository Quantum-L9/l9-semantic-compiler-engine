"""Conformance rehearsal on published l9-state candidates (Quantum-L9/l9-wip#39), as regression evidence.

* 281712e: State before A9. Refused on all 31 law sources and on three restated blocks.
* 202a630: State after A9 (canonical law source, no restated subject/authority/provenance). With
  coordinate-declared contracts indexed (gap 1) and the authored problem_contract_refs resolving in
  that index (ruling 3d), Stages 8 and 12 pass and the suite is rendered; execution stays pending.
* 711da68: State after A10, which adds the State-owned conformance driver factory
  (l9_state_conformance_harness.driver:create_driver). 0 refusals; the factory passes the static
  checks (under the declared harness root, raw digest recorded). The suite itself runs only in the
  rehearsal runner, never here.

Evidence, not a target: the rehearsal must refuse exactly where the declarations do not meet rulings
L1, (i), gap 1 and 3d. No State code is imported or executed here: the rehearsal parses source (AST)
and never runs the suite (tools/run_conformance_suite.py does, outside the compiler).
"""

from __future__ import annotations

import collections
import hashlib
import shutil
import tarfile
from pathlib import Path

import pytest
import yaml
from workflow_calculus_overlay import overlay_calculus_ref

from l9_semantic_compiler.product.rehearsal import REHEARSAL_FAILED, rehearse

SPECIMENS = Path(__file__).parent / "specimens"
SPECIMEN = SPECIMENS / "l9-state-281712e"
SPECIMEN_A9 = SPECIMENS / "l9-state-202a630"
SPECIMEN_A10 = SPECIMENS / "l9-state-711da68"
STATE_DRIVER = "l9_state_conformance_harness.driver:create_driver"
F1 = Path(__file__).parent / "specimens" / "github-semantics-f1-v3.40.0" / "semantics"
AUTHORITY = "Quantum-L9/.github@44e02a090ea0e27f91c8fe3c245e2033ad80699f"


@pytest.mark.parametrize(
    "specimen", [SPECIMEN, SPECIMEN_A9, SPECIMEN_A10], ids=lambda p: p.name
)
def test_specimen_bytes_are_the_recorded_git_blobs(specimen):
    record = yaml.safe_load((specimen / "SPECIMEN.yaml").read_text())
    archive = (specimen / "source.tar.gz").read_bytes()
    assert (
        "sha256:" + hashlib.sha256(archive).hexdigest() == record["archive"]["sha256"]
    )
    with tarfile.open(specimen / "source.tar.gz") as tar:
        members = {
            m.name: tar.extractfile(m).read() for m in tar.getmembers() if m.isfile()
        }  # type: ignore[union-attr]
    for rel, blob in record["git_blob_sha1"].items():
        data = members[rel] if rel.startswith("src/") else (specimen / rel).read_bytes()
        assert (
            hashlib.sha1(
                b"blob %d\0" % len(data) + data, usedforsecurity=False
            ).hexdigest()
            == blob
        ), rel
    assert set(members) == {r for r in record["git_blob_sha1"] if r.startswith("src/")}


def _rehearse(tmp_path_factory, specimen, driver=None):
    root = tmp_path_factory.mktemp("rehearsal") / "l9-state"
    shutil.copytree(specimen, root)
    overlay_calculus_ref(
        root / "workflow-spec.yaml"
    )  # G10: temporary copy only (tests/workflow_calculus_overlay.py)
    shutil.copytree(
        Path("authority/admitted/.github"), root / "authority/admitted/.github"
    )
    with tarfile.open(root / "source.tar.gz") as tar:
        tar.extractall(root, filter="data")
    # Declared validation root the specimen does not carry (State tests are not evidence here).
    (root / "tests").mkdir(exist_ok=True)
    lock = yaml.safe_load(Path("semantics.lock.yaml").read_text())
    authority = {
        k: lock["authority"][k]
        for k in ("repository", "baseline_revision", "current_global_sources")
    }
    authority["effective_revision"] = (
        f"Quantum-L9/.github@{lock['authority']['baseline_revision']}"
    )
    (root / "semantics.lock.yaml").write_text(
        yaml.safe_dump(
            {"schema": lock["schema"], "authority": authority}, sort_keys=False
        )
    )
    schemas = {
        k: yaml.safe_load((F1 / f"{k}.schema.yaml").read_text())
        for k in ("fixture_ir", "conformance_ir", "harness_surface")
    }
    return rehearse(
        topology_path=root / "product-topology.yaml",
        repository_path=root / "repository-spec.yaml",
        workflow_path=root / "workflow-spec.yaml",
        authority_lock_path=root / "semantics.lock.yaml",
        authority_revision=AUTHORITY,
        schemas=schemas,
        driver=driver,
    )


@pytest.fixture(scope="module")
def record(tmp_path_factory):
    return _rehearse(tmp_path_factory, SPECIMEN)


@pytest.fixture(scope="module")
def record_a9(tmp_path_factory):
    return _rehearse(tmp_path_factory, SPECIMEN_A9)


def test_rehearsal_fails_and_never_reaches_execution(record):
    assert record["status"] == REHEARSAL_FAILED
    assert set(record["stages"]) == {"product_gate", "fixtures"}
    assert "execution" not in record["stages"]
    assert record["artifacts"] == {}


def test_product_gate_resolves_the_coordinate_declared_operation_semantics(record):
    assert record["stages"]["product_gate"] == {"resolved": True}
    assert not [r for r in record["refusals"] if r["stage"] == "product_gate"]


def test_conformance_files_resolve_on_raw_bytes(record):
    assert record["digests"]["fixture_case_refs[0]"] == (
        "sha256:254c0ab88feda64593a7773fe5f09be2af2070ccee46c9fe30c615075a61cbec"
    )
    assert record["digests"]["harness_surface"] == (
        "sha256:138ac82ae125359633769a81dea6f65cc683ac7f49feba6f020bbb40af045630"
    )
    assert not [
        r
        for r in record["refusals"]
        if r["stage"] in {"product_files", "harness_surface"}
    ]


def test_stage_8_refuses_state_restatements_and_unverifiable_laws(record):
    fixtures = [r for r in record["refusals"] if r["stage"] == "fixtures"]
    codes = collections.Counter(r["code"] for r in fixtures)
    assert codes == {"product_file_ref_unresolved": 31, "derived_block_differs": 3}
    assert sorted(
        r["field"] for r in fixtures if r["code"] == "derived_block_differs"
    ) == [
        "authority.authority_revision",
        "provenance.closure_digest",
        "subject.closure_digest",
    ]
    assert {
        r["field"] for r in fixtures if r["code"] == "product_file_ref_unresolved"
    } == {
        f"law_index({ref}).source"
        for ref in {
            e["law_ref"]
            for e in yaml.safe_load(
                (SPECIMEN / "fixtures/conformance/STATE_FIXTURE_CASES.yaml").read_text()
            )["law_index"]
        }
    }


def test_a9_passes_stages_8_and_12_and_renders_the_suite(record_a9):
    assert record_a9["refusals"] == []
    assert record_a9["status"] == REHEARSAL_FAILED  # never passed before execution
    assert record_a9["stages"]["fixtures"] == {"status": "lowered", "refusals": 0}
    assert record_a9["stages"]["execution"] == {"status": "pending"}
    assert record_a9["digests"]["fixture_case_refs[0]"] == (
        "sha256:90e55346e9c3f258a1c631bb77a533f47a4a918c45c8edf63f12d2e3175fb1e8"
    )
    ir = record_a9["artifacts"]["conformance_ir"]
    assert len(ir["obligations"]) == 31
    assert set(record_a9["artifacts"]["suite"]) == {
        "conftest.py",
        "l9_conformance_cases.json",
        "l9_conformance_eval.py",
        "test_l9_conformance.py",
    }


@pytest.mark.parametrize(
    "driver, code",
    [
        # State has not yet published its factory (ruling D2/D3).
        (
            "l9_state_conformance_harness.driver:conformance_driver",
            "driver_module_unresolved",
        ),
        (
            "l9_state_conformance_harness.controls:make_driver",
            "driver_factory_not_defined",
        ),
        # State's own code outside the harness root is never a driver factory.
        ("l9_state.service:StateService", "driver_module_outside_harness_roots"),
    ],
)
def test_a9_driver_factory_input_is_checked_statically(tmp_path_factory, driver, code):
    record = _rehearse(tmp_path_factory, SPECIMEN_A9, driver)
    assert [(r["stage"], r["code"]) for r in record["refusals"]] == [("driver", code)]
    assert "driver_factory" not in record


def test_a10_driver_factory_is_checked_and_recorded_with_zero_refusals(
    tmp_path_factory,
):
    record = _rehearse(tmp_path_factory, SPECIMEN_A10, STATE_DRIVER)
    assert record["refusals"] == []
    assert record["stages"]["execution"] == {"status": "pending"}
    assert record["driver_factory"] == {
        "driver": STATE_DRIVER,
        "module_path": "src/l9_state_conformance_harness/driver.py",
        "harness_root": "src/l9_state_conformance_harness",
        "import_root": "src",
        "digest": "sha256:efa18eeb555631c0b5dc3fe793dd01c8eb5ef1ae1200ed4bac69329c7bb4662c",
    }
    assert len(record["artifacts"]["conformance_ir"]["obligations"]) == 31
