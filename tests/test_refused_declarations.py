"""A refused build says what it leaves open, or that nobody could look yet (docs/adr/0040).

One test for each place where a build command refuses. The table is in
docs/campaigns/SCE-FULL-PRODUCT-REALIZATION-01/lanes/TRIAL-IDENTITY.md.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
import synthetic_behavior_dependency as sbd
import synthetic_behavior_node as sbn
import synthetic_http_service as shs
from test_partial_build import _run, _two_operations, _undecided
from test_product import _canonical_authority_store

from l9_semantic_compiler import cli
from l9_semantic_compiler.cli import main
from l9_semantic_compiler.engine.source_identity import compiler_source_digest
from l9_semantic_compiler.passes.unrealized import LISTS

NEEDS_THE_IR = {"unbound_operations", "open_obligations", "provider_gaps"}


@pytest.fixture(scope="module")
def store(tmp_path_factory) -> Path:
    return _canonical_authority_store(tmp_path_factory.mktemp("authority") / "a")


@pytest.fixture(scope="module")
def provider(store, tmp_path_factory) -> Path:
    base = tmp_path_factory.mktemp("provider")
    root = shs.write_provider(base / "product", store)
    out = ["--output-dir", str(base / "out")]
    assert main(["package-build", "--source-root", str(root), *out]) == 0
    return base / "out" / "package"


def _says(report: dict[str, Any], command: str, not_computed: set[str]) -> None:
    """The report names the lists nobody computed, counts none of them and gives no total."""
    assert report["compiler_source"] == compiler_source_digest()
    said = report["unrealized_declarations"]
    assert said["command"] == command
    assert set(said["not_computed"]) == not_computed
    assert "total" not in said
    for name in LISTS:
        if name in not_computed:
            assert said[name]["computed"] is False and said[name]["reason"]
            assert not {"count", "entries"} & said[name].keys()
        else:
            assert said[name]["computed"] is True
            assert said[name]["count"] == len(said[name]["entries"])


@pytest.mark.parametrize("command", ["package-build", "implementation-build"])
def test_a_composition_over_a_refused_contract(
    capsys, tmp_path, store, provider, command
):
    """The finding: this refusal said nothing about what the product leaves open."""
    root = _two_operations(tmp_path / "p", store)
    out = tmp_path / "out"
    code, report = _run(capsys, command, root, out, "--consumed-package", provider)
    assert (code, report["status"]) == (2, "refused")
    assert "example.behavior/review@1" in report["diagnostics"]["refused"]
    _says(report, command, {"unread_sources", *NEEDS_THE_IR})
    sections = report["unrealized_declarations"]["unread_sections"]["entries"]
    assert any(e["document"] == "workflow-spec" for e in sections)
    assert report["partial"]["accepted_operations"] == ["order"]
    assert {p.name for p in out.iterdir()} == {"partial"}


@pytest.mark.parametrize("command", ["package-build", "implementation-build"])
def test_a_composition_that_is_refused_itself(
    capsys, tmp_path, store, provider, command
):
    """No product model is ever made here, so every list says that nobody looked."""

    def topology(t: dict[str, Any]) -> None:
        shs.composes(t)
        t["adapters"]["outbound"][1]["composition"]["operations"] = []

    root = shs.write_service(
        tmp_path / "p", store, edit_topology=topology, edit_repository=shs.pins
    )
    out = tmp_path / "out"
    code, report = _run(capsys, command, root, out, "--consumed-package", provider)
    assert (code, report["status"]) == (2, "refused")
    assert "adapters" in report["diagnostics"]
    _says(report, command, set(LISTS))
    assert "partial" not in report
    assert not list(out.glob("*"))


def test_a_refused_contract_without_a_composition(capsys, tmp_path, store):
    """Nothing judges the contract before the ImplementationIR, which then names it as open."""
    product = sbd.write_product(
        tmp_path / "p", store, contracts={"coverage_judge": _undecided}
    )
    code, report = _run(capsys, "package-build", product.root, tmp_path / "out")
    assert (code, report["status"]) == (2, "refused")
    _says(report, "package-build", {"unread_sources"})
    assert report["partial"]["refused_operations"] == ["coverage_judge"]
    code, report = _run(capsys, "implementation-build", product.root, tmp_path / "o")
    assert (code, report["status"]) == (2, "unresolved")
    assert report["unrealized_declarations"]["total"] > 0


@pytest.mark.parametrize(
    "command", ["package-build", "implementation-build", "node-build"]
)
def test_a_target_binding_that_does_not_apply(capsys, tmp_path, store, command):
    if command == "node-build":
        root, binding = tmp_path / "p", "l9.binding/python-dependency-package@2"
        sbn.write_product(root, "orders")
    else:
        root, binding = sbd.write_product(tmp_path / "p", store).root, sbn.BINDING
    code, report = _run(
        capsys, command, root, tmp_path / "out", "--target-binding", binding
    )
    assert (code, report["status"]) == (2, "refused")
    assert "target binding" in report["message"]
    _says(report, command, {"unread_sources", *NEEDS_THE_IR})


def test_implementation_build_asks_for_a_partial_output_only_for_a_refused_contract(
    capsys, tmp_path, store, monkeypatch
):
    """Its refusal now has a product model at hand, and still writes nothing (docs/adr/0040, point 1)."""
    asked: list[str] = []
    monkeypatch.setattr(
        cli, "write_partial_build", lambda *_, command, **__: asked.append(command)
    )
    root = sbd.write_product(tmp_path / "p", store).root
    for command in ("package-build", "implementation-build"):
        extra = ["--target-binding", sbn.BINDING]
        code, report = _run(capsys, command, root, tmp_path / command, *extra)
        assert (code, report["status"]) == (2, "refused")
        assert "behavior_contracts" not in report["diagnostics"]
    assert asked == ["package-build"]


@pytest.mark.parametrize(
    "command", ["package-build", "implementation-build", "node-build"]
)
def test_an_unknown_that_blocks_every_build(capsys, tmp_path, store, command):
    def undecided(t: dict[str, Any]) -> None:
        t["unknowns"]["material"] = [
            {
                "id": "WHO",
                "question": "Who decides?",
                "owner": "operator",
                "blocks": ["implementation_build", "node_build", "package_build"],
            }
        ]

    extra = []
    if command == "node-build":
        root = tmp_path / "p"
        sbn.write_product(root, "orders", topology=undecided)
        extra = ["--target-binding", sbn.BINDING]
    else:
        root = shs.write_service(tmp_path / "p", store, edit_topology=undecided)
    code, report = _run(capsys, command, root, tmp_path / "out", *extra)
    assert (code, report["status"]) == (2, "refused")
    assert "unknown_blocks_stage:WHO" in report["diagnostics"]["failed"]
    _says(report, command, {"unread_sources", *NEEDS_THE_IR})


def test_a_package_with_an_open_adapter_still_names_what_is_open(
    capsys, tmp_path, store
):
    """The ImplementationIR exists here, so every list but the one about reads is there, as before."""

    def opened(t: dict[str, Any]) -> None:
        del t["adapters"]["outbound"][1]["implementation_ref"]

    root = shs.write_service(tmp_path / "p", store, edit_topology=opened)
    code, report = _run(capsys, "package-build", root, tmp_path / "out")
    assert (code, report["status"]) == (2, "refused")
    _says(report, "package-build", {"unread_sources"})
    assert report["unrealized_declarations"]["provider_gaps"]["count"] > 0


@pytest.mark.parametrize(
    "command", ["package-build", "implementation-build", "node-build"]
)
def test_a_refusal_before_the_product_model_says_nothing_of_declarations(
    capsys, tmp_path, store, command
):
    root = shs.write_service(tmp_path / "p", store)
    (root / "workflow-spec.yaml").write_text("[")
    code, report = _run(capsys, command, root, tmp_path / "out")
    assert (code, report["status"]) == (2, "refused")
    assert set(report) == {"status", "typed_failure", "message", "diagnostics"}


@pytest.mark.parametrize("refused", ["behavior_contracts", "adapters"])
@pytest.mark.parametrize(
    "command", ["package-build", "implementation-build", "node-build"]
)
def test_a_refusal_under_a_pending_gate_says_nothing_of_declarations(
    tmp_path, monkeypatch, command, refused
):
    """Its contracts are judged under a schema the lock does not bind, so no model is made over them."""

    def never(**kwargs: Any) -> Any:
        raise AssertionError("a product model under an unadmitted schema")

    monkeypatch.setattr(cli, "compile_product", never)
    args = SimpleNamespace(cmd=command, pending_admission_gate="example-gate")
    refusal = {"diagnostics": {refused: ["example"]}}
    assert cli._left_open(args, tmp_path, refusal, {}, None) == {}


def test_a_refused_claim_of_birth_readiness_prints_what_it_did(capsys, tmp_path):
    root = tmp_path / "p"
    sbn.write_product(root, "orders")
    extra = ["--birth-ready", "--target-binding", "l9.binding/nobody@1"]
    extra += ["--source-revision", "0" * 40]
    code, report = _run(capsys, "node-build", root, tmp_path / "out", *extra)
    assert (code, report["status"]) == (2, "refused")
    assert not {"unrealized_declarations", "compiler_source"} & report.keys()


def test_an_unresolved_node_names_the_compiler_but_not_in_a_claim_of_readiness(
    capsys, tmp_path
):
    def opened(t: dict[str, Any]) -> None:
        del t["adapters"]["integration"][0]["implementation_ref"]

    root = tmp_path / "p"
    sbn.write_product(root, "orders", topology=opened)
    given = ["--target-binding", sbn.BINDING]
    code, plain = _run(capsys, "node-build", root, tmp_path / "a", *given)
    assert (code, plain.pop("compiler_source")) == (2, compiler_source_digest())
    given += ["--birth-ready", "--source-revision", "0" * 40]
    code, strict = _run(capsys, "node-build", root, tmp_path / "b", *given)
    assert (code, strict["status"]) == (2, "unresolved")
    assert strict.keys() == plain.keys()


def test_birth_closure_has_no_such_report_sound_or_refused(
    capsys, tmp_path, store, provider
):
    """Its refusal has a frozen shape for the birth factory, and its answer never had the key."""
    root = _two_operations(tmp_path / "p", store)
    extra = ["--consumed-package", provider, "--source-revision", "0" * 40]
    code, report = _run(capsys, "birth-closure", root, tmp_path / "out", *extra)
    assert (code, report["status"]) == (2, "refused")
    assert set(report) == {"status", "typed_failure", "message", "diagnostics"}
