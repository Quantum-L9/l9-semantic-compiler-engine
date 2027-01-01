"""SCE-GDR-01 W1: compiler baseline and the exact authority closure of the realization path.

Lane SCE-GDR-01 (Generic Domain Realization). The spec is
``docs/campaigns/sce-gdr-01/SCE-GDR-01-W1.spec.md``. This module records the baseline at
compiler ``main`` ``bdebb04`` (v0.19.0) that later witnesses are measured against:

* the compiler version, and the admitted ``.github`` revision every pinned catalog comes from;
* the exact set of authority, contract and resource files that the realization path reads:
  ``product-build`` (stage 13) and ``node-build`` (stages 13-15), traced from real file opens,
  not declared;
* the sha256 and git blob id of every admitted authority file in that closure. Each is
  checked against the lock's own pin and against the value recorded at the baseline. A change
  to those bytes happens only by a new admission, which must re-baseline this module.
* byte-stable recompilation of the product build (the W5 baseline).

It changes no compiler behavior.
"""

from __future__ import annotations

import builtins
import hashlib
import io
import os
import subprocess
import tomllib
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import yaml

from l9_semantic_compiler.cli import main
from l9_semantic_compiler.engine.compiler import SemanticCompiler
from l9_semantic_compiler.passes import validate
from l9_semantic_compiler.product import compiler as product_compiler

ROOT = Path(__file__).resolve().parents[1]
# SCE-REL MR14 (A): restamped to 0.20.0; the baseline was recorded at v0.19.0 (docstring).
# R1 v0.21.0 (B17, CNV-16): restamped 0.20.0 -> 0.21.0, version-only
# (docs/release/v0.21.0/VERSION-RESTAMP.md).
# v0.22.0 (B17): restamped 0.21.0 -> 0.22.0, version-only (docs/release/v0.22.0/VERSION-RESTAMP.md).
# v0.22.1: restamped 0.22.0 -> 0.22.1, version-only (docs/release/v0.22.1/VERSION-RESTAMP.md).
# v0.23.0: restamped 0.22.1 -> 0.23.0, version-only (docs/release/v0.23.0/VERSION-RESTAMP.md).
# v0.24.0: restamped 0.23.0 -> 0.24.0, version-only (docs/release/v0.24.0/VERSION-RESTAMP.md).
# v0.25.0: restamped 0.24.0 -> 0.25.0, version-only (docs/release/v0.25.0/VERSION-RESTAMP.md).
# v0.26.0: restamped 0.25.0 -> 0.26.0, version-only (docs/release/v0.26.0/VERSION-RESTAMP.md).
# v0.27.0: restamped 0.26.0 -> 0.27.0, version-only (docs/release/v0.27.0/VERSION-RESTAMP.md).
BASELINE_VERSION = "0.27.0"
ADMITTED_REVISION = "d00784301547a2e3fd97ff2fbb36b22093d7deff"

# Admitted authority bytes in the realization closure, at the baseline: path -> (sha256, blob).
ADMITTED_CLOSURE: dict[str, tuple[str, str]] = {
    "authority/admitted/.github/authority_model.yaml": (
        "d57a8de84700e7b318a0090157efc07bb6523ca92f86db12c2713230845eb70b",
        "f7648fa6696731d652c9941d4ce5ee94859fab57",
    ),
    # SCE-REPIN: re-baselined by the v3.55.0 admission (Quantum-L9/.github@88f6f96c, ADR-046),
    # the only closure catalog whose bytes change; it was 6f634102… / 55ba048e… at 575ed15e.
    # v3.62.0 pin (Quantum-L9/.github@218057b0, docs/adr/0012): re-baselined again, with
    # technology_capabilities.yaml below; the two closure catalogs whose bytes change. Previous
    # values at 88f6f96c: 3292fe53… / 454e3187… and 2c7f8c3f… / 153ae7e7….
    # v3.63.0 pin (Quantum-L9/.github@1a98aa83, docs/adr/0021): re-baselined with
    # product_topology.schema.yaml below. Previous values at 218057b0: e5e19b38… / 3db89eda… and
    # 2f3d9f8b… / 29021246….
    # v3.64.0 pin (Quantum-L9/.github@bd9cf664, docs/adr/0022): re-baselined with authority_model,
    # compilation_profiles, product_kinds, product_topology.schema and technology_capabilities. Their
    # bytes at 1a98aa83 are kept under authority/replay/ (docs/evidence/authority-pin-v3.64.0).
    # v3.66.0 pin (Quantum-L9/.github@6f4ab2cf, docs/adr/0026): re-baselined with compilation_profiles,
    # product_topology.schema and technology_capabilities. Their bytes at bd9cf664 are kept under
    # authority/replay/bd9cf664/ (docs/evidence/authority-pin-v3.66.0).
    # v3.67.0 pin (Quantum-L9/.github@4926bd02, docs/adr/0028): this catalog alone.
    "authority/admitted/.github/binding_catalog.yaml": (
        "c4d29208e8e5584826d2117a4246535c5421af6d4891f4ad80f2cf9143aaeb8d",
        "aaf3167ace1351e204aefafa20e81d6bfdd35e0e",
    ),
    # SCE-BEHAVIORAL-REALIZATION-01 C3 (docs/adr/0017): every product build derives the obligations
    # of its selected patterns, so it reads the pattern catalog, the derivation profiles and
    # the IR schema.
    "authority/admitted/.github/architecture_patterns.yaml": (
        "c4adbeff6e953404aaafe275a13a387e9fdd0d9bd8dbe3adfa46af88cfe2a323",
        "34514b74f464b52133ce2d58c33416a9bf967c5d",
    ),
    "authority/admitted/.github/derivation_profiles.yaml": (
        "98c3d74473f099d68d777e0934d4fb8eab9b8daebc69b873a2273aafea0f169b",
        "7f35ecfbdd921bbf817bfa325e6ad4f04c3bac15",
    ),
    "authority/admitted/.github/port_obligation_ir.schema.yaml": (
        "a78b76fc556572705bab645d5a5ab02ee4bf10492d007e006fc2453a24090e7d",
        "e9813adfe011a7dcaa5d6d7263bd95009fb28322",
    ),
    # SCE-BEHAVIORAL-REALIZATION-01 C1 (docs/adr/0015): the lock pins the two stage-profile
    # catalogs, so product-build reads them to project each stage's solver. Before, the lock named
    # neither and every stage was unknown/profile_unresolved.
    "authority/admitted/.github/compilation_profiles.yaml": (
        "49476e117c8634e31592c7a359303d4d7fcd8142111a4405e82e3ba9eb7ed0c9",
        "514c816b9196ea1758bc9354ee8b20bd2e6e4650",
    ),
    "authority/admitted/.github/solver_catalog.yaml": (
        "9cc64acaec10063d1e6fb87d87bcb97f5fc264fec679a440995c287fe8a16760",
        "f6cb667010db32deea8bfb2f701d9ae50893aeb5",
    ),
    "authority/admitted/.github/dependency_archetypes.yaml": (
        "31d846c51c4f83c87c3ce697e720e73921d108a1946ed81e121f7bfa61e0a8d7",
        "88fb55a52086a69d11ae0193a7ac17576baec6c1",
    ),
    "authority/admitted/.github/implementation_ir.schema.yaml": (
        "ecd8423b052edbf5496249464d3d1f567b328b1a37c0fceb40af93dfdccb08d6",
        "79f41ae3b9acbc479cc8125a9ea830061091cf79",
    ),
    "authority/admitted/.github/product_kinds.yaml": (
        "d4ff8bd06935210519a0e5bc1afd451f801efc3f92a30a952b20b94b6c87510a",
        "03c138596ba71be290aa2498873e507e599e9b15",
    ),
    "authority/admitted/.github/product_topology.schema.yaml": (
        "c48d1f4220a13eeb2cb0c76ee95111bbb43709a83cd8a4442d1ac84d9fb0bc9a",
        "57f31b185599e07d936891a15896de22f6246084",
    ),
    "authority/admitted/.github/technology_capabilities.yaml": (
        "9678dd2535d13e6fe641e01af1880b0cdea6248f47e01c3597337dee8bc4f0fb",
        "0fd727b5997343f03dcaca9ddab2c30dea0395d9",
    ),
    "authority/admitted/l9-assurance/semantic-compiler-core.profile.yaml": (
        "5452f875dceeb412da82fed501735dceb17ce36b72b3e3e88c27d28703537a73",
        "7d34f8576e571956a00330ac732f4c052c79acd7",
    ),
}
# Repository-owned inputs the same path reads. Their bytes are owned here and may change with
# ordinary lanes, so only membership is asserted, not bytes.
REPOSITORY_CLOSURE = frozenset(
    {
        "semantics.lock.yaml",
        "contracts/compiler-core.yaml",
        "src/l9_semantic_compiler/resources/bindings.yaml",
        "src/l9_semantic_compiler/resources/workflow_spec.schema.yaml",
        # Read by Stage 1 to resolve the declared workflow.calculus_ref since SCE-REL C-W1 (#157),
        # which did not add it here; the trace has recorded the read since then.
        "src/l9_semantic_compiler/resources/workflow_calculus.yaml",
    }
)
_TRACED_ROOTS = ("authority", "contracts", "src/l9_semantic_compiler/resources")


def _blob_sha1(data: bytes) -> str:
    # Git object identity, compared with the lock's recorded blob ids.
    return hashlib.sha1(  # nosemgrep: python.lang.security.insecure-hash-algorithms.insecure-hash-algorithm-sha1
        b"blob %d\0" % len(data) + data, usedforsecurity=False
    ).hexdigest()


def _lock() -> dict[str, Any]:
    document: dict[str, Any] = yaml.safe_load(
        (ROOT / "semantics.lock.yaml").read_text("utf-8")
    )
    return document


def _run(
    args: list[str], monkeypatch: pytest.MonkeyPatch
) -> tuple[int, frozenset[str]]:
    """Run one CLI command from the repository root; return its exit code and traced reads."""
    seen: set[str] = set()
    real_open: Callable[..., Any] = io.open

    def traced(file: Any, *args: Any, **kwargs: Any) -> Any:
        if isinstance(file, (str, os.PathLike)):
            path = Path(file).resolve()
            if path.is_relative_to(ROOT):
                rel = path.relative_to(ROOT).as_posix()
                if rel == "semantics.lock.yaml" or rel.startswith(_TRACED_ROOTS):
                    seen.add(rel)
        return real_open(file, *args, **kwargs)

    # The trace must start cold: the workflow-spec schema is cached per process
    # (``passes/validate.py`` ``workflow_spec_schema``), so a test that ran earlier in the
    # same process would hide its read. The packaged workflow calculus is cached the same way
    # (``workflow_calculus``, since #157); without clearing it the closure depended on test order.
    validate.workflow_spec_schema.cache_clear()
    validate.workflow_calculus.cache_clear()
    monkeypatch.chdir(ROOT)
    monkeypatch.setattr(io, "open", traced)
    monkeypatch.setattr(builtins, "open", traced)
    try:
        code = main(args)
    finally:
        monkeypatch.undo()
    return code, frozenset(seen)


def _realization_exit() -> int:
    """The product-build exit code this checkout's own realization gate gives.

    CNV-17 is admitted (Semantic Foundation v3.57.0, f2e8d0a5): a declared root whose files are all
    committed at HEAD with unchanged bytes is product-authored and realized, so a clean checkout
    builds with exit 0. A root holding an untracked or modified file stays unprovenanced and the
    post-build realization gate is unresolved (exit 2). The expectation is read from the same
    gate, never assumed clean or dirty.
    """
    spec = yaml.safe_load((ROOT / "repository-spec.yaml").read_text("utf-8"))
    return 2 if product_compiler.declared_root_failures(spec, ROOT) else 0


def _product_authored_reads() -> frozenset[str]:
    """Traced files product-build reads to provenance product-authored source (CNV-17, admitted).

    The class reads each regular file under a declared root that is committed at HEAD and that no
    compiler receipt attests, to compare its working bytes with the committed bytes
    (``passes/product_authored_source.py``). Before admission it read nothing. The set is taken
    from git's own index, not from the compiler, intersected with the traced roots.
    """
    spec = yaml.safe_load((ROOT / "repository-spec.yaml").read_text("utf-8"))
    structure = spec["repository_structure"]
    roots = [
        str(rel).rstrip("/") + "/"
        for group in ("semantic_roots", "implementation_roots", "validation_roots")
        for rel in structure.get(group) or []
    ]
    tracked = subprocess.run(
        ["git", "ls-files", "-z", "--", *_TRACED_ROOTS],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.split("\0")
    attested = product_compiler._attested_paths(ROOT)
    return frozenset(
        rel
        for rel in tracked
        if rel
        and (ROOT / rel).is_file()
        and not (ROOT / rel).is_symlink()
        and "__pycache__" not in rel.split("/")
        and rel not in attested
        and any(rel.startswith(root) for root in roots)
    )


def test_compiler_version_is_the_baseline() -> None:
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text("utf-8"))
    assert pyproject["project"]["version"] == BASELINE_VERSION
    assert SemanticCompiler.version == BASELINE_VERSION


def test_every_pinned_catalog_comes_from_the_admitted_revision() -> None:
    sources = _lock()["authority"]["current_global_sources"]
    # v3.62.0 pin: 12 vendored sources. SCE-BEHAVIORAL-REALIZATION-01 C1 (docs/adr/0015) adds four
    # (compilation_profiles, solver_catalog, law_ir.schema, port_obligation_ir.schema) and removes
    # the four bare blob ids nothing resolved: every source is now vendored and revision-bound.
    # v3.63.0 pin (docs/adr/0021): three contracts are pinned for the first time.
    # v3.64.0 pin (docs/adr/0022): the service and website archetype catalogs are pinned.
    # v3.66.0 pin (docs/adr/0026): the ImplementationIR v4 schema is pinned.
    assert len(sources) == 22
    assert {pin["source_revision"] for pin in sources.values()} == {ADMITTED_REVISION}
    assert all((ROOT / pin["path"]).is_file() for pin in sources.values())
    assert product_compiler._CANONICAL_AUTHORITY_REVISION == ADMITTED_REVISION


def test_product_build_reads_exactly_the_recorded_closure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    code, product = _run(
        ["product-build", "--output-dir", str(tmp_path / "product")], monkeypatch
    )
    # W2-3 (c2) + CNV-17: realized (exit 0) when every declared root is committed product-authored
    # source; otherwise the post-build realization gate is unresolved (exit 2). Either way it reads
    # the same closure.
    assert code == _realization_exit()
    # Stages 13-15 on this repository's own seeds. The only implementation binding is
    # l9.binding/python-gate-node@1, which applies to ProductKind node. This product is a
    # dependency, so stage 14 refuses with a typed failure after reading the target catalogs.
    code, node = _run(
        [
            "node-build",
            "--output-dir",
            str(tmp_path / "node"),
            "--target-binding",
            "l9.binding/python-gate-node@1",
        ],
        monkeypatch,
    )
    assert code == 2
    assert (
        product | node
        == frozenset(ADMITTED_CLOSURE) | REPOSITORY_CLOSURE | _product_authored_reads()
    )
    # W2-RG03: the binding catalog also feeds a dependency product's distribution plan
    # (repository-operations-pyproject@1), so it is read by product-build and is not Node-only.
    assert node - product == frozenset(
        {
            "authority/admitted/.github/implementation_ir.schema.yaml",
            "authority/admitted/.github/technology_capabilities.yaml",
        }
    )


def test_admitted_closure_bytes_are_the_baseline_and_the_lock_pins() -> None:
    lock = _lock()
    pins = {
        pin["path"]: pin
        for pin in lock["authority"]["current_global_sources"].values()
        if "path" in pin
    }
    profile = lock["resolved_product_closure"]["conformance_profile"]
    for path, (sha256, blob) in ADMITTED_CLOSURE.items():
        data = (ROOT / path).read_bytes()
        assert hashlib.sha256(data).hexdigest() == sha256, path
        assert _blob_sha1(data) == blob, path
        if path == profile["path"]:
            assert profile["digest"] == f"sha256:{sha256}"
            continue
        assert pins[path]["blob_sha"] == blob, path
        if "sha256" in pins[path]:
            assert pins[path]["sha256"] == sha256, path


def test_product_build_is_byte_stable_and_names_the_admitted_revision(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    builds = []
    for name in ("first", "second"):
        code, _ = _run(
            ["product-build", "--output-dir", str(tmp_path / name)], monkeypatch
        )
        assert (
            code == _realization_exit()
        )  # only the realization gate can be unresolved
        builds.append(
            {
                p.relative_to(tmp_path / name).as_posix(): p.read_bytes()
                for p in sorted((tmp_path / name).rglob("*"))
                if p.is_file()
            }
        )
    assert builds[0] == builds[1]
    assert sorted(builds[0]) == [
        "conformance-stages.yaml",
        "product-manifest.yaml",
        "product-topology.ir.yaml",
        "repository-spec.ir.yaml",
        "workflow-spec.ir.yaml",
    ]
    manifest = yaml.safe_load(builds[0]["product-manifest.yaml"])
    assert (
        manifest["provenance"]["authority_revision"]
        == f"Quantum-L9/.github@{ADMITTED_REVISION}"
    )
