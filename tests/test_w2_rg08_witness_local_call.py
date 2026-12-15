"""W2-RG08: declared witnesses lowered to fixture cases, and a local-call (non-Gate) pytest driver.

Spec: docs/campaigns/scu-2026-12/W2-RG08.spec.md. The product under test is the synthetic
dependency package tests/fixtures/w2_rg08/rg08_parity (names no real product); its declaration and
witnesses are tests/fixtures/w2_rg08/product.yaml. The rendered local-call suite runs in a
subprocess with entry-point plugins disabled; its outcome record is the per-case result.
"""

from __future__ import annotations

import copy
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
import yaml
from test_f1_corpus import HARNESS_SURFACE
from test_fixture_ir import POSITIVE as GATE_FIXTURE_IR

from l9_semantic_compiler.passes.conformance_ir import derive_conformance_ir
from l9_semantic_compiler.passes.fixture_lowering import (
    WITNESS_PROFILE_OWNER,
    lower_declared_witnesses,
)
from l9_semantic_compiler.passes.pytest_suite import (
    CONFTEST,
    EVAL_MODULE,
    LOCAL_CASES_FILE,
    LOCAL_TEST_MODULE,
    LocalCallRefused,
    render_local_call_suite,
    render_pytest_suite,
)

FIXTURES = Path(__file__).parent / "fixtures" / "w2_rg08"
PRODUCT = yaml.safe_load((FIXTURES / "product.yaml").read_text(encoding="utf-8"))
SURFACES = PRODUCT["interfaces"]["public_programmatic_surfaces"]
LAW_REFS = [e["law_ref"] for e in PRODUCT["law_index"]]
OPERATIONS = [s["id"] for s in SURFACES]
BINDINGS = {"parity": "rg08_parity:parity"}
CLASSIFIES, REFUSES = LAW_REFS

# pytest/v2 (Gate) suite bytes rendered by the unmodified renderer at origin/main 289ef23, before
# this lane's edits. A regression pin of existing output only; no digest basis is claimed (U-07).
# SCE-10 re-pin: conftest.py moved when the Gate conftest gained its optional run record (previous
# de605ed4…); the other three files are unchanged
# (docs/campaigns/CONSTELLATION-ADVANCE/evidence/SCE-10-RUN-SUBJECT.md).
GATE_SUITE_SHA256 = {
    "conftest.py": "3f20379148ec1b4bc910e16eed046882bd44d9b331cf1384e175a07823e69140",
    "l9_conformance_cases.json": "fdced5c86316211b18cd733803835afac002deaf1c436b0bc63f84328ff1ce45",
    "l9_conformance_eval.py": "004baaf7e72427fecf351770f59eb34310f83a918a0b573c7a5adebdf82f819f",
    "test_l9_conformance.py": "82c082f71c3068301a7b6707b8bfb1b3142a8a1829ad4fff3d5f9e872d4b9836",
}


def _lower(witnesses):
    return lower_declared_witnesses(witnesses, law_refs=LAW_REFS, operations=OPERATIONS)


def _witness(**overrides):
    base = {
        "id": "W-x",
        "polarity": "positive",
        "cites": [CLASSIFIES],
        "input": {"operation": "parity", "request": {"value": 4}},
        "expected": [{"path": "parity", "predicate": "equals", "operand": "even"}],
    }
    base.update(overrides)
    return {k: v for k, v in base.items() if v is not None}


def _fixture_ir(cases):
    return {
        "schema": "l9.fixture-ir/v1",
        "subject": {
            "product_ref": PRODUCT["product_ref"],
            "closure_digest": "sha256:" + "0" * 64,
        },
        "law_index": [
            {
                **e,
                "source": {
                    "artifact": "law.yaml",
                    "revision": "r1",
                    "digest": "sha256:" + "1" * 64,
                },
            }
            for e in PRODUCT["law_index"]
        ],
        "fixture_cases": cases,
        "unresolved": [],
    }


def _run_local(tmp_path: Path, files: dict[str, bytes]) -> dict[str, str]:
    suite = tmp_path / "suite"
    suite.mkdir()
    for name, content in files.items():
        (suite / name).write_bytes(content)
    outcomes = tmp_path / "outcomes.json"
    env = {
        **os.environ,
        "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
        "PYTHONPATH": str(FIXTURES),
        "L9_CONFORMANCE_OUTCOMES": str(outcomes),
    }
    env.pop("L9_CONFORMANCE_DRIVER", None)
    subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", str(suite)],
        cwd=suite,
        env=env,
        capture_output=True,
        check=False,
    )
    return json.loads(outcomes.read_text())


# ─────────────────────────────────────────────────────────────────── lowering: positive


def test_declared_witnesses_lower_to_fixture_cases_from_their_declarations_only():
    lowered = _lower(PRODUCT["witnesses"])
    assert not lowered.refused
    assert [c["id"] for c in lowered.cases] == ["W-even", "W-odd", "W-refuse-string"]
    even = lowered.cases[0]
    assert even == {
        "id": "W-even",
        "disposition": "executable",
        "source_law_refs": [CLASSIFIES],
        "given": {"steps": []},
        "when": {"mode": "single", "operation": "parity", "request": {"value": 4}},
        "expect": {
            "observations": [],
            "assertions": [
                {
                    "id": "a1",
                    "law_ref": CLASSIFIES,
                    "target": {"kind": "step", "ref": "when", "path": "status"},
                    "predicate": "equals",
                    "operand": "ok",
                },
                {
                    "id": "a2",
                    "law_ref": CLASSIFIES,
                    "target": {"kind": "step", "ref": "when", "path": "parity"},
                    "predicate": "equals",
                    "operand": "even",
                },
            ],
        },
        "provenance": {
            "derived_from": "owner_authored_case",
            "derivation_ref": "witness:W-even",
        },
    }
    # The input is copied, not aliased: a later mutation of the declaration changes no case.
    assert even["when"]["request"] is not PRODUCT["witnesses"][0]["input"]["request"]


def test_lowered_cases_feed_conformance_obligations_unchanged():
    lowered = _lower(PRODUCT["witnesses"])
    conformance = derive_conformance_ir(
        _fixture_ir(lowered.cases), authority_revision="r", compiler_version="0"
    )
    by_law = {o["governing_refs"][0]: o for o in conformance["obligations"]}
    assert by_law[CLASSIFIES]["witnessed_by"] == ["W-even", "W-odd"]
    assert by_law[REFUSES]["witnessed_by"] == ["W-refuse-string"]
    assert {o["disposition"] for o in conformance["obligations"]} == {"executable"}


def test_profile_decisions_and_digest_basis_are_typed_unknowns():
    lowered = _lower(PRODUCT["witnesses"])
    assert [d["decision"] for d in lowered.profile_decisions] == [
        "witness_set_sufficiency",
        "negative_witness_outcome_form",
        "local_call_convention",
    ]
    assert all(
        d["result"] == "unresolved" and d["owner"] == WITNESS_PROFILE_OWNER
        for d in lowered.profile_decisions
    )
    assert WITNESS_PROFILE_OWNER == "Quantum-L9/l9-conformance#13"
    assert lowered.digest_basis["result"] == "unknown"
    assert lowered.digest_basis["unknown_ref"] == "U-07"
    assert "digest" not in json.dumps(lowered.cases)


# ─────────────────────────────────────────────────────────────────── lowering: negative


def test_a_witness_without_an_expected_result_stays_unresolved_and_is_not_a_case():
    lowered = _lower(PRODUCT["witnesses"])
    entry = next(u for u in lowered.unresolved if u["witness_ref"] == "W-prose-only")
    assert entry == {
        "witness_ref": "W-prose-only",
        "polarity": "positive",
        "result": "unresolved",
        "reasons": ["witness_expected_result_not_declared"],
    }
    assert "W-prose-only" not in [c["id"] for c in lowered.cases]


def test_a_witness_citing_no_clause_stays_unresolved():
    lowered = _lower(PRODUCT["witnesses"])
    entry = next(u for u in lowered.unresolved if u["witness_ref"] == "W-uncited")
    assert entry["reasons"] == ["witness_clause_not_cited"]
    assert "W-uncited" not in [c["id"] for c in lowered.cases]


@pytest.mark.parametrize(
    ("overrides", "reasons"),
    [
        ({"cites": []}, ["witness_clause_not_cited"]),
        ({"cites": "urn:example:law/x"}, ["witness_clause_not_cited"]),
        ({"cites": [CLASSIFIES, CLASSIFIES]}, ["witness_clause_malformed"]),
        ({"cites": ["urn:example:law/undeclared"]}, ["witness_clause_not_declared"]),
        ({"input": None}, ["witness_input_not_declared"]),
        ({"input": {"operation": "parity"}}, ["witness_input_not_declared"]),
        (
            {"input": {"operation": "parity", "request": {"value": 4}, "context": {}}},
            ["witness_input_not_declared"],
        ),
        (
            {"input": {"operation": "gate.action", "request": {}}},
            ["witness_operation_not_declared"],
        ),
        (
            {"input": {"operation": "parity", "request": {"$from": {"step": "a"}}}},
            ["witness_input_not_literal"],
        ),
        ({"expected": []}, ["witness_expected_result_not_declared"]),
        ({"expected": "even"}, ["witness_expected_result_not_declared"]),
        (
            {
                "expected": [
                    {
                        "path": "parity",
                        "predicate": "result_contract_is",
                        "operand": "c",
                    }
                ]
            },
            ["witness_expected_result_malformed"],
        ),
        (
            {"expected": [{"path": "parity", "predicate": "is_present", "operand": 1}]},
            ["witness_expected_result_malformed"],
        ),
        (
            {"expected": [{"path": "parity", "predicate": "equals"}]},
            ["witness_expected_result_malformed"],
        ),
        (
            {
                "expected": [
                    {"path": "parity", "predicate": "equals", "operand": 1, "why": "x"}
                ]
            },
            ["witness_expected_result_malformed"],
        ),
        (
            {
                "expected": [
                    {
                        "path": "parity",
                        "predicate": "equals",
                        "operand": {"$observed": {"step": "when", "path": "parity"}},
                    }
                ]
            },
            ["witness_expected_result_not_literal"],
        ),
        (
            {"cites": [CLASSIFIES, REFUSES]},
            ["witness_expected_clause_ambiguous"],
        ),
        (
            {
                "expected": [
                    {
                        "path": "parity",
                        "predicate": "equals",
                        "operand": "even",
                        "law_ref": REFUSES,
                    }
                ]
            },
            ["witness_expected_clause_not_cited"],
        ),
        (
            {"cites": None, "input": None, "expected": None},
            [
                "witness_clause_not_cited",
                "witness_input_not_declared",
                "witness_expected_result_not_declared",
            ],
        ),
    ],
)
def test_undeclared_or_malformed_parts_are_named_unresolved_reasons(overrides, reasons):
    witness = _witness(**{k: v for k, v in overrides.items() if v is not None})
    for key in [k for k, v in overrides.items() if v is None]:
        witness.pop(key, None)
    lowered = _lower([witness])
    assert lowered.cases == []
    assert not lowered.refused
    assert lowered.unresolved == [
        {
            "witness_ref": "W-x",
            "polarity": "positive",
            "result": "unresolved",
            "reasons": reasons,
        }
    ]


@pytest.mark.parametrize(
    ("witnesses", "code"),
    [
        ({"W-x": {}}, "witnesses_not_a_list"),
        (["W-x"], "witness_malformed"),
        ([_witness(id="")], "witness_id_not_declared"),
        ([_witness(), _witness()], "witness_id_duplicate"),
    ],
)
def test_malformed_witness_declarations_are_refused(witnesses, code):
    lowered = _lower(witnesses)
    assert [r.code for r in lowered.refusals][-1] == code


def test_an_undeclared_polarity_is_an_unresolved_reason_not_a_case():
    lowered = _lower([_witness(polarity="neutral")])
    assert lowered.cases == [] and not lowered.refused
    assert lowered.unresolved == [
        {
            "witness_ref": "W-x",
            "polarity": None,
            "result": "unresolved",
            "reasons": ["witness_polarity_not_declared"],
        }
    ]


def test_a_prose_only_witness_lowers_to_unresolved_and_nothing_is_synthesised():
    # The shape of a WorkflowSpec validation witness: prose given/expect, nothing structured.
    prose = {"id": "W-prose", "given": "Some state.", "expect": "Some outcome."}
    lowered = _lower([prose])
    assert lowered.cases == [] and not lowered.refused
    assert lowered.unresolved[0]["reasons"] == [
        "witness_polarity_not_declared",
        "witness_clause_not_cited",
        "witness_input_not_declared",
        "witness_expected_result_not_declared",
    ]


# ─────────────────────────────────────────────────────────────────── local-call driver


def _local_files(cases):
    return render_local_call_suite(
        _fixture_ir(cases), public_surfaces=SURFACES, bindings=BINDINGS
    )


def test_generated_local_call_module_runs_the_witnesses_in_process(tmp_path):
    cases = _lower(PRODUCT["witnesses"]).cases
    files = _local_files(cases)
    assert set(files) == {EVAL_MODULE, LOCAL_CASES_FILE, CONFTEST, LOCAL_TEST_MODULE}
    module = files[LOCAL_TEST_MODULE].decode()
    for forbidden in (
        "l9_driver",
        "L9_CONFORMANCE_DRIVER",
        "interface_action",
        "socket",
        "http",
    ):
        assert forbidden not in module
    assert _run_local(tmp_path, files) == {
        "W-even": "pass",
        "W-odd": "pass",
        "W-refuse-string": "pass",
    }


def test_a_wrong_expectation_fails_and_never_passes(tmp_path):
    wrong = _lower(
        [
            _witness(
                id="W-wrong",
                expected=[{"path": "parity", "predicate": "equals", "operand": "odd"}],
            )
        ]
    ).cases
    absent = _lower(
        [
            _witness(
                id="W-absent",
                expected=[{"path": "missing", "predicate": "equals", "operand": 1}],
            )
        ]
    ).cases
    assert _run_local(tmp_path, _local_files(wrong + absent)) == {
        "W-wrong": "fail",
        "W-absent": "error",
    }


def test_cases_the_local_call_cannot_run_as_declared_are_unresolved(tmp_path):
    base = _lower([_witness()]).cases[0]
    setup = {**copy.deepcopy(base), "id": "W-setup"}
    setup["given"]["steps"] = [
        {"id": "s", "kind": "port_fixture", "operation": "p", "request": {}}
    ]
    observed = {**copy.deepcopy(base), "id": "W-observed"}
    observed["expect"]["observations"] = [
        {"id": "o", "kind": "harness_observation", "operation": "h", "request": {}}
    ]
    contract = {**copy.deepcopy(base), "id": "W-contract"}
    contract["expect"]["assertions"] = [
        {
            "id": "a1",
            "law_ref": CLASSIFIES,
            "target": {"kind": "step", "ref": "when"},
            "predicate": "result_contract_is",
            "operand": "urn:example:contract/parity@1",
        }
    ]
    files = render_local_call_suite(
        _fixture_ir([setup, observed, contract]),
        public_surfaces=SURFACES,
        bindings=BINDINGS,
    )
    data = json.loads(files[LOCAL_CASES_FILE])
    assert {c["id"]: c["blocked_by"] for c in data["cases"]} == {
        "W-setup": ["local_call_supports_one_single_when_without_setup"],
        "W-observed": ["local_call_has_no_observation_surface"],
        "W-contract": ["local_call_has_no_result_contract_or_group"],
    }
    unbound = render_local_call_suite(
        _fixture_ir([base]), public_surfaces=SURFACES, bindings={}
    )
    assert json.loads(unbound[LOCAL_CASES_FILE])["cases"][0]["blocked_by"] == [
        "local_call_binding_not_declared"
    ]
    assert _run_local(tmp_path, unbound) == {"W-x": "unresolved"}


@pytest.mark.parametrize("surfaces", [[], None, [{"capability_ref": "c"}]])
def test_a_non_gate_product_that_declares_no_public_api_is_refused(surfaces):
    with pytest.raises(LocalCallRefused) as caught:
        render_local_call_suite(_fixture_ir([]), public_surfaces=surfaces, bindings={})
    assert caught.value.reason == "no_public_programmatic_surface"


@pytest.mark.parametrize(
    ("bindings", "reason"),
    [
        ({"not_declared": "rg08_parity:parity"}, "binding_names_no_public_surface"),
        ({"parity": "rg08_parity"}, "binding_target_malformed"),
        ({"parity": "rg08_parity:parity; import os"}, "binding_target_malformed"),
    ],
)
def test_bindings_must_name_a_declared_surface_and_an_importable_callable(
    bindings, reason
):
    with pytest.raises(LocalCallRefused) as caught:
        render_local_call_suite(
            _fixture_ir([]), public_surfaces=SURFACES, bindings=bindings
        )
    assert caught.value.reason == reason


def test_a_case_calling_an_undeclared_surface_is_refused():
    case = _lower([_witness()]).cases[0]
    case["when"]["operation"] = "gate.action"
    with pytest.raises(LocalCallRefused) as caught:
        render_local_call_suite(
            _fixture_ir([case]), public_surfaces=SURFACES, bindings=BINDINGS
        )
    assert caught.value.reason == "operation_not_a_public_surface"


# ─────────────────────────────────────────────────────────────────── determinism and Gate bytes


_RENDER_ONCE = """
import json, sys, hashlib, yaml
from pathlib import Path
from l9_semantic_compiler.passes.fixture_lowering import lower_declared_witnesses
from l9_semantic_compiler.passes.pytest_suite import render_local_call_suite
product = yaml.safe_load(Path(sys.argv[1]).read_text())
laws = [e["law_ref"] for e in product["law_index"]]
surfaces = product["interfaces"]["public_programmatic_surfaces"]
lowered = lower_declared_witnesses(product["witnesses"], law_refs=laws, operations=[s["id"] for s in surfaces])
ir = {"subject": {"product_ref": product["product_ref"]}, "fixture_cases": lowered.cases}
files = render_local_call_suite(ir, public_surfaces=surfaces, bindings={"parity": "rg08_parity:parity"})
payload = {"lowered": [lowered.cases, lowered.unresolved, lowered.profile_decisions],
           "files": {k: v.decode() for k, v in sorted(files.items())}}
sys.stdout.write(json.dumps(payload, sort_keys=True))
"""


def test_two_runs_are_byte_identical():
    outputs = []
    for seed in ("1", "2"):
        src = str(Path(__file__).resolve().parents[1] / "src")
        path = os.pathsep.join(filter(None, [src, os.environ.get("PYTHONPATH")]))
        env = {**os.environ, "PYTHONHASHSEED": seed, "PYTHONPATH": path}
        outputs.append(
            subprocess.run(
                [sys.executable, "-c", _RENDER_ONCE, str(FIXTURES / "product.yaml")],
                env=env,
                capture_output=True,
                check=True,
            ).stdout
        )
    assert outputs[0] == outputs[1]
    assert outputs[0]


def test_gate_pytest_output_is_byte_identical():
    files = render_pytest_suite(GATE_FIXTURE_IR, HARNESS_SURFACE)
    assert {
        k: hashlib.sha256(v).hexdigest() for k, v in files.items()
    } == GATE_SUITE_SHA256
