"""TEST-COGEN-R2: a traceable, law-grounded generated suite (static and compile-time only).

Realizes the measurable core of the PR #62 DevPack (TASK-004, -005, -006, -009) on the subject
``tests/specimens/l9-state-354a177`` at the admitted pin. The birth closure is compiled twice on
temporary copies of the specimen (never the specimen itself) and read back as data: nothing here
imports or executes the rendered suite, the State source or a conformance runner, so nothing here
claims a conformance pass or a mutant kill. The closure and the table stay rehearsal candidates.

Baselines measured on 354a177 before the change (docs/campaigns/SCE-REL/TEST-COGEN-R2/REPORT.md):
74 rendered ``test_*``, 74 fixture case ids, 27 ``fixture_replay`` laws out of 31 in law_index.
"""

from __future__ import annotations

import copy
import json
import shutil
import tarfile
from pathlib import Path

import pytest
import yaml
from workflow_calculus_overlay import overlay_calculus_ref

from l9_semantic_compiler.cli import main
from l9_semantic_compiler.passes.conformance_ir import (
    ASSERTED,
    FIXTURE_REPLAY,
    LAW_TABLE_AUTHORITY_CLASS,
    NOT_ASSERTED_DISPOSITIONS,
    LawTableRefused,
    law_assertion_table,
    law_assertion_table_bytes,
    verify_law_assertion_table,
)
from l9_semantic_compiler.passes.fixture_lowering import (
    DERIVATION_PROFILE_REF,
    LawGroundingRefused,
    derivation_identity,
    derivation_staleness,
    law_grounded_assertions,
)
from l9_semantic_compiler.passes.pytest_suite import (
    TEST_MODULE,
    SuiteUntraceable,
    render_pytest_suite,
    suite_trace,
)

ROOT = Path(__file__).resolve().parents[1]
SPECIMEN = ROOT / "tests/specimens/l9-state-354a177"
REVISION = "354a177e0fa7e3e50d7954df00ea9b5f796fccf7"
# Measured baselines (REPORT.md §1); the gates below are traced == total and accounted == 1.0.
BASELINE_TESTS = 74
BASELINE_CASES = 74
BASELINE_REPLAY_LAWS = 27


def _prepared(base: Path) -> Path:
    """A temporary overlaid copy of the specimen, prepared as tests/test_harness_data_files.py does."""
    root = base / "l9-state-354a177"
    shutil.copytree(SPECIMEN, root)
    shutil.copytree(
        ROOT / "authority/admitted/.github", root / "authority/admitted/.github"
    )
    with tarfile.open(root / "source.tar.gz") as tar:
        tar.extractall(root, filter="data")
    (root / "tests").mkdir(exist_ok=True)
    lock = yaml.safe_load((ROOT / "semantics.lock.yaml").read_text())
    authority = {
        k: lock["authority"][k]
        for k in ("repository", "baseline_revision", "current_global_sources")
    }
    (revision,) = {
        s["source_revision"]
        for s in authority["current_global_sources"].values()
        if s.get("source_revision")
    }
    authority["effective_revision"] = f"Quantum-L9/.github@{revision}"
    (root / "semantics.lock.yaml").write_text(
        yaml.safe_dump(
            {"schema": lock["schema"], "authority": authority}, sort_keys=False
        )
    )
    # G10: the real l9-state@354a177 refuses at Stage 1 (no workflow.calculus_ref); the temporary
    # copy carries the shared admitted overlay so the closure stage is reached.
    overlay_calculus_ref(root / "workflow-spec.yaml")
    return root


def _build(base: Path) -> Path:
    out = base / "out"
    code = main(
        [
            "birth-closure",
            "--output-dir",
            str(out),
            "--source-root",
            str(_prepared(base)),
            "--source-revision",
            REVISION,
        ]
    )
    assert code == 0
    return out / "conformance"


def _read(conformance: Path) -> dict:
    suite = conformance / "suite"
    return {
        "closure": json.loads((conformance / "closure.json").read_text()),
        "fixture_ir": json.loads((conformance / "fixture-ir.json").read_text()),
        "conformance_ir": json.loads((conformance / "conformance-ir.json").read_text()),
        "suite": {p.name: p.read_bytes() for p in sorted(suite.iterdir())},
    }


@pytest.fixture(scope="module")
def runs(tmp_path_factory) -> tuple[dict, dict]:
    return (
        _read(_build(tmp_path_factory.mktemp("cogen-a"))),
        _read(_build(tmp_path_factory.mktemp("cogen-b"))),
    )


@pytest.fixture(scope="module")
def run(runs) -> dict:
    return runs[0]


@pytest.fixture(scope="module")
def table(run) -> dict:
    return law_assertion_table(run["conformance_ir"], run["fixture_ir"])


# ── acceptance 1: traced == total ─────────────────────────────────────────────


def test_every_rendered_test_traces_to_a_fixture_ir_case(run):
    trace = suite_trace(run["suite"], run["fixture_ir"])
    case_ids = [c["id"] for c in run["fixture_ir"]["fixture_cases"]]
    assert (trace["total"], len(case_ids)) == (BASELINE_TESTS, BASELINE_CASES)
    assert trace["traced"] == trace["total"]
    assert all(t["problem"] is None for t in trace["tests"])
    assert sorted(t["case_id"] for t in trace["tests"]) == sorted(case_ids)
    assert trace["cases_without_test"] == []
    assert trace["closure_digest"] == run["closure"]["product_manifest_closure_digest"]


# ── acceptance 2: the per-law table accounts every fixture_replay law ────────


def test_the_table_covers_every_fixture_replay_law_with_an_assertion_or_typed_disposition(
    run, table
):
    replay = [
        law["law_ref"]
        for law in run["fixture_ir"]["law_index"]
        if law["verification_class"] == FIXTURE_REPLAY
    ]
    assert len(replay) == BASELINE_REPLAY_LAWS
    assert [row["law_ref"] for row in table["laws"]] == replay
    for row in table["laws"]:
        if row["disposition"] == ASSERTED:
            assert row["assertions"]
        else:
            assert row["disposition"] in NOT_ASSERTED_DISPOSITIONS
            assert row["assertions"] == []
    metrics = table["metrics"]
    assert metrics["d1_denominator"] == metrics["d1_accounted"] == len(replay)
    # D1_asserted is reported, never gated: it is only checked to be the table's own count.
    assert metrics["d1_asserted"] == sum(
        row["disposition"] == ASSERTED for row in table["laws"]
    )
    assert metrics["d1_asserted_gated"] is False


def test_every_counted_assertion_is_law_grounded_in_an_executable_witness(run, table):
    cases = {c["id"]: c for c in run["fixture_ir"]["fixture_cases"]}
    for row in table["laws"]:
        for record in row["assertions"]:
            case = cases[record["case_id"]]
            assert case["disposition"] == "executable"
            assert record["case_id"] in row["witness_cases"]
            assert row["law_ref"] in case["source_law_refs"]
            (assertion,) = [
                a
                for a in case["expect"]["assertions"]
                if a["id"] == record["assertion_id"]
            ]
            assert assertion["law_ref"] == row["law_ref"]


# ── acceptance 3: two runs are byte-identical ────────────────────────────────


def test_two_runs_give_a_byte_identical_suite_and_table(runs):
    first, second = runs
    assert first["suite"] == second["suite"]
    assert law_assertion_table_bytes(
        law_assertion_table(first["conformance_ir"], first["fixture_ir"])
    ) == law_assertion_table_bytes(
        law_assertion_table(second["conformance_ir"], second["fixture_ir"])
    )


def test_the_rendered_suite_is_the_render_of_its_fixture_ir(run):
    # The trace is read from the rendered bytes; rendering them again changes nothing.
    rendered = render_pytest_suite(run["fixture_ir"], None)
    assert rendered[TEST_MODULE] == run["suite"][TEST_MODULE]


# ── acceptance 5: rehearsal class, no verdict or kill claim ──────────────────


def test_the_closure_and_table_stay_rehearsal_candidates(run, table):
    assert run["closure"]["authority_status"] == "candidate_not_admitted"
    assert table["authority_class"] == LAW_TABLE_AUTHORITY_CLASS
    assert LAW_TABLE_AUTHORITY_CLASS == "candidate_authority_rehearsal"
    assert table["claims"] == {
        "conformance_verdict": "not_claimed",
        "mutation_kill": "not_claimed",
    }
    text = law_assertion_table_bytes(table).decode()
    for claim in ('"verdict"', '"pass"', '"killed"', '"survived"'):
        assert claim not in text


# ── derivation identity (TASK-006) ───────────────────────────────────────────


def test_the_table_carries_and_verifies_its_derivation_identity(run, table):
    identity = table["derivation"]
    assert identity == derivation_identity(run["fixture_ir"])
    assert identity["profile_ref"] == DERIVATION_PROFILE_REF
    assert derivation_staleness(identity, run["fixture_ir"]) == []
    verify_law_assertion_table(table, run["conformance_ir"], run["fixture_ir"])


def test_a_changed_input_makes_the_table_stale_and_refused(run, table):
    changed = copy.deepcopy(run["fixture_ir"])
    changed["law_index"][0]["statement"] += " (changed)"
    assert derivation_staleness(table["derivation"], changed) == [
        "input law_index_digest changed"
    ]
    with pytest.raises(LawTableRefused) as caught:
        verify_law_assertion_table(table, run["conformance_ir"], changed)
    assert caught.value.reason == "stale_derivation"


def test_a_tampered_identity_or_row_is_refused(run, table):
    forged = copy.deepcopy(table)
    forged["derivation"]["profile_ref"] = "l9.compiler/invented@1"
    with pytest.raises(LawTableRefused):
        verify_law_assertion_table(forged, run["conformance_ir"], run["fixture_ir"])
    edited = copy.deepcopy(table)
    edited["laws"][0]["disposition"] = "no_witness_case"
    with pytest.raises(LawTableRefused) as caught:
        verify_law_assertion_table(edited, run["conformance_ir"], run["fixture_ir"])
    assert caught.value.reason == "table_differs_from_derivation"


def test_a_table_for_another_fixture_ir_is_refused(run):
    other = copy.deepcopy(run["fixture_ir"])
    other["fixture_cases"] = other["fixture_cases"][:-1]
    with pytest.raises(LawTableRefused) as caught:
        law_assertion_table(run["conformance_ir"], other)
    assert caught.value.reason == "fixture_ir_mismatch"


# ── negative cases on minimal fixture IRs ────────────────────────────────────


def _case(case_id, *, laws=("L1",), assertions=None, disposition="executable"):
    return {
        "id": case_id,
        "disposition": disposition,
        "source_law_refs": list(laws),
        "expect": {
            "observations": [],
            "assertions": [{"id": "a1", "law_ref": "L1", "predicate": "is_present"}]
            if assertions is None
            else assertions,
        },
    }


def _fixture_ir(*cases):
    return {
        "subject": {"product_ref": "p", "closure_digest": "sha256:" + "0" * 64},
        "law_index": [
            {"law_ref": "L1", "verification_class": FIXTURE_REPLAY},
            {"law_ref": "L2", "verification_class": FIXTURE_REPLAY},
        ],
        "fixture_cases": list(cases),
    }


@pytest.mark.parametrize(
    ("cases", "reason"),
    [
        ([{"disposition": "executable"}], "case_without_id"),
        ([_case("c1"), _case("c1")], "duplicate_case_id"),
    ],
)
def test_rendering_refuses_an_untraceable_case(cases, reason):
    with pytest.raises(SuiteUntraceable) as caught:
        render_pytest_suite(_fixture_ir(*cases), None)
    assert caught.value.reason == reason


def test_the_trace_reports_every_untraceable_test_function():
    fixture_ir = _fixture_ir(_case("c1"), _case("c2"))
    module = (
        "@_case('c1')\ndef test_one(l9_run): pass\n\n"
        "@_case('c1')\ndef test_again(l9_run): pass\n\n"
        "@_case('c9')\ndef test_outside(l9_run): pass\n\n"
        "def test_unbound(l9_run): pass\n\n"
        "@_case(CASE)\ndef test_indirect(l9_run): pass\n"
    )
    trace = suite_trace({TEST_MODULE: module.encode()}, fixture_ir)
    problems = {t["test"]: t["problem"] for t in trace["tests"]}
    assert problems == {
        "test_one": "case_bound_to_several_tests",
        "test_again": "case_bound_to_several_tests",
        "test_outside": "case_not_in_fixture_ir",
        "test_unbound": "no_case_binding",
        "test_indirect": "case_binding_not_a_literal",
    }
    assert (trace["total"], trace["traced"]) == (5, 0)
    assert trace["cases_without_test"] == ["c1", "c2"]


def test_an_assertion_citing_an_unknown_law_is_refused():
    bad = _case("c1", assertions=[{"id": "a1", "law_ref": "L9", "predicate": "x"}])
    with pytest.raises(LawGroundingRefused) as caught:
        law_grounded_assertions(_fixture_ir(bad))
    assert caught.value.reason == "assertion_cites_unknown_law"


def test_a_duplicate_assertion_id_is_refused():
    twice = {"id": "a1", "law_ref": "L1", "predicate": "is_present"}
    with pytest.raises(LawGroundingRefused) as caught:
        law_grounded_assertions(_fixture_ir(_case("c1", assertions=[twice, twice])))
    assert caught.value.reason == "duplicate_assertion_id"


def test_ungrounded_and_zero_assertion_cases_are_visible_and_never_counted():
    ungrounded = _case(
        "c1", laws=("L1",), assertions=[{"id": "a1", "law_ref": "L2", "predicate": "p"}]
    )
    empty = _case("c2", laws=("L1",), assertions=[])
    unresolved = _case("c3", laws=("L1",), disposition="unresolved")
    view = law_grounded_assertions(_fixture_ir(ungrounded, empty, unresolved))
    assert view["by_law"] == {"L1": [], "L2": []}
    assert view["ungrounded"] == [
        {"case_id": "c1", "assertion_id": "a1", "predicate": "p", "law_ref": "L2"}
    ]
    assert view["zero_assertion_executable_cases"] == ["c2"]
