"""The compiled dependency closure, loaded and executed by l9-conformance itself (docs/adr/0014).

The closure is produced through the real CLI (``tests/synthetic_dependency_product.py``) and laid out
with ``tools/runner_workdir.py``; the runner is the conformance owner's own code, run in its own
interpreter. The compiler repository depends on neither.

Prerequisite, declared as the State acceptance declares its own:

* ``L9_CONFORMANCE_PYTHON`` -- an interpreter with ``l9-conformance`` (a revision that reads
  ``l9.conformance-closure/v3`` and records the Foundation release this compiler is pinned to) and pytest
  installed. l9-conformance refuses an admitted claim at a release it does not record, and is right to.

Without it the tests skip and name the variable. ``L9_CONFORMANCE_REQUIRED=1`` makes its absence a
failure. Nothing here substitutes for the runner: a green run means it executed the cases.
"""

from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
import synthetic_composed_product as scp
import synthetic_dependency_product as sdp
from test_dependency_closure import (
    ENCLOSING,
    RESUMES,
    _build,
    _case,
    _factory_checkout,
)
from test_product import _canonical_authority_store

from l9_semantic_compiler.cli import main
from l9_semantic_compiler.product.compiler import _CANONICAL_AUTHORITY_REVISION

_SPEC = importlib.util.spec_from_file_location(
    "runner_workdir", sdp.ROOT / "tools/runner_workdir.py"
)
runner_workdir = importlib.util.module_from_spec(_SPEC)  # type: ignore[arg-type]
_SPEC.loader.exec_module(runner_workdir)  # type: ignore[union-attr]

_RELEASE = "v3.67.1"

# The runner's own entry point for a work directory, against a catalog this test supplies.
_RUN = """
import json, sys
from pathlib import Path
from l9_conformance.runner import ClosureRunRequest, RunnerRefusal, run_closure
work, catalog = Path(sys.argv[1]), sys.argv[2]
extra = {"catalog_index": Path(catalog)} if catalog else {}
try:
    receipt = run_closure(ClosureRunRequest(
        closure_path=work / "closure/closure.json", product_root=work / "product",
        timeout_seconds=60.0, reproduction="test", **extra))
except RunnerRefusal as exc:
    print(json.dumps({"refused": str(exc)}))
else:
    print(json.dumps(receipt))
"""


def _unavailable(reason: str) -> None:
    if os.environ.get("L9_CONFORMANCE_REQUIRED") == "1":
        pytest.fail(f"the conformance runner is required but unavailable: {reason}")
    pytest.skip(reason)


@pytest.fixture(scope="module")
def runner() -> Path:
    declared = os.environ.get("L9_CONFORMANCE_PYTHON")
    if not declared or not Path(declared).is_file():
        _unavailable(
            "l9-conformance interpreter not provided: set L9_CONFORMANCE_PYTHON"
        )
    probe = subprocess.run(
        [
            str(declared),
            "-c",
            "from l9_conformance.closure import CLOSURE_SCHEMA_V3; print(CLOSURE_SCHEMA_V3)",
        ],
        capture_output=True,
        text=True,
        check=False,
        env={"PATH": "/usr/bin:/bin"},
    )
    if probe.stdout.strip() != "l9.conformance-closure/v3":
        _unavailable(
            "the l9-conformance of L9_CONFORMANCE_PYTHON does not read "
            f"l9.conformance-closure/v3: {probe.stderr.strip()[-300:]}"
        )
    coordinate = f"Quantum-L9/.github@{_CANONICAL_AUTHORITY_REVISION}"
    recorded = subprocess.run(
        [
            str(declared),
            "-c",
            "import sys; from l9_conformance.composed.authority import release_at; "
            "found = release_at(sys.argv[1]); print(found.version if found else '')",
            coordinate,
        ],
        capture_output=True,
        text=True,
        check=False,
        env={"PATH": "/usr/bin:/bin"},
    )
    if recorded.stdout.strip() != _RELEASE:
        _unavailable(
            f"the l9-conformance of L9_CONFORMANCE_PYTHON does not record {_RELEASE} "
            f"({coordinate}) as admitted: {recorded.stderr.strip()[-300:]}"
        )
    return Path(str(declared))


@pytest.fixture(scope="module")
def store(tmp_path_factory) -> Path:
    return _canonical_authority_store(tmp_path_factory.mktemp("authority"))


def _run(runner: Path, tmp_path: Path, store: Path, **edits: Any) -> dict[str, Any]:
    return _run_product(
        runner, tmp_path, store, sdp.write_product(tmp_path, store, **edits)
    )


def _run_product(
    runner: Path, tmp_path: Path, store: Path, product: sdp.Product, *extra: str
) -> dict[str, Any]:
    out = tmp_path / "out"
    argv = _build(product, store, out, "--source-revision", product.commit, *extra)
    assert main(argv) == 0
    return _judge(runner, tmp_path / "work", out, product)


def _judge(runner: Path, at: Path, out: Path, product: sdp.Product) -> dict[str, Any]:
    work = runner_workdir.assemble(out, product.root, at)
    index = str(product.catalog / "catalog/INDEX.yaml") if product.catalog else ""
    done = subprocess.run(
        [str(runner), "-c", _RUN, str(work), index],
        capture_output=True,
        text=True,
        check=False,
        env={"PATH": "/usr/bin:/bin"},
    )
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout.splitlines()[-1])


def _verdicts(receipt: dict[str, Any]) -> tuple[dict[str, str], dict[str, str]]:
    """(law ref -> obligation verdict, case id -> case verdict)."""
    outcome = receipt["observation_or_outcome"]
    laws: dict[str, str] = {}
    cases: dict[str, str] = {}
    for obligation in outcome["obligations"]:
        for law in obligation["governing_laws"]:
            laws[law["law_ref"]] = obligation["verdict"]
        for case in obligation["cases"]:
            cases[case["case_id"]] = case["verdict"]
    return laws, cases


def test_the_runner_loads_and_executes_the_compiled_closure(
    runner, tmp_path, store, capsys
):
    receipt = _run(runner, tmp_path, store)
    assert "refused" not in receipt, receipt
    laws, cases = _verdicts(receipt)
    assert cases == {RESUMES: "pass", "W-SUM": "pass", "W-REJECT": "pass"}
    assert {laws[law] for law in sdp.LAWS} == {"pass"}
    # What fixture replay cannot prove stays open: never a pass.
    assert {laws[law] for law in sdp.PROFILE_LAWS} == {"unresolved"}
    assert receipt["observation_or_outcome"]["overall_verdict"] == "unresolved"


def test_a_payload_named_by_its_enclosing_repository_is_executed(
    runner, tmp_path, store, capsys
):
    """The runner needs no change to read ``<enclosing repository>@<commit>`` (docs/adr/0014)."""
    payload = _factory_checkout(tmp_path, sdp.write_product(tmp_path, store))
    named = replace(payload, commit=f"{ENCLOSING}@{payload.commit}")
    receipt = _run_product(runner, tmp_path, store, named)
    assert "refused" not in receipt, receipt
    assert named.commit in json.dumps(receipt)
    assert set(_verdicts(receipt)[1].values()) == {"pass"}


def test_a_wrong_expectation_fails(runner, tmp_path, store, capsys):
    def fixture(document):
        document["witnesses"][0]["expected"][1]["operand"] = 11

    laws, cases = _verdicts(_run(runner, tmp_path, store, fixture=fixture))
    assert cases["W-SUM"] == "fail" and cases["W-REJECT"] == "pass"
    assert laws["TALLY-SUM-001"] == "fail" and laws["TALLY-REJECT-001"] == "pass"


def test_a_defective_product_fails_its_multi_step_case(runner, tmp_path, store, capsys):
    """The other direction: the expectations hold and the product is wrong."""

    def source(root: Path) -> None:
        path = root / f"src/{sdp.PACKAGE}/core/service.py"
        path.write_text(path.read_text().replace("prior + sum", "sum"))

    laws, cases = _verdicts(_run(runner, tmp_path, store, source=source))
    assert cases[RESUMES] == "fail" and cases["W-SUM"] == "pass"
    assert laws["TALLY-RESUME-001"] == "fail"


def test_an_inexpressible_case_stays_unresolved(runner, tmp_path, store, capsys):
    def fixture(document):
        step = _case(document, RESUMES)["when"]["steps"][0]
        step["context"] = {"tenant_ref": "t", "principal_ref": "p"}

    laws, cases = _verdicts(_run(runner, tmp_path, store, fixture=fixture))
    assert RESUMES not in cases or cases[RESUMES] == "unresolved"
    assert laws["TALLY-RESUME-001"] == "unresolved"
    assert laws["TALLY-SUM-001"] == "unresolved"
    assert laws["TALLY-REJECT-001"] == "pass"


def test_an_assertion_without_its_operand_stays_unresolved(
    runner, tmp_path, store, capsys
):
    """F-231-2: the runner refuses the whole closure when the table carries such a case."""

    def fixture(document):
        _case(document, RESUMES)["expect"]["assertions"][0].pop("operand")

    receipt = _run(runner, tmp_path, store, fixture=fixture)
    assert "refused" not in receipt, receipt
    laws, cases = _verdicts(receipt)
    assert cases.get(RESUMES, "unresolved") == "unresolved"
    assert laws["TALLY-RESUME-001"] == "unresolved"
    assert laws["TALLY-REJECT-001"] == "pass"


def test_a_v2_fixture_ir_is_accepted(runner, tmp_path, store, capsys):
    def fixture(document):
        document["schema"] = "l9.fixture-ir/v2"

    receipt = _run(runner, tmp_path, store, fixture=fixture)
    assert "refused" not in receipt, receipt
    assert set(_verdicts(receipt)[1].values()) == {"pass"}


def test_a_closure_without_a_bound_profile_is_executed_and_not_birth_passable(
    runner, tmp_path, store, capsys
):
    receipt = _run(runner, tmp_path, store, bind_profile=False)
    assert "refused" not in receipt, receipt
    outcome = receipt["observation_or_outcome"]
    assert outcome["overall_verdict"] == "pass"
    assert outcome["birth_gate"]["birth_passable"] is False


def test_a_closure_whose_ir_lost_a_profile_obligation_is_refused_by_the_runner(
    runner, tmp_path, store, capsys
):
    """The coverage rule the compiler's IR obligations exist for, on the runner's side."""
    product = sdp.write_product(tmp_path, store)
    out = tmp_path / "out"
    assert main(_build(product, store, out, "--source-revision", product.commit)) == 0
    base = out / "conformance"
    ir = json.loads((base / "conformance-ir.json").read_text())
    dropped = next(iter(sdp.PROFILE_LAWS))
    lost = {o["id"] for o in ir["obligations"] if o["governing_refs"] == [dropped]}
    ir["obligations"] = [o for o in ir["obligations"] if o["id"] not in lost]
    ir["unresolved"] = [u for u in ir["unresolved"] if u["obligation_ref"] not in lost]
    raw = (json.dumps(ir, sort_keys=True, indent=1) + "\n").encode()
    (base / "conformance-ir.json").write_bytes(raw)
    closure = json.loads((base / "closure.json").read_text())
    closure["ir_digest"] = sdp.sha256(raw)
    (base / "closure.json").write_text(json.dumps(closure))
    work = runner_workdir.assemble(out, product.root, tmp_path / "work")
    assert product.catalog is not None
    done = subprocess.run(
        [
            str(runner),
            "-c",
            _RUN,
            str(work),
            str(product.catalog / "catalog/INDEX.yaml"),
        ],
        capture_output=True,
        text=True,
        check=True,
        env={"PATH": "/usr/bin:/bin"},
    )
    assert dropped in json.loads(done.stdout.splitlines()[-1])["refused"]


def test_the_receipt_records_the_admitted_release(runner, tmp_path, store, capsys):
    """The runner checks the claim against its own record; the synthetic profile is no admitted one."""
    receipt = _run(runner, tmp_path, store)
    text = json.dumps(receipt)
    assert '"admitted": true' in text and f'"release": "{_RELEASE}"' in text


def test_an_admitted_claim_with_another_schema_digest_is_refused_by_the_runner(
    runner, tmp_path, store, capsys
):
    product = sdp.write_product(tmp_path, store)
    out = tmp_path / "out"
    assert main(_build(product, store, out, "--source-revision", product.commit)) == 0
    path = out / "conformance/closure.json"
    closure = json.loads(path.read_text())
    closure["schema_binding"]["schemas"]["fixture_ir"]["digest"] = "sha256:" + "0" * 64
    path.write_text(json.dumps(closure))
    assert (
        f"{_RELEASE} admitted"
        in _judge(runner, tmp_path / "w", out, product)["refused"]
    )


def test_a_composed_product_runs_with_the_package_it_was_built_against(
    runner, tmp_path, store, capsys
):
    """And with no other: a second core, itself valid, in its place is refused."""
    provider = scp.write_provider(tmp_path / "provider", store)
    package = scp.compiled_package(provider, store, tmp_path / "provider-out")
    consumer = scp.write_consumer(tmp_path / "consumer", store)
    receipt = _run_product(
        runner, tmp_path, store, consumer, "--consumed-package", str(package)
    )
    assert "refused" not in receipt, receipt
    # The consumer's sum comes from the provider, so these pass only when its code ran.
    assert set(_verdicts(receipt)[1].values()) == {"pass"}

    other = scp.write_provider(
        tmp_path / "other",
        store,
        repository=lambda r: r["packaging"].update(requires_python=">=3.12"),
    )
    substitute = scp.compiled_package(other, store, tmp_path / "other-out")
    bound = tmp_path / "out/conformance/consumed/0"
    shutil.rmtree(bound)
    shutil.copytree(substitute, bound)
    refused = _judge(runner, tmp_path / "again", tmp_path / "out", consumer)
    assert "refused" in refused, refused
