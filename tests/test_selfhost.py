from pathlib import Path
import shutil
import yaml

from l9_semantic_compiler.selfhost.reconcile import reconcile


def _copy_tree(src: Path, dst: Path):
    if src.is_dir():
        shutil.copytree(src, dst)
    else:
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(src, dst)


def test_self_host_compiles_own_three_contracts_and_reaches_fixed_point(tmp_path):
    for n in (
        "product-topology.yaml",
        "repository-spec.yaml",
        "workflow-spec.yaml",
        "README.md",
        "semantics.lock.yaml",
    ):
        shutil.copy(n, tmp_path / n)
    _copy_tree(Path("profiles"), tmp_path / "profiles")
    _copy_tree(Path("authority"), tmp_path / "authority")
    _copy_tree(Path("contracts"), tmp_path / "contracts")
    _copy_tree(Path("src"), tmp_path / "src")
    _copy_tree(Path("tests"), tmp_path / "tests")
    original = (tmp_path / "README.md").read_text()
    (tmp_path / "README.md").write_text("UNOWNED PREFIX\n\n" + original)

    first = reconcile(tmp_path)
    second = reconcile(tmp_path)

    assert set(first.compiler_statuses.values()) == {"succeeded"}
    assert set(second.compiler_statuses.values()) == {"no_change"}
    assert second.changed == ()
    assert (tmp_path / "SELF_HOST_PROOF.yaml").exists()
    assert (tmp_path / ".l9/architecture.yaml").exists()
    assert (tmp_path / ".l9/compiler/selfhost/seeds/product-topology.yaml").exists()
    assert (tmp_path / ".l9/compiler/selfhost/seeds/repository-spec.yaml").exists()
    assert (tmp_path / ".l9/compiler/selfhost/seeds/workflow-spec.yaml").exists()
    assert (
        tmp_path / ".l9/compiler/receipts/selfhost/repository-projection.receipt.yaml"
    ).exists()
    assert (tmp_path / "README.md").read_text().startswith("UNOWNED PREFIX\n\n")

    proof = yaml.safe_load((tmp_path / "SELF_HOST_PROOF.yaml").read_text())
    assert proof["mode"] == "generic_compiler_repository_projection"
    assert proof["resolved_manifest_gate"] is True


def test_selfhost_module_contains_no_surface_templates():
    source = Path("src/l9_semantic_compiler/selfhost/reconcile.py").read_text()
    assert "_upsert_marker" not in source
    assert "_marker_block" not in source
    assert "Generated L9 Semantic Compiler Agent Contract" not in source
    assert "Generated Claude Contract" not in source
    assert "'.l9/architecture.yaml':" not in source


def test_self_host_receipts_bind_current_root_contract_revision_not_donor_revision(
    tmp_path,
):
    for n in (
        "product-topology.yaml",
        "repository-spec.yaml",
        "workflow-spec.yaml",
        "README.md",
        "semantics.lock.yaml",
    ):
        shutil.copy(n, tmp_path / n)
    _copy_tree(Path("profiles"), tmp_path / "profiles")
    _copy_tree(Path("authority"), tmp_path / "authority")
    _copy_tree(Path("contracts"), tmp_path / "contracts")
    _copy_tree(Path("src"), tmp_path / "src")
    _copy_tree(Path("tests"), tmp_path / "tests")
    reconcile(tmp_path)
    for name in ("product-topology.yaml", "repository-spec.yaml", "workflow-spec.yaml"):
        seed = yaml.safe_load((tmp_path / name).read_text())
        receipt = yaml.safe_load(
            (
                tmp_path / ".l9/compiler/receipts/selfhost" / f"{name}.receipt.yaml"
            ).read_text()
        )
        current = seed["provenance"]["current_revision"]
        donor = seed["provenance"].get("source_revision")
        assert receipt["inputs"][0]["revision"] == current
        assert current != donor


def test_self_host_rejects_missing_current_revision_instead_of_falling_back(tmp_path):
    import pytest

    for n in (
        "product-topology.yaml",
        "repository-spec.yaml",
        "workflow-spec.yaml",
        "README.md",
        "semantics.lock.yaml",
    ):
        shutil.copy(n, tmp_path / n)
    _copy_tree(Path("profiles"), tmp_path / "profiles")
    _copy_tree(Path("authority"), tmp_path / "authority")
    _copy_tree(Path("contracts"), tmp_path / "contracts")
    _copy_tree(Path("src"), tmp_path / "src")
    _copy_tree(Path("tests"), tmp_path / "tests")
    topology = yaml.safe_load((tmp_path / "product-topology.yaml").read_text())
    topology["provenance"].pop("current_revision", None)
    (tmp_path / "product-topology.yaml").write_text(
        yaml.safe_dump(topology, sort_keys=False)
    )
    with pytest.raises(
        ValueError, match="requires non-empty provenance.current_revision"
    ):
        reconcile(tmp_path)
