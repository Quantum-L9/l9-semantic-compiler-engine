"""Audit of Quantum-L9/l9-semantic-compiler-engine#107 (DEP-C) at head 12cf3b9.

Finding F107-1 (a dependency that declares Gate actions must be refused; lane spec check 5).
``product_kinds.yaml`` (admitted @95015fcb) forbids a ``dependency`` ``implicit_gate_registration``
and ``remote_invocation_as_canonical_consumption``. The l9-state node declares its Gate action
surface as ``consumption.public_entry_modes: [gate_action, ...]``. DEP-C's ``gate_exposure``
recognises only ``adapters.inbound`` and ``communication.transport_contract_refs``, so a dependency
whose public entry mode is ``gate_action`` gets no ``kind`` refusal. Nothing else catches it: the
resolved-manifest product gate fails the same six checks with or without that entry mode, so the
declaration passes silently. The closure must refuse it at the ``kind`` stage, as it refuses an
inbound adapter or a transport contract.
"""

from __future__ import annotations

import copy
import shutil
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
import yaml

from l9_semantic_compiler.product import birth_closure as bc
from l9_semantic_compiler.product import compiler as product_compiler

ROOT = Path(__file__).resolve().parents[2]
SYNTHETIC = (
    ROOT
    / "tests/fixtures/synthetic_dependency_catalog/synthetic_dependency_binding.yaml"
)


@pytest.fixture
def synthetic_catalog(monkeypatch: pytest.MonkeyPatch) -> str:
    """The admitted catalog plus the lane's TEST-ONLY dependency binding, in memory only."""
    entry = yaml.safe_load(SYNTHETIC.read_text("utf-8"))
    real = product_compiler.implementation_authority

    def _with_synthetic(lock: Any) -> Any:
        authority = real(lock)
        catalog = copy.deepcopy(dict(authority.binding_catalog))
        catalog["bindings"] = [*catalog["bindings"], entry]
        return replace(authority, binding_catalog=catalog)

    monkeypatch.setattr(product_compiler, "implementation_authority", _with_synthetic)
    monkeypatch.setattr(
        bc,
        "compile_node",
        lambda *a, **k: pytest.fail("compile_node ran for a dependency"),
    )
    return str(entry["id"])


def test_f107_1_a_dependency_with_a_gate_action_entry_mode_is_refused(
    tmp_path: Path, synthetic_catalog: str
) -> None:
    topology = yaml.safe_load((ROOT / "product-topology.yaml").read_text("utf-8"))
    assert topology["product"]["kind"] == "dependency"
    topology["consumption"]["public_entry_modes"].append("gate_action")
    path = tmp_path / "product-topology.yaml"
    path.write_text(yaml.safe_dump(topology, sort_keys=False), "utf-8")
    for name in ("repository-spec.yaml", "workflow-spec.yaml"):
        shutil.copy(ROOT / name, tmp_path / name)
    with pytest.raises(bc.BirthClosureRefused) as caught:
        bc.compile_birth_closure(
            topology_path=path,
            repository_path=tmp_path / "repository-spec.yaml",
            workflow_path=tmp_path / "workflow-spec.yaml",
            authority_lock_path=ROOT / "semantics.lock.yaml",
            source_revision="6fa635d",
            target_binding=synthetic_catalog,
        )
    kind = [r for r in caught.value.diagnostics["refusals"] if r["stage"] == "kind"]
    assert kind, "a dependency whose public entry mode is gate_action is not refused"
    assert kind[0]["code"] == "dependency_declares_gate_actions"
    assert "consumption.public_entry_modes" in kind[0]["field"]
