"""The rehearsal's ``product_gate`` stage, pinned in both directions (SCE-REL REHEARSAL-GATE-PIN).

Spec: ``docs/campaigns/SCE-REL/REHEARSAL-GATE-PIN.spec.md``. Commit 9294e4e made the stage report
the pre-build gate only: ``repository_structure_realized`` is judged after the build (W2-3), so a
pending realization check must not turn a passing pre-build gate into a failed stage, and any other
failing check must still fail the stage, as its own ``product_gate`` refusal, before any later stage.

The rehearsal runs on the l9-state specimen ``tests/test_rehearsal_state.py`` uses. Only the gate is
varied: ``compile_product`` inside the rehearsal module is wrapped so the real build carries the
chosen gate values, with ``resolved`` and ``unresolved`` recomputed exactly as the compiler derives
them (``resolved = not failed_checks``, product/compiler.py). The inputs are therefore builds the
compiler can produce, never a gate that contradicts its own ``resolved`` flag.
"""

from __future__ import annotations

import dataclasses

import pytest
from test_rehearsal_state import SPECIMEN, _rehearse

from l9_semantic_compiler.passes.conformance import (
    POST_BUILD_GATES,
    REPOSITORY_STRUCTURE_REALIZED,
)
from l9_semantic_compiler.product import rehearsal
from l9_semantic_compiler.product.rehearsal import REHEARSAL_FAILED

GATE_PREFIX = "resolved_manifest_gate:"


def _with_gate(build, overrides):
    """The build as the compiler would emit it had these gate checks come out this way."""
    gate = {**build.product_manifest["resolved_manifest_gate"], **overrides}
    failed = sorted(name for name, passed in gate.items() if not passed)
    unresolved = tuple(
        u for u in build.unresolved if not str(u).startswith(GATE_PREFIX)
    ) + tuple(GATE_PREFIX + name for name in failed)
    manifest = {
        **build.product_manifest,
        "resolved_manifest_gate": gate,
        "unresolved": list(unresolved),
    }
    return dataclasses.replace(
        build, product_manifest=manifest, resolved=not failed, unresolved=unresolved
    )


@pytest.fixture
def rehearse_with_gate(tmp_path_factory, monkeypatch):
    """Rehearse the specimen with gate overrides chosen from the real gate; return the record and
    the build the wrapped ``compile_product`` emitted."""

    def run(choose):
        real = rehearsal.compile_product
        emitted = []

        def compile_product(**kwargs):
            build = real(**kwargs)
            gate = build.product_manifest["resolved_manifest_gate"]
            # Premise: the unmodified specimen passes every pre-build check (its declared roots are
            # not realized in the rehearsal copy), so only the overrides decide the pre-build gate.
            assert gate and all(
                passed
                for name, passed in gate.items()
                if name != REPOSITORY_STRUCTURE_REALIZED
            )
            overrides = choose(sorted(gate))
            assert set(overrides) <= set(gate)
            emitted.append(_with_gate(build, overrides))
            return emitted[-1]

        monkeypatch.setattr(rehearsal, "compile_product", compile_product)
        record = _rehearse(tmp_path_factory, SPECIMEN)
        assert len(emitted) == 1
        return record, emitted[0]

    return run


def _gate_refusals(record):
    return [r for r in record["refusals"] if r["stage"] == "product_gate"]


def _first_pre_build_check(names):
    """A real check of the emitted gate that is judged before the build (not a post-build gate)."""
    return next(name for name in names if name not in POST_BUILD_GATES)


def test_passing_pre_build_gate_is_its_own_passed_stage(rehearse_with_gate):
    record, build = rehearse_with_gate(
        lambda names: {REPOSITORY_STRUCTURE_REALIZED: False}
    )

    # The raw build flag is false: realization is still pending after the build.
    assert build.resolved is False
    assert build.unresolved == (GATE_PREFIX + REPOSITORY_STRUCTURE_REALIZED,)
    # The stage reports the pre-build gate, which passes, and refuses nothing.
    assert next(iter(record["stages"])) == "product_gate"
    assert record["stages"]["product_gate"] == {"resolved": True}
    assert _gate_refusals(record) == []


def test_failing_pre_build_gate_is_reported_failed_first_and_apart(rehearse_with_gate):
    chosen = []

    def choose(names):
        chosen.append(_first_pre_build_check(names))
        # Realization stays pending, as in the specimen, so both kinds of check fail together.
        return {chosen[0]: False, REPOSITORY_STRUCTURE_REALIZED: False}

    record, build = rehearse_with_gate(choose)
    check = chosen[0]

    assert build.resolved is False
    # The stage reports the failing pre-build gate as failed ...
    assert record["stages"]["product_gate"] == {"resolved": False}
    # ... as its own stage, the first one, ahead of every later stage ...
    assert next(iter(record["stages"])) == "product_gate"
    # ... with exactly one product_gate refusal naming the failing check, and never the post-build
    # realization check, ahead of every later stage's refusal.
    refusal = rehearsal._refusal(
        "product_gate", "resolved_manifest_gate_failed", check, "gate check is false"
    )
    assert _gate_refusals(record) == [refusal]
    assert record["refusals"][0] == refusal
    # The failing gate keeps the rehearsal from passing or reaching the conformance stages.
    assert record["status"] == REHEARSAL_FAILED
    assert "execution" not in record["stages"]
    assert "conformance_ir" not in record["artifacts"]
    assert "suite" not in record["artifacts"]
