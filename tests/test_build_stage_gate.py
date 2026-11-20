"""Building is not admitting.

A ProductManifest is `resolved` only when every gate passes and no material unknown remains.
That is the admission rule and it does not move. But a build is a narrower question: can the
artifact be produced, and will it then say what it does not claim? Before this, any material
unknown refused `node-build`, including unknowns whose own `blocks` named only later stages --
which made an unknown that blocks `node_build` impossible to retire, because the only evidence
that retires it is a node build.
"""

from __future__ import annotations

from l9_semantic_compiler.passes.implementation import manifest_gate_failures

GATE_WITH_UNKNOWNS = {
    "product_kind_resolved": True,
    "repository_structure_realized": True,
    "unresolved_hard_semantic_gaps_empty": False,
}


def _manifest(records, *, gate=None, unresolved=("product-topology: {'id': 'X'}",)):
    return {
        "resolved_manifest_gate": GATE_WITH_UNKNOWNS if gate is None else gate,
        "unresolved": list(unresolved),
        "unresolved_unknowns": records,
    }


def test_an_unknown_that_blocks_only_a_later_stage_does_not_block_the_build():
    manifest = _manifest(
        [
            {
                "id": "CTR_FINAL_CONFORMANCE",
                "source": "product-topology",
                "blocks": ["final_conformance", "product_admission"],
            }
        ]
    )
    assert manifest_gate_failures(manifest, resolved=False) == []


def test_an_unknown_that_names_no_stage_blocks_no_build():
    manifest = _manifest(
        [{"id": "CTR_CANDIDATE_REPO", "source": "repository-spec", "blocks": []}]
    )
    assert manifest_gate_failures(manifest, resolved=False) == []


def test_an_unknown_that_blocks_node_build_refuses_and_names_itself():
    manifest = _manifest(
        [
            {
                "id": "CTR_IMPLEMENTATION_BINDINGS",
                "source": "product-topology",
                "blocks": ["implementation_build", "node_build"],
            }
        ]
    )
    assert manifest_gate_failures(manifest, resolved=False) == [
        "unknown_blocks_stage:CTR_IMPLEMENTATION_BINDINGS"
    ]


def test_a_failing_gate_other_than_the_unknowns_gate_still_refuses():
    gate = dict(GATE_WITH_UNKNOWNS, repository_structure_realized=False)
    manifest = _manifest([], gate=gate)
    assert manifest_gate_failures(manifest, resolved=False) == [
        "repository_structure_realized"
    ]


def test_a_manifest_without_structured_records_keeps_the_fail_closed_rule():
    """An older manifest cannot say which stage an unknown blocks, so nothing is assumed."""
    manifest = {
        "resolved_manifest_gate": GATE_WITH_UNKNOWNS,
        "unresolved": ["product-topology: {'id': 'X'}"],
    }
    assert manifest_gate_failures(manifest, resolved=False) == [
        "product_build_unresolved",
        "manifest_unresolved_not_empty",
    ]


def test_a_missing_gate_still_refuses():
    manifest = {"unresolved": [], "unresolved_unknowns": []}
    assert manifest_gate_failures(manifest, resolved=True) == [
        "resolved_manifest_gate_missing"
    ]
