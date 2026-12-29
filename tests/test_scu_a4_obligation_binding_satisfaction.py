"""scu-2026-12 A4: each derived port obligation resolves against the existing qualified bindings.

The State and Cog witnesses run through one code path: A3 derives ``port_obligation_ir`` from the
topology's declared selection, then A4 gives every obligation exactly one status against the pinned
binding catalog and the declared topology. Expectations are in
``tests/fixtures/scu_2026_12/a4/expected_satisfaction.yaml``.
"""

from __future__ import annotations

import ast
import copy
import json
from pathlib import Path

import pytest
import yaml

from l9_semantic_compiler.cli import main
from l9_semantic_compiler.engine.canonical import digest
from l9_semantic_compiler.engine.errors import InvalidRequest, UnsatisfiedPrecondition
from l9_semantic_compiler.passes import obligation_binding_satisfaction as obs
from l9_semantic_compiler.passes import pattern_port_obligations as ppo
from l9_semantic_compiler.product.compiler import (
    _BINDING_CATALOG,
    _CANONICAL_CATALOG_PINS,
    _git_blob_sha,
    _pinned_catalog,
)

ROOT = Path(__file__).resolve().parents[1]
LOCK = ROOT / "semantics.lock.yaml"
EXPECTED = yaml.safe_load(
    (ROOT / "tests/fixtures/scu_2026_12/a4/expected_satisfaction.yaml").read_text()
)
MODULE = ROOT / "src/l9_semantic_compiler/passes/obligation_binding_satisfaction.py"
GATE = ppo.PENDING_ADMISSION_GATE
STATUSES = {obs.DECLARED, obs.UNSATISFIED, obs.UNRESOLVED}


def _lock() -> dict:
    return yaml.safe_load(LOCK.read_text())


def _topology(case: str) -> dict:
    return yaml.safe_load((ROOT / EXPECTED["witnesses"][case]["topology"]).read_text())


def _derive(topology: dict) -> dict:
    return ppo.derive_from_lock(
        lock=_lock(),
        lock_root=ROOT,
        selection=ppo.selection_from_topology(topology),
        subject={"product_ref": topology["product"]["id"]},
        pending_admission_gate=GATE,
    )


def _resolve(topology: dict, ir: dict | None = None, gate=GATE) -> dict:
    return obs.resolve_from_lock(
        lock=_lock(),
        lock_root=ROOT,
        port_obligation_ir=_derive(topology) if ir is None else ir,
        topology=topology,
        pending_admission_gate=gate,
    )


def _resolve_path(document, path: str):
    """Follow a dotted/indexed field path such as ``a.b[2].c``."""
    node = document
    for part in path.replace("]", "").split("."):
        name, *indexes = part.split("[")
        if name:
            node = node[name]
        for index in indexes:
            node = node[int(index)]
    return node


@pytest.mark.parametrize("case", sorted(EXPECTED["witnesses"]))
def test_every_obligation_gets_exactly_one_status_with_a_field_level_trace(case):
    topology = _topology(case)
    ir = _derive(topology)
    result = _resolve(topology, ir)
    ids = [o["obligation_id"] for o in ir["obligations"]]
    assert ids, case
    assert [r["obligation_id"] for r in result["records"]] == ids
    catalog = _pinned_catalog(_lock(), ROOT, _BINDING_CATALOG)
    for record in result["records"]:
        assert record["status"] in STATUSES
        assert record["reason"]
        assert record["obligation_trace"]["source_field"]
        if record["status"] == obs.DECLARED:
            assert record["evidence"]
            for evidence in record["evidence"]:
                if "binding_id" in evidence:
                    assert evidence["binding_id"] in record["binding_ids"]
                    binding = catalog["bindings"][
                        int(evidence["json_pointer"].rsplit("/", 1)[1])
                    ]
                    assert binding["id"] == evidence["binding_id"]
                    # The traced field is declared and carries the obligation token exactly.
                    path = evidence["binding_field"]
                    try:
                        value = _resolve_path(binding, path)
                        tokens = {obs.normalize_token(value)}
                    except (KeyError, TypeError):
                        tokens = set()
                    tokens.add(obs.normalize_token(path.rsplit(".", 1)[-1]))
                    assert record["token"] in tokens
                else:
                    value = _resolve_path(topology, evidence["topology_field"])
                    assert obs.normalize_token(value) == record["token"]
    assert sum(result["counts"].values()) == len(ids)


@pytest.mark.parametrize("case", sorted(EXPECTED["witnesses"]))
def test_witness_statuses_match_the_hand_derived_expectations(case):
    expected = EXPECTED["witnesses"][case]
    result = _resolve(_topology(case))
    assert sorted(
        a["binding_id"] for a in result["binding_applicability"] if a["applicable"]
    ) == sorted(expected["applicable_bindings"])
    declared = {
        r["obligation_id"]: r.get("binding_ids", [])
        for r in result["records"]
        if r["status"] == obs.DECLARED
    }
    assert declared == expected["declared"]
    by_id = {r["obligation_id"]: r for r in result["records"]}
    for obligation_id in expected.get("unresolved", []):
        assert by_id[obligation_id]["status"] == obs.UNRESOLVED
    if not expected["applicable_bindings"]:
        # No catalog binding realizes anything for this subject: non-forbidden is UNSATISFIED.
        for record in result["records"]:
            if record["operator"] != "forbidden_surface":
                assert record["status"] == obs.UNSATISFIED
                assert record["reason"] == "no_catalog_binding_applies_to_the_subject"


# ── forbidden_surface: DECLARED only by declared absence ─────────────────────


def test_forbidden_surface_is_declared_only_by_declared_absence():
    topology = _topology("W-COG/C1")
    obligation = "l9.pattern/dependency-package@1#forbidden_surface/forbidden:implicit_gate_registration"
    ir = _derive(topology)

    def status(top):
        result = obs.resolve_binding_satisfaction(
            port_obligation_ir=ir,
            binding_catalog=_pinned_catalog(_lock(), ROOT, _BINDING_CATALOG),
            topology=top,
            pending_admission_gate=GATE,
        )
        return {r["obligation_id"]: r for r in result["records"]}[obligation]

    declared = status(topology)
    assert declared["status"] == obs.DECLARED
    assert declared["evidence"] == [
        {"topology_field": "consumption.forbidden_consumption_modes[1]"}
    ]

    # Remove the declaration: no evidence of absence is UNRESOLVED, never DECLARED.
    silent = copy.deepcopy(topology)
    silent["consumption"]["forbidden_consumption_modes"].remove(
        "implicit_gate_registration"
    )
    assert status(silent)["status"] == obs.UNRESOLVED
    assert status(silent)["reason"] == "no_declared_evidence_of_absence"

    # Declare the surface as present as well: the contradiction is UNSATISFIED.
    present = copy.deepcopy(topology)
    present.setdefault("communication", {})["paths"] = ["implicit_gate_registration"]
    assert status(present)["status"] == obs.UNSATISFIED


def test_state_forbidden_surfaces_without_a_declared_absence_stay_unresolved():
    result = _resolve(_topology("W-STATE"))
    forbidden = [r for r in result["records"] if r["operator"] == "forbidden_surface"]
    assert forbidden
    assert {r["status"] for r in forbidden} == {obs.UNRESOLVED}


# ── Generic: no id branch, no catalog change ──────────────────────────────────


def test_the_module_has_no_product_pattern_or_binding_id_branch():
    tree = ast.parse(MODULE.read_text())
    constants = [
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant) and isinstance(node.value, str)
    ]
    markers = (
        "l9.pattern/",
        "l9.binding/",
        "pytest/v",
        "l9-state",
        "l9.state",
        "cognitive",
        "mongodb",
        "gate-node",
        "gate_sdk",
    )
    assert [c for c in constants if any(m in c.lower() for m in markers)] == []


def test_no_binding_or_binding_kind_is_added_to_the_catalog():
    lock = _lock()
    source = lock["authority"]["current_global_sources"][_BINDING_CATALOG]
    _, blob_sha, _ = _CANONICAL_CATALOG_PINS[_BINDING_CATALOG]
    raw = (ROOT / source["path"]).read_bytes()
    assert _git_blob_sha(raw) == blob_sha
    catalog = _pinned_catalog(lock, ROOT, _BINDING_CATALOG)
    # SCE-REPIN: the admitted catalog at 88f6f96c carries eight bindings; the eighth,
    # l9.binding/python-dependency-package@1, is admitted .github content (v3.50.0), not an A4
    # addition. A4 still adds no binding and no family: the catalog is exactly the pinned blob.
    # v3.62.0 pin (218057b0): the ninth, l9.binding/validation/local-sat-law-ir@1, is admitted
    # .github content (v3.62.0) under the existing validation family; still no A4 addition.
    # v3.63.0 pin (1a98aa83): four more, admitted .github content under the target family
    # (tests/test_authority_pin_move_v3_63.py names them); still no A4 addition.
    # v3.64.0 pin (bd9cf664): one more, l9.binding/astro-static-website@1; still no A4 addition.
    # v3.66.0 pin (6f4ab2cf): two more, l9.binding/python-http-service@1 and
    # l9.binding/provider/postgresql@1; still no A4 addition.
    # v3.67.0 pin (4926bd02): one more, l9.binding/astro-static-website@2; still no A4 addition.
    ids = [b["id"] for b in catalog["bindings"]]
    assert len(ids) == 17 == len(set(ids))
    assert "l9.binding/python-dependency-package@1" in ids
    assert "l9.binding/validation/local-sat-law-ir@1" in ids
    assert sorted(catalog["binding_families"]) == ["provider", "target", "validation"]


def test_both_witnesses_run_through_the_same_code_path(monkeypatch):
    calls = []
    original = obs._binding_applicability

    def spy(binding, topology):
        calls.append(topology["product"]["id"])
        return original(binding, topology)

    monkeypatch.setattr(obs, "_binding_applicability", spy)
    for case in ("W-STATE", "W-COG/C1"):
        _resolve(_topology(case))
    assert sorted(set(calls)) == sorted(
        {_topology(c)["product"]["id"] for c in ("W-STATE", "W-COG/C1")}
    )


def test_no_build_path_reads_the_diagnostic():
    """Equal tokens are not a placement, so nothing under product/ or in Stage 14 imports it."""
    importers = [
        path.relative_to(ROOT).as_posix()
        for path in sorted((ROOT / "src").rglob("*.py"))
        if "obligation_binding_satisfaction import" in path.read_text("utf-8")
    ]
    assert importers == ["src/l9_semantic_compiler/cli.py"]


# ── Retired gate; A3 output untouched ─────────────────────────────────────────


def test_the_retired_gate_changes_nothing_and_an_unknown_gate_is_refused():
    topology = _topology("W-STATE")
    assert _resolve(topology, gate=None) == _resolve(topology, gate=GATE)
    for gate in ("", "admitted"):
        with pytest.raises(InvalidRequest):
            _resolve(topology, gate=gate)


def test_the_output_names_itself_a_diagnostic_and_leaves_the_a3_ir_unchanged():
    topology = _topology("W-STATE")
    ir = _derive(topology)
    before = json.dumps(ir, sort_keys=True)
    result = _resolve(topology, ir)
    assert json.dumps(ir, sort_keys=True) == before
    assert result["role"] == "diagnostic_never_placement"
    assert result["canonical"] is False
    assert result["port_obligation_ir_digest"] == digest(ir)
    assert "l9.port-ir/v1" not in json.dumps(result)


def test_satisfaction_requires_a_declared_topology():
    ir = _derive(_topology("W-STATE"))
    with pytest.raises(UnsatisfiedPrecondition) as refused:
        obs.resolve_from_lock(
            lock=_lock(),
            lock_root=ROOT,
            port_obligation_ir=ir,
            topology=None,
            pending_admission_gate=GATE,
        )
    assert refused.value.diagnostics["precondition"] == "declared_product_topology"


def test_the_command_emits_satisfaction_alongside_the_ir_and_keeps_its_default(
    tmp_path,
):
    topology = EXPECTED["witnesses"]["W-STATE"]["topology"]
    base = [
        "pattern-port-obligations",
        "--authority-lock",
        str(LOCK),
        "--topology",
        topology,
        "--pending-admission-gate",
        GATE,
    ]
    plain = tmp_path / "plain.json"
    both = tmp_path / "both.json"
    assert main([*base, "--out", str(plain)]) == 0
    assert main([*base, "--with-binding-satisfaction", "--out", str(both)]) == 0
    plain_ir = json.loads(plain.read_text())
    combined = json.loads(both.read_text())
    assert plain_ir["schema"] == "l9.port-obligation-ir/v1"
    assert combined["port_obligation_ir"] == plain_ir
    assert combined["binding_satisfaction"]["kind"] == obs.SATISFACTION_KIND


@pytest.mark.parametrize(
    ("value", "declared"),
    [
        (True, True),
        ("required", False),
        (["x"], False),
        ({"k": True}, False),
        (False, False),
        (None, False),
        ("disabled", False),
        ("none", False),
        ([], False),
        (0, False),
        ("Unknown", False),
        ("UNRESOLVED", False),
        ("satisfied", False),
        ("TBD", False),
        ("free text that is prose", False),
        ("l9.binding/x@1", False),
        ("gate-sdk", False),
    ],
)
def test_a_key_declares_its_token_only_when_its_value_is_boolean_true(value, declared):
    """F120-1..3: a key name declares its token only when its value is the boolean ``true``."""
    ir = {
        "schema": "l9.port-obligation-ir/v1",
        "subject": None,
        "obligations": [
            {
                "obligation_id": "p#capability_requirement/guarantee:capability_x",
                "operator": "capability_requirement",
                "item": "capability_x",
            }
        ],
    }
    catalog = {
        "artifact_id": obs.BINDING_CATALOG_ARTIFACT,
        "bindings": [
            {
                "id": "synthetic@1",
                "class": "target",
                "applies_to": {"product_kind": "node"},
                "target": {"capability_x": value},
            }
        ],
    }
    result = obs.resolve_binding_satisfaction(
        port_obligation_ir=ir,
        binding_catalog=catalog,
        topology={"product": {"kind": "node"}},
        pending_admission_gate=GATE,
    )
    status = result["records"][0]["status"]
    assert status == (obs.DECLARED if declared else obs.UNRESOLVED)


def test_a_scalar_value_equal_to_the_token_is_an_explicit_declaration():
    """Declaration by VALUE is unchanged: ``technology: capability-x`` declares capability_x."""
    ir = {
        "schema": "l9.port-obligation-ir/v1",
        "subject": None,
        "obligations": [
            {
                "obligation_id": "p#capability_requirement/guarantee:capability_x",
                "operator": "capability_requirement",
                "item": "capability_x",
            }
        ],
    }
    catalog = {
        "artifact_id": obs.BINDING_CATALOG_ARTIFACT,
        "bindings": [
            {
                "id": "synthetic@1",
                "class": "target",
                "applies_to": {"product_kind": "node"},
                "target": {"technology": "capability-x"},
            }
        ],
    }
    record = obs.resolve_binding_satisfaction(
        port_obligation_ir=ir,
        binding_catalog=catalog,
        topology={"product": {"kind": "node"}},
        pending_admission_gate=GATE,
    )["records"][0]
    assert record["status"] == obs.DECLARED
    assert record["evidence"][0]["binding_field"] == "target.technology"


# ── PHASE-AUDIT F2-3: a status read from declarations never claims satisfaction ──


@pytest.mark.parametrize("case", sorted(EXPECTED["witnesses"]))
def test_no_record_claims_satisfaction_from_declarations(case):
    """F2-3: every status comes from declarations, so none may read SATISFIED. A declared binding
    or a declared absence is DECLARED; UNSATISFIED and UNRESOLVED are unchanged, and the output
    names its successor schema."""
    result = _resolve(_topology(case))
    statuses = {r["status"] for r in result["records"]}
    assert "SATISFIED" not in statuses
    assert statuses <= {obs.DECLARED, obs.UNSATISFIED, obs.UNRESOLVED}
    assert set(result["counts"]) == {"DECLARED", "UNSATISFIED", "UNRESOLVED"}
    assert result["schema"] == (
        "l9.semantic-compiler.port-obligation-binding-satisfaction/v3"
    )
    assert not hasattr(obs, "SATISFIED")
