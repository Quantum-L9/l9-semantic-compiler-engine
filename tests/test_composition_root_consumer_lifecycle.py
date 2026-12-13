"""The composition-root obligation of a binding whose consumer owns the process lifecycle.

The dependency-package binding declares that it emits no composition root. Under a schema whose
composition-root disposition enum is generable, bound or unresolved (implementation-ir@1, and @2
before Semantic Foundation v3.58.0) the obligation stays ``unresolved``, never defaulted, and its
reason names that schema conflict and its owner rather than a missing map.

Semantic Foundation v3.58.0 (admitted at Quantum-L9/.github c4037484, ADR-050; #305 option A) adds
the disposition ``consumer_owned`` to implementation-ir@2. Under those exact bytes
(``tests/specimens/github-semantics-c4037484``) the root is ``consumer_owned`` with a reason, is not
listed as unresolved, and the four revised rules are implemented by the validator.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest
import yaml
from test_scu_impl_ir_v2_candidate import _V2_SCHEMA_TEXT, _candidate, _candidate_store
from test_scu_w2_rg02_dependency_selection import (
    _CANDIDATE_BINDING_CATALOG,
    _DEPENDENCY_BINDING,
    ROOT,
)

from l9_semantic_compiler.passes.implementation import (
    COMPOSITION_ROOT_MAP,
    CONSUMER_LIFECYCLE_ROOT_REASON,
    CONSUMER_LIFECYCLE_RULE,
    CONSUMER_OWNED,
    CONSUMER_OWNED_ROOT_REASON,
    DISPOSITIONS,
    RULE_CHECKS,
    V2_RULE_CHECKS,
    ImplementationAuthority,
    _RuleContext,
    composition_root_classification,
)
from l9_semantic_compiler.product.compiler import (
    compile_implementation,
    compile_product,
)

_SPECIMEN = Path(__file__).parent / "specimens/github-semantics-c4037484"
_V358_SCHEMA = _SPECIMEN / "implementation_ir_v2.schema.yaml"
_V358_BLOB = "61588fa8d7122ffcd7a188a8bbdbdc07e4dc9862"
_V358_SHA256 = "0c0120c7c3c8a0297ac9824072da1354b611cc69aaebb7a0d132f52c79c26584"
_LIFECYCLE = {"maps": {}, "rules": [CONSUMER_LIFECYCLE_RULE]}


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


def test_the_lifecycle_rule_under_an_admitting_schema_is_consumer_owned():
    c = composition_root_classification(_LIFECYCLE, consumer_owned_admitted=True)
    assert (c.disposition, c.result) == (CONSUMER_OWNED, None)
    assert c.reason == CONSUMER_OWNED_ROOT_REASON
    # Without the rule, admission of the disposition changes nothing.
    c = composition_root_classification({"maps": {}}, consumer_owned_admitted=True)
    assert c.disposition == "unresolved"
    assert c.reason == "target binding does not map a composition root"


# --- Semantic Foundation v3.58.0, admitted bytes ---------------------------------------------------


def _schema(raw: bytes) -> dict:
    return yaml.safe_load(raw)


def _authority(schema: dict) -> ImplementationAuthority:
    return ImplementationAuthority(
        revision="c40374846c35772be570371b50f52d6f4f61417b",
        schema=schema,
        binding_catalog={"bindings": []},
        technology_catalog={"technologies": []},
    )


def test_the_carried_schema_is_the_exact_admitted_blob():
    raw = _V358_SCHEMA.read_bytes()
    assert hashlib.sha1(
        b"blob %d\0" % len(raw) + raw, usedforsecurity=False
    ).hexdigest() == (_V358_BLOB)
    assert hashlib.sha256(raw).hexdigest() == _V358_SHA256
    specimen = yaml.safe_load((_SPECIMEN / "SPECIMEN.yaml").read_text())
    assert (
        specimen["files"]["implementation_ir_v2.schema.yaml"]["git_blob_sha1"]
        == _V358_BLOB
    )


def test_only_the_v358_schema_admits_consumer_owned():
    assert _authority(_schema(_V358_SCHEMA.read_bytes())).admits_consumer_owned_root
    assert not _authority(_schema(_V2_SCHEMA_TEXT.encode())).admits_consumer_owned_root


def test_every_v358_rule_is_implemented():
    rules = set(_schema(_V358_SCHEMA.read_bytes())["semantic_rules"])
    assert rules <= set(V2_RULE_CHECKS)
    # The revision replaces the closed disposition rule and adds three.
    added = rules - set(RULE_CHECKS)
    assert (
        "no_disposition_named_or_implied_other_than_generable_bound_or_unresolved"
        not in rules
    )
    assert len(added) == 6


def _ir(root: dict) -> dict:
    return {
        "target": {"binding_ref": _DEPENDENCY_BINDING},
        "composition": {"root": {"binding_map": COMPOSITION_ROOT_MAP, **root}},
    }


def _violations(rule: str, root: dict, binding: dict) -> list[str]:
    authority = ImplementationAuthority(
        revision="c40374846c35772be570371b50f52d6f4f61417b",
        schema=_schema(_V358_SCHEMA.read_bytes()),
        binding_catalog={"bindings": [{"id": _DEPENDENCY_BINDING, **binding}]},
        technology_catalog={"technologies": []},
    )
    context = _RuleContext(_ir(root), {}, True, authority, Path("."))
    return list(V2_RULE_CHECKS[rule](context))


_REQUIRES_RULE = (
    "composition_root_consumer_owned_is_valid_only_when_the_selected_target_binding_rules_declare_"
    + CONSUMER_LIFECYCLE_RULE
)
_REASON_RULE = (
    "a_consumer_owned_composition_root_carries_a_non_empty_reason_or_an_owner_ref_and_emits_no"
    "_composition_root"
)
_ONLY_RULE = "reason_and_owner_ref_appear_on_the_composition_root_only_when_its_disposition_is_consumer_owned"


@pytest.mark.parametrize(
    ("rule", "root", "binding", "bad"),
    [
        (
            _REQUIRES_RULE,
            {"disposition": "consumer_owned", "reason": "x"},
            _LIFECYCLE,
            False,
        ),
        (
            _REQUIRES_RULE,
            {"disposition": "consumer_owned", "reason": "x"},
            {"rules": []},
            True,
        ),
        (
            _REASON_RULE,
            {"disposition": "consumer_owned", "reason": "x"},
            _LIFECYCLE,
            False,
        ),
        (
            _REASON_RULE,
            {"disposition": "consumer_owned", "owner_ref": "o"},
            _LIFECYCLE,
            False,
        ),
        (
            _REASON_RULE,
            {"disposition": "consumer_owned", "reason": "  "},
            _LIFECYCLE,
            True,
        ),
        (_REASON_RULE, {"disposition": "consumer_owned"}, _LIFECYCLE, True),
        (
            _REASON_RULE,
            {"disposition": "consumer_owned", "reason": "x"},
            {"maps": {COMPOSITION_ROOT_MAP: "f"}, "rules": [CONSUMER_LIFECYCLE_RULE]},
            True,
        ),
        (
            _ONLY_RULE,
            {"disposition": "consumer_owned", "reason": "x"},
            _LIFECYCLE,
            False,
        ),
        (_ONLY_RULE, {"disposition": "unresolved", "reason": "x"}, _LIFECYCLE, True),
        (_ONLY_RULE, {"disposition": "generable", "owner_ref": "o"}, _LIFECYCLE, True),
        (_ONLY_RULE, {"disposition": "unresolved"}, _LIFECYCLE, False),
    ],
)
def test_the_v358_root_rules(rule, root, binding, bad):
    assert bool(_violations(rule, root, binding)) is bad


def _gated_self(tmp_path, monkeypatch, schema: bytes):
    monkeypatch.chdir(ROOT)
    product = compile_product()
    store, revision = _candidate_store(
        tmp_path, schema=schema, binding=_CANDIDATE_BINDING_CATALOG.encode()
    )
    candidate = _candidate(
        {"authority_lock_path": "semantics.lock.yaml"}, store, revision
    )
    return compile_implementation(
        product,
        authority_lock_path="semantics.lock.yaml",
        repository_path="repository-spec.yaml",
        target_binding=_DEPENDENCY_BINDING,
        candidate=candidate,
    )


def test_the_compilers_own_dependency_root_is_consumer_owned_at_v358(
    tmp_path, monkeypatch
):
    built = _gated_self(tmp_path, monkeypatch, _V358_SCHEMA.read_bytes())
    root = built.implementation_ir["composition"]["root"]
    assert root == {
        "binding_map": COMPOSITION_ROOT_MAP,
        "disposition": CONSUMER_OWNED,
        "reason": CONSUMER_OWNED_ROOT_REASON,
    }
    listed = [u["obligation_ref"] for u in built.implementation_ir["unresolved"]]
    assert f"{_DEPENDENCY_BINDING}#{COMPOSITION_ROOT_MAP}" not in listed


def test_the_same_product_before_v358_keeps_the_typed_unknown(tmp_path, monkeypatch):
    built = _gated_self(tmp_path, monkeypatch, _V2_SCHEMA_TEXT.encode())
    root = built.implementation_ir["composition"]["root"]
    assert root == {"binding_map": COMPOSITION_ROOT_MAP, "disposition": "unresolved"}
    entries = {u["obligation_ref"]: u for u in built.implementation_ir["unresolved"]}
    entry = entries[f"{_DEPENDENCY_BINDING}#{COMPOSITION_ROOT_MAP}"]
    assert entry["reason"] == CONSUMER_LIFECYCLE_ROOT_REASON
