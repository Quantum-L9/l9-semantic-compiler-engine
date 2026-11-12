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
        "sha256:2be9d557f0a865ab59a45d35fe18d29ca9af7b975caef08601d91faf9a1cb479"
    )
    assert sorted(p.name for p in (tmp_path / "suite").iterdir()) == [
        "conftest.py",
        "l9_conformance_cases.json",
        "l9_conformance_eval.py",
        "test_l9_conformance.py",
    ]
    assert not (tmp_path / "pytest.log").exists()
