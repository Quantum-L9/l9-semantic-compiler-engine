"""The dependency lock of a service, as a file of its compiled package (docs/adr/0046).

A service runs from the compiled package, the product's own source, the packages it consumes and its locked
dependencies. The closure binds the first three. This puts the fourth into the package, as the product wrote it:
its entry in ``emission.artifacts`` is classified ``product_supplied``, and every reader that asks what the
compiler generated asks :func:`generated_artifacts`.

The package build copies the lock and does not judge it, because a product has to build once before it can lock
again. :func:`lock_refusals` judges it when the closure is made.
"""

from __future__ import annotations

import copy
import re
import tomllib
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

from ..engine.canonical import digest, digest_bytes
from ..engine.errors import InvalidSpec
from ..engine.models import ArtifactSpec
from ..passes.fixture_lowering import Refusal
from ..passes.locked_ranges import range_problems
from ..passes.node_deploy import BASE_PYTHON, DEPENDENCY_LOCK
from ..passes.source_revision import CommittedSource, revision_differences
from .distribution_version import same_version

PRODUCT_SUPPLIED = "product_supplied"
LOCK_TARGET = "product_file"
# The open item of the birth requirements that a service without a lock gets.
LOCK_FIELD = "packaging.dependency_lock"


def generated_artifacts(emission: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    """The files of a package the compiler wrote: every one that is not the product's own."""
    return [
        a
        for a in emission.get("artifacts") or []
        if a.get("classification") != PRODUCT_SUPPLIED
    ]


def generated_emission(emission: Mapping[str, Any]) -> dict[str, Any]:
    """*emission* with only the files the compiler wrote, for a reader that reports those."""
    return {**emission, "artifacts": generated_artifacts(emission)}


def with_product_lock(
    record: dict[str, Any], binding_ref: str, repo_root: Path
) -> tuple[dict[str, Any], tuple[ArtifactSpec, ...]]:
    """*record* with the product's lock among its files, and that file; both as they are without a lock."""
    path = repo_root / DEPENDENCY_LOCK
    if not path.is_file():
        return record, ()
    raw = path.read_bytes()
    try:
        raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise InvalidSpec(
            f"{DEPENDENCY_LOCK} is not a text file",
            diagnostics={"lock": DEPENDENCY_LOCK, "error": str(exc)},
        ) from exc
    content = digest_bytes(raw)
    found = copy.deepcopy(record)
    found["artifacts"].append(
        {
            "path": DEPENDENCY_LOCK,
            "classification": PRODUCT_SUPPLIED,
            "read_from": DEPENDENCY_LOCK,
            "digest": content,
        }
    )
    found["record_digest"] = digest(
        {k: v for k, v in found.items() if k != "record_digest"}
    )
    spec = ArtifactSpec(
        f"{binding_ref}#{DEPENDENCY_LOCK}", DEPENDENCY_LOCK, LOCK_TARGET, content, raw
    )
    return found, (spec,)


def _name(distribution: str) -> str:
    return re.sub(r"[-_.]+", "-", distribution).lower()


def _locked_versions(raw: bytes) -> dict[str, set[str]]:
    """Every version the lock holds of each distribution; raises ValueError when it cannot be read."""
    packages = tomllib.loads(raw.decode("utf-8")).get("package", [])
    if not isinstance(packages, list):
        raise ValueError("package is not a list of tables")
    found: dict[str, set[str]] = {}
    for package in packages:
        if isinstance(package, Mapping) and isinstance(package.get("name"), str):
            found.setdefault(_name(package["name"]), set()).add(
                str(package.get("version", ""))
            )
    return found


def lock_refusals(
    raw: bytes | None,
    *,
    committed: CommittedSource,
    commit: str,
    consumed: Iterable[Mapping[str, Any]],
    packaging: Mapping[str, Any] | None = None,
) -> list[Refusal]:
    """Why the closure cannot bind *raw*, the lock in the package, or None for a package without one.

    The lock is source of the product, so it has to be the named commit's. And it has to hold each package of
    *consumed*, the records the product was compiled against, at exactly that version, and every dependency that
    *packaging* declares inside its range. The image asks the same, and a service without one has this alone.
    """
    if raw is None:
        if committed.blob(DEPENDENCY_LOCK) is None:
            return []
        return [
            Refusal(
                "source_differs_from_revision",
                DEPENDENCY_LOCK,
                f"{commit} holds it and the package does not; the closure binds the source of exactly "
                "that commit",
            )
        ]
    refusals = revision_differences(
        committed,
        {DEPENDENCY_LOCK: raw},
        directories=(),
        generated=(),
        commit=commit,
    )
    try:
        locked = _locked_versions(raw)
    except ValueError as exc:
        return [
            *refusals,
            Refusal(
                "dependency_lock_not_readable",
                DEPENDENCY_LOCK,
                f"it is not readable as a lock: {exc}",
            ),
        ]
    for record in consumed:
        name, version = (
            record["distribution"]["name"],
            record["distribution"]["version"],
        )
        held = locked.get(_name(name), set())
        if not held or not all(same_version(version, h) for h in held):
            refusals.append(
                Refusal(
                    "dependency_lock_holds_another_version",
                    DEPENDENCY_LOCK,
                    f"the product was compiled against {name} {version} and the lock holds "
                    f"{', '.join(sorted(held)) or 'none'}; lock again and commit the lock",
                )
            )
    if refusals or packaging is None:
        return refusals
    return [
        Refusal(
            "dependency_lock_outside_the_declared_range",
            DEPENDENCY_LOCK,
            f"{problem.text()}; lock again and commit the lock",
        )
        for problem in range_problems(
            raw,
            distribution_name=str(packaging.get("distribution_name")),
            extras=(),
            requirements=packaging.get("runtime_dependencies") or [],
            python=BASE_PYTHON,
        )
    ]


__all__ = [
    "LOCK_FIELD",
    "LOCK_TARGET",
    "PRODUCT_SUPPLIED",
    "generated_artifacts",
    "generated_emission",
    "lock_refusals",
    "with_product_lock",
]
