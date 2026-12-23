"""MI-ACTIVATION I1: LocalSATBinding realizes the Stage 7 satisfiability solver (validation only).

The binding's identity, admission and qualification come from the admitted binding catalog. That
entry marks every required capability ``unknown``, so Stage 7 stays ``unknown`` whatever the solver
answers. Verdicts are exercised only through ``law_ir_authority.unadmitted_qualified_binding``, a
TEST-ONLY entry no Foundation revision states. ``test_law_ir_solver_oracle.py`` checks the answers.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

import law_ir_authority as authority
import pytest
import yaml
from law_ir_oracle import DOOR_ARTIFACT, door_artifacts, door_law, with_digest

from l9_semantic_compiler.engine import local_sat
from l9_semantic_compiler.engine.canonical import digest
from l9_semantic_compiler.engine.errors import InvalidRequest, UnresolvedReference
from l9_semantic_compiler.engine.law_ir import (
    BOUNDED_REACHABILITY,
    CONSISTENCY,
    INITIAL_CONSISTENCY,
    LAW_IR_SCHEMA,
    QUERY_PARAMETERS,
)
from l9_semantic_compiler.engine.local_sat import (
    SAT,
    SOLVER_UNKNOWN,
    UNSAT,
    Z3_PINNED_ARTIFACT_DIGESTS,
    Z3_PINNED_VERSION,
    LocalSATBinding,
    check_satisfiable,
    installed_artifact,
    judge_law,
    laws_validator,
    query_result,
    z3_module,
)
from l9_semantic_compiler.engine.solver_profile import (
    BINDING_CAPABILITY_UNKNOWN,
    BINDING_PROVIDER_UNRESOLVED,
    BINDING_UNADMITTED,
    COMPILATION_PROFILES,
    FAIL,
    INPUTS_UNRESOLVED,
    INVALID,
    LAW_RESULT_CEILING,
    PASS,
    SOLVER_CATALOG,
    SOLVER_INCONCLUSIVE,
    SOLVER_OBLIGATION_UNSATISFIED,
    SOLVER_PROFILE_AUTHORITY_REVISION,
    SOLVER_UNREGISTERED,
    UNKNOWN,
    resolve_solver_profile,
)
from l9_semantic_compiler.product import compiler as compiler_module
from l9_semantic_compiler.product.stage_validation import (
    CANONICAL_STAGE_IDS,
    build_registry,
    judge_product_build,
    registry_from_lock,
)

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures" / "solver_profile"

z3 = z3_module()
needs_z3 = pytest.mark.skipif(
    z3 is None,
    reason=(
        f"z3-solver=={Z3_PINNED_VERSION} (optional extra 'solver') is not installed; "
        "test_the_solver_extra_is_installed_where_the_suite_runs fails instead of hiding it"
    ),
)


def _docs():
    return (
        yaml.safe_load((FIXTURES / "compilation_profiles.yaml").read_text()),
        yaml.safe_load((FIXTURES / "solver_catalog.yaml").read_text()),
    )


SCHEMA = authority.law_ir_schema()


def _admitted_binding():
    return LocalSATBinding.from_catalog(
        authority.admitted_catalog(), authority.laws_solver()
    )


def _judge(document, binding=None, z3m=z3, artifacts=None):
    return judge_law(
        document,
        SCHEMA,
        authority.laws_solver(),
        binding or authority.unadmitted_qualified_binding(),
        z3m,
        door_artifacts() if artifacts is None else artifacts,
    )


def _consistent(z3m):
    x = z3m.Int("x")
    b = z3m.Bool("b")
    return [x > 2, x < 5, z3m.Or(b, x == 3)]


def _contradictory(z3m):
    x = z3m.Int("x")
    return [x > 5, x < 3]


# --- pin ------------------------------------------------------------------------------------


def test_the_solver_extra_pins_exactly_the_bound_version():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    assert project["optional-dependencies"]["solver"] == [
        f"z3-solver=={Z3_PINNED_VERSION}"
    ]
    assert not any("z3" in dep for dep in project["dependencies"])
    requirements = (ROOT / "requirements.txt").read_text()
    block = requirements.split(f"z3-solver=={Z3_PINNED_VERSION} \\\n", 1)
    assert len(block) == 2
    hashes = [
        line
        for line in block[1].splitlines()
        if line.strip().startswith("--hash=sha256:")
    ]
    # The binding's pin_rule: the artifacts the lock pins are the only ones that qualify.
    assert {h.strip().rstrip(" \\").removeprefix("--hash=") for h in hashes} == (
        Z3_PINNED_ARTIFACT_DIGESTS
    )


def test_the_solver_extra_is_installed_where_the_suite_runs():
    assert z3 is not None, (
        f"z3-solver=={Z3_PINNED_VERSION} must be installed (pip install -e '.[dev,solver]')"
    )


@needs_z3
def test_the_installed_artifact_is_shown_by_its_files_not_by_its_version(tmp_path):
    artifact = installed_artifact()
    assert artifact in Z3_PINNED_ARTIFACT_DIGESTS
    installed = Path(z3.__file__).parent
    copied = tmp_path / "same" / "z3"
    shutil.copytree(installed, copied)
    assert local_sat._artifact_of(copied) == artifact
    for name, change in (
        ("edited", lambda p: (p / "z3printer.py").write_bytes(b"# edited\n")),
        ("extra", lambda p: (p / "lib" / "extra.so").write_bytes(b"")),
        ("missing", lambda p: (p / "z3util.py").unlink()),
    ):
        other = tmp_path / name / "z3"
        shutil.copytree(installed, other, copy_function=os.link)
        if name == "edited":
            (other / "z3printer.py").unlink()
        change(other)
        assert local_sat._artifact_of(other) is None, name


def test_the_lane_record_states_what_its_evidence_holds():
    record = ROOT / "docs/campaigns/SCE-BEHAVIORAL-REALIZATION-01"
    evidence = json.loads(
        (record / "evidence/local_sat_runtime_qualification.json").read_text()
    )
    decided = evidence["probes"]["decides_qf_lia_bounded"]
    total = sum(decided["queries_by_enumerated_answer"].values())
    text = (record / "C2.md").read_text()
    assert f"| {total} answers, {len(decided['disagreements'])} disagreements" in text
    assert f"{decided['laws']} in the evidence run ({total} queries)" in text
    # The digests that identify an installed wheel, as recomputed from the wheels.
    assert {
        w["artifact_digest"]: w["package_contents_digest"]
        for w in evidence["provider"]["wheels"]
    } == {a: c for a, c in local_sat.Z3_PINNED_ARTIFACTS.items() if c is not None}


@needs_z3
def test_a_library_from_the_working_directory_is_not_the_installed_artifact(tmp_path):
    """z3 looks there before its own package, and nothing about the version string changes."""
    probe = (
        "from l9_semantic_compiler.engine import local_sat; "
        "print(local_sat.z3_module() is not None, local_sat.installed_artifact())"
    )

    def shown() -> list[str]:
        out = subprocess.run(
            [sys.executable, "-c", probe],
            capture_output=True,
            text=True,
            check=True,
            cwd=tmp_path,
        )
        return out.stdout.split()

    assert shown() == ["True", installed_artifact()]
    for library in (Path(z3.__file__).parent / "lib").iterdir():
        shutil.copy(library, tmp_path)
    assert shown() == ["True", "None"]


def test_the_core_compiler_never_imports_z3():
    probe = (
        "import sys; import l9_semantic_compiler.product.compiler; "
        "import l9_semantic_compiler.product.stage_validation; "
        "print('z3' in sys.modules)"
    )
    out = subprocess.run(
        [sys.executable, "-c", probe], capture_output=True, text=True, check=True
    )
    assert out.stdout.strip() == "False"


# --- solver core ----------------------------------------------------------------------------


@needs_z3
def test_qf_bool_lia_sat_and_unsat():
    assert check_satisfiable(z3, _consistent(z3)).status == SAT
    assert check_satisfiable(z3, _contradictory(z3)).status == UNSAT


@needs_z3
def test_results_are_deterministic():
    runs = {check_satisfiable(z3, _consistent(z3)).status for _ in range(5)}
    assert runs == {SAT}


@needs_z3
def test_resource_limit_yields_unknown_never_a_guess():
    # Pigeonhole: 9 integers in [0, 7] pairwise distinct is unsat but costly; a tiny rlimit
    # stops the search, and the outcome must be unknown with z3's own reason.
    xs = [z3.Int(f"p{i}") for i in range(9)]
    assertions = [z3.And(x >= 0, x <= 7) for x in xs] + [z3.Distinct(*xs)]
    outcome = check_satisfiable(z3, assertions, rlimit=1)
    assert outcome.status == SOLVER_UNKNOWN
    assert outcome.reason_unknown


# --- the admitted binding entry ---------------------------------------------------------------


def test_identity_and_admission_come_from_the_admitted_catalog_entry():
    binding = _admitted_binding()
    entry = authority.entry_of(authority.admitted_catalog())
    identity = binding.identity()
    assert binding.admitted and binding.binding_ref == authority.BINDING_REF
    assert identity["class"] == "validation"
    assert identity["entry_digest"] == digest(entry)
    assert identity["provider"] == {"version": "UNRESOLVED", "artifact_digest": None}
    assert identity["compiler_pin"]["version"] == Z3_PINNED_VERSION


def test_the_admitted_entry_is_not_qualified_and_says_what_is_missing():
    qualification = _admitted_binding().identity()["qualification"]
    assert qualification["status"] == "incompatible_until_resolved"
    assert qualification["owner"] == "Quantum-L9/.github"
    assert [(g["subject"], g["gap"]) for g in qualification["gaps"]] == [
        ("required_capabilities.decides_qf_lia_bounded", "capability_unknown"),
        (
            "required_capabilities.deterministic_for_identical_input_and_version",
            "capability_unknown",
        ),
        (
            "required_capabilities.reports_unknown_on_resource_limit",
            "capability_unknown",
        ),
        ("required_capabilities.returns_model_on_sat", "capability_unknown"),
        ("provider.version", "provider_version_unresolved"),
        ("provider.artifact_digest", "provider_artifact_digest_unresolved"),
    ]
    # The owner's own words: a vendor citation plus an executed runtime qualification.
    assert "vendor" in qualification["requires"][0]
    assert "runtime" in qualification["requires"][0]
    assert "artifact digest" in qualification["requires"][1]


def _capability(**fields):
    """One capability of the TEST-ONLY entry with *fields* changed; None removes one."""

    def change(entry):
        fact = entry["required_capabilities"]["returns_model_on_sat"]
        fact |= fields
        for field in [name for name, value in fields.items() if value is None]:
            del fact[field]

    return change


_CITED = {"url": "https://example.invalid/", "quote": "TEST-ONLY"}
_CAPABILITY_GAPS = {
    "capability_unknown": [_capability(status="unknown"), _capability(status=None)],
    "capability_not_provided": [_capability(status="not_provided")],
    "capability_without_vendor_fact_basis": [
        _capability(fact_basis=basis)
        for basis in (None, "none", "unknown", "", ["vendor_statement"])
    ]
    # An inferred fact states its inference.
    + [_capability(fact_basis="inference_from_vendor_statements")],
    "capability_without_vendor_citation": [
        _capability(citations=citations)
        for citations in (
            None,
            [],
            ["none"],
            "https://example.invalid/",
            [{}],
            [{**_CITED, "quote": " "}],
            [{**_CITED, "url": "none"}],
            [{**_CITED, "url": "http://example.invalid/"}],
            [_CITED, "none"],
        )
    ],
    "capability_without_executed_runtime_qualification": [
        _capability(runtime_qualification_obligation=recorded)
        for recorded in (None, ["executed"], {"status": "not_executed"})
    ],
    "capability_without_passing_runtime_qualification": [
        _capability(runtime_qualification_obligation={"status": "executed", **recorded})
        for recorded in (
            {},
            {"result": "failed"},
            {"result": "pass"},
            {"verdict": "fail"},
            {"verdict": True},
            {"verdict": "pass", "result": "failed"},
        )
    ],
}


def test_an_inferred_fact_that_states_its_inference_is_a_vendor_basis():
    """As ``l9.binding/provider/mongodb@1`` records ``snapshot_isolation``."""
    catalog = authority.unadmitted_qualified_catalog()
    _capability(fact_basis="inference_from_vendor_statements", inference="TEST-ONLY")(
        authority.entry_of(catalog)
    )
    assert LocalSATBinding.from_catalog(catalog, authority.laws_solver()).gaps() == []


@pytest.mark.parametrize(
    ("change", "gap", "reason"),
    [
        *[
            (change, gap, BINDING_CAPABILITY_UNKNOWN)
            for gap, changes in _CAPABILITY_GAPS.items()
            for change in changes
        ],
        (
            lambda e: e["provider"].update(version="UNRESOLVED"),
            "provider_version_unresolved",
            BINDING_PROVIDER_UNRESOLVED,
        ),
        (
            lambda e: e["provider"].update(version="5.4.0.0"),
            "provider_version_is_not_the_compiler_pin",
            BINDING_PROVIDER_UNRESOLVED,
        ),
        (
            lambda e: e["provider"].pop("artifact_digest"),
            "provider_artifact_digest_unresolved",
            BINDING_PROVIDER_UNRESOLVED,
        ),
        *[
            (
                lambda e, value=value: e["provider"].update(artifact_digest=value),
                "provider_artifact_digest_is_not_in_the_compiler_lock",
                BINDING_PROVIDER_UNRESOLVED,
            )
            for value in ("sha256:" + "0" * 64, ["sha256:" + "0" * 64])
        ],
        *[
            (
                lambda e, value=value: e["provider"].update(artifact_digest=value),
                "provider_artifact_is_not_shown_to_be_the_installed_solver",
                BINDING_PROVIDER_UNRESOLVED,
            )
            # Every other platform's wheel, and the source archive.
            for value in sorted(Z3_PINNED_ARTIFACT_DIGESTS - {installed_artifact()})
        ],
    ],
)
@needs_z3
def test_one_missing_fact_keeps_every_result_unknown(change, gap, reason):
    catalog = authority.unadmitted_qualified_catalog()
    assert LocalSATBinding.from_catalog(catalog, authority.laws_solver()).gaps() == []
    change(authority.entry_of(catalog))
    binding = LocalSATBinding.from_catalog(catalog, authority.laws_solver())
    assert [g["gap"] for g in binding.gaps()] == [gap]
    record = _judge(door_law(), binding)
    assert record["result"] == UNKNOWN
    assert record["unknown_reasons"] == [reason]
    assert {q["result"] for q in record["queries"]} == {UNKNOWN}


@pytest.mark.parametrize(
    ("change", "problem"),
    [
        (lambda e: e.update({"class": "provider"}), "class_is_not_validation"),
        (lambda e: e.update(family="SchemaBinding"), "family_is_not_LocalSATBinding"),
        (lambda e: e.update(stage="fixtures"), "stage_is_not_laws"),
        (
            lambda e: e.update(schema_ref="l9.schema/law-ir@2"),
            "schema_ref_is_not_l9.schema/law-ir@1",
        ),
        (
            lambda e: e["provider"]["semantic_ownership"].update(implied=True),
            "provider_claims_semantic_ownership",
        ),
        (
            lambda e: e["encoding"].update(result_mapping="SAT is PASS, UNSAT is FAIL"),
            "result_mapping_is_not_taken_by_reference",
        ),
        (
            lambda e: e["encoding"].update(
                result_narrowing=[{"from": "UNKNOWN", "to": "PASS"}]
            ),
            "encoding_declares_unrealized_result_narrowing",
        ),
        (
            lambda e: e["encoding"].update(lowering={"sat_means": "PASS"}),
            "restates_sat_means",
        ),
        (lambda e: e.update(rules=[]), "narrow_only_rule_is_missing"),
        (
            lambda e: e.update(required_capabilities={}),
            "no_required_capability_is_declared",
        ),
        (
            lambda e: e["required_capabilities"].pop("returns_model_on_sat"),
            "required_capability_is_not_declared:returns_model_on_sat",
        ),
        (
            lambda e: e.update(required_capabilities=["returns_model_on_sat"]),
            "no_required_capability_is_declared",
        ),
    ],
)
def test_an_entry_that_is_not_this_binding_is_refused(change, problem):
    catalog = authority.admitted_catalog()
    change(authority.entry_of(catalog))
    with pytest.raises(UnresolvedReference) as refused:
        LocalSATBinding.from_catalog(catalog, authority.laws_solver())
    assert refused.value.diagnostics["problems"] == [problem]


def test_two_entries_for_one_solver_are_refused_and_none_is_unadmitted():
    catalog = authority.admitted_catalog()
    catalog["bindings"].append(authority.entry_of(catalog))
    with pytest.raises(UnresolvedReference):
        LocalSATBinding.from_catalog(catalog, authority.laws_solver())
    assert not LocalSATBinding.from_catalog(
        {"bindings": []}, authority.laws_solver()
    ).admitted


# --- query verdicts and the law result (law_ir.schema.yaml#result_mapping) ----------------------


def test_the_same_raw_answer_means_opposite_things_for_witness_and_violation_queries():
    """The mapping this module had, sat -> pass and unsat -> fail for every query, is the
    schema's mapping only for the two witness kinds."""
    witness = {CONSISTENCY, INITIAL_CONSISTENCY}
    for kind in QUERY_PARAMETERS:
        sat = query_result(kind, SAT, unbounded_domain=False)
        unsat = query_result(kind, UNSAT, unbounded_domain=False)
        assert sat == ((PASS if kind in witness else FAIL), None)
        if kind == BOUNDED_REACHABILITY:
            assert unsat == (UNKNOWN, "bounded_k")
        else:
            assert unsat == ((FAIL if kind in witness else PASS), None)
        capped = query_result(kind, UNSAT, unbounded_domain=True)
        if kind not in witness and kind != BOUNDED_REACHABILITY:
            assert capped == (UNKNOWN, "within_declared_bounds")
        for nothing in (SOLVER_UNKNOWN, None):
            assert query_result(kind, nothing, unbounded_domain=False) == (
                UNKNOWN,
                None,
            )


@needs_z3
def test_a_law_passes_only_with_every_witness_and_no_ceiling():
    document = door_law()
    record = _judge(document)
    assert record["result"] == PASS
    assert record["evidence"]["pass_blockers"] == []

    def without(query_id):
        out = door_law()
        out["queries"] = [q for q in out["queries"] if q["id"] != query_id]
        return with_digest(out)

    def edited(change):
        out = door_law()
        change(out)
        return with_digest(out)

    blocked = {
        "initial_invariant_without_initial_consistency": without("q_init"),
        "proving_query_without_matching_consistency": without("q_cons"),
        "unresolved_entries_present": edited(
            lambda d: d["unresolved"].append(
                {
                    "id": "u_other",
                    "reason": "other_owner_law",
                    "locator": "elsewhere",
                    "statement": "Not modelled.",
                }
            )
        ),
        "obligation_without_proving_query": edited(
            lambda d: d["law"]["obligations"][1].update(realized_by=["query:q_cons"])
        ),
        "bounded_reachability_query_present": edited(
            lambda d: d["queries"].append(
                {
                    "id": "q_reach",
                    "kind": "bounded_reachability",
                    "transition": "door",
                    "invariants": ["opened_once"],
                    "k": 3,
                }
            )
        ),
    }
    for blocker, variant in blocked.items():
        record = _judge(variant)
        assert record["result"] == UNKNOWN, blocker
        assert record["unknown_reasons"] == [LAW_RESULT_CEILING]
        assert [b.split(":")[0] for b in record["evidence"]["pass_blockers"]] == [
            blocker
        ]


def _obligation(record, name):
    return next(
        o for o in record["evidence"]["solver_obligations"] if o["obligation"] == name
    )


def test_every_solver_obligation_of_the_schema_is_accounted_for():
    judged = {local_sat.SOURCE_OBLIGATION, local_sat.GUARD_OBLIGATION}
    by_construction = local_sat.OBLIGATIONS_HELD_BY_CONSTRUCTION
    assert judged | by_construction == set(SCHEMA["solver_obligations"])
    assert not judged & by_construction


@needs_z3
def test_a_law_whose_source_was_never_compared_does_not_pass():
    document = door_law()
    document["law"]["source"] |= {
        "artifact": "no/such/file.yaml",
        "digest": "sha256:" + "f" * 64,
    }
    record = _judge(with_digest(document))
    assert {q["result"] for q in record["queries"]} == {PASS}
    assert record["evidence"]["pass_blockers"] == []
    assert record["result"] == UNKNOWN
    assert record["unknown_reasons"] == [SOLVER_OBLIGATION_UNSATISFIED]
    source = _obligation(record, local_sat.SOURCE_OBLIGATION)
    assert (source["status"], source["finding"]) == (
        "undecided",
        "owner_artifact_not_supplied",
    )
    assert _judge(door_law(), artifacts={})["result"] == UNKNOWN


@needs_z3
@pytest.mark.parametrize(
    ("raw", "locator", "status", "finding"),
    [
        (DOOR_ARTIFACT, "laws[id=door]", "satisfied", None),
        (None, "laws[id=door]", "violated", "owner_artifact_missing_at_revision"),
        (
            DOOR_ARTIFACT.replace(b"at most once", b"twice"),
            "laws[id=door]",
            "violated",
            "source_digest_is_not_the_owner_records",
        ),
        (DOOR_ARTIFACT, "laws", "violated", "source_digest_is_not_the_owner_records"),
        *[
            (raw, locator, "violated", "owner_record_missing_at_revision")
            for raw, locator in (
                (DOOR_ARTIFACT, "laws[id=gate]"),
                (DOOR_ARTIFACT, "rules[id=door]"),
                (b"- id: door\n", "laws"),
                (b"laws: {id: door}\n", "laws[id=door]"),
            )
        ],
        *[
            (DOOR_ARTIFACT, locator, "undecided", "locator_form_not_supported")
            for locator in ("laws[0]", "$.laws", "laws[id=door].statement", "laws\n[")
        ],
        *[
            (raw, "laws[id=door]", "undecided", "owner_artifact_unreadable")
            for raw in (b"", b"laws: [", b"\xff", b"laws: !!timestamp x")
        ],
        # The loader refuses a document that contains itself (docs/adr/0018).
        (b"laws: &a [*a]\n", "laws", "undecided", "owner_artifact_unreadable"),
        (
            DOOR_ARTIFACT + b"- id: door\n",
            "laws[id=door]",
            "undecided",
            "locator_names_more_than_one_record",
        ),
        *[
            (raw, "laws", "undecided", "owner_record_has_no_semantic_digest")
            for raw in (
                b"laws: 2026-12-23\n",
                b"laws: {1: x}\n",
                b'laws: "\\ud800"\n',
            )
        ],
    ],
)
def test_the_source_digest_is_compared_with_the_owner_record(
    raw, locator, status, finding
):
    document = door_law()
    document["law"]["source"]["locator"] = locator
    record = _judge(with_digest(document), artifacts=door_artifacts(raw))
    source = _obligation(record, local_sat.SOURCE_OBLIGATION)
    assert (source["status"], source["finding"]) == (status, finding)
    assert record["result"] == (PASS if status == "satisfied" else UNKNOWN)
    if raw is not None:
        assert source["owner_artifact_digest"] == (
            "sha256:" + hashlib.sha256(raw).hexdigest()
        )


@needs_z3
def test_a_violated_law_fails_whatever_its_source():
    """``law_result``: FAIL if any query is FAIL."""
    weakened = authority.foundation("positive/state_fence_001.law_ir.yaml")
    record = _judge(weakened, artifacts={})
    assert record["result"] == FAIL
    source = _obligation(record, local_sat.SOURCE_OBLIGATION)
    assert source["status"] == "undecided"


@needs_z3
def test_a_guard_no_bounded_state_satisfies_is_named_and_the_law_does_not_pass():
    """Another branch still applies, so the law's consistency query cannot show the dead guard."""
    document = door_law()
    door = document["transitions"][0]
    dead = {**door["branches"][1], "id": "never"}
    dead["guard"] = {
        "op": "gt",
        "args": [{"var": "count", "at": "pre"}, {"const": 2}],
    }
    door["branches"].append(dead)
    record = _judge(with_digest(document))
    assert record["evidence"]["query_results"]["q_cons"] == PASS
    assert {q["result"] for q in record["queries"]} == {PASS}
    assert record["result"] == UNKNOWN
    assert record["unknown_reasons"] == [SOLVER_OBLIGATION_UNSATISFIED]
    guards = _obligation(record, local_sat.GUARD_OBLIGATION)
    assert guards["status"] == "violated"
    assert guards["guards_unsatisfiable_within_bounds"] == [
        "transition:door/branch:never"
    ]
    assert _obligation(_judge(door_law()), local_sat.GUARD_OBLIGATION) == {
        "obligation": local_sat.GUARD_OBLIGATION,
        "status": "satisfied",
        "finding": None,
        "guards_unsatisfiable_within_bounds": [],
        "guards_not_decided": [],
    }


@needs_z3
def test_an_obligation_a_later_schema_adds_keeps_the_law_unknown():
    schema = {**SCHEMA, "solver_obligations": [*SCHEMA["solver_obligations"], "new"]}
    record = judge_law(
        door_law(),
        schema,
        authority.laws_solver(),
        authority.unadmitted_qualified_binding(),
        z3,
        door_artifacts(),
    )
    assert record["result"] == UNKNOWN
    assert record["unknown_reasons"] == [SOLVER_OBLIGATION_UNSATISFIED]
    assert _obligation(record, "new")["finding"] == "not_realized_by_this_compiler"


@needs_z3
def test_a_vacuous_proof_fails_through_its_witness_query():
    document = door_law()
    document["initial"] = {
        "op": "and",
        "args": [document["initial"], {"var": "open"}],
    }
    record = _judge(with_digest(document))
    results = record["evidence"]["query_results"]
    assert (
        results["q_start"] == PASS
    )  # unsat, but only because there is no initial state
    assert results["q_init"] == FAIL
    assert record["result"] == FAIL


@needs_z3
def test_query_records_carry_the_validation_receipt_fields():
    document = door_law()
    record = _judge(document)
    for judged in (record, *record["queries"]):
        assert judged["receipt_family"] == "l9.receipt/validation@1"
        assert judged["candidate_digest"] == document["law_ir_digest"]
        assert judged["validator_or_solver_ref"] == "logic-sat/v1"
        assert judged["provider_binding_ref"] == authority.BINDING_REF
        assert judged["validator_or_solver_version"]["version"] == Z3_PINNED_VERSION
        assert judged["validation_profile_or_ruleset_digest"] == digest(SCHEMA)
        assert judged["evidence"]["declared_variables_digest"].startswith("sha256:")
    assert record["applicable_constraint_refs"] == ["o_once", "o_order"]
    assert sorted(q["applicable_constraint_refs"][0] for q in record["queries"]) == (
        sorted(q["id"] for q in document["queries"])
    )
    json.dumps(record)


@needs_z3
def test_resource_limits_are_unknown_never_a_verdict():
    starved = _judge(door_law(), authority.unadmitted_qualified_binding(rlimit=1))
    assert starved["result"] == UNKNOWN
    assert starved["unknown_reasons"] == [SOLVER_INCONCLUSIVE]
    undecided = [
        q for q in starved["queries"] if q["evidence"]["raw_answer"] == SOLVER_UNKNOWN
    ]
    assert undecided and all(
        q["result"] == UNKNOWN and q["evidence"]["solver_reason_unknown"]
        for q in undecided
    )
    document = door_law()
    document["queries"].append(
        {
            "id": "q_far",
            "kind": "bounded_reachability",
            "transition": "door",
            "invariants": ["opened_once"],
            "k": 10**12,
        }
    )
    far = _judge(with_digest(document))
    judged = next(
        q for q in far["queries"] if q["applicable_constraint_refs"] == ["q_far"]
    )
    assert (judged["result"], judged["evidence"]["raw_answer"]) == (UNKNOWN, None)
    assert judged["unknown_reasons"] == [SOLVER_INCONCLUSIVE]


# --- Stage 7 validator ----------------------------------------------------------------------


def _stage(binding, *documents, schema=SCHEMA, **options):
    return laws_validator(binding, lambda: schema, **options)(
        authority.laws_solver(),
        {"law_documents": list(documents), "law_owner_artifacts": door_artifacts()},
    )


def test_unadmitted_binding_judges_nothing():
    v = _stage(LocalSATBinding(), door_law())
    assert v.result == UNKNOWN
    assert v.unknown_reason == BINDING_UNADMITTED
    assert v.validator_or_solver_ref == authority.laws_solver().solver_ref


@needs_z3
def test_the_admitted_binding_records_raw_answers_and_stays_unknown():
    v = _stage(_admitted_binding(), door_law())
    assert (v.result, v.unknown_reason) == (UNKNOWN, BINDING_CAPABILITY_UNKNOWN)
    (law,) = v.evidence["laws"]
    raw = {
        q["applicable_constraint_refs"][0]: q["evidence"]["raw_answer"]
        for q in law["queries"]
    }
    assert raw == {
        "q_init": SAT,
        "q_cons": SAT,
        "q_start": UNSAT,
        "q_keep": UNSAT,
        "q_refine": UNSAT,
    }
    assert {q["result"] for q in law["queries"]} == {UNKNOWN}
    assert law["validator_or_solver_version"]["version"] == "UNRESOLVED"


@needs_z3
def test_a_violated_law_is_not_reported_as_failed_by_an_unqualified_binding():
    weakened = authority.foundation("positive/state_fence_001.law_ir.yaml")
    assert _stage(authority.unadmitted_qualified_binding(), weakened).result == FAIL
    assert _stage(_admitted_binding(), weakened).result == UNKNOWN


@pytest.mark.parametrize(
    "binding", [_admitted_binding(), authority.unadmitted_qualified_binding()]
)
def test_a_rejected_document_is_invalid_and_never_reaches_the_solver(
    binding, monkeypatch
):
    def never(*_args, **_kwargs):
        raise AssertionError("a rejected law IR was encoded")

    monkeypatch.setattr(local_sat, "LawEncoder", never)
    document = door_law()
    document["queries"][0]["verdict"] = "PASS"
    v = _stage(binding, with_digest(document))
    assert (v.result, v.unknown_reason) == (INVALID, None)
    (law,) = v.evidence["laws"]
    assert law["queries"] == []
    assert law["evidence"]["violations"][0]["rule"] == (
        "every_mapping_carries_only_the_fields_this_schema_declares_for_it"
    )
    assert _stage(binding, {}).result == INVALID


def test_a_number_too_long_to_write_is_invalid_through_the_stage(monkeypatch):
    lock = _lock(monkeypatch, *STAGE_CATALOGS, "binding_catalog.yaml", LAW_IR_SCHEMA)
    document = door_law()
    document["variables"][0]["bounds"]["max"] = yaml.safe_load("0x" + "f" * 5000)
    v = judge_product_build(
        registry_from_lock(lock, ROOT),
        gate={},
        conformance_record={},
        law_documents=[document],
    )[CANONICAL_STAGE_IDS.index("laws")]
    assert (v.result, v.unknown_reason) == (INVALID, None)
    assert v.evidence["laws"][0]["evidence"]["violations"] == [
        {
            "rule": "structural",
            "location": "$",
            "detail": "$.variables[0].bounds.max: an integer has more than 4300 digits",
        }
    ]


@needs_z3
def test_a_model_value_too_long_to_convert_is_kept_as_text():
    """An observation has no bound, so an accepted law can observe a longer integer than it holds."""
    document = json.loads(json.dumps(door_law()))
    document["variables"].append(
        {
            "name": "seen",
            "sort": "int",
            "role": "observation",
            "bounds": {"min": 0, "max": 1},
        }
    )
    factor = 10**4000
    value = {"op": "scale", "k": -factor, "args": [{"const": factor}]}
    for transition in document["transitions"]:
        for branch in [*transition["branches"], transition["otherwise"]]:
            branch["observations"].append(
                {"order": 2, "target": "seen", "value": value}
            )
    record = _judge(with_digest(document))
    assert record["result"] == PASS
    step = next(
        q["evidence"]["model"]
        for q in record["queries"]
        if q["applicable_constraint_refs"] == ["q_cons"]
    )
    assert step["observations"]["seen"] == "-1" + "0" * 8000
    json.dumps(record)


@pytest.mark.parametrize(
    "declared",
    [
        pytest.param(10**5000, id="long_integer"),
        "\ud800",
        "sha256:0",
        [1],
        None,
    ],
)
def test_only_a_digest_is_recorded_as_the_candidate_digest(declared):
    record = _judge({**door_law(), "law_ir_digest": declared})
    assert (record["result"], record["candidate_digest"]) == (INVALID, None)
    json.dumps(record)


def test_missing_solver_is_unknown():
    qualified = authority.unadmitted_qualified_binding()
    v = _stage(qualified, door_law(), z3_loader=lambda: None)
    assert (v.result, v.unknown_reason) == (UNKNOWN, SOLVER_UNREGISTERED)
    (law,) = v.evidence["laws"]
    assert {q["evidence"]["raw_answer"] for q in law["queries"]} == {None}


def test_missing_inputs_are_named():
    def not_read():
        raise AssertionError("the law-ir schema was read with no law to check")

    nothing = laws_validator(_admitted_binding(), not_read)(authority.laws_solver(), {})
    assert nothing.unknown_reason == INPUTS_UNRESOLVED
    assert nothing.evidence["detail"] == (
        "no l9.law-ir/v1 document is supplied to this stage"
    )
    unpinned = _stage(_admitted_binding(), door_law(), schema=None)
    assert unpinned.unknown_reason == INPUTS_UNRESOLVED
    assert "l9.schema/law-ir@1" in unpinned.evidence["detail"]


@needs_z3
def test_the_stage_takes_its_most_severe_law():
    binding = authority.unadmitted_qualified_binding()
    passing = door_law()
    failing = authority.foundation("positive/state_fence_001.law_ir.yaml")
    capped = authority.foundation("positive/l9_revision_001.law_ir.yaml")
    assert _stage(binding, passing).result == PASS
    assert _stage(binding, passing, capped).unknown_reason == LAW_RESULT_CEILING
    assert _stage(binding, passing, capped, failing).result == FAIL
    assert _stage(binding, failing, {}).result == INVALID


def test_binding_realizes_only_a_satisfiability_solver():
    ports = resolve_solver_profile(*_docs()).for_stage("ports")
    with pytest.raises(InvalidRequest):
        laws_validator(_admitted_binding(), lambda: SCHEMA)(
            ports, {"law_documents": [door_law()]}
        )


# --- registry ---------------------------------------------------------------------------------


def test_stage_7_registers_only_under_the_profile_solver_and_only_when_supplied():
    profiles, catalog = _docs()
    laws_ref = authority.laws_solver().solver_ref
    assert laws_ref not in build_registry(profiles, catalog).registered()
    registry = build_registry(profiles, catalog, local_sat=LocalSATBinding())
    assert laws_ref in registry.registered()
    v = registry.judge("laws", {"law_documents": [door_law()]})
    assert v.validator_or_solver_ref == laws_ref
    assert v.unknown_reason == BINDING_UNADMITTED


def _source(path):
    raw = path.read_bytes()
    return {
        "path": str(path),
        "source_revision": SOLVER_PROFILE_AUTHORITY_REVISION,
        "blob_sha": hashlib.sha1(
            b"blob %d\0" % len(raw) + raw, usedforsecurity=False
        ).hexdigest(),
        "sha256": hashlib.sha256(raw).hexdigest(),
        "semantic_digest": digest(yaml.safe_load(raw)),
    }


def _lock(monkeypatch, *names):
    """A lock carrying the named Foundation sources at the admitted revision, by exact bytes."""
    schema = authority.FOUNDATION / "semantics" / LAW_IR_SCHEMA
    monkeypatch.setitem(
        compiler_module._CANONICAL_CATALOG_PINS,
        LAW_IR_SCHEMA,
        (
            "l9.schema/law-ir@1",
            authority.BLOBS[f"semantics/{LAW_IR_SCHEMA}"],
            digest(SCHEMA),
        ),
    )
    paths = {
        COMPILATION_PROFILES: FIXTURES / COMPILATION_PROFILES,
        SOLVER_CATALOG: FIXTURES / SOLVER_CATALOG,
        "binding_catalog.yaml": authority.ADMITTED_BINDING_CATALOG,
        LAW_IR_SCHEMA: schema,
    }
    sources = {name: _source(paths[name]) for name in names}
    return {"authority": {"current_global_sources": sources}}


STAGE_CATALOGS = (COMPILATION_PROFILES, SOLVER_CATALOG)


def test_the_lock_supplies_the_binding_and_a_product_without_laws_stays_unknown(
    monkeypatch,
):
    lock = _lock(monkeypatch, *STAGE_CATALOGS, "binding_catalog.yaml", LAW_IR_SCHEMA)
    registry = registry_from_lock(lock, ROOT)
    verdicts = judge_product_build(registry, gate={}, conformance_record={})
    assert [v.stage_id for v in verdicts] == list(CANONICAL_STAGE_IDS)
    laws = verdicts[CANONICAL_STAGE_IDS.index("laws")]
    assert (laws.result, laws.unknown_reason) == (UNKNOWN, INPUTS_UNRESOLVED)
    assert laws.evidence["binding"]["binding_ref"] == authority.BINDING_REF
    assert laws.evidence["binding"]["qualification"]["status"] == (
        "incompatible_until_resolved"
    )


@needs_z3
def test_no_lock_makes_production_take_a_qualified_binding(monkeypatch, tmp_path):
    names = (*STAGE_CATALOGS, "binding_catalog.yaml", LAW_IR_SCHEMA)

    def judged(lock):
        return judge_product_build(
            registry_from_lock(lock, ROOT),
            gate={},
            conformance_record={},
            law_documents=[door_law()],
        )[CANONICAL_STAGE_IDS.index("laws")]

    lock = _lock(monkeypatch, *names)
    v = judged(lock)
    assert (v.result, v.unknown_reason) == (UNKNOWN, BINDING_CAPABILITY_UNKNOWN)
    # The TEST-ONLY catalog, locked under its own true coordinates, is not the compiler's pin.
    qualified = tmp_path / "binding_catalog.yaml"
    qualified.write_text(yaml.safe_dump(authority.unadmitted_qualified_catalog()))
    lock["authority"]["current_global_sources"]["binding_catalog.yaml"] = _source(
        qualified
    )
    assert judged(lock).unknown_reason == SOLVER_UNREGISTERED


def test_the_product_build_judge_hands_the_owner_artifacts_to_the_stage(monkeypatch):
    lock = _lock(monkeypatch, *STAGE_CATALOGS, "binding_catalog.yaml", LAW_IR_SCHEMA)
    for artifacts, status in ((None, "undecided"), (door_artifacts(), "satisfied")):
        v = judge_product_build(
            registry_from_lock(lock, ROOT),
            gate={},
            conformance_record={},
            law_documents=[door_law()],
            law_owner_artifacts=artifacts,
        )[CANONICAL_STAGE_IDS.index("laws")]
        assert (v.result, v.unknown_reason) == (UNKNOWN, BINDING_CAPABILITY_UNKNOWN)
        (law,) = v.evidence["laws"]
        source = _obligation(law, local_sat.SOURCE_OBLIGATION)
        assert source["status"] == status


def test_a_lock_without_the_law_sources_says_so(monkeypatch):
    laws = CANONICAL_STAGE_IDS.index("laws")
    for names, reason in (
        (STAGE_CATALOGS, SOLVER_UNREGISTERED),
        ((*STAGE_CATALOGS, "binding_catalog.yaml"), INPUTS_UNRESOLVED),
    ):
        v = judge_product_build(
            registry_from_lock(_lock(monkeypatch, *names), ROOT),
            gate={},
            conformance_record={},
            law_documents=[door_law()],
        )[laws]
        assert (v.result, v.unknown_reason) == (UNKNOWN, reason)


def test_binding_module_names_no_solver_id():
    source = Path(local_sat.__file__).read_text()
    catalog = _docs()[1]
    assert not any(s["id"] in source for s in catalog["solvers"])
