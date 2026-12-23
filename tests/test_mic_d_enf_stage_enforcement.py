"""MI-ACTIVATION-CLOSURE MIC-D-ENF (gap G-D): mandatory stage outcomes control resolution.

Decision Q-MIC1 (master CTO, 2026-12-16):

- a mandatory Stage 7 FAIL blocks ``resolved``;
- a mandatory Stage 7 UNKNOWN is recorded as not qualified and leaves ``resolved`` unchanged;
- unknown is never PASS, and it never fails every build while the binding is unadmitted.

Stage verdicts here are synthetic: this lane owns the plumbing, not the Stage 7 encoder. The profile
is the byte-pinned copy of ``Quantum-L9/.github`` ``semantics/compilation_profiles.yaml`` (its pins
are checked in ``test_mi_activation_lane_a.py``).
"""

from __future__ import annotations

import copy
from pathlib import Path

import pytest
import yaml

from l9_semantic_compiler.engine.solver_profile import (
    BINDING_UNADMITTED,
    COMPILATION_PROFILES,
    FAIL,
    INVALID,
    PASS,
    PRODUCT_BUILD_PROFILE,
    SOLVER_CATALOG,
    SOLVER_UNREGISTERED,
    UNKNOWN,
    SolverProfile,
    StageVerdict,
    resolve_solver_profile,
    unknown_verdict,
    verdict,
)
from l9_semantic_compiler.product import compiler as compiler_module
from l9_semantic_compiler.product.stage_validation import (
    CANONICAL_STAGE_IDS,
    STAGE_FAILURE_PREFIX,
    resolve_stage_outcomes,
)

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures" / "solver_profile"


def _docs() -> tuple[dict, dict]:
    return (
        yaml.safe_load((FIXTURES / COMPILATION_PROFILES).read_text()),
        yaml.safe_load((FIXTURES / SOLVER_CATALOG).read_text()),
    )


def _profile(*, not_required: tuple[str, ...] = ()) -> SolverProfile:
    profiles, catalog = _docs()
    profiles = copy.deepcopy(profiles)
    entry = next(p for p in profiles["profiles"] if p["id"] == PRODUCT_BUILD_PROFILE)
    for stage in entry["stages"]:
        if stage["id"] in not_required:
            stage["validation"]["required"] = False
    return resolve_solver_profile(profiles, catalog)


def _verdicts(
    profile: SolverProfile, overrides: dict[str, StageVerdict] | None = None
) -> tuple[StageVerdict, ...]:
    overrides = overrides or {}
    return tuple(overrides.get(s.stage_id) or verdict(s, PASS) for s in profile.stages)


def _laws(profile: SolverProfile, result: str, reason: str | None = None):
    solver = profile.for_stage("laws")
    if result == UNKNOWN:
        return unknown_verdict(solver, reason or SOLVER_UNREGISTERED)
    return verdict(solver, result, {"sat_result": "unsat"})


# --- the admitted profile decides what is mandatory ---------------------------------------------


def test_mandatory_stages_are_read_from_the_admitted_profile():
    profiles, _ = _docs()
    entry = next(p for p in profiles["profiles"] if p["id"] == PRODUCT_BUILD_PROFILE)
    declared = [
        s["id"] for s in entry["stages"] if s["validation"].get("required") is True
    ]
    resolution = resolve_stage_outcomes(_profile(), ())
    assert list(resolution.mandatory) == declared
    assert "laws" in resolution.mandatory


# --- fail blocks ---------------------------------------------------------------------------------


@pytest.mark.parametrize("result", [FAIL, INVALID])
def test_a_violated_mandatory_stage_7_law_blocks_and_is_named(result):
    profile = _profile()
    resolution = resolve_stage_outcomes(
        profile, _verdicts(profile, {"laws": _laws(profile, result)})
    )
    assert resolution.blocking == ("laws",)
    assert resolution.failure_names == (f"{STAGE_FAILURE_PREFIX}laws",)
    assert not resolution.qualified
    assert resolution.record()["not_qualified"] == [
        {"stage_id": "laws", "result": result, "unknown_reason": None}
    ]


def test_a_stage_failure_a_failed_gate_check_already_names_is_not_named_twice():
    profile = _profile()
    solver = profile.for_stage("ports")
    failed = verdict(
        solver,
        FAIL,
        {"failed_checks": ["required_ports_resolved"], "checks": {}},
    )
    resolution = resolve_stage_outcomes(
        profile,
        _verdicts(profile, {"ports": failed}),
        failed_checks=("required_ports_resolved",),
    )
    assert resolution.blocking == ("ports",)
    assert resolution.newly_named == ()
    # Without that failed gate check, the same stage failure is named.
    unnamed = resolve_stage_outcomes(profile, _verdicts(profile, {"ports": failed}))
    assert unnamed.newly_named == ("ports",)


# --- unknown is not pass -------------------------------------------------------------------------


@pytest.mark.parametrize("reason", [SOLVER_UNREGISTERED, BINDING_UNADMITTED])
def test_a_mandatory_stage_7_unknown_is_not_qualified_and_does_not_block(reason):
    profile = _profile()
    resolution = resolve_stage_outcomes(
        profile, _verdicts(profile, {"laws": _laws(profile, UNKNOWN, reason)})
    )
    assert resolution.blocking == ()
    assert resolution.failure_names == ()
    assert not resolution.qualified
    assert resolution.record()["not_qualified"] == [
        {"stage_id": "laws", "result": UNKNOWN, "unknown_reason": reason}
    ]


def test_unknown_is_never_counted_as_pass():
    profile = _profile()
    all_pass = resolve_stage_outcomes(profile, _verdicts(profile))
    assert all_pass.qualified
    for stage in profile.stages:
        one_unknown = resolve_stage_outcomes(
            profile,
            _verdicts(
                profile, {stage.stage_id: unknown_verdict(stage, SOLVER_UNREGISTERED)}
            ),
        )
        assert not one_unknown.qualified, stage.stage_id
        assert [e["stage_id"] for e in one_unknown.not_qualified] == [stage.stage_id]


def test_a_mandatory_stage_without_a_verdict_is_unknown_never_pass():
    profile = _profile()
    verdicts = tuple(v for v in _verdicts(profile) if v.stage_id != "laws")
    resolution = resolve_stage_outcomes(profile, verdicts)
    assert not resolution.qualified
    assert resolution.not_qualified[0]["stage_id"] == "laws"
    assert resolution.not_qualified[0]["result"] == UNKNOWN


def test_an_unresolved_profile_qualifies_nothing_and_blocks_nothing():
    resolution = resolve_stage_outcomes(None, ())
    assert not resolution.qualified
    assert resolution.blocking == ()
    assert resolution.record()["profile_resolved"] is False


# --- a non-mandatory stage does not block -------------------------------------------------------


def test_a_non_mandatory_stage_does_not_block_or_count_toward_qualification():
    profile = _profile(not_required=("laws",))
    assert "laws" not in resolve_stage_outcomes(profile, ()).mandatory
    resolution = resolve_stage_outcomes(
        profile, _verdicts(profile, {"laws": _laws(profile, FAIL)})
    )
    assert resolution.blocking == ()
    assert resolution.failure_names == ()
    assert resolution.qualified


# --- compile_product wiring ----------------------------------------------------------------------


def _build_with_laws(monkeypatch, laws_result: str | None):
    """compile_product with every stage verdict synthetic; *laws_result* None keeps stage 7 real."""
    profile = _profile()
    real_judge = compiler_module.judge_product_build

    def synthetic(registry, **kwargs):
        verdicts = {v.stage_id: v for v in real_judge(registry, **kwargs)}
        if laws_result is not None:
            verdicts["laws"] = _laws(profile, laws_result)
        return tuple(verdicts[s] for s in CANONICAL_STAGE_IDS if s in verdicts)

    monkeypatch.setattr(compiler_module, "profile_from_lock", lambda *a: profile)
    monkeypatch.setattr(compiler_module, "judge_product_build", synthetic)
    return compiler_module.compile_product()


def test_compile_product_stage_7_fail_blocks_resolved(monkeypatch):
    baseline = _build_with_laws(monkeypatch, UNKNOWN)
    failed = _build_with_laws(monkeypatch, FAIL)
    assert failed.resolved is False
    name = f"{STAGE_FAILURE_PREFIX}laws"
    assert name in failed.unresolved
    assert name in failed.product_manifest["unresolved"]
    assert name not in baseline.unresolved
    # The lock pins the stage profile (docs/adr/0015), so the other stages carry real verdicts and a
    # checkout whose own realization gate fails blocks at product_manifest in both builds. Stage 7
    # adds exactly itself.
    assert set(failed.stage_qualification["blocking_stages"]) == {
        *baseline.stage_qualification["blocking_stages"],
        "laws",
    }
    assert "laws" not in baseline.stage_qualification["blocking_stages"]
    assert failed.stage_qualification["qualified"] is False


def test_compile_product_stage_7_unknown_leaves_resolved_and_digest_unchanged(
    monkeypatch,
):
    default = compiler_module.compile_product()
    unknown = _build_with_laws(monkeypatch, UNKNOWN)
    assert unknown.resolved == default.resolved
    assert (
        unknown.product_manifest["manifest_digest"]
        == default.product_manifest["manifest_digest"]
    )
    assert unknown.stage_qualification["qualified"] is False
    laws = next(
        e
        for e in unknown.stage_qualification["not_qualified"]
        if e["stage_id"] == "laws"
    )
    assert laws == {
        "stage_id": "laws",
        "result": UNKNOWN,
        "unknown_reason": SOLVER_UNREGISTERED,
    }


def test_default_build_carries_no_stage_failure_and_keeps_qualification_beside_the_manifest():
    build = compiler_module.compile_product()
    assert not any(str(u).startswith(STAGE_FAILURE_PREFIX) for u in build.unresolved)
    assert "stage_qualification" not in build.product_manifest
    assert build.stage_qualification["qualified"] is False
