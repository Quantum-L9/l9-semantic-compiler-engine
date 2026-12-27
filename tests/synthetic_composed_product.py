"""Synthetic dependencies that compose with one another (docs/adr/0023, docs/adr/0025).

The provider is the product of ``tests/synthetic_behavior_dependency.py``: its judge is generated, so the
compiled package holds all of it. A consumer is the tally product under its own names, whose service asks
that judge before it adds, so its cases pass only when the provider's code runs. Nothing here names a real
product, and nothing here is a test.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import synthetic_behavior_dependency as sbd
import synthetic_dependency_product as sdp

from l9_semantic_compiler.cli import main

PROVIDER = "l9.semantic-compiler"
CONSUMER = "l9.synthetic-consumer"
CONSUMER_PACKAGE = "synthetic_consumer"
CAPABILITY = sdp.SURFACE["capability_ref"]
# The provider's generated surface, and the surface every product here offers.
JUDGE = sbd.PUBLIC[0]
TALLY = sdp.SURFACE["contract_ref"]
_ADDS = "        return prior + sum(entries)"
# Nothing is known of a unit no record names, and only the provider's judge says so.
_ASKS = f"""\
        answer = coverage_judge(
            request={{
                "requirement": {{"id": "r", "revision": "1", "declaration": {{"total": 1}}}},
                "subject": "u",
            }}
        )
        if answer.outcome != "no_evidence":
            raise RuntimeError(answer.outcome)
{_ADDS}"""


def renamed(value: Any, product: str, package: str) -> Any:
    """The tally product's documents as those of *product*, shipped as *package*."""
    if isinstance(value, dict):
        return {k: renamed(v, product, package) for k, v in value.items()}
    if isinstance(value, list):
        return [renamed(v, product, package) for v in value]
    if value == PROVIDER:
        return product
    if isinstance(value, str):
        return value.replace(sdp.PACKAGE, package).replace(
            sdp.PACKAGE.replace("_", "-"), package.replace("_", "-")
        )
    return value


def _in_place(document: dict[str, Any], product: str, package: str) -> None:
    held = renamed(document, product, package)
    document.clear()
    document.update(held)


def write_provider(
    base: Path, authority: Path, repository: sdp.Edit | None = None
) -> sdp.Product:
    return sbd.write_product(base, authority, repository=repository)


def write_consumer(
    base: Path,
    authority: Path,
    *,
    product: str = CONSUMER,
    package: str = CONSUMER_PACKAGE,
    consumes: dict[str, str] | None = None,
    contract: str = JUDGE,
    source: Callable[[Path], None] | None = None,
    repository: sdp.Edit | None = None,
) -> sdp.Product:
    """A product that consumes each product of *consumes* (product ref -> import package)."""
    consumes = {PROVIDER: sdp.PACKAGE} if consumes is None else consumes

    def files(root: Path) -> None:
        (root / "src" / sdp.PACKAGE).rename(root / "src" / package)
        for path in [*root.rglob("src/**/*.py"), *root.rglob("tests/*.py")]:
            path.write_text(path.read_text("utf-8").replace(sdp.PACKAGE, package))
        service = root / "src" / package / "core/service.py"
        text = service.read_text("utf-8")
        assert text.count(_ADDS) == text.count("\n\n\nclass ") == 1
        service.write_text(
            text.replace(_ADDS, _ASKS).replace(
                "\n\n\nclass ",
                f"\n\nfrom {sdp.PACKAGE} import coverage_judge\n\n\nclass ",
            )
        )
        if source is not None:
            source(root)

    def topology(t: dict[str, Any]) -> None:
        _in_place(t, product, package)
        t["capabilities"]["requires"] = [
            {"capability_ref": CAPABILITY, "contract_refs": [contract]}
        ]
        t["relationships"]["products"] = [
            {"product_ref": ref, "relation": "composes_locally"} for ref in consumes
        ]

    def declared(r: dict[str, Any]) -> None:
        _in_place(r, product, package)
        r["packaging"]["runtime_dependencies"] = [
            f"{name.replace('_', '-')}==0.1.0" for name in consumes.values()
        ]
        if repository is not None:
            repository(r)

    return sdp.write_product(
        base,
        authority,
        topology=topology,
        repository=declared,
        workflow=lambda w: _in_place(w, product, package),
        fixture=lambda d: _in_place(d, product, package),
        source=files,
    )


def arguments(
    command: str,
    product: sdp.Product,
    authority: Path,
    out: Path,
    consumed: tuple[Path, ...] = (),
) -> list[str]:
    argv = [
        command,
        *product.inputs(),
        *("--authority-lock", str(product.root / "semantics.lock.yaml")),
        *("--contract-catalog", str(product.root / "contracts/compiler-core.yaml")),
        *("--authority-root", str(authority)),
        *("--output-dir", str(out)),
    ]
    if command == "birth-closure":
        argv += ["--source-revision", product.commit]
    for package in consumed:
        argv += ["--consumed-package", str(package)]
    return argv


def compiled_package(
    product: sdp.Product, authority: Path, out: Path, *consumed: Path
) -> Path:
    assert main(arguments("package-build", product, authority, out, consumed)) == 0
    return out / "package"
