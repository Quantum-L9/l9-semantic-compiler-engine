"""The conformance closure of a service (docs/adr/0032).

A synthetic service whose pricing adapter is generated from a composition, with two conformance cases that call
it through its own module. The last tests load and execute the closure with l9-conformance itself, under the
prerequisite ``tests/test_dependency_closure_runner.py`` states (``L9_CONFORMANCE_PYTHON``); without it they skip.
"""

from __future__ import annotations

import contextlib
import io
import json
import shutil
from pathlib import Path
from typing import Any, NamedTuple

import pytest
import synthetic_dependency_product as sdp
import synthetic_http_service as shs
import yaml
from test_dependency_closure_runner import _judge, _verdicts, runner
from test_product import _canonical_authority_store

from l9_semantic_compiler.cli import main
from l9_semantic_compiler.product.birth_closure import gate_exposure

__all__ = ["runner"]


class Built(NamedTuple):
    store: Path
    package: Path
    service: sdp.Product
    out: Path


def _closure(
    store: Path, root: Path, out: Path, *consumed: Path, extra: tuple[str, ...] = ()
) -> tuple[int, dict[str, Any], sdp.Product]:
    commit = sdp.commit(root)
    product = sdp.Product(root, commit, "example/order-service", None)
    argv = ["birth-closure", "--source-root", str(root), "--output-dir", str(out)]
    argv += ["--authority-root", str(store), "--source-revision"]
    argv += [f"{product.repository_id}@{commit}", *extra]
    for package in consumed:
        argv += ["--consumed-package", str(package)]
    printed = io.StringIO()
    with contextlib.redirect_stdout(printed):
        code = main(argv)
    return code, yaml.safe_load(printed.getvalue()), product


@pytest.fixture(scope="module")
def store(tmp_path_factory) -> Path:
    return _canonical_authority_store(tmp_path_factory.mktemp("authority") / "a")


def _provider(store: Path, base: Path) -> Path:
    shs.write_provider(base / "provider", store)
    argv = ["package-build", "--source-root", str(base / "provider")]
    argv += ["--authority-root", str(store), "--output-dir", str(base / "provided")]
    assert main(argv) == 0
    return base / "provided/package"


@pytest.fixture(scope="module")
def built(store, tmp_path_factory) -> Built:
    base = tmp_path_factory.mktemp("closure")
    package = _provider(store, base)
    root = shs.write_conforming_service(base / "service", store)
    code, _, product = _closure(store, root, base / "out", package)
    assert code == 0
    return Built(store, package, product, base / "out")


def test_the_closure_names_the_service_its_package_and_what_it_consumes(built):
    closure = json.loads((built.out / "conformance/closure.json").read_text())
    assert closure["schema"] == "l9.conformance-closure/v3"
    assert closure["subject"]["kind"] == "service"
    assert closure["subject"]["archetype_ref"].startswith("l9.service-archetype/")
    (consumed,) = closure["consumed_packages"]
    assert consumed["product_ref"] == shs.PROVIDER
    composed = yaml.safe_load(
        (built.out / "conformance/package/evidence/artifact-manifest.yaml").read_text()
    )
    (adapter,) = composed["emission"]["generated_outbound_adapters"]
    assert adapter["package_manifest_digest"] == consumed["manifest_digest"]


def test_its_documents_name_its_entrypoint(built):
    text = (built.out / "birth-package/README.md").read_text()
    assert "example_order.asgi:build_app, an ASGI application factory" in text


def _codes(report: dict[str, Any]) -> set[str]:
    return {r["code"] for r in report["diagnostics"]["refusals"]}


def test_a_birth_ready_claim_is_not_defined_for_a_service(built, tmp_path):
    root = tmp_path / "service"
    shutil.copytree(built.service.root, root, ignore=shutil.ignore_patterns(".git"))
    code, report, _ = _closure(
        built.store, root, tmp_path / "out", built.package, extra=("--birth-ready",)
    )
    assert code == 2
    assert "birth_ready_not_defined_for_product_kind" in _codes(report)


def test_a_service_without_cases_gets_no_closure(built, tmp_path):
    def silent(t: dict[str, Any]) -> None:
        del t["conformance"]["fixture_case_refs"]

    root = shs.write_conforming_service(
        tmp_path / "service", built.store, edit_topology=silent
    )
    code, report, _ = _closure(built.store, root, tmp_path / "out", built.package)
    assert code == 2
    assert _codes(report)
    assert not (tmp_path / "out/conformance").exists()


# ── Gate exposure, by kind (SCE-FPR-B20) ─────────────────────────────────────

INBOUND = {"adapters": {"inbound": [{"adapter_ref": "example.adapter/https"}]}}


def test_an_inbound_adapter_is_a_service_s_own_endpoint():
    assert gate_exposure(INBOUND, "service") == []
    assert gate_exposure(INBOUND, "dependency") == ["adapters.inbound"]


@pytest.mark.parametrize("kind", ["service", "dependency"])
def test_a_gate_transport_or_entry_mode_is_exposure_for_either(kind):
    topology = {
        "communication": {"transport_contract_refs": ["l9.contract/x@1"]},
        "consumption": {"public_entry_modes": ["gate_action"]},
    }
    assert len(gate_exposure(topology, kind)) == 2


# ── executed by l9-conformance ───────────────────────────────────────────────


def test_the_runner_executes_the_service_with_the_package_it_was_compiled_against(
    runner, built, tmp_path
):
    receipt = _judge(runner, tmp_path / "work", built.out, built.service)
    assert "refused" not in receipt, receipt
    laws, cases = _verdicts(receipt)
    assert cases == {
        "order.refuses_a_stranger": "pass",
        "order.costs_the_quoted_price": "pass",
    }
    assert {laws[law] for law in shs.LAWS} == {"pass"}


def test_the_runner_refuses_the_service_with_another_package(runner, built, tmp_path):
    out = tmp_path / "out"
    shutil.copytree(built.out, out)
    module = out / "conformance/consumed/0/src/example_pricing/behavior_quote.py"
    module.write_text(module.read_text() + "\n")
    receipt = _judge(runner, tmp_path / "work", out, built.service)
    assert "refused" in receipt
