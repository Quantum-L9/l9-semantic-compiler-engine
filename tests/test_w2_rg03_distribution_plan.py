"""W2-RG03: a Python distribution plan for products whose kind law requires an installable artifact.

Spec: docs/campaigns/scu-2026-12/W2-RG03.spec.md. Gap: RG-03 of the W2-2 realization census.

The dependency fixture copies the recorded Cog W2 product inputs (a ``dependency`` product) into a
temporary directory and replaces only its ``/packaging`` block with fixture values; nothing under
``docs/evidence/cog-rebirth-01/`` is edited, and DECISION-1 is not written into the W2 inputs.

CTO ruling E-135: no admitted law says how the Python ecosystem resolves, so through
``compile_product`` every dependency plan is unresolved on ``python_ecosystem_unresolved``. The
positive path and the exact-field witnesses call the pass directly (the test-only route) with a
fixture binding resolution, ``FIXTURE_ECOSYSTEM``.
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

import pytest
import yaml

from l9_semantic_compiler.passes import distribution_plan as dp
from l9_semantic_compiler.passes.repository_operations import render_pyproject
from l9_semantic_compiler.product.compiler import compile_product

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_acceptance_l9_state import _specimen_args  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
W2_PRODUCT = ROOT / "docs/evidence/cog-rebirth-01/W2/run1/product"

FULL_PACKAGING = {
    "distribution_name": "fixture-dependency",
    "import_package": "fixture_dependency",
    "version": "0.1.0",
    "requires_python": ">=3.12",
    "runtime_dependencies": ["pyyaml>=6.0.2"],
    "build_system": {
        "backend": "setuptools.build_meta",
        "requires": ["setuptools>=75.0.0", "wheel"],
        "package_dir": {"": "src"},
        "packages": ["fixture_dependency", "fixture_dependency.core"],
    },
}

CATALOG = yaml.safe_load(
    (ROOT / "authority/admitted/.github/binding_catalog.yaml").read_text("utf-8")
)
# Test-only: a fixture binding that resolves the Python ecosystem (opted-in pending admission).
FIXTURE_ECOSYSTEM = {
    "binding": "l9.binding/test-fixture-python-ecosystem@1",
    "ecosystem": "python",
    "admission": "pending_admission",
}

# The State node product's manifest digest, independent of the temporary directory: a node
# manifest must not change. Re-pinned by W2-3 (scu-2026-12, CTO-approved): the realization gate
# `repository_structure_realized` now reads false on this specimen (empty_root:tests/ and
# unprovenanced roots), so exactly two manifest fields move: the gate's own value and its
# `unresolved` entry (and with them manifest_digest). Previous pin (origin/main 2084aac):
# sha256:f4e7c457a766524696186672713f341b03d1ad27d8436a4e3bad9d702ff5ed10
# SCE-REL AUTHORITY-REPIN: the pin moved 95015fcb -> 575ed15e; only the three authority-revision
# fields, compiler.profile_digest and manifest_digest differ (field-diff proof:
# docs/evidence/sce-rel/AUTHORITY-REPIN.md). Previous pin:
# sha256:f486a5adc9ef6474712a738d14787a4ce155fb14bac525003c9aee702029f2f6
# SCE-REL MR14 (A): version 0.19.0 -> 0.20.0, version-only (previous:
# sha256:9cbe8aa50e424971511cbcb3b6ad04654360f9bf19544417936ae66f05c876d1).
# SCE-REPIN: the pin moved 575ed15e -> 88f6f96c, revision fields and derived digests only
# (previous: sha256:9a54ebe900685a1e2b06e0c058409da915732196d1c2cfed70160952e4c517e6).
# R1 v0.21.0 (B17, CNV-16): version 0.20.0 -> 0.21.0, version-only (previous:
# sha256:b993d7a8ebc8fc9da95e11624b008813806c7c7d6d997d132fcc2a977cca5bec;
# docs/release/v0.21.0/VERSION-RESTAMP.md).
# v0.22.0 (B17): version 0.21.0 -> 0.22.0, version-only (previous: sha256:b735c71504acb3b85d8425527c5983132946f65efa26939e37e648ea1730eca7).
# v0.22.1: version 0.22.0 -> 0.22.1, version-only (previous: sha256:7191f115610873e855431d9e7e85994ca1e0c00415ff1e75942937546d60e752; docs/release/v0.22.1/VERSION-RESTAMP.md).
# v3.62.0 pin (docs/adr/0012): the pin moved 88f6f96c -> 218057b0, the three authority-revision
# fields, compiler.profile_digest and manifest_digest only (previous:
# sha256:5c6ec692a3271b6ec4e42e66e4edd7e0bf58efc6455142b229e5b659a78d23d7; field-diff proof:
# docs/evidence/authority-pin-v3.62.0/PIN-MOVE.md).
# v0.24.0: version 0.23.0 -> 0.24.0, version-only (previous: sha256:729af10ee1b01843458aeeefef89ede297036aca2d4f74bd7e580f2ce3d8817b; docs/release/v0.24.0/VERSION-RESTAMP.md).
# v3.63.0 pin (docs/adr/0021): the three authority-revision fields, compiler.profile_digest and
# manifest_digest only (previous: sha256:85420d2918ce08d239d07372cc4a499989b7c8aec45218d67950b41157c5779e;
# field-diff proof: docs/evidence/authority-pin-v3.63.0/PIN-MOVE.md).
# v3.64.0 pin (docs/adr/0022): the same five fields (previous: sha256:e5f6147019fca0bccf056d82ffd9dbce71208dbc948f25a18059470d63af7097;
# docs/evidence/authority-pin-v3.64.0/PIN-MOVE.md).
# v0.25.0: version 0.24.0 -> 0.25.0, version-only (previous: sha256:82fdb35f4a770a91d2edb23649a4d82d4b44bcb8863082cb2bb4760ac64fb676;
# docs/release/v0.25.0/VERSION-RESTAMP.md).
# v3.66.0 pin (docs/adr/0026): the same five fields (previous: sha256:646fcec07010dc8e5537d90c4e78dc2cd27bcd7d45d05af3cc08e8a7b534fa29;
# docs/evidence/authority-pin-v3.66.0/PIN-MOVE.md).
# v3.67.0 pin (docs/adr/0028): the same five fields (previous: sha256:be8919350d73f7147b0be12d6f5584fc8af294f66c1d6057f8c40cfdf720618e;
# docs/evidence/authority-pin-v3.67.0/PIN-MOVE.md).
# v3.67.1 pin (docs/adr/0033): the same five fields (previous: sha256:46da4407972af3d82bc628e8d22c86ce89bb502dfabd2d176dcf9829311245b4;
# docs/evidence/authority-pin-v3.67.1/PIN-MOVE.md).
# v0.26.0: version 0.25.0 -> 0.26.0, version-only (previous: sha256:e9aa0a2ccac3f8c63472bd0ca16c3136e33a26083d3aa5209cb123992f372285;
# docs/release/v0.26.0/VERSION-RESTAMP.md).
# v0.27.0: version 0.26.0 -> 0.27.0, version-only (previous: sha256:fbc4a338d4060b3012cdc5bdedeef9b08cf0c940950bdefacc9a87f45cb2828f;
# docs/release/v0.27.0/VERSION-RESTAMP.md).
# CORE-COMPILATION: the manifest has no conformance.compilation while nothing is compiled. With that record put
# back, every pin here holds unchanged (docs/campaigns/SCE-FULL-PRODUCT-REALIZATION-01/lanes/CORE-COMPILATION.md).
# Previous value: sha256:f99201f6….
NODE_MANIFEST_DIGEST = (
    "sha256:6469030ad9e3c21aa3628c6c351f29fd36ca20d187cdf3b17b0b9f923ee97df9"
)


def _dependency_product(tmp_path: Path, packaging) -> dict:
    root = tmp_path / "product"
    shutil.copytree(W2_PRODUCT, root)
    spec_path = root / "repository-spec.yaml"
    spec = yaml.safe_load(spec_path.read_text())
    if packaging is None:
        spec.pop("packaging", None)
    else:
        spec["packaging"] = packaging
    spec_path.write_text(yaml.safe_dump(spec, sort_keys=False))
    return {
        "topology_path": root / "product-topology.yaml",
        "repository_path": spec_path,
        "workflow_path": root / "workflow-spec.yaml",
        "authority_lock_path": root / "semantics.lock.yaml",
    }


def _plan(tmp_path: Path, packaging) -> dict:
    manifest = compile_product(
        **_dependency_product(tmp_path, packaging)
    ).product_manifest
    assert manifest["product"]["kind"] == "dependency"
    return manifest["distribution_plan"]


def _direct(packaging, resolution=FIXTURE_ECOSYSTEM) -> dict:
    """The pass alone, with a fixture binding that resolved the ecosystem (test-only route)."""
    repository = {} if packaging is None else {"packaging": packaging}
    return dp.distribution_plan(
        repository=repository,
        binding_catalog=CATALOG,
        ecosystem_resolution=resolution,
    )


def _unresolved(plan: dict) -> set[tuple[str, str]]:
    return {(u["field"], u["reason"]) for u in plan["unresolved"]}


# ── positive witness ───────────────────────────────────────────────────────────


def test_a_fully_declared_dependency_gets_its_pyproject_through_the_admitted_binding():
    plan = _direct(FULL_PACKAGING)
    assert plan["status"] == dp.RESOLVED
    assert plan["ecosystem"] == {
        "status": dp.RESOLVED,
        "ecosystem": "python",
        "binding": FIXTURE_ECOSYSTEM["binding"],
        "admission": "pending_admission",
    }
    assert plan["binding"] == "l9.binding/repository-operations-pyproject@1"
    assert plan["applies_because"] == {"kind_requires": "installable_artifact"}
    document = plan["pyproject"]["document"]
    assert document["project"] == {
        "name": "fixture-dependency",
        "version": "0.1.0",
        "requires-python": ">=3.12",
        "dependencies": ["pyyaml>=6.0.2"],
    }
    assert document["build-system"] == {
        "requires": ["setuptools>=75.0.0", "wheel"],
        "build-backend": "setuptools.build_meta",
    }
    assert document["tool"]["setuptools"] == {
        "packages": ["fixture_dependency", "fixture_dependency.core"],
        "package-dir": {"": "src"},
    }
    (artifact,) = plan["artifacts"]
    assert artifact["classification"] == "generated"
    assert artifact["classification"] in dp.ARTIFACT_CLASSES
    # U-07: no digest basis is claimed for a generated target artifact.
    assert "digest" not in artifact
    assert artifact["digest_basis"] == {"status": dp.UNRESOLVED, "unknown": "U-07"}
    assert render_pyproject(
        document
    )  # the existing binding renderer accepts the document
    for name, record in plan["fields"].items():
        assert record["status"] in {dp.RESOLVED, dp.NOT_DECLARED}, name


def test_two_runs_are_byte_identical(tmp_path):
    first = compile_product(
        **_dependency_product(tmp_path / "a", FULL_PACKAGING)
    ).product_manifest
    second = compile_product(
        **_dependency_product(tmp_path / "b", FULL_PACKAGING)
    ).product_manifest
    assert yaml.safe_dump(first["distribution_plan"], sort_keys=True) == yaml.safe_dump(
        second["distribution_plan"], sort_keys=True
    )
    assert first["manifest_digest"] == second["manifest_digest"]
    # The resolved plan (test-only route) is byte-identical across runs too.
    assert yaml.safe_dump(_direct(FULL_PACKAGING), sort_keys=True) == yaml.safe_dump(
        _direct(FULL_PACKAGING), sort_keys=True
    )


# ── negative witnesses: the exact field, never a default ───────────────────────


def test_an_unknown_build_system_is_unresolved_never_defaulted():
    plan = _direct({**FULL_PACKAGING, "build_system": "unknown"})
    assert plan["status"] == dp.UNRESOLVED
    assert ("/packaging/build_system", dp.DECLARED_UNKNOWN) in _unresolved(plan)
    assert "pyproject" not in plan
    assert plan["artifacts"] == [
        {"path": "pyproject.toml", "classification": "unresolved"}
    ]


def test_a_missing_distribution_name_is_unresolved_with_its_field():
    packaging = {k: v for k, v in FULL_PACKAGING.items() if k != "distribution_name"}
    plan = _direct(packaging)
    assert plan["status"] == dp.UNRESOLVED
    assert _unresolved(plan) == {("/packaging/distribution_name", dp.NOT_DECLARED)}
    assert "pyproject" not in plan


@pytest.mark.parametrize(
    ("change", "field", "reason"),
    [
        ({"version": None}, "/packaging/version", dp.NOT_DECLARED),
        (
            {"requires_python": "unknown"},
            "/packaging/requires_python",
            dp.DECLARED_UNKNOWN,
        ),
        (
            {"runtime_dependencies": "pyyaml"},
            "/packaging/runtime_dependencies",
            dp.MALFORMED,
        ),
        ({"import_package": None}, "/packaging/import_package", dp.NOT_DECLARED),
        (
            {"build_system": {**FULL_PACKAGING["build_system"], "backend": "unknown"}},
            "/packaging/build_system/backend",
            dp.DECLARED_UNKNOWN,
        ),
        (
            {
                "build_system": {
                    k: v
                    for k, v in FULL_PACKAGING["build_system"].items()
                    if k != "packages"
                }
            },
            "/packaging/build_system/packages",
            dp.NOT_DECLARED,
        ),
        (
            {
                "build_system": {
                    **FULL_PACKAGING["build_system"],
                    "packages": ["other_package"],
                }
            },
            "/packaging/build_system/packages",
            dp.MALFORMED,
        ),
    ],
)
def test_each_unresolved_field_is_named_exactly(change, field, reason):
    packaging = {k: v for k, v in {**FULL_PACKAGING, **change}.items() if v is not None}
    plan = _direct(packaging)
    assert plan["status"] == dp.UNRESOLVED
    assert (field, reason) in _unresolved(plan)
    assert "pyproject" not in plan


def test_an_undeclared_packaging_block_is_unresolved():
    plan = _direct(None)
    assert plan["status"] == dp.UNRESOLVED
    assert _unresolved(plan) == {("/packaging", dp.NOT_DECLARED)}


def test_a_backend_the_binding_cannot_realize_is_refused_by_the_binding():
    """The binding lowering itself refuses a non-setuptools backend; the plan records the refusal."""
    build = {**FULL_PACKAGING["build_system"], "backend": "hatchling.build"}
    plan = _direct({**FULL_PACKAGING, "build_system": build})
    assert plan["status"] == dp.UNRESOLVED
    (refusal,) = plan["unresolved"]
    assert refusal["reason"] == "binding_lowering_refused"
    assert refusal["refusal"] == "LoweringUnavailable"


def test_the_recorded_cog_w2_input_is_unresolved_on_its_declared_unknowns(tmp_path):
    """The W2 input itself (unchanged): build_system unknown, and version and dependencies absent."""
    root = tmp_path / "product"
    shutil.copytree(W2_PRODUCT, root)
    manifest = compile_product(
        topology_path=root / "product-topology.yaml",
        repository_path=root / "repository-spec.yaml",
        workflow_path=root / "workflow-spec.yaml",
        authority_lock_path=root / "semantics.lock.yaml",
    ).product_manifest
    plan = manifest["distribution_plan"]
    assert plan["status"] == dp.UNRESOLVED
    assert ("/packaging/build_system", dp.DECLARED_UNKNOWN) in _unresolved(plan)
    assert ("ecosystem", dp.ECOSYSTEM_UNRESOLVED) in _unresolved(plan)


# ── E-135: the ecosystem is resolved only by a binding, never by declared data ───


def test_a_dependency_without_a_resolving_binding_is_python_ecosystem_unresolved(
    tmp_path,
):
    """Through compile_product no admitted binding resolves the ecosystem for a dependency, so a
    fully declared /packaging (requires_python included) is still unresolved, with the owner."""
    plan = _plan(tmp_path, FULL_PACKAGING)
    assert plan["status"] == dp.UNRESOLVED
    assert _unresolved(plan) == {("ecosystem", dp.ECOSYSTEM_UNRESOLVED)}
    (entry,) = plan["unresolved"]
    assert entry["owner"] == {
        "repository": "Quantum-L9/.github",
        "candidate": "Quantum-L9/.github#316",
    }
    assert plan["ecosystem"]["status"] == dp.UNRESOLVED
    assert "pyproject" not in plan
    # requires_python is carried as declared data; it decides nothing about the ecosystem.
    assert plan["fields"]["python_runtime_constraint"]["value"] == ">=3.12"


@pytest.mark.parametrize(
    "resolution",
    [
        {**FIXTURE_ECOSYSTEM, "ecosystem": "typescript"},
        {**FIXTURE_ECOSYSTEM, "admission": "candidate"},
        {k: v for k, v in FIXTURE_ECOSYSTEM.items() if k != "binding"},
        "python",
    ],
)
def test_a_malformed_ecosystem_resolution_is_unresolved(resolution):
    plan = _direct(FULL_PACKAGING, resolution)
    assert plan["status"] == dp.UNRESOLVED
    assert _unresolved(plan) == {("ecosystem", dp.ECOSYSTEM_UNRESOLVED)}


# ── selection by kind law, and the node witness ────────────────────────────────


def test_selection_is_by_kind_law_not_by_name():
    assert dp.applies({"requires": ["installable_artifact", "x"]})
    assert not dp.applies({"requires": ["independent_runtime_identity"]})
    assert not dp.applies(None)


def test_a_node_product_manifest_is_byte_identical_to_main(tmp_path):
    """Node kind law does not require an installable artifact (its distribution is realized by
    python-gate-node@1 on the node path), so its manifest has no plan and keeps main's digest."""
    manifest = compile_product(**_specimen_args(tmp_path)).product_manifest
    assert manifest["product"]["kind"] == "node"
    assert "distribution_plan" not in manifest
    assert manifest["manifest_digest"] == NODE_MANIFEST_DIGEST
