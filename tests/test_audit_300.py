"""Audit of CORE-COMPILATION (F300-1): a partial output also holds a product manifest.

Condition 1 of the lane: while nothing is compiled, the status and every reason of Stages 8 and 12 stay
visible. Up to 0.27.0 the manifest in ``partial/product-model.partial.yaml`` carried them.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import synthetic_http_service as shs
import yaml
from test_conformance_stages import _pin_test_lock
from test_partial_build import _two_operations, _undecided
from test_product import _canonical_authority_store

from l9_semantic_compiler.cli import main
from l9_semantic_compiler.passes.conformance import (
    REFUSED,
    SCHEMA_UNBOUND,
    STAGE_12_NOT_COMPILED,
)

REASONS = (
    "fixture_ir_schema:digest_mismatch",
    "conformance_ir_schema:digest_mismatch",
)


@pytest.fixture(scope="module")
def store(tmp_path_factory) -> Path:
    return _canonical_authority_store(tmp_path_factory.mktemp("authority") / "a")


@pytest.fixture(scope="module")
def provider(store, tmp_path_factory) -> Path:
    base = tmp_path_factory.mktemp("provider")
    root = shs.write_provider(base / "product", store)
    argv = ["package-build", "--source-root", str(root)]
    assert main([*argv, "--output-dir", str(base / "out")]) == 0
    return base / "out" / "package"


def _words(node: Any) -> set[str]:
    if isinstance(node, dict):
        return {w for value in node.values() for w in _words(value)}
    if isinstance(node, list):
        return {w for value in node for w in _words(value)}
    return {node} if isinstance(node, str) else set()


@pytest.mark.parametrize("command", ["product-build", "package-build"])
@pytest.mark.parametrize("refused", [True, False], ids=["refused", "not run"])
def test_a_partial_output_keeps_the_status_and_the_reasons_of_both_stages(
    capsys, tmp_path, store, provider, command, refused
):
    """One behavior contract is refused, so the command leaves only its refusal and ``partial/``."""
    root = _two_operations(tmp_path / "service", store)
    if refused:
        _pin_test_lock(
            {"authority_lock_path": root / "semantics.lock.yaml"}, tamper=True
        )
    out = tmp_path / "out"
    argv = [command, "--source-root", str(root), "--output-dir", str(out)]
    capsys.readouterr()
    assert main([*argv, "--consumed-package", str(provider)]) == 2
    report = yaml.safe_load(capsys.readouterr().out)
    assert report["partial"]["status"] == "partial"
    model = yaml.safe_load((out / "partial/product-model.partial.yaml").read_text())
    assert "compilation" not in model["model"]["product_manifest"]["conformance"]

    wanted = {REFUSED, *REASONS} if refused else {SCHEMA_UNBOUND}
    wanted |= {STAGE_12_NOT_COMPILED}
    said = _words(report)
    for path in (out / "partial").rglob("*.yaml"):
        said |= _words(yaml.safe_load(path.read_text()))
    assert wanted <= said, f"neither printed nor written: {sorted(wanted - said)}"


def _composed_with_one_contract(root: Path, store: Path) -> Path:
    """The only behavior contract is refused, so there is nothing sound to write as a partial output."""
    document = shs.behavior()
    _undecided(document)
    return shs.write_service(
        root,
        store,
        document=document,
        edit_topology=shs.composes,
        edit_repository=shs.pins,
    )


@pytest.mark.parametrize("command", ["product-build", "package-build"])
@pytest.mark.parametrize(
    "case", ["partial output obstructed", "no sound contract beside it"]
)
def test_a_refusal_without_a_partial_output_says_both_stages_in_every_command(
    capsys, tmp_path, store, provider, command, case
):
    """F300-2. ``product-build`` refuses with the same reason as the others, and says neither stage."""
    out = tmp_path / "out"
    if case == "partial output obstructed":
        root = _two_operations(tmp_path / "service", store)
        out.mkdir()
        (out / "partial").write_text("not a partial output")
    else:
        root = _composed_with_one_contract(tmp_path / "service", store)
    argv = [command, "--source-root", str(root), "--output-dir", str(out)]
    capsys.readouterr()
    assert main([*argv, "--consumed-package", str(provider)]) == 2
    report = yaml.safe_load(capsys.readouterr().out)
    assert "behavior_contracts" in report["diagnostics"]
    assert "partial" not in report
    assert {SCHEMA_UNBOUND, STAGE_12_NOT_COMPILED} <= _words(report)


@pytest.mark.parametrize("command", ["product-build", "node-build"])
def test_a_refused_composition_adds_nothing_to_these_two_refusals(
    capsys, tmp_path, store, provider, command
):
    """F300-3. No product model can be made over it, so there is no stage to name and nothing else to say.

    ``product-build`` and a ``node-build`` that claims birth readiness never said more than the refusal here;
    the other commands say which compiler refused and that no declaration was computed.
    """

    def wrong(t: dict[str, Any]) -> None:
        shs.composes(t)
        t["adapters"]["outbound"][1]["composition"]["operations"] = []

    root = shs.write_service(
        tmp_path / "service", store, edit_topology=wrong, edit_repository=shs.pins
    )
    argv = [command, "--source-root", str(root), "--output-dir", str(tmp_path / "out")]
    if command == "product-build":
        argv += ["--consumed-package", str(provider)]
    else:
        # A claim of birth readiness takes no consumed package.
        argv += ["--birth-ready", "--source-revision", "a" * 40]
    capsys.readouterr()
    assert main(argv) == 2
    report = yaml.safe_load(capsys.readouterr().out)
    assert "adapters" in report["diagnostics"]
    assert set(report) == {"status", "typed_failure", "message", "diagnostics"}
