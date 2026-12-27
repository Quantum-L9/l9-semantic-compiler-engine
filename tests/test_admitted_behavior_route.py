"""The admitted route of generated behavior, topology inputs and enforcing schemas (docs/adr/0021).

Semantic Foundation v3.63.0 is the pin, so none of them needs a pending-admission gate. The bytes come from
the pinned catalogs through the product's own lock. The gates stay for a revision the compiler does not pin.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import structural_requirements_support as support
import synthetic_behavior_dependency as sbd
import synthetic_behavior_node as sbn
import yaml
from test_json_schema_2_candidate import _SPECIMEN
from test_product import (
    _CANONICAL_AUTHORITY_REVISION,
    _canonical_authority_store,
)
from test_topology_inputs_build import _declare, _stage, _state

from l9_semantic_compiler.cli import main
from l9_semantic_compiler.engine.errors import UnresolvedReference
from l9_semantic_compiler.product.compiler import (
    compile_product,
    implementation_authority,
)

BEHAVIOR = "behavior_contract.schema.yaml"
IR_V3 = "implementation_ir_v3.schema.yaml"


@pytest.fixture(scope="module")
def store(tmp_path_factory) -> Path:
    return _canonical_authority_store(tmp_path_factory.mktemp("authority"))


def _run(capsys, *argv: str) -> tuple[int, dict]:
    capsys.readouterr()
    code = main([str(a) for a in argv])
    return code, yaml.safe_load(capsys.readouterr().out)


def _package(capsys, product, store: Path, out: Path, *extra: str) -> tuple[int, dict]:
    return _run(
        capsys,
        "package-build",
        *product.inputs(),
        *("--authority-lock", product.root / "semantics.lock.yaml"),
        *("--contract-catalog", product.root / "contracts/compiler-core.yaml"),
        *("--authority-root", store),
        *("--output-dir", out),
        *extra,
    )


def _sources(lock: Path) -> dict:
    return yaml.safe_load(lock.read_text())["authority"]["current_global_sources"]


def _label_free(out: Path) -> bool:
    return not any(
        b"pending_admission" in p.read_bytes() for p in out.rglob("*") if p.is_file()
    )


def test_a_dependency_generates_its_surfaces_without_a_gate(capsys, tmp_path, store):
    product = sbd.write_product(tmp_path / "p", store)
    code, report = _package(capsys, product, store, tmp_path / "admitted")
    assert code == 0, report
    assert report["binding_admission"] == "admitted"
    assert sorted(report["generated_behavior"]) == ["bump_counter", "coverage_judge"]
    assert _label_free(tmp_path / "admitted")
    receipt = yaml.safe_load(
        (
            tmp_path / "admitted/implementation/implementation-ir.receipt.yaml"
        ).read_text()
    )
    inputs = {entry["ref"] for entry in receipt["inputs"]}
    assert {"l9.schema/behavior-contract@1", "l9.schema/implementation-ir@3"} <= inputs
    assert "l9.schema/implementation-ir@1" not in inputs


def test_the_gate_and_the_admitted_route_generate_the_same_code(
    capsys, tmp_path, store
):
    product = sbd.write_product(tmp_path / "p", store)
    admitted, gated = tmp_path / "admitted", tmp_path / "gated"
    assert _package(capsys, product, store, admitted)[0] == 0
    flags = sbd.flags(sbd.foundation())
    assert _package(capsys, product, store, gated, *flags)[0] == 0
    modules = sorted(p.name for p in admitted.rglob("behavior_*.py"))
    assert len(modules) == 2
    for name in modules:
        one, two = (next(d.rglob(name)).read_bytes() for d in (admitted, gated))
        assert one == two


def test_a_node_generates_its_actions_without_a_gate(capsys, tmp_path, store):
    args = sbn.write_product(tmp_path / "p", "orders")
    root = args["topology_path"].parent
    documents = (
        *("--topology", args["topology_path"]),
        *("--repository-spec", args["repository_path"]),
        *("--workflow-spec", args["workflow_path"]),
    )
    args["authority_lock_path"].unlink()
    code, report = _run(
        capsys,
        "product-lock",
        *documents,
        *("--authority-root", store),
        *("--authority-revision", _CANONICAL_AUTHORITY_REVISION),
        *("--output", args["authority_lock_path"]),
    )
    assert code == 0, report
    # The caller names the binding, not the product: its declared contracts bring the schema.
    assert BEHAVIOR in _sources(args["authority_lock_path"])
    assert IR_V3 not in _sources(args["authority_lock_path"])
    out = tmp_path / "out"
    code, report = _run(
        capsys,
        "node-build",
        *documents,
        *("--authority-lock", args["authority_lock_path"]),
        *("--contract-catalog", root / "contracts/compiler-core.yaml"),
        *("--target-binding", sbn.BINDING),
        *("--output-dir", out),
    )
    assert code == 0, report
    assert len(list(out.rglob("behavior_*.py"))) == 3
    assert _label_free(out)


def test_a_lock_without_the_contracts_is_refused_and_never_downgraded(tmp_path, store):
    product = sbd.write_product(tmp_path / "p", store)
    lock = product.root / "semantics.lock.yaml"
    document = yaml.safe_load(lock.read_text())
    for name in (BEHAVIOR, IR_V3):
        edited = json.loads(json.dumps(document))
        del edited["authority"]["current_global_sources"][name]
        lock.write_text(yaml.safe_dump(edited))
        with pytest.raises(UnresolvedReference) as refused:
            implementation_authority(lock, target_binding=sbd.BINDING)
        assert refused.value.diagnostics["catalogs"] == [name]


def test_a_product_without_generated_behavior_locks_none_of_its_contracts(
    tmp_path, store
):
    import synthetic_dependency_product as sdp

    sources = _sources(sdp.write_product(tmp_path, store).root / "semantics.lock.yaml")
    assert not {BEHAVIOR, IR_V3, "structural_requirements_ir.schema.yaml"} & set(
        sources
    )


@pytest.mark.parametrize(
    ("entry", "resolved"), [({}, True), ({"deployment_profile": "standalone"}, False)]
)
def test_topology_inputs_are_judged_without_a_gate(tmp_path, entry, resolved):
    """A provider that cannot do what its port requires now blocks the product."""
    args = _state(tmp_path)
    _declare(args, entry=entry)
    product = compile_product(**args)
    assert product.topology_inputs_label is None
    assert "pending_admission" not in product.product_manifest
    for record in (product.provider_compatibility, product.pattern_obligations):
        assert record and "pending_admission" not in record
    assert product.pattern_obligations["placements"]
    assert _stage(product).result == ("pass" if resolved else "fail")
    blocked = any(
        str(u).startswith("provider_incompatible:") for u in product.unresolved
    )
    assert blocked is not resolved


def test_an_enforcing_schema_compiles_from_the_pinned_catalogs(capsys, tmp_path, store):
    path = tmp_path / "request.yaml"
    path.write_text(yaml.safe_dump(support.request(_SPECIMEN, tmp_path / "out")))
    code, report = _run(capsys, "compile", path, "--authority-root", store)
    assert (code, report["status"]) == (0, "succeeded")
    assert "pending_admission" not in json.dumps(report)
    assert (tmp_path / "out/contract.schema.json").is_file()
    code, report = _run(
        capsys,
        "compile",
        path,
        *("--authority-root", store),
        *("--pending-admission-gate", support.GATE),
    )
    assert code == 2
    # Without an authority the document is refused, as before.
    assert _run(capsys, "compile", path)[0] == 2


def test_an_authority_with_other_bytes_is_refused(capsys, tmp_path):
    other = _canonical_authority_store(tmp_path, omit=("binding_catalog.yaml",))
    path = tmp_path / "request.yaml"
    path.write_text(yaml.safe_dump(support.request(_SPECIMEN, tmp_path / "out")))
    code, _ = _run(capsys, "compile", path, "--authority-root", other)
    assert code == 2 and not (tmp_path / "out/contract.schema.json").exists()
