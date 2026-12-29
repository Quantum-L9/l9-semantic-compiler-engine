"""The composition-root obligation of a binding whose consumer owns the process lifecycle.

The dependency-package binding declares that it emits no composition root. Under a schema whose
composition-root disposition enum is generable, bound or unresolved (implementation-ir@1, and @2
before Semantic Foundation v3.58.0) the obligation stays ``unresolved``, never defaulted, and its
reason names that schema conflict and its owner rather than a missing map.

Semantic Foundation v3.58.0 (admitted at Quantum-L9/.github c4037484, ADR-050; #305 option A) adds
the disposition ``consumer_owned`` to implementation-ir@2. Under those exact bytes
(carried verbatim below as ``_V358_SCHEMA_TEXT``, blob-pinned) the root is ``consumer_owned`` with a reason, is not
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
    V2_CONSUMER_OWNED_RULE_CHECKS,
    V2_RULE_CHECKS,
    ImplementationAuthority,
    _RuleContext,
    composition_root_classification,
)
from l9_semantic_compiler.product.compiler import (
    compile_implementation,
    compile_product,
)

# Quantum-L9/.github semantics/implementation_ir_v2.schema.yaml at the Semantic Foundation v3.58.0
# admission commit c40374846c35772be570371b50f52d6f4f61417b (merge of #394; packet
# docs/semantic-foundation/v3.58.0/admission-decision.json, verified ADMITTED by verify_released.py).
# Evidence, not authority: exact bytes, pinned by git blob and sha256.
_V358_BLOB = "61588fa8d7122ffcd7a188a8bbdbdc07e4dc9862"
_V358_SHA256 = "0c0120c7c3c8a0297ac9824072da1354b611cc69aaebb7a0d132f52c79c26584"
_V358_SCHEMA_TEXT = r"""schema: l9.schema-definition/v1
canonical: true
authority:
  owner: Quantum-L9/.github
  authority_class: canonical
  scope: l9_global_implementation_ir_schema
artifact_id: l9.schema/implementation-ir@2
successor_of: l9.schema/implementation-ir@1
canonical_source:
  format: yaml
  artifact: implementation_ir_v2.schema.yaml
governed_by:
  contracts:
  - l9.contract/product-manifest@1
  - l9.contract/technology-binding@1
  - l9.contract/derived-artifact@1
  - l9.contract/provenance-and-coordinate@1
  - l9.contract/unknown-and-degradation@1
  - l9.contract/validation-and-correctness@1
purpose: Structural contract of l9.implementation-ir/v2, the output of compilation Stage 14 (implementation) and the
  only input of Stage 15 (target_artifacts). It fixes the shape a compiler must produce and a validator must check.
  It adds no product meaning. Every value is lowered from one resolved ProductManifest and one admitted target
  binding, and every realizable obligation carries exactly one disposition. v2 is v1 plus the optional
  interfaces.public_programmatic_surfaces, preserved exactly from the manifest, so a dependency product's public
  programmatic contract survives lowering (Quantum-L9/.github#305). Every v1 field, requirement and rule is unchanged,
  except that a declared revision (v3.58.0 candidate, Quantum-L9/.github#305 option A) adds the composition-root disposition
  consumer_owned, its optional reason and owner_ref, and the rules that confine it to a target binding declaring a
  consumer-owned process lifecycle; the closed disposition rule names that one exception.
witness:
  representation_loss: l9.implementation-ir/v1 has no field for a ProductTopology interfaces.public_programmatic_surfaces
    entry, so lowering a dependency product loses its public programmatic contract and the dependency target binding
    has nothing to render it from.
  source: Cog W2 ProductTopology, Quantum-L9/semantic-compiler-engine fea45a69
    docs/evidence/cog-rebirth-01/W2/run1/product/product-topology.yaml:154-157 (archetype
    l9.dependency-archetype/semantic-subsystem@1), entry {id, capability_ref, contract_ref}.
  item_shape: Derived from that witness only. No implementation_ref and no surface-to-port cross-reference are added;
    each needs its own witness. The witness's surface contract also appears on an inbound port (:161-164); that
    correspondence is recorded here and not encoded as a field.
dispositions:
  generable: The obligation is completely determined by the ImplementationIR and the admitted target binding, so
    the target binding may emit it.
  bound: An existing product-owned implementation, named by an admitted implementation_ref coordinate, realizes the
    obligation. It is verified and bound, never regenerated.
  unresolved: Neither complete executable semantics nor an acceptable binding exists. The obligation is recorded
    and its realization is refused.
  consumer_owned: Composition root only. The selected target binding declares that the consumer owns the process
    lifecycle, so the product has no composition root of its own to emit or bind. The root carries a non-empty reason
    or an owner_ref naming who owns it, and nothing is emitted for it (Quantum-L9/.github#305, option A).
type: object
required:
- schema
- subject
- authority
- target
- interfaces
- ports
- adapters
- composition
- conformance
- unresolved
- provenance
properties:
  schema:
    const: l9.implementation-ir/v2
  subject:
    type: object
    required:
    - product_ref
    - product_kind
    - archetype_ref
    - manifest_digest
    properties:
      product_ref:
        type: semantic_ref
      product_kind:
        type: semantic_ref
      archetype_ref:
        type: semantic_ref
      manifest_digest:
        type: semantic_digest
  authority:
    type: object
    required:
    - authority_revision
    - compilation_profile_ref
    - stage
    properties:
      authority_revision:
        type: semantic_ref
      compilation_profile_ref:
        const: l9.compilation/product-build@1
      stage:
        const: implementation
  target:
    type: object
    required:
    - binding_ref
    - technology
    properties:
      binding_ref:
        type: semantic_ref
      technology:
        type: semantic_ref
      transport_technology:
        type: semantic_ref
  interfaces:
    type: object
    required:
    - actions
    - forbidden_actions
    properties:
      actions:
        type: array
        items:
          type: object
          required:
          - action_ref
          - request_contract_ref
          - effect_class
          - consequential
          - inbound_port_ref
          - behavior
          properties:
            action_ref:
              type: semantic_ref
            request_contract_ref:
              type: semantic_ref
            result_contract_ref:
              type: semantic_ref
            effect_class:
              type: semantic_ref
            consequential:
              type: boolean
            inbound_port_ref:
              type: semantic_ref
            behavior:
              type: object
              required:
              - disposition
              properties:
                disposition:
                  enum:
                  - generable
                  - bound
                  - unresolved
                implementation_ref:
                  type: string
                behavior_contract_ref:
                  type: semantic_ref
      forbidden_actions:
        type: array
        items:
          type: semantic_ref
      public_programmatic_surfaces:
        type: array
        items:
          type: object
          required:
          - id
          - capability_ref
          - contract_ref
          properties:
            id:
              type: string
            capability_ref:
              type: semantic_ref
            contract_ref:
              type: semantic_ref
  ports:
    type: array
    items:
      type: object
      required:
      - port_ref
      - direction
      - contract_refs
      - required
      - disposition
      properties:
        port_ref:
          type: semantic_ref
        direction:
          enum:
          - inbound
          - outbound
          - extension
        contract_refs:
          type: array
          min_items: 1
          items:
            type: semantic_ref
        required:
          type: boolean
        disposition:
          enum:
          - generable
          - bound
          - unresolved
        implementation_ref:
          type: string
  adapters:
    type: array
    items:
      type: object
      required:
      - adapter_ref
      - realizes_port_ref
      - disposition
      properties:
        adapter_ref:
          type: semantic_ref
        realizes_port_ref:
          type: semantic_ref
        provider_ref:
          type: semantic_ref
        disposition:
          enum:
          - generable
          - bound
          - unresolved
        implementation_ref:
          type: string
  composition:
    type: object
    required:
    - root
    - dependencies
    properties:
      root:
        type: object
        required:
        - binding_map
        - disposition
        properties:
          binding_map:
            const: composition_root
          disposition:
            enum:
            - generable
            - bound
            - unresolved
            - consumer_owned
          reason:
            type: string
          owner_ref:
            type: semantic_ref
      dependencies:
        type: array
        items:
          type: object
          required:
          - port_ref
          - satisfied_by
          properties:
            port_ref:
              type: semantic_ref
            satisfied_by:
              type: array
              items:
                type: semantic_ref
  conformance:
    type: array
    items:
      type: object
      required:
      - obligation_ref
      - applies_to
      properties:
        obligation_ref:
          type: semantic_ref
        applies_to:
          type: array
          min_items: 1
          items:
            type: semantic_ref
  unresolved:
    type: array
    items:
      type: object
      required:
      - obligation_ref
      - result
      - reason
      properties:
        obligation_ref:
          type: semantic_ref
        result:
          enum:
          - unresolved
          - incompatible
          - unsat
          - ambiguous
        reason:
          type: string
  provenance:
    type: object
    required:
    - manifest_digest
    - product_topology_digest
    - repository_spec_digest
    - workflow_spec_digest
    - behavior_contracts
    - compiler
    properties:
      manifest_digest:
        type: semantic_digest
      product_topology_digest:
        type: semantic_digest
      repository_spec_digest:
        type: semantic_digest
      workflow_spec_digest:
        type: semantic_digest
      behavior_contracts:
        type: array
        items:
          type: object
          required:
          - ref
          - digest
          properties:
            ref:
              type: semantic_ref
            digest:
              type: semantic_digest
      compiler:
        type: object
        required:
        - compiler_version
        properties:
          compiler_version:
            type: semantic_ref
semantic_rules:
- implementation_ir_is_lowered_only_from_a_manifest_satisfying_the_resolved_manifest_gate
- subject_and_provenance_manifest_digest_are_the_consumed_manifest_digest
- subject_product_kind_and_archetype_equal_the_manifest_product
- target_binding_is_admitted_and_its_applies_to_and_source_ir_admit_the_subject
- interface_actions_are_exactly_the_manifest_interfaces_actions_with_no_addition_omission_or_reordering_of_identity
- consequential_is_true_exactly_for_the_manifest_effects_consequential_operations
- forbidden_actions_are_exactly_the_manifest_interfaces_forbidden_actions_and_none_is_an_interface_action
- public_programmatic_surfaces_are_exactly_the_manifest_interfaces_public_programmatic_surfaces_preserved_entry_for_entry_in_order_and_present_exactly_when_the_manifest_declares_them
- a_manifest_public_programmatic_surface_entry_lacking_id_capability_ref_or_contract_ref_or_carrying_any_other_key_is_an_unresolved_realization_and_is_never_lowered_truncated_or_completed
- ports_and_adapters_are_exactly_the_manifest_ports_and_adapters
- a_port_is_required_unless_the_manifest_declares_no_adapter_and_no_inbound_action_for_it
- bound_requires_an_admitted_implementation_ref_preserved_exactly_from_the_manifest
- generable_requires_a_behavior_contract_ref_or_a_target_binding_map_that_determines_the_obligation
- a_behavior_contract_ref_supports_generable_only_when_it_resolves_to_an_admitted_behavior_contract_listed_exactly_once_in_provenance_behavior_contracts_and_every_listed_entry_is_so_referenced
- each_provenance_behavior_contract_digest_is_the_semantic_digest_of_that_contracts_resolved_content_and_a_mismatch_makes_the_implementation_ir_and_its_target_artifacts_stale
- unresolved_obligations_are_listed_in_unresolved_and_are_never_realized
- each_unresolved_entry_result_is_the_resolution_model_result_for_that_obligation_and_never_resolved_and_its_reason_only_explains_it
- no_optional_port_receives_an_invented_adapter_or_provider
- no_disposition_named_or_implied_other_than_generable_bound_or_unresolved_except_consumer_owned_on_the_composition_root
- composition_root_consumer_owned_is_valid_only_when_the_selected_target_binding_rules_declare_emits_no_composition_root_process_entrypoint_or_lifecycle_control_because_the_consumer_owns_the_process_lifecycle
- a_consumer_owned_composition_root_carries_a_non_empty_reason_or_an_owner_ref_and_emits_no_composition_root
- reason_and_owner_ref_appear_on_the_composition_root_only_when_its_disposition_is_consumer_owned
- provenance_digests_equal_the_manifest_provenance_digests
- implementation_ir_adds_no_product_meaning_and_is_never_semantic_authority
enforcement:
  structural: This schema, through the l9.schema-definition/v1 interpreter.
  semantic_rules: implementation-contract-validator/v1 (solver_catalog.yaml, stage implementation). The v1 interpreter
    checks shape only; the rules above are cross-field obligations that solver must check against the consumed
    manifest and the selected target binding.
"""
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
    raw = _V358_SCHEMA_TEXT.encode()
    assert hashlib.sha1(
        b"blob %d\0" % len(raw) + raw, usedforsecurity=False
    ).hexdigest() == (_V358_BLOB)
    assert hashlib.sha256(raw).hexdigest() == _V358_SHA256


def test_only_the_v358_schema_admits_consumer_owned():
    assert _authority(_schema(_V358_SCHEMA_TEXT.encode())).admits_consumer_owned_root
    assert not _authority(_schema(_V2_SCHEMA_TEXT.encode())).admits_consumer_owned_root


def test_every_v358_rule_is_implemented():
    rules = set(_schema(_V358_SCHEMA_TEXT.encode())["semantic_rules"])
    assert rules == set(V2_CONSUMER_OWNED_RULE_CHECKS)
    # The pre-v3.58.0 v2 text keeps exactly its own rule map.
    assert set(_schema(_V2_SCHEMA_TEXT.encode())["semantic_rules"]) == set(
        V2_RULE_CHECKS
    )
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
        schema=_schema(_V358_SCHEMA_TEXT.encode()),
        binding_catalog={"bindings": [{"id": _DEPENDENCY_BINDING, **binding}]},
        technology_catalog={"technologies": []},
    )
    context = _RuleContext(_ir(root), {}, True, authority, Path("."))
    return list(V2_CONSUMER_OWNED_RULE_CHECKS[rule](context))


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
    built = _gated_self(tmp_path, monkeypatch, _V358_SCHEMA_TEXT.encode())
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


# ── the admitted route (v3.62.0 pin, docs/adr/0012) ──────────────────────────────────────────
#
# The pinned Foundation admits l9.schema/implementation-ir@2 with the consumer_owned disposition, so
# the admitted route (no gate, no candidate) lowers from it for a target binding whose own rules
# declare that it consumes l9.implementation-ir/v2, and from @1 for every other binding.

_NODE_BINDING = "l9.binding/python-gate-node@1"
_PRIOR_PIN = "88f6f96c2c1d7b61d7be3ede05df603f2174110b"
_V2_CATALOG = "implementation_ir_v2.schema.yaml"


def _admitted_self(monkeypatch, **overrides):
    monkeypatch.chdir(ROOT)
    return compile_implementation(
        compile_product(),
        authority_lock_path=overrides.pop("lock", "semantics.lock.yaml"),
        repository_path="repository-spec.yaml",
        target_binding=_DEPENDENCY_BINDING,
        **overrides,
    )


def test_the_ir_contract_is_read_from_the_bindings_own_rule(monkeypatch):
    from l9_semantic_compiler.passes.implementation import (
        CONSUMES_IMPLEMENTATION_IR_V2_RULE,
        binding_consumes_ir_v2,
        binding_consumes_ir_v3,
    )
    from l9_semantic_compiler.product.compiler import implementation_authority

    monkeypatch.chdir(ROOT)
    default = implementation_authority("semantics.lock.yaml")
    assert not default.emits_v2
    declared = {
        b["id"]: (binding_consumes_ir_v2(b), binding_consumes_ir_v3(b))
        for b in default.binding_catalog["bindings"]
        if b.get("class") == "target" and b.get("source_ir") == "implementation_ir"
    }
    assert declared == {
        _NODE_BINDING: (False, False),
        _DEPENDENCY_BINDING: (True, False),
        "l9.binding/python-gate-node@2": (False, False),
        "l9.binding/python-dependency-package@2": (False, True),
        # v3.64.0: a Website, whose realization the catalog states as unknown.
        "l9.binding/astro-static-website@1": (True, False),
        # v3.66.0: a Service. It consumes ImplementationIR v4 (docs/adr/0030).
        "l9.binding/python-http-service@1": (False, False),
        # v3.67.0: a Website whose source passes/static_site.py emits.
        "l9.binding/astro-static-website@2": (True, False),
    }
    assert (
        CONSUMES_IMPLEMENTATION_IR_V2_RULE
        in default.binding(_DEPENDENCY_BINDING)["rules"]
    )
    for binding, (v2, v3) in declared.items():
        authority = implementation_authority(
            "semantics.lock.yaml", target_binding=binding
        )
        assert (authority.emits_v2, authority.emits_v3) == (v2, v3), binding
        v4 = binding == "l9.binding/python-http-service@1"
        assert authority.emits_v4 is v4, binding
        assert authority.admits_consumer_owned_root is (v2 or v3 or v4), binding
        assert authority.revision == default.revision
    # A binding the catalog does not hold declares nothing: lowering refuses it by its own rule.
    assert not implementation_authority(
        "semantics.lock.yaml", target_binding="l9.binding/absent@1"
    ).emits_v2
    assert not binding_consumes_ir_v2(None)


def test_the_admitted_route_emits_v2_with_a_consumer_owned_root_and_no_pending_label(
    monkeypatch,
):
    built = _admitted_self(monkeypatch, binding_declared_ir=True)
    ir, receipt = built.implementation_ir, built.receipt
    assert ir["schema"] == "l9.implementation-ir/v2"
    assert ir["composition"]["root"] == {
        "binding_map": COMPOSITION_ROOT_MAP,
        "disposition": CONSUMER_OWNED,
        "reason": CONSUMER_OWNED_ROOT_REASON,
    }
    root = f"{_DEPENDENCY_BINDING}#{COMPOSITION_ROOT_MAP}"
    assert root not in [u["obligation_ref"] for u in ir["unresolved"]]
    assert root not in [b["obligation_ref"] for b in built.blockers]
    governing = receipt["governing_coordinates"]
    assert "pending_admission" not in governing
    assert receipt["output"]["ref"] == "l9.implementation-ir/v2"
    # The receipt names the v2 contract it lowered from, never the v1 contract it did not read.
    refs = [i["ref"] for i in receipt["inputs"]]
    assert "l9.schema/implementation-ir@2" in refs
    assert "l9.schema/implementation-ir@1" not in refs
    # The compiler's own port and action have no bound implementation: genuine product facts.
    assert receipt["result"] == "unresolved"
    assert [b["obligation_ref"] for b in built.blockers] == [
        "l9.semantic-compiler.port/semantic-compilation",
        "semantic.compile",
    ]


def test_without_the_flag_every_binding_keeps_the_v1_output(monkeypatch):
    # birth-closure's caller: its non-node refusal shape is a frozen factory interface (DEP-C).
    built = _admitted_self(monkeypatch)
    ir = built.implementation_ir
    assert ir["schema"] == "l9.implementation-ir/v1"
    assert ir["composition"]["root"] == {
        "binding_map": COMPOSITION_ROOT_MAP,
        "disposition": "unresolved",
    }
    assert f"{_DEPENDENCY_BINDING}#{COMPOSITION_ROOT_MAP}" in [
        b["obligation_ref"] for b in built.blockers
    ]
    assert "l9.schema/implementation-ir@1" in [
        i["ref"] for i in built.receipt["inputs"]
    ]


def test_an_admitted_v2_build_is_written_and_read_back_without_the_gate(
    tmp_path, monkeypatch
):
    from l9_semantic_compiler.engine.errors import UnsatisfiedPrecondition
    from l9_semantic_compiler.product.compiler import (
        refuse_pending_admission,
        verify_implementation_build,
        write_implementation_build,
    )

    built = _admitted_self(monkeypatch, binding_declared_ir=True)
    write_implementation_build(built, tmp_path)
    assert verify_implementation_build(tmp_path) == built.implementation_ir
    refuse_pending_admission(built.implementation_ir, built.receipt)
    # Stage 15 lowers only v1: an admitted v2 IR is still not its input.
    with pytest.raises(UnsatisfiedPrecondition):
        refuse_pending_admission(
            built.implementation_ir,
            built.receipt,
            admitted_schemas=("l9.implementation-ir/v1",),
        )
    # A candidate (gated) v2 build stays refused by every admitted reader.
    labelled = {
        **built.receipt,
        "governing_coordinates": {
            **built.receipt["governing_coordinates"],
            "pending_admission": {"status": "IMPLEMENTATION_IR_V2_PENDING_ADMISSION"},
        },
    }
    with pytest.raises(UnsatisfiedPrecondition):
        refuse_pending_admission(built.implementation_ir, labelled)


def _lock_copy(tmp_path, mutate) -> Path:
    lock = yaml.safe_load((ROOT / "semantics.lock.yaml").read_text())
    for source in lock["authority"]["current_global_sources"].values():
        if "path" in source:
            source["path"] = str(ROOT / source["path"])
    mutate(lock["authority"]["current_global_sources"])
    path = tmp_path / "semantics.lock.yaml"
    path.write_text(yaml.safe_dump(lock, sort_keys=True))
    return path


def test_a_current_lock_without_the_v2_contract_is_refused_never_downgraded(tmp_path):
    from l9_semantic_compiler.engine.errors import UnresolvedReference
    from l9_semantic_compiler.product.compiler import implementation_authority

    lock = _lock_copy(tmp_path, lambda sources: sources.pop(_V2_CATALOG))
    assert not implementation_authority(lock).emits_v2
    assert not implementation_authority(lock, target_binding=_NODE_BINDING).emits_v2
    with pytest.raises(UnresolvedReference) as refused:
        implementation_authority(lock, target_binding=_DEPENDENCY_BINDING)
    assert refused.value.diagnostics["catalogs"] == [_V2_CATALOG]
    assert refused.value.diagnostics["binding_ref"] == _DEPENDENCY_BINDING


def test_a_replay_lock_at_the_prior_pin_keeps_its_v1_typed_unknown(tmp_path):
    """88f6f96c never pinned the v2 contract: its replay is the output it had when current."""
    from l9_semantic_compiler.product.compiler import (
        _HISTORICAL_REPLAY_CATALOG_PINS,
        implementation_authority,
    )

    def relabel(sources):
        # The v2 entry stays in the lock, relabelled: a replay must not resolve it either way.
        for name, source in sources.items():
            if "source_revision" not in source:
                continue
            source["source_revision"] = _PRIOR_PIN
            override = _HISTORICAL_REPLAY_CATALOG_PINS[_PRIOR_PIN].get(name)
            if override is not None:
                source.update(
                    path=str(ROOT / "authority/replay/88f6f96c" / name),
                    blob_sha=override[1],
                    semantic_digest=override[2],
                )

    lock = _lock_copy(tmp_path, relabel)
    authority = implementation_authority(lock, target_binding=_DEPENDENCY_BINDING)
    assert authority.revision == _PRIOR_PIN
    assert not authority.emits_v2 and not authority.admits_consumer_owned_root
    binding = authority.binding(_DEPENDENCY_BINDING)
    classified = composition_root_classification(
        binding, consumer_owned_admitted=authority.admits_consumer_owned_root
    )
    assert (classified.disposition, classified.reason) == (
        "unresolved",
        CONSUMER_LIFECYCLE_ROOT_REASON,
    )
    # The replay reads the 88f6f96c catalogs: the node binding still names the pre-rename id.
    assert authority.binding(_NODE_BINDING)["target"]["transport_technology"] == (
        "gate-sdk"
    )
    assert "gate-sdk" in authority.technologies()


# ── a port serving a declared public surface is required (v2) ────────────────────────────────
#
# A dependency whose public contract is a programmatic surface routes no interface action to its
# inbound port. Left optional, that port could be neither bound nor a realization blocker, so the
# product was accepted with its only public port unrealized. Under l9.implementation-ir/v2 (the IR
# that carries the surfaces) the port a surface's contract appears on is required.

_SURFACE_CONTRACT = "l9.semantic-compiler.contract/compile@1"
_SURFACE_PORT = "l9.semantic-compiler.port/semantic-compilation"
_SURFACE = {
    "id": "compile_api",
    "capability_ref": "l9.capability/semantic-compilation",
    "contract_ref": _SURFACE_CONTRACT,
}


def _surface_only_dependency(monkeypatch, *, implementation_ref=None, surfaces=None):
    """The compiler's own dependency, re-declared with a public surface and no interface action."""
    from dataclasses import replace

    from l9_semantic_compiler.passes.implementation import manifest_self_digest

    monkeypatch.chdir(ROOT)
    product = compile_product()
    manifest = yaml.safe_load(yaml.safe_dump(product.product_manifest))
    manifest["interfaces"]["actions"] = []
    manifest["interfaces"]["public_programmatic_surfaces"] = (
        [dict(_SURFACE)] if surfaces is None else surfaces
    )
    manifest["effects"]["consequential_operations"] = []
    (port,) = manifest["ports"]["inbound"]
    assert port["port_ref"] == _SURFACE_PORT
    assert port["contract_refs"] == [_SURFACE_CONTRACT]
    if implementation_ref is not None:
        port["implementation_ref"] = implementation_ref
    manifest["manifest_digest"] = manifest_self_digest(manifest)
    topology_ir = yaml.safe_load(yaml.safe_dump(product.product_topology_ir))
    topology_ir["payload"]["interfaces"] = manifest["interfaces"]
    topology_ir["payload"]["effects"] = manifest["effects"]
    return replace(product, product_manifest=manifest, product_topology_ir=topology_ir)


def _lower_surface_only(product, *, v2: bool):
    return compile_implementation(
        product,
        authority_lock_path="semantics.lock.yaml",
        repository_path="repository-spec.yaml",
        target_binding=_DEPENDENCY_BINDING,
        binding_declared_ir=v2,
    )


def test_an_unbound_port_serving_a_public_surface_blocks_realization(monkeypatch):
    built = _lower_surface_only(_surface_only_dependency(monkeypatch), v2=True)
    ir = built.implementation_ir
    assert ir["interfaces"]["public_programmatic_surfaces"] == [_SURFACE]
    (port,) = ir["ports"]
    assert (port["port_ref"], port["required"], port["disposition"]) == (
        _SURFACE_PORT,
        True,
        "unresolved",
    )
    assert ir["unresolved"] == [
        {
            "obligation_ref": _SURFACE_PORT,
            "result": "unresolved",
            "reason": "required port declares no implementation_ref",
        }
    ]
    assert ir["composition"]["dependencies"] == [
        {"port_ref": _SURFACE_PORT, "satisfied_by": []}
    ]
    # The product's only public port is unrealized: never accepted.
    assert [b["obligation_ref"] for b in built.blockers] == [_SURFACE_PORT]
    assert not built.realizable
    assert built.receipt["result"] == "unresolved"
    assert built.receipt["verification_basis"]["realization_blockers"] == [
        _SURFACE_PORT
    ]


def test_a_bound_port_serving_a_public_surface_is_realizable(monkeypatch):
    coordinate = "src/l9_semantic_compiler/engine/compiler.py::SemanticCompiler"
    built = _lower_surface_only(
        _surface_only_dependency(monkeypatch, implementation_ref=coordinate), v2=True
    )
    ir = built.implementation_ir
    (port,) = ir["ports"]
    assert (port["required"], port["disposition"], port["implementation_ref"]) == (
        True,
        "bound",
        coordinate,
    )
    assert ir["unresolved"] == []
    assert ir["composition"]["root"]["disposition"] == CONSUMER_OWNED
    assert built.blockers == ()
    assert built.realizable
    assert built.receipt["result"] == "pass"


def test_a_coordinate_that_names_no_code_still_blocks(monkeypatch):
    built = _lower_surface_only(
        _surface_only_dependency(
            monkeypatch, implementation_ref="src/l9_semantic_compiler/absent.py"
        ),
        v2=True,
    )
    assert [b["obligation_ref"] for b in built.blockers] == [_SURFACE_PORT]
    assert built.implementation_ir["unresolved"][0]["reason"] == (
        "implementation_ref names no existing file"
    )


def test_a_port_no_surface_action_or_adapter_names_stays_optional(monkeypatch):
    # The canonical rule's own case: no surface at all, no action, no adapter. A declared surface
    # that no inbound port serves is not this case: the binding's rule
    # unresolved_contract_port_adapter_or_implementation_ref_fails_closed refuses it (below).
    built = _lower_surface_only(
        _surface_only_dependency(monkeypatch, surfaces=[]), v2=True
    )
    (port,) = built.implementation_ir["ports"]
    assert (port["required"], port["disposition"]) == (False, "unresolved")
    assert built.blockers == ()


_BOUND = "src/l9_semantic_compiler/engine/compiler.py::SemanticCompiler"
_SERVED = "l9.semantic-compiler.contract/semantic-spec@1"
_UNSERVED = {
    "id": "spec_api",
    "capability_ref": "l9.capability/semantic-compilation",
    "contract_ref": _SERVED,
}


def _reseal(product, mutate):
    from dataclasses import replace

    from l9_semantic_compiler.passes.implementation import manifest_self_digest

    manifest = yaml.safe_load(yaml.safe_dump(product.product_manifest))
    mutate(manifest)
    manifest["manifest_digest"] = manifest_self_digest(manifest)
    return replace(product, product_manifest=manifest)


def _outbound_only(manifest):
    manifest["ports"]["outbound"] = [
        {"port_ref": "l9.semantic-compiler.port/out", "contract_refs": [_SERVED]}
    ]


@pytest.mark.parametrize(
    ("surfaces", "mutate"),
    [
        ([_UNSERVED], None),
        ([_UNSERVED], _outbound_only),
        ([{**_UNSERVED, "contract_ref": "l9.nonexistent.contract/nope@9"}], None),
        ([_SURFACE, _UNSERVED], None),
        ([_UNSERVED, _SURFACE], None),
    ],
    ids=["unserved", "outbound_only", "unknown_contract", "second", "first"],
)
def test_a_public_surface_no_inbound_port_serves_is_refused_by_name(
    monkeypatch, tmp_path, capsys, surfaces, mutate
):
    """F-229-1: as an interface action with no inbound port is; no IR and no receipt are made."""
    from l9_semantic_compiler import cli
    from l9_semantic_compiler.engine.errors import UnresolvedReference

    product = _surface_only_dependency(
        monkeypatch,
        implementation_ref=_BOUND,
        surfaces=[dict(s) for s in surfaces],
    )
    if mutate is not None:
        product = _reseal(product, mutate)
    with pytest.raises(UnresolvedReference) as refused:
        _lower_surface_only(product, v2=True)
    (unserved,) = refused.value.diagnostics["surfaces"]
    assert unserved["id"] == "spec_api"

    monkeypatch.setattr(cli, "compile_product", lambda **_: product)
    out = tmp_path / "out"
    argv = ["implementation-build", "--output-dir", str(out)]
    assert cli.main([*argv, "--target-binding", _DEPENDENCY_BINDING]) == 2
    report = yaml.safe_load(capsys.readouterr().out)
    assert report["status"] == "refused"
    assert report["diagnostics"]["surfaces"] == [unserved]
    assert not out.exists() or not any(out.iterdir())


def test_the_validator_names_a_surface_no_inbound_port_serves(monkeypatch):
    from l9_semantic_compiler.passes.implementation import implementation_ir_violations
    from l9_semantic_compiler.product.compiler import implementation_authority

    product = _surface_only_dependency(monkeypatch, implementation_ref=_BOUND)
    ir = _lower_surface_only(product, v2=True).implementation_ir
    unserved = _surface_only_dependency(
        monkeypatch, implementation_ref=_BOUND, surfaces=[_SURFACE, _UNSERVED]
    )
    details = [
        v["detail"]
        for v in implementation_ir_violations(
            ir,
            manifest=unserved.product_manifest,
            resolved=unserved.resolved,
            authority=implementation_authority(
                "semantics.lock.yaml", target_binding=_DEPENDENCY_BINDING
            ),
            repo_root=ROOT,
        )
    ]
    assert any("spec_api" in d and "no inbound port" in d for d in details)


@pytest.mark.parametrize("order", [1, -1], ids=["declared", "reversed"])
def test_every_surface_entry_is_counted_and_a_repeated_id_is_refused(
    monkeypatch, order
):
    """F-229-2: neither the ids nor the order of the surfaces hides a port."""
    from l9_semantic_compiler.engine.errors import AmbiguousSemantics
    from l9_semantic_compiler.passes.implementation import (
        required_ports,
        surface_routes,
    )

    bound_port = "l9.semantic-compiler.port/spec"

    def two_ports(manifest):
        manifest["ports"]["inbound"].append(
            {
                "port_ref": bound_port,
                "contract_refs": [_SERVED],
                "implementation_ref": _BOUND,
            }
        )

    def product(second_id):
        surfaces = [dict(_SURFACE), {**_UNSERVED, "id": second_id}][::order]
        return _reseal(
            _surface_only_dependency(monkeypatch, surfaces=surfaces), two_ports
        )

    repeated = product(_SURFACE["id"])
    assert len(surface_routes(repeated.product_manifest)) == 2
    assert required_ports(repeated.product_manifest, public_surfaces=True) == {
        _SURFACE_PORT,
        bound_port,
    }
    with pytest.raises(AmbiguousSemantics) as refused:
        _lower_surface_only(repeated, v2=True)
    assert refused.value.diagnostics["surface_ids"] == [_SURFACE["id"]]
    # Distinct ids: the unimplemented port is the blocker in both orders.
    built = _lower_surface_only(product("spec_api"), v2=True)
    assert [b["obligation_ref"] for b in built.blockers] == [_SURFACE_PORT]


@pytest.mark.parametrize("key", ["id", "capability_ref", "contract_ref"])
@pytest.mark.parametrize("value", [["x"], {"x": 1}, 7, "", " ", None])
def test_a_surface_field_that_is_not_a_reference_is_a_typed_refusal(
    monkeypatch, key, value
):
    from l9_semantic_compiler.engine.errors import UnsatisfiedPrecondition

    product = _surface_only_dependency(
        monkeypatch, implementation_ref=_BOUND, surfaces=[{**_SURFACE, key: value}]
    )
    with pytest.raises(UnsatisfiedPrecondition) as refused:
        _lower_surface_only(product, v2=True)
    (entry,) = refused.value.diagnostics["entries"]
    assert (entry["index"], entry["not_a_reference"]) == (0, [key])


# ── the admitted route says the binding's selection was not evaluated (F-229-4) ──────────────


def test_the_admitted_route_states_that_selection_was_not_evaluated(
    monkeypatch, tmp_path, capsys
):
    from l9_semantic_compiler import cli

    product = _surface_only_dependency(monkeypatch, implementation_ref=_BOUND)

    def typescript(manifest):
        manifest["technology"] = {
            "language_constraints": [
                "technology_capabilities.yaml#technologies[typescript]"
            ]
        }

    product = _reseal(product, typescript)
    built = _lower_surface_only(product, v2=True)
    stated = built.receipt["verification_basis"]["binding_selection"]
    assert stated["status"] == "not_evaluated"
    assert stated["binding_ref"] == _DEPENDENCY_BINDING

    monkeypatch.setattr(cli, "compile_product", lambda **_: product)
    argv = ["implementation-build", "--output-dir", str(tmp_path / "out")]
    assert cli.main([*argv, "--target-binding", _DEPENDENCY_BINDING]) == 0
    report = yaml.safe_load(capsys.readouterr().out)
    assert report["status"] == "realizable"
    assert report["binding_selection"] == stated
    # A v1 lowering keeps its receipt.
    v1 = _lower_surface_only(product, v2=False)
    assert "binding_selection" not in v1.receipt["verification_basis"]


def test_v1_has_no_surface_field_and_its_required_rule_is_unchanged(monkeypatch):
    built = _lower_surface_only(_surface_only_dependency(monkeypatch), v2=False)
    ir = built.implementation_ir
    assert ir["schema"] == "l9.implementation-ir/v1"
    assert "public_programmatic_surfaces" not in ir["interfaces"]
    (port,) = ir["ports"]
    assert (port["required"], port["disposition"]) == (False, "unresolved")
    assert [b["obligation_ref"] for b in built.blockers] == [
        f"{_DEPENDENCY_BINDING}#{COMPOSITION_ROOT_MAP}"
    ]


def test_the_validator_refuses_a_required_flag_that_ignores_the_surface(monkeypatch):
    from l9_semantic_compiler.passes.implementation import (
        implementation_ir_violations,
        required_ports,
        surface_routes,
    )
    from l9_semantic_compiler.product.compiler import implementation_authority

    product = _surface_only_dependency(monkeypatch)
    manifest = product.product_manifest
    assert surface_routes(manifest) == [(_SURFACE, [_SURFACE_PORT])]
    assert required_ports(manifest) == set()
    assert required_ports(manifest, public_surfaces=True) == {_SURFACE_PORT}
    built = _lower_surface_only(product, v2=True)
    authority = implementation_authority(
        "semantics.lock.yaml", target_binding=_DEPENDENCY_BINDING
    )
    tampered = yaml.safe_load(yaml.safe_dump(built.implementation_ir))
    tampered["ports"][0]["required"] = False
    tampered["composition"]["dependencies"] = []
    violations = implementation_ir_violations(
        tampered,
        manifest=manifest,
        resolved=product.resolved,
        authority=authority,
        repo_root=ROOT,
    )
    assert {
        "rule": "a_port_is_required_unless_the_manifest_declares_no_adapter_and_no_inbound_action_for_it",
        "detail": f"{_SURFACE_PORT}: required flag is not derived from adapters, "
        "actions and public surfaces",
    } in violations
