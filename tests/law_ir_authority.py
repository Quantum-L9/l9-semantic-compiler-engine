"""Stage 7 authority for tests: exact Foundation bytes, and one TEST-ONLY qualified binding.

``tests/fixtures/law_ir/github-218057b0`` holds byte-exact copies of ``Quantum-L9/.github`` files at
218057b0 (Semantic Foundation v3.62.0). Every read checks the pinned git blob, so an edited copy
fails instead of testing something else.
"""

from __future__ import annotations

import copy
import hashlib
import importlib.util
import sys
import tempfile
import types
from functools import cache
from pathlib import Path
from typing import Any

import yaml

from l9_semantic_compiler.engine.local_sat import (
    Z3_PINNED_VERSION,
    LocalSATBinding,
    installed_artifact,
)
from l9_semantic_compiler.engine.solver_profile import (
    StageSolver,
    resolve_solver_profile,
)

ROOT = Path(__file__).resolve().parents[1]
FOUNDATION = ROOT / "tests" / "fixtures" / "law_ir" / "github-218057b0"
SOLVER_PROFILE = ROOT / "tests" / "fixtures" / "solver_profile"
ADMITTED_BINDING_CATALOG = ROOT / "authority/admitted/.github/binding_catalog.yaml"
BINDING_CATALOG_BLOB = "c9de125b226b4aba92982dfc1494d044b364de61"  # at the current pin; the binding is unchanged since 218057b0
BINDING_REF = "l9.binding/validation/local-sat-law-ir@1"

# copy -> git blob of its source file at 218057b0
BLOBS = {
    "semantics/law_ir.schema.yaml": "69e718c7ba0fcb599801078c4c9512a190fafb90",
    "scripts/law_ir.py.txt": "7d1e3389d3d8c7cf3c98fc41f7cacebd42b06ca5",
    "scripts/fixture_conformance_ir.py.txt": "3b67a98e11e660fcb07a6cae8eff3615f57f097a",
    "positive/l9_revision_001.law_ir.yaml": "f17f4fd9dab8aff0b94d411d8bf4faeb7e5ff6e6",
    "positive/state_fence_001.law_ir.yaml": "d95523c3788b2d59b7d439282d6ab64755e9efc0",
    "negative/l9_revision_001.negatives.yaml": "27f09c2fc16ffd71ac5d8ad7e515310d1df3271a",
    "negative/state_fence_001.negatives.yaml": "fe1733e108927b3f157d24d1626f648b4e0eee2f",
    "ceiling/law_result.ceilings.yaml": "f66501091fb04609276d4ff7c67816eb1efa29b8",
}


def _checked(path: Path, blob: str) -> bytes:
    raw = path.read_bytes()
    found = hashlib.sha1(
        b"blob %d\0" % len(raw) + raw, usedforsecurity=False
    ).hexdigest()
    assert found == blob, f"{path} is blob {found}, not the pinned {blob}"
    return raw


@cache
def _parsed(relative: str) -> Any:
    return yaml.safe_load(_checked(FOUNDATION / relative, BLOBS[relative]))


def foundation(relative: str) -> Any:
    """A fresh copy of one parsed Foundation document."""
    return copy.deepcopy(_parsed(relative))


def law_ir_schema() -> dict:
    return _parsed("semantics/law_ir.schema.yaml")


@cache
def reference_validator() -> types.ModuleType:
    """The Foundation's ``scripts/law_ir.py`` at its pinned bytes, imported from a scratch copy."""
    sibling = "fixture_conformance_ir"
    path, held = list(sys.path), sys.modules.pop(sibling, None)
    with tempfile.TemporaryDirectory() as scratch:
        scripts = Path(scratch) / "scripts"
        scripts.mkdir()
        for name in (sibling, "law_ir"):
            relative = f"scripts/{name}.py.txt"
            raw = _checked(FOUNDATION / relative, BLOBS[relative])
            (scripts / f"{name}.py").write_bytes(raw)
        spec = importlib.util.spec_from_file_location(
            "foundation_law_ir_reference", scripts / "law_ir.py"
        )
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        try:  # it prepends its own directory to sys.path and imports its sibling by name
            spec.loader.exec_module(module)
        finally:
            sys.path[:] = path
            sys.modules.pop(sibling, None)
            if held is not None:
                sys.modules[sibling] = held
    return module


@cache
def laws_solver() -> StageSolver:
    stage = resolve_solver_profile(
        yaml.safe_load((SOLVER_PROFILE / "compilation_profiles.yaml").read_bytes()),
        yaml.safe_load((SOLVER_PROFILE / "solver_catalog.yaml").read_bytes()),
    ).for_stage("laws")
    assert stage is not None
    return stage


@cache
def _parsed_catalog() -> dict:
    return yaml.safe_load(_checked(ADMITTED_BINDING_CATALOG, BINDING_CATALOG_BLOB))


def admitted_catalog() -> dict:
    """A fresh copy of the binding catalog the compiler pins."""
    return copy.deepcopy(_parsed_catalog())


def entry_of(catalog: dict) -> dict:
    return next(b for b in catalog["bindings"] if b["id"] == BINDING_REF)


def unadmitted_qualified_catalog() -> dict:
    """TEST-ONLY. The admitted catalog with invented qualification facts, so verdicts are testable.

    No Foundation revision states these facts. The one that is real is the artifact: it is the wheel
    installed here, because an entry that names another never qualifies. Production reads the binding only from the lock's
    pinned bytes (``stage_validation.registry_from_lock``), whose digest this document never has.
    """
    catalog = admitted_catalog()
    entry = entry_of(catalog)
    for fact in entry["required_capabilities"].values():
        fact |= {
            "status": "provided",
            "fact_basis": "vendor_statement",
            "citations": [{"url": "https://example.invalid/", "quote": "TEST-ONLY"}],
            "runtime_qualification_obligation": {
                "status": "executed",
                "verdict": "pass",
            },
        }
    entry["provider"] |= {
        "version": Z3_PINNED_VERSION,
        "artifact_digest": installed_artifact(),
    }
    return catalog


def unadmitted_qualified_binding(**options: Any) -> LocalSATBinding:
    return LocalSATBinding.from_catalog(
        unadmitted_qualified_catalog(), laws_solver(), **options
    )
