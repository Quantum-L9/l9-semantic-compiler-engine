"""A product compiled against the compiled package of another one (docs/adr/0023).

The provider is the synthetic dependency with generated behavior; the consumer is a second product that
requires one of its capabilities. Both are written, locked, committed and built through the CLI. The consumer
declares the provider with the fields products already have, and its manifest and receipt then carry the
provider's manifest digest. What does not fit is refused, and what has changed since is stale.
"""

from __future__ import annotations

import copy
import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import synthetic_behavior_dependency as sbd
import synthetic_dependency_product as sdp
import yaml
from test_product import _canonical_authority_store

from l9_semantic_compiler.cli import main
from l9_semantic_compiler.engine.canonical import digest
from l9_semantic_compiler.engine.errors import (
    RevisionMismatch,
    UnresolvedReference,
    UnsatisfiedPrecondition,
)
from l9_semantic_compiler.product.compiler import verify_package_build
from l9_semantic_compiler.product.consumed_packages import (
    required_capabilities,
    resolve_consumed_packages,
)

PROVIDER = "l9.semantic-compiler"
CONSUMER = "l9.synthetic-consumer"
CAPABILITY = "l9.capability/semantic-compilation"
CONTRACT = sbd.PUBLIC[0]
PIN = "synthetic-tally==0.1.0"


def _renamed(value: Any) -> Any:
    """The provider's own documents as those of another product."""
    if isinstance(value, dict):
        return {k: _renamed(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_renamed(v) for v in value]
    return CONSUMER if value == PROVIDER else value


def _rename(document: dict[str, Any]) -> None:
    held = _renamed(document)
    document.clear()
    document.update(held)


def _composes(t: dict[str, Any]) -> None:
    _rename(t)
    t["capabilities"]["requires"] = [
        {"capability_ref": CAPABILITY, "contract_refs": [CONTRACT]}
    ]
    t["relationships"]["products"] = [
        {"product_ref": PROVIDER, "relation": "composes_locally"}
    ]


def _pins(r: dict[str, Any]) -> None:
    _rename(r)
    r["packaging"]["runtime_dependencies"] = [PIN]


def _build(
    product: sdp.Product, store: Path, out: Path, *consumed: Path
) -> tuple[int, Path]:
    argv = [
        "package-build",
        *product.inputs(),
        *("--authority-lock", str(product.root / "semantics.lock.yaml")),
        *("--contract-catalog", str(product.root / "contracts/compiler-core.yaml")),
        *("--authority-root", str(store)),
        *("--output-dir", str(out)),
    ]
    for package in consumed:
        argv += ["--consumed-package", str(package)]
    return main(argv), out / "package"


@pytest.fixture(scope="module")
def built(tmp_path_factory) -> dict[str, Any]:
    base = tmp_path_factory.mktemp("composed")
    store = _canonical_authority_store(base / "authority")
    provider = sbd.write_product(base / "provider", store)
    consumer = sbd.write_product(
        base / "consumer",
        store,
        topology=_composes,
        repository=_pins,
        workflow=_rename,
    )
    code, package = _build(provider, store, base / "provider-out")
    assert code == 0
    code, composed = _build(consumer, store, base / "consumer-out", package)
    assert code == 0
    code, alone = _build(consumer, store, base / "alone-out")
    assert code == 0
    return {
        "store": store,
        "provider": provider,
        "consumer": consumer,
        "package": package,
        "composed": composed,
        "alone": alone,
    }


def _yaml(path: Path) -> dict[str, Any]:
    return yaml.safe_load(path.read_text())


def test_the_consumer_records_the_provider_it_was_compiled_against(built):
    provider = verify_package_build(built["package"])
    manifest = verify_package_build(
        built["composed"], consumed_packages=[built["package"]]
    )
    (record,) = manifest["consumed_packages"]
    assert record["product_ref"] == PROVIDER
    assert record["manifest_digest"] == digest(provider)
    assert record["distribution"] == {"name": "synthetic-tally", "version": "0.1.0"}
    (capability,) = record["capabilities"]
    assert capability["capability_ref"] == CAPABILITY
    (surface,) = capability["surfaces"]
    assert surface["contract_ref"] == CONTRACT
    assert surface["behavior_contract_digest"].startswith("sha256:")

    product = _yaml(built["composed"].parent / "product/product-manifest.yaml")
    assert product["provenance"]["consumed_packages"] == [record]
    receipt = _yaml(built["composed"] / "evidence/compilation-receipt.yaml")
    assert {
        "ref": f"{PROVIDER}#{provider['schema']}",
        "digest": digest(provider),
    } in receipt["inputs"]


def test_without_a_package_nothing_is_recorded_or_assumed(built):
    manifest = verify_package_build(built["alone"])
    assert "consumed_packages" not in manifest
    product = _yaml(built["alone"].parent / "product/product-manifest.yaml")
    assert "consumed_packages" not in product["provenance"]
    with pytest.raises(RevisionMismatch) as stale:
        verify_package_build(built["alone"], consumed_packages=[built["package"]])
    assert stale.value.diagnostics["compiled_against"] is None


def test_only_what_names_the_provider_differs_between_the_two_builds(built):
    def files(root: Path) -> dict[str, bytes]:
        return {
            str(p.relative_to(root)): p.read_bytes()
            for p in root.rglob("*")
            if p.is_file()
        }

    alone, composed = files(built["alone"]), files(built["composed"])
    assert set(alone) == set(composed)
    assert {name for name in alone if alone[name] != composed[name]} == {
        "evidence/artifact-manifest.yaml",
        "evidence/compilation-receipt.yaml",
        f"src/{sdp.PACKAGE}/__init__.py",  # its header names the ImplementationIR
    }


def test_a_changed_provider_makes_the_consumer_stale(built, tmp_path):
    changed = sbd.write_product(
        tmp_path / "p",
        built["store"],
        repository=lambda r: r["packaging"].update(requires_python=">=3.12"),
    )
    code, package = _build(changed, built["store"], tmp_path / "out")
    assert code == 0
    before, after = (
        digest(verify_package_build(built["package"])),
        digest(verify_package_build(package)),
    )
    assert before != after
    with pytest.raises(RevisionMismatch) as stale:
        verify_package_build(built["composed"], consumed_packages=[package])
    assert stale.value.diagnostics == {
        "product_ref": PROVIDER,
        "compiled_against": before,
        "observed": after,
    }


def test_a_package_edited_by_hand_is_not_consumed(built, tmp_path, capsys):
    package = tmp_path / "package"
    shutil.copytree(built["package"], package)
    target = package / f"src/{sdp.PACKAGE}/__init__.py"
    target.write_text(target.read_text() + "\n# edited\n")
    capsys.readouterr()
    code, _ = _build(built["consumer"], built["store"], tmp_path / "out", package)
    assert code == 2
    report = yaml.safe_load(capsys.readouterr().out)
    assert report["typed_failure"].endswith("/REVISION_MISMATCH")


# ── what does not fit is refused ─────────────────────────────────────────────


def _case(built: dict[str, Any]) -> dict[str, Any]:
    root = built["consumer"].root
    package = verify_package_build(built["package"])
    return {
        "package": copy.deepcopy(package),
        "topology": _yaml(root / "product-topology.yaml"),
        "repository": _yaml(root / "repository-spec.yaml"),
        "revision": package["authority_revision"],
    }


def _resolve(case: dict[str, Any], times: int = 1) -> list[dict[str, Any]]:
    return resolve_consumed_packages(
        [case["package"]] * times,
        topology=case["topology"],
        repository=case["repository"],
        authority_revision=case["revision"],
    )


def _need(case: dict[str, Any]) -> dict[str, Any]:
    return case["topology"]["capabilities"]["requires"][0]


@pytest.mark.parametrize(
    ("problem", "error", "damage"),
    [
        (
            "package_is_pending_admission",
            UnsatisfiedPrecondition,
            lambda c: c["package"].update(binding_admission="pending"),
        ),
        (
            "package_was_compiled_at_another_authority_revision",
            RevisionMismatch,
            lambda c: c.update(revision="Quantum-L9/.github@" + "0" * 40),
        ),
        (
            "product_is_not_in_relationships_products",
            UnresolvedReference,
            lambda c: c["topology"]["relationships"].update(products=[]),
        ),
        (
            "required_capability_names_no_contract",
            UnresolvedReference,
            lambda c: _need(c).pop("contract_refs"),
        ),
        (
            "package_does_not_offer_a_required_contract",
            UnresolvedReference,
            lambda c: _need(c).update(contract_refs=[CONTRACT, "example.contract/x@9"]),
        ),
        (
            "package_provides_no_required_capability",
            UnresolvedReference,
            lambda c: _need(c).update(capability_ref="l9.capability/other"),
        ),
        (
            "runtime_dependencies_do_not_pin_the_package",
            UnsatisfiedPrecondition,
            lambda c: c["repository"]["packaging"].update(
                runtime_dependencies=["synthetic-tally>=0.1.0"]
            ),
        ),
        (
            "runtime_dependencies_do_not_pin_the_package",
            UnsatisfiedPrecondition,
            lambda c: c["repository"]["packaging"].update(
                runtime_dependencies=["synthetic-tally==0.2.0"]
            ),
        ),
    ],
)
def test_a_package_that_does_not_fit_is_refused(
    built, problem: str, error: type[Exception], damage: Callable[[dict], Any]
):
    case = _case(built)
    assert len(_resolve(case)) == 1
    damage(case)
    with pytest.raises(error) as refused:
        _resolve(case)
    assert refused.value.diagnostics["problem"] == problem
    assert refused.value.diagnostics["product_ref"] == PROVIDER


def test_the_same_product_twice_is_refused(built):
    with pytest.raises(UnsatisfiedPrecondition) as refused:
        _resolve(_case(built), times=2)
    assert refused.value.diagnostics["problem"] == "package_is_given_twice"


def test_a_capability_nobody_provides_is_reported_and_not_assumed(built):
    case = _case(built)
    case["topology"]["capabilities"]["requires"].append(
        {"capability_ref": "l9.capability/other"}
    )
    assert required_capabilities(case["topology"], _resolve(case)) == [
        {"capability_ref": CAPABILITY, "provided_by": PROVIDER},
        {"capability_ref": "l9.capability/other", "provided_by": None},
    ]
