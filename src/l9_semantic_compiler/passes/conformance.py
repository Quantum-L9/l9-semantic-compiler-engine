"""Compilation Stages 8 (``fixtures``) and 12 (``conformance``) of ``l9.compilation/product-build@1``.

Both stages run in canonical position, before the Stage 13 ProductManifest is sealed. Their outcome is a
record beside the manifest (``conformance-stages.yaml``). The manifest's own ``conformance.compilation`` is
written only for a compiled pair (``passes/closure.py``). They never manufacture conformance:

* ``schema_unbound`` -- the authority lock pins no fixture-IR / conformance-IR schema (the
  production lock until those schemas are admitted). Recorded; no gate failure; never satisfied.
* ``none_declared`` -- schemas pinned, the product declares no fixture cases. Recorded; no gate
  failure; never satisfied.
* ``refused`` -- schemas pinned and fixture cases declared, but they cannot be lowered and
  validated. The only status that adds ``resolved_manifest_gate`` failures. Those gates
  (:data:`POST_BUILD_GATES`) leave the manifest unresolved and block final conformance and
  admission; they do not block the build, because the fixture-IR and conformance-IR are phase-3
  apparatus, not a precondition of compiling or realizing the product.
* ``compiled`` -- reserved for validated fixture-IR / conformance-IR. Lowering against the
  candidate schemas is not implemented until their bytes are bound, so a pinned schema with
  declared cases is ``refused`` with that exact reason rather than guessed.

Stage 12 is ``stage_12_not_compiled`` whenever Stage 8 is not ``compiled``.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any

from ..engine.canonical import digest_bytes

SCHEMA_UNBOUND = "schema_unbound"
NONE_DECLARED = "none_declared"
COMPILED = "compiled"
REFUSED = "refused"
STAGE_12_NOT_COMPILED = "stage_12_not_compiled"

LOCK_BLOCK = "conformance_compilation"
_SCHEMA_PINS = ("fixture_ir_schema", "conformance_ir_schema")

FIXTURE_IR_VALID = "fixture_ir_valid"
CONFORMANCE_IR_VALID = "conformance_ir_valid"
# The Stage 8/12 gate checks. They judge the conformance apparatus, so they block the post-build
# stages (final conformance, admission) and keep ``resolved`` false; a build does not wait on them.
# W2-3: ``repository_structure_realized`` is post-realization evidence of the same kind. The
# declared roots are realized by the build, so gating the build on them would be a proof gate
# placed too early; it keeps ``resolved`` false and blocks final conformance and admission.
REPOSITORY_STRUCTURE_REALIZED = "repository_structure_realized"
POST_BUILD_GATES = frozenset(
    {FIXTURE_IR_VALID, CONFORMANCE_IR_VALID, REPOSITORY_STRUCTURE_REALIZED}
)


@dataclass(frozen=True)
class ConformanceCompilation:
    record: dict[str, Any]
    gate_checks: dict[str, bool] = field(default_factory=dict)

    @property
    def stage_12_status(self) -> str:
        return stage_12_status(self.record)


def stage_12_status(stages: Mapping[str, Any]) -> str:
    """The status of Stage 12 in the record of both stages; no record means that nothing was compiled."""
    stage = stages.get("conformance")
    status = stage.get("status") if isinstance(stage, Mapping) else None
    return str(status) if status else STAGE_12_NOT_COMPILED


def _record(stage_8: str, refusals: list[str]) -> dict[str, Any]:
    return {
        "fixtures": {
            "status": stage_8,
            "case_count": 0,
            "refusals": refusals,
        },
        "conformance": {
            "status": STAGE_12_NOT_COMPILED,
            "cases": {"required": 0, "unresolved": 0},
            "unknowns": [],
        },
    }


def _pin_failures(block: Any, lock_root: Path) -> list[str]:
    if not isinstance(block, Mapping):
        return [f"{LOCK_BLOCK}:not_a_mapping"]
    failures = []
    for name in _SCHEMA_PINS:
        pin = block.get(name)
        path = pin.get("path") if isinstance(pin, Mapping) else None
        expected = pin.get("digest") if isinstance(pin, Mapping) else None
        if not isinstance(path, str) or not isinstance(expected, str):
            failures.append(f"{name}:pin_incomplete")
            continue
        resolved = Path(path) if Path(path).is_absolute() else lock_root / path
        if not resolved.is_file():
            failures.append(f"{name}:absent")
        elif digest_bytes(resolved.read_bytes()) != expected:
            failures.append(f"{name}:digest_mismatch")
    return failures


def declared_fixture_files(repository: Mapping[str, Any], repo_root: Path) -> list[str]:
    """Regular files under the RepositorySpec-declared fixture roots (provisional declaration form)."""
    structure = repository.get("repository_structure") or {}
    roots = structure.get("fixture_roots") if isinstance(structure, Mapping) else None
    found: set[str] = set()
    base = repo_root.resolve()
    for root in roots or []:
        if not isinstance(root, str):
            continue
        rel = PurePosixPath(root.rstrip("/"))
        if rel.is_absolute() or ".." in rel.parts or not rel.parts:
            continue
        directory = base / Path(*rel.parts)
        if directory.is_dir():
            found.update(
                p.relative_to(base).as_posix()
                for p in directory.rglob("*")
                if p.is_file()
            )
    return sorted(found)


def compile_conformance_stages(
    *,
    lock: Mapping[str, Any],
    lock_root: Path,
    repository: Mapping[str, Any],
    repo_root: Path,
) -> ConformanceCompilation:
    """Run Stages 8 and 12 for one product; see the module docstring for the statuses."""
    if LOCK_BLOCK not in lock:
        return ConformanceCompilation(_record(SCHEMA_UNBOUND, []))
    failures = _pin_failures(lock[LOCK_BLOCK], lock_root)
    if not failures and not declared_fixture_files(repository, repo_root):
        return ConformanceCompilation(_record(NONE_DECLARED, []))
    if not failures:
        failures = [
            "fixture_lowering_unavailable_until_fixture_ir_schema_bytes_are_bound"
        ]
    return ConformanceCompilation(
        _record(REFUSED, failures),
        {FIXTURE_IR_VALID: False, CONFORMANCE_IR_VALID: False},
    )
