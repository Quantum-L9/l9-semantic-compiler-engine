"""W2-3: birth does not need realized roots; realization is judged after the build and birth.

Lane W2-3 (campaign scu-2026-12), CAND-A REQ-SEM-W Q3. Spec:
``docs/campaigns/scu-2026-12/W2-3.spec.md``.

``repository_structure_realized`` is in ``POST_BUILD_GATES``. Like the Stage 8/12 gates (F1-1,
#128) it keeps ``resolved`` false and blocks ``final_conformance`` and ``product_admission``, but
it does not refuse the build. Birth produces the repository whose declared roots it realizes, so
the birth closure (``product/rehearsal.py`` product_gate stage) and birth readiness
(``passes/birth_ready.py``) set aside this one gate. Every other failing gate still refuses them.
"""

from __future__ import annotations

import json

import pytest
import yaml
from test_birth_closure import REVISION, _state

from l9_semantic_compiler.passes.birth_ready import verify_birth_ready
from l9_semantic_compiler.passes.conformance import (
    CONFORMANCE_IR_VALID,
    FIXTURE_IR_VALID,
    POST_BUILD_GATES,
    REPOSITORY_STRUCTURE_REALIZED,
)
from l9_semantic_compiler.passes.implementation import (
    manifest_gate_failures,
    post_build_gate_failures,
)
from l9_semantic_compiler.product.birth_closure import (
    BirthClosureRefused,
    compile_birth_closure,
)
from l9_semantic_compiler.product.compiler import (
    compile_product,
    declared_root_failures,
)

GATE_ENTRY = f"resolved_manifest_gate:{REPOSITORY_STRUCTURE_REALIZED}"


def test_the_realization_gate_is_a_post_build_gate() -> None:
    assert POST_BUILD_GATES == {
        FIXTURE_IR_VALID,
        CONFORMANCE_IR_VALID,
        REPOSITORY_STRUCTURE_REALIZED,
    }


def _manifest(**gates: bool) -> dict:
    gate = {"capability_closure_resolved": True, **gates}
    return {
        "resolved_manifest_gate": gate,
        "unresolved": [
            f"resolved_manifest_gate:{k}" for k, passed in gate.items() if not passed
        ],
    }


def test_an_unrealized_root_does_not_refuse_the_build_but_blocks_acceptance() -> None:
    manifest = _manifest(**{REPOSITORY_STRUCTURE_REALIZED: False})
    assert manifest_gate_failures(manifest, resolved=False) == []
    assert post_build_gate_failures(manifest, False, "final_conformance") == [
        REPOSITORY_STRUCTURE_REALIZED
    ]
    assert REPOSITORY_STRUCTURE_REALIZED in post_build_gate_failures(
        manifest, False, "product_admission"
    )
    assert "manifest_not_resolved" in post_build_gate_failures(
        manifest, False, "product_admission"
    )


def test_any_other_failing_gate_still_refuses_the_build() -> None:
    manifest = _manifest(
        **{REPOSITORY_STRUCTURE_REALIZED: False, "capability_closure_resolved": False}
    )
    assert "capability_closure_resolved" in manifest_gate_failures(
        manifest, resolved=False
    )


def test_resolved_beside_a_failing_realization_gate_is_a_contradiction() -> None:
    manifest = _manifest(**{REPOSITORY_STRUCTURE_REALIZED: False})
    assert "product_build_resolved_contradiction" in manifest_gate_failures(
        manifest, resolved=True
    )


@pytest.fixture(scope="module")
def unrealized_state(tmp_path_factory):
    """The A10 State specimen: its declared ``tests/`` root is created empty."""
    args = _state(tmp_path_factory.mktemp("w23"))
    repository = yaml.safe_load(args["repository_path"].read_text())
    product = compile_product(
        topology_path=args["topology_path"],
        repository_path=args["repository_path"],
        workflow_path=args["workflow_path"],
        authority_lock_path=args["authority_lock_path"],
    )
    return args, repository, product


def test_the_specimen_is_unresolved_only_because_tests_is_unrealized(unrealized_state):
    args, repository, product = unrealized_state
    root = args["repository_path"].parent
    # contracts/ and src/ are real, hand-written State sources no receipt attests (c2);
    # tests/ is empty.
    assert declared_root_failures(repository, root) == [
        "unprovenanced_root:contracts/",
        "unprovenanced_root:src/",
        "empty_root:tests/",
    ]
    assert product.resolved is False
    gate = product.product_manifest["resolved_manifest_gate"]
    assert {k for k, passed in gate.items() if passed is not True} == {
        REPOSITORY_STRUCTURE_REALIZED
    }
    assert product.product_manifest["unresolved"] == [GATE_ENTRY]


def test_birth_closure_is_built_before_realization(unrealized_state):
    args, _, product = unrealized_state
    build = compile_birth_closure(source_revision=REVISION, **args)
    closure = json.loads(build.files["closure.json"])
    assert closure["source_revision"] == REVISION
    # Realization is still owed: acceptance of the born product stays refused on it.
    assert post_build_gate_failures(
        product.product_manifest, product.resolved, "final_conformance"
    ) == [REPOSITORY_STRUCTURE_REALIZED]


def test_birth_closure_still_refuses_on_any_other_failing_gate(tmp_path):
    args = _state(tmp_path)
    topology = yaml.safe_load(args["topology_path"].read_text())
    topology["capabilities"]["provides"][0]["capability_ref"] = (
        "l9.state.capability/none"
    )
    raw = yaml.safe_dump(topology, sort_keys=False).encode()
    args["topology_path"].write_bytes(raw)
    with pytest.raises(BirthClosureRefused) as refused:
        compile_birth_closure(source_revision=REVISION, **args)
    codes = {r["code"] for r in refused.value.diagnostics["refusals"]}
    assert "resolved_manifest_gate_failed" in codes


def test_birth_readiness_sets_aside_only_the_realization_gap() -> None:
    gaps = [GATE_ENTRY, "resolved_manifest_gate:capability_closure_resolved"]
    verdict = verify_birth_ready(
        _NoNode(), topology={}, product_manifest={"unresolved": gaps}, files={}
    )
    fields = {
        m["field"]
        for m in verdict["missing"]
        if m["obligation"] == "product.unresolved"
    }
    assert fields == {"resolved_manifest_gate:capability_closure_resolved"}


class _NoNode:
    """A node build with no manifest or plan: only the product gaps are judged here."""

    manifest: dict = {}
    receipt: dict = {}

    class plan:  # noqa: N801 - mirrors NodeBuild.plan
        artifacts: tuple = ()
