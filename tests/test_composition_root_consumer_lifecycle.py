"""The composition-root obligation of a binding whose consumer owns the process lifecycle.

The dependency-package binding declares that it emits no composition root, but both admitted
Implementation IR schemas require ``composition.root`` with disposition generable, bound or
unresolved. The obligation therefore stays ``unresolved``, never defaulted, and its reason names
that schema conflict and its owner rather than a missing map.
"""

from __future__ import annotations

from l9_semantic_compiler.passes.implementation import (
    COMPOSITION_ROOT_MAP,
    CONSUMER_LIFECYCLE_ROOT_REASON,
    CONSUMER_LIFECYCLE_RULE,
    DISPOSITIONS,
    composition_root_classification,
)


def test_mapped_root_is_generable():
    c = composition_root_classification({"maps": {COMPOSITION_ROOT_MAP: "x"}})
    assert c.disposition == "generable"


def test_unmapped_root_without_the_lifecycle_rule_keeps_the_missing_map_reason():
    c = composition_root_classification({"maps": {}, "rules": ["some_other_rule"]})
    assert (c.disposition, c.result) == ("unresolved", "unresolved")
    assert c.reason == "target binding does not map a composition root"


def test_consumer_lifecycle_binding_is_unresolved_with_a_typed_owned_reason():
    c = composition_root_classification(
        {"maps": {}, "rules": [CONSUMER_LIFECYCLE_RULE]}
    )
    assert (c.disposition, c.result) == ("unresolved", "unresolved")
    assert c.reason == CONSUMER_LIFECYCLE_ROOT_REASON
    assert "owner Quantum-L9/.github" in c.reason
    # No disposition outside the admitted schema enum is ever produced.
    assert c.disposition in DISPOSITIONS


def test_a_mapped_root_wins_over_the_lifecycle_rule():
    c = composition_root_classification(
        {"maps": {COMPOSITION_ROOT_MAP: "x"}, "rules": [CONSUMER_LIFECYCLE_RULE]}
    )
    assert c.disposition == "generable"
