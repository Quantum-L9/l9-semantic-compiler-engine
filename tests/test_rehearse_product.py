"""tools/rehearse_product.py up to execution: committed inputs only, no product code executed."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
_SPEC = importlib.util.spec_from_file_location(
    "rehearse_product", _ROOT / "tools" / "rehearse_product.py"
)
tool = importlib.util.module_from_spec(_SPEC)  # type: ignore[arg-type]
_SPEC.loader.exec_module(tool)  # type: ignore[union-attr]


def test_the_state_711da68_document_stops_at_execution_pending_without_a_venv(tmp_path):
    document = tool.rehearse_specimen(
        _ROOT / "tests/specimens/l9-state-711da68",
        compiler_root=_ROOT,
        schemas_dir=_ROOT / "tests/specimens/github-semantics-f1-v3.40.0/semantics",
        authority_revision="Quantum-L9/.github@44e02a090ea0e27f91c8fe3c245e2033ad80699f",
        driver="l9_state_conformance_harness.driver:create_driver",
        out=tmp_path,
    )
    assert document == json.loads((tmp_path / "rehearsal_record.json").read_text())
    assert document["status"] == "rehearsal_failed"
    assert document["refusals"] == []
    assert document["stages"]["execution"] == {"status": "pending"}
    assert document["venv_receipt_sha256"] is None
    assert document["subject"] == {
        "repository": "Quantum-L9/l9-wip",
        "revision": "711da6842378eea88d5dace26ffa48bedd632a7b",
        "specimen": "tests/specimens/l9-state-711da68",
    }
    assert document["digests"]["conformance_ir"] == (
        "sha256:cdd9be8ab1083d0ac769e86a1ef3a7fda33dd5f8840187c7edb15f2d708b196a"
    )
    assert sorted(p.name for p in (tmp_path / "suite").iterdir()) == [
        "conftest.py",
        "l9_conformance_cases.json",
        "l9_conformance_eval.py",
        "test_l9_conformance.py",
    ]
    assert not (tmp_path / "pytest.log").exists()


def _own_receipt() -> dict:
    import subprocess
    import sys

    listed = json.loads(
        subprocess.run(
            [sys.executable, "-I", "-m", "pip", "list", "--format=json"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout
    )
    pip = next(d["version"] for d in listed if d["name"].lower() == "pip")
    return {"pip": pip, "installed": [d for d in listed if d["name"].lower() != "pip"]}


def test_the_interpreter_is_bound_to_its_venv_receipt():
    """T5-E: equal installed sets bind; any name or version difference is reported."""
    import sys

    receipt = _own_receipt()
    assert tool.installed_set_mismatch(sys.executable, receipt) == []
    altered = json.loads(json.dumps(receipt))
    altered["installed"][0]["version"] = "0.0.0-not-installed"
    altered["installed"].append({"name": "not-a-real-dist", "version": "1"})
    assert len(tool.installed_set_mismatch(sys.executable, altered)) == 2


def test_a_mismatched_venv_receipt_is_refused_and_nothing_executes(
    tmp_path, monkeypatch
):
    """T5-E: the suite never runs on an interpreter its receipt does not describe."""
    import sys

    class NoRun:
        def run_suite(self, *args, **kwargs):
            raise AssertionError("the suite must not run on an unbound interpreter")

    monkeypatch.setattr(tool, "_runner", lambda: NoRun())
    receipt = tmp_path / "receipt.json"
    receipt.write_text(json.dumps({"pip": "0", "installed": []}))
    document = tool.rehearse_specimen(
        _ROOT / "tests/specimens/l9-state-711da68",
        compiler_root=_ROOT,
        schemas_dir=_ROOT / "tests/specimens/github-semantics-f1-v3.40.0/semantics",
        authority_revision="Quantum-L9/.github@44e02a090ea0e27f91c8fe3c245e2033ad80699f",
        driver="l9_state_conformance_harness.driver:create_driver",
        out=tmp_path / "out",
        python=sys.executable,
        venv_receipt=receipt,
    )
    assert document["python"] == sys.executable
    assert document["status"] == "rehearsal_failed"
    assert {r["code"] for r in document["refusals"]} == {"venv_receipt_mismatch"}
    assert document["stages"]["execution"] == {"status": "pending"}
    assert not (tmp_path / "out" / "pytest.log").exists()
