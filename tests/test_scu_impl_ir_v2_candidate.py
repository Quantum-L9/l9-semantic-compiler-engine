"""IMPL-IR-V2: candidate l9.implementation-ir/v2 emission behind a pending-admission gate.

Spec: docs/campaigns/scu-2026-12/IMPL-IR-V2.spec.md. The v2 schema (l9.schema/implementation-ir@2)
is a Foundation candidate on Quantum-L9/.github#316, not admitted; its exact bytes are carried
below and pinned to their git blob id at the bound candidate head. The route is modelled on the
PHASE-F1-2 membership-closure gate (#127), the model and not the authority. Each of the six route
conditions has its own test (C1-C6), plus the v2 preservation and v1 byte-identity obligations.
"""

from __future__ import annotations

import hashlib
import inspect
import json
import os
import subprocess
from pathlib import Path

import pytest
import yaml
from test_implementation import _BINDING, _compile, _rewrite_topology, _state

from l9_semantic_compiler.cli import main
from l9_semantic_compiler.engine.errors import (
    InvalidRequest,
    InvalidSpec,
    RevisionMismatch,
    UnsatisfiedPrecondition,
)
from l9_semantic_compiler.passes.implementation import (
    IMPLEMENTATION_IR_SCHEMA,
    IMPLEMENTATION_IR_V2_PENDING_ADMISSION,
    IMPLEMENTATION_IR_V2_PENDING_ADMISSION_GATE,
    IMPLEMENTATION_IR_V2_SCHEMA,
    RULE_CHECKS,
    V2_RULE_CHECKS,
    implementation_ir_violations,
)
from l9_semantic_compiler.product import compiler as product_compiler
from l9_semantic_compiler.product.compiler import (
    _CANONICAL_AUTHORITY_REVISION,
    candidate_implementation_authority,
    compile_implementation,
    compile_node,
    compile_product,
    implementation_authority,
    refuse_pending_admission,
    verify_implementation_build,
    write_implementation_build,
)

_ADMITTED_PIN = "d00784301547a2e3fd97ff2fbb36b22093d7deff"
# The bound candidate head: Quantum-L9/.github refs/pull/316/head at AUDIT PASS (2026-12-07).
_CANDIDATE_HEAD = "26b0ba5cae3176c6dfb90df15ad9bf1f9596ba33"
_V2_SCHEMA_BLOB = "9aeb651446c1b6d3e70cb0d6ae79afe73dcc1753"
_ADMITTED_GITHUB = Path("authority/admitted/.github")
# The Cog W2 witness (#305): its ProductTopology interfaces.public_programmatic_surfaces entry.
_W2_TOPOLOGY = Path(
    "docs/evidence/cog-rebirth-01/W2/run1/product/product-topology.yaml"
)
# Admitted v1 output for the l9-state specimen (no candidate). Re-pinned by W2-3 (scu-2026-12,
# CTO-approved): the IR embeds the product manifest, whose realization gate
# `repository_structure_realized` now reads false on this specimen. Previous pin (origin/main
# 5b59a66): 11d03fc6238595e06061b9359f20302944df032dbd99d4d969e3d5f745489186
# SCE-REL AUTHORITY-REPIN: the pin moved 95015fcb -> 575ed15e; only the authority-revision fields
# and digests derived from them differ (field-diff proof: docs/evidence/sce-rel/AUTHORITY-REPIN.md).
# Previous pin: 455c0b5af296599d48886ce1124234fa9ba3b8022c1905170b54e9a613bc587c
# SCE-REL MR14 (A): version 0.19.0 -> 0.20.0, version-only (previous IR
# 51ddccf39fd29acb88ba96c4d700e9e98eedcc6826877efce23d674af001d85b, receipt
# 5dc757b3d6790de77af4f77147f42c9a3e2a063f658745415c4ba6a6d80631dd).
# SCE-REPIN: the pin moved 575ed15e -> 88f6f96c; only authority_revision and the manifest digest
# derived from it differ in the IR; the receipt also binds the re-vendored binding_catalog digest
# (inputs[1]) and the profile digest (field-diff proof: docs/evidence/state-first/SCE-REPIN.md).
# Previous IR 481dcc1be35c9d0fb1fc7ea990f3e943b8b3a9de6c62db754489c9a0fb912e22, receipt
# 60b0f50afedb6b80868a3893f1be206b995246635b98e356cd03563921366b27.
# R1 v0.21.0 (B17, CNV-16): version 0.20.0 -> 0.21.0, version-only (previous IR
# 1938c5e82a7ab1076c038363fc57993edbd5c1a5bfd482d8c3dafe8412bd1e02, receipt
# 749ad4bfdc2fa707edbe8f3991626b2115f9690aa6e1c060ace13551cf25a147;
# docs/release/v0.21.0/VERSION-RESTAMP.md).
# v0.22.0 (B17): version 0.21.0 -> 0.22.0, version-only (previous IR f3295ce637c4873fcd7fcd2a7c8086a219b8fbc58f0310a7fa667b41d75945a5; docs/release/v0.22.0/VERSION-RESTAMP.md).
# v0.22.1: version 0.22.0 -> 0.22.1, version-only (previous IR b0c085af25d24565de468eb9ec3f5bb6ebe12bb2180c91da80d0ed9ad5adcf36; docs/release/v0.22.1/VERSION-RESTAMP.md).
# v3.62.0 pin (docs/adr/0012): the pin moved 88f6f96c -> 218057b0. In the IR authority_revision,
# the two manifest digests derived from it and target.transport_technology (gate-sdk ->
# gate-sdk-transport, the Foundation's rename) differ; the receipt also binds the two re-vendored
# catalog digests (inputs[1], inputs[3]) and the profile digest (field-diff proof:
# docs/evidence/authority-pin-v3.62.0/PIN-MOVE.md). Previous IR
# 4c7fa7603aa9a7996a914605c171e08218d6918579ff88a51b009fa6f70996b3, receipt
# e1ae2bd2d01c22812d7ffded4608b705fc6d1e87f2779e38692a4d53cf2b2101.
# v0.24.0: version 0.23.0 -> 0.24.0, version-only (previous IR f712c64e3e786fdd45e03614fa45382f1a2e8ab07b304bf9233e9f580d9a50a6; docs/release/v0.24.0/VERSION-RESTAMP.md).
# v3.63.0 pin (docs/adr/0021): authority_revision and the two manifest digests derived from it (previous IR
# 28c142ceffb197c8a592ac2318631a1f4727452ff65bb3a4fbc8417ceea58846; docs/evidence/authority-pin-v3.63.0/PIN-MOVE.md).
# v3.64.0 pin (docs/adr/0022): the same three fields (previous IR
# ab9607cd797b4edddc8c4f72a6b921cda038742ba2ecde57da66826404667022; docs/evidence/authority-pin-v3.64.0/PIN-MOVE.md).
# v0.25.0: version 0.24.0 -> 0.25.0, version-only (previous IR
# 4906101abc07b69398a462ac1e5c60a19f0f8404782adde724be3a94fe905c6c; docs/release/v0.25.0/VERSION-RESTAMP.md).
# v3.66.0 pin (docs/adr/0026; docs/evidence/authority-pin-v3.66.0/PIN-MOVE.md): previous
# 4f5e86900335661a747f486bf4ce58d80bc55a12e26f870681356cfc53fe48e5.
# v3.67.0 pin (docs/adr/0028; docs/evidence/authority-pin-v3.67.0/PIN-MOVE.md): previous
# 0ab723f08a241de051078bf0c5e17c35375df88a6b049d4d05fca0917d220478.
# v3.67.1 pin (docs/adr/0033; docs/evidence/authority-pin-v3.67.1/PIN-MOVE.md): previous
# b93ace569b308a3de6449d3d026087c395c3279fe9a16fda261370194c5a09f9.
# v0.26.0: version 0.25.0 -> 0.26.0, version-only (docs/release/v0.26.0/VERSION-RESTAMP.md): previous
# 226beaf326369bc994d61303d6136690f5261f29ec6819881c58fff6588767ef.
# v0.27.0: version 0.26.0 -> 0.27.0, version-only (docs/release/v0.27.0/VERSION-RESTAMP.md): previous
# 6068ccb067b2e6b5f402867e514fbad148573f174485340ddab36cde766aabc5.
_V1_IR_SHA256 = "b40dcfcf56cea84e00712cccb2527883cf5c86ba387155c59d7a74cea60aed0a"
# Re-pinned by W2-3 for the same cause: the receipt's only moved fields are derived from the two
# digests above (inputs[0].digest, output.digest, receipt_digest, receipt_identity). Previous pin
# (origin/main 5b59a66): 347c44f1b4816619720a9498ec9fd160fa28beb3ab211ea1785fa77dd050d9e4
# Previous pin (SCE-REL AUTHORITY-REPIN): bfc7bb0ef2a7d885ddfe778d2f4e40314dff701c1b43842ab676f46b3f2e790a
# R1 v0.21.0 (B17, CNV-16): version 0.20.0 -> 0.21.0, version-only (previous:
# 749ad4bfdc2fa707edbe8f3991626b2115f9690aa6e1c060ace13551cf25a147;
# docs/release/v0.21.0/VERSION-RESTAMP.md).
# v0.22.0 (B17): version 0.21.0 -> 0.22.0, version-only (previous: 2540bd4297b78d2e6d482e790531582afd073f9e19d81b3219c3471103f77d62).
# v0.22.1: version 0.22.0 -> 0.22.1, version-only (previous: e2179072177a8eee818ba4001040632743899bcf29d06b81868aea535e5c6d0a).
# PR #230 (F-230-6): verification_basis gains residual_obligations, the digest of the residuals document
# written beside the IR; the IR bytes above do not move (previous: 6b842e41190661671fc6e9bcd72e12bda203f0f80c47012fc8213744236d5600).
# v0.24.0: version 0.23.0 -> 0.24.0, version-only (previous: cd9c386b5cb4fd4c56160b26e7a4bdb3e86c5ed31a62b0380f1eade95f6854b1; docs/release/v0.24.0/VERSION-RESTAMP.md).
# v3.63.0 pin: the revision, the binding catalog's digest and what derives from them (previous:
# 0eb862b0e54766b95bb83c3215b0f5a784eaeabe704620d866fa2becbb9f370d).
# v3.64.0 pin (docs/adr/0022): previous pin d1fe6d246128bd52e6b2cc996e69fb57f3b0257223a87bbe3c806d5545faa355.
# v0.25.0: version 0.24.0 -> 0.25.0, version-only (previous: 9b8f9d0fe3cb932c29b0fa49f92184de2162592d8a5a8349762b3625e3a93b8a; docs/release/v0.25.0/VERSION-RESTAMP.md).
# v3.66.0 pin (docs/adr/0026; docs/evidence/authority-pin-v3.66.0/PIN-MOVE.md): previous
# 8cf53ac498a046a0a11645eee8bae9c5575c08ed83a60692b29e579b4c011957.
# v3.67.0 pin (docs/adr/0028; docs/evidence/authority-pin-v3.67.0/PIN-MOVE.md): previous
# acf48d47c4da8022a336496ce28a9780c26c72e81a439025ddc3c6a8597299f5.
# v3.67.1 pin (docs/adr/0033; docs/evidence/authority-pin-v3.67.1/PIN-MOVE.md): previous
# 2d885a5fb7fd8c31475c36ffdfb5888a620d295b126dff9d0835c8c97c994f25.
# v0.26.0: version 0.25.0 -> 0.26.0, version-only (docs/release/v0.26.0/VERSION-RESTAMP.md): previous
# 305940a6782caa8e40935199c8749a87cdc09c8a805852933f9d098c33500900.
# v0.27.0: version 0.26.0 -> 0.27.0, version-only (docs/release/v0.27.0/VERSION-RESTAMP.md): previous
# 4a2caf29813e718761794d6316cf10edeb6c0816900ad04e203d70cc74907a22.
# CORE-COMPILATION: the manifest has no conformance.compilation while nothing is compiled. With that record put
# back, every pin here holds unchanged (docs/campaigns/SCE-FULL-PRODUCT-REALIZATION-01/lanes/CORE-COMPILATION.md).
# Previous values: 5711af81… and f39702c5….
_V1_RECEIPT_SHA256 = "85a7aea09fd8d6dd403ad1b42ef3691648c0014b97a2cc10450a423c62b1dfea"

_V2_SCHEMA_TEXT = r"""schema: l9.schema-definition/v1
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
  programmatic contract survives lowering (Quantum-L9/.github#305). Every v1 field, requirement and rule is unchanged.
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
- no_disposition_named_or_implied_other_than_generable_bound_or_unresolved
- provenance_digests_equal_the_manifest_provenance_digests
- implementation_ir_adds_no_product_meaning_and_is_never_semantic_authority
enforcement:
  structural: This schema, through the l9.schema-definition/v1 interpreter.
  semantic_rules: implementation-contract-validator/v1 (solver_catalog.yaml, stage implementation). The v1 interpreter
    checks shape only; the rules above are cross-field obligations that solver must check against the consumed
    manifest and the selected target binding.
"""


# ─────────────────────────────────────────────────────────────────────────────
# Fixtures
# ─────────────────────────────────────────────────────────────────────────────


def _blob(raw: bytes) -> str:
    return hashlib.sha1(
        b"blob %d\0" % len(raw) + raw, usedforsecurity=False
    ).hexdigest()


def _candidate_store(tmp_path, *, schema=None, technology=None, binding=None):
    """A git repository whose one commit holds the candidate catalogs; returns (root, rev)."""
    root = tmp_path / "candidate-authority"
    semantics = root / "semantics"
    semantics.mkdir(parents=True)
    (semantics / "implementation_ir_v2.schema.yaml").write_bytes(
        _V2_SCHEMA_TEXT.encode() if schema is None else schema
    )
    (semantics / "binding_catalog.yaml").write_bytes(
        (_ADMITTED_GITHUB / "binding_catalog.yaml").read_bytes()
        if binding is None
        else binding
    )
    (semantics / "technology_capabilities.yaml").write_bytes(
        (_ADMITTED_GITHUB / "technology_capabilities.yaml").read_bytes()
        if technology is None
        else technology
    )
    env = {
        **os.environ,
        "GIT_AUTHOR_NAME": "candidate",
        "GIT_AUTHOR_EMAIL": "candidate@invalid",
        "GIT_COMMITTER_NAME": "candidate",
        "GIT_COMMITTER_EMAIL": "candidate@invalid",
        "GIT_AUTHOR_DATE": "2026-12-06T00:00:00Z",
        "GIT_COMMITTER_DATE": "2026-12-06T00:00:00Z",
    }
    for command in (
        ["git", "init", "-q"],
        ["git", "add", "semantics"],
        ["git", "-c", "commit.gpgsign=false", "commit", "-q", "-m", "candidate"],
    ):
        subprocess.run(command, cwd=root, env=env, check=True)
    revision = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    return root / ".git", revision


def _w2_surfaces():
    """The W2 witness entry, read from its evidence file at the cited lines 154-157."""
    raw = _W2_TOPOLOGY.read_text()
    lines = raw.splitlines()
    assert lines[153:157] == [
        "  public_programmatic_surfaces:",
        "  - id: mission_demand",
        "    capability_ref: l9.cognitive-runtime.capability/mission-demand",
        "    contract_ref: l9.cognitive-runtime.contract/mission-demand@1",
    ]
    surfaces = yaml.safe_load(raw)["interfaces"]["public_programmatic_surfaces"]
    assert surfaces == [
        {
            "id": "mission_demand",
            "capability_ref": "l9.cognitive-runtime.capability/mission-demand",
            "contract_ref": "l9.cognitive-runtime.contract/mission-demand@1",
        }
    ]
    return surfaces


def _declare(args, surfaces):
    """Declare *surfaces* and serve them, as the witness topology does (:161-164).

    Each surface's contract is a product-owned schema on an inbound port. A surface no inbound
    port serves is refused before any IR exists (test_composition_root_consumer_lifecycle).
    """
    contracts = [s["contract_ref"] for s in surfaces if "contract_ref" in s]

    def mutate(topology):
        topology.setdefault("interfaces", {})["public_programmatic_surfaces"] = surfaces
        topology["ports"]["inbound"][0]["contract_refs"] += contracts

    _rewrite_topology(args, mutate)
    schemas = Path(args["repository_path"]).parent / "contracts/schemas"
    for index, ref in enumerate(contracts):
        (schemas / f"Surface{index}.schema.json").write_text(
            json.dumps({"$id": ref, "type": "object"})
        )


def _candidate(args, root, revision, gate=IMPLEMENTATION_IR_V2_PENDING_ADMISSION_GATE):
    return candidate_implementation_authority(
        args["authority_lock_path"],
        gate=gate,
        authority_root=root,
        candidate_revision=revision,
    )


def _gated(tmp_path, surfaces=None):
    args = _state(tmp_path)
    if surfaces is not None:
        _declare(args, surfaces)
    root, revision = _candidate_store(tmp_path)
    product = compile_product(**args)
    candidate = _candidate(args, root, revision)
    built = compile_implementation(
        product,
        authority_lock_path=args["authority_lock_path"],
        repository_path=args["repository_path"],
        target_binding=_BINDING,
        candidate=candidate,
    )
    return args, product, candidate, built


def _cli(args, out, *extra):
    return main(
        [
            "implementation-build",
            "--topology",
            str(args["topology_path"]),
            "--repository-spec",
            str(args["repository_path"]),
            "--workflow-spec",
            str(args["workflow_path"]),
            "--authority-lock",
            str(args["authority_lock_path"]),
            "--contract-catalog",
            str(args["contract_catalog_path"]),
            "--target-binding",
            _BINDING,
            "--output-dir",
            str(out),
            *extra,
        ]
    )


def _gate_args(root, revision, gate=IMPLEMENTATION_IR_V2_PENDING_ADMISSION_GATE):
    return (
        "--pending-admission-gate",
        gate,
        "--candidate-authority-root",
        str(root),
        "--candidate-authority-revision",
        revision,
    )


def test_carried_v2_schema_is_the_exact_candidate_blob():
    raw = _V2_SCHEMA_TEXT.encode()
    assert _blob(raw) == _V2_SCHEMA_BLOB
    document = yaml.safe_load(raw)
    assert document["artifact_id"] == "l9.schema/implementation-ir@2"
    assert document["successor_of"] == "l9.schema/implementation-ir@1"
    # Every v2 rule is implemented, and v2 adds exactly two rules to the v1 set.
    assert set(V2_RULE_CHECKS) == set(document["semantic_rules"])
    assert set(V2_RULE_CHECKS) - set(RULE_CHECKS) == {
        "public_programmatic_surfaces_are_exactly_the_manifest_interfaces_public_programmatic"
        "_surfaces_preserved_entry_for_entry_in_order_and_present_exactly_when_the_manifest"
        "_declares_them",
        "a_manifest_public_programmatic_surface_entry_lacking_id_capability_ref_or_contract_ref"
        "_or_carrying_any_other_key_is_an_unresolved_realization_and_is_never_lowered"
        "_truncated_or_completed",
    }


# ─────────────────────────────────────────────────────────────────────────────
# v1 unchanged
# ─────────────────────────────────────────────────────────────────────────────


def test_default_v1_emission_is_byte_identical_to_main(tmp_path):
    _, built = _compile(_state(tmp_path))
    ir = yaml.safe_dump(built.implementation_ir, sort_keys=True, allow_unicode=True)
    receipt = yaml.safe_dump(built.receipt, sort_keys=True, allow_unicode=True)
    assert hashlib.sha256(ir.encode()).hexdigest() == _V1_IR_SHA256
    assert hashlib.sha256(receipt.encode()).hexdigest() == _V1_RECEIPT_SHA256
    assert built.implementation_ir["schema"] == IMPLEMENTATION_IR_SCHEMA
    assert "pending_admission" not in built.receipt["governing_coordinates"]
    assert built.receipt["verification_basis"]["residual_obligations"] == {
        "ref": built.residuals["schema"],
        "digest": built.residuals["document_digest"],
    }


def test_v1_never_carries_public_surfaces_even_when_declared(tmp_path):
    args = _state(tmp_path)
    _declare(args, _w2_surfaces())
    _, built = _compile(args)
    assert built.implementation_ir["schema"] == IMPLEMENTATION_IR_SCHEMA
    assert "public_programmatic_surfaces" not in built.implementation_ir["interfaces"]


# ─────────────────────────────────────────────────────────────────────────────
# v2 preservation
# ─────────────────────────────────────────────────────────────────────────────


def test_v2_preserves_the_w2_witness_surfaces_field_by_field(tmp_path):
    witness = _w2_surfaces()
    _, product, _, built = _gated(tmp_path, witness)
    ir = built.implementation_ir
    assert ir["schema"] == IMPLEMENTATION_IR_V2_SCHEMA
    emitted = ir["interfaces"]["public_programmatic_surfaces"]
    assert len(emitted) == len(witness)
    for source, entry in zip(witness, emitted):
        for field in ("id", "capability_ref", "contract_ref"):
            assert entry[field] == source[field]
        assert set(entry) == set(source)
    assert (
        product.product_manifest["interfaces"]["public_programmatic_surfaces"]
        == emitted
    )
    # Every v1 field is unchanged: the v2 IR without its one new field is the v1 IR shape.
    v1 = _compile(_state(tmp_path / "v1"))[1].implementation_ir
    assert set(ir) == set(v1)


def test_v2_preserves_order_and_presence_exactly(tmp_path):
    many = [
        {
            "id": f"s{i}",
            "capability_ref": f"c.cap/s{i}",
            "contract_ref": f"c.contract/s{i}@1",
        }
        for i in (3, 1, 2)
    ]
    ir = _gated(tmp_path / "many", many)[3].implementation_ir
    assert ir["interfaces"]["public_programmatic_surfaces"] == many
    empty = _gated(tmp_path / "empty", [])[3].implementation_ir
    assert empty["interfaces"]["public_programmatic_surfaces"] == []
    absent = _gated(tmp_path / "absent")[3].implementation_ir
    assert "public_programmatic_surfaces" not in absent["interfaces"]


def test_v2_validator_refuses_any_departure_from_the_manifest(tmp_path):
    _, product, candidate, built = _gated(tmp_path, _w2_surfaces())
    rule = (
        "public_programmatic_surfaces_are_exactly_the_manifest_interfaces_public_programmatic"
        "_surfaces_preserved_entry_for_entry_in_order_and_present_exactly_when_the_manifest"
        "_declares_them"
    )

    def violated(ir):
        return {
            v["rule"]
            for v in implementation_ir_violations(
                ir,
                manifest=product.product_manifest,
                resolved=product.resolved,
                authority=candidate.authority,
                repo_root=Path(tmp_path / "l9-state"),
            )
        }

    good = built.implementation_ir
    assert violated(good) == set()
    altered = yaml.safe_load(yaml.safe_dump(good))
    altered["interfaces"]["public_programmatic_surfaces"][0]["contract_ref"] = "x.y/z@1"
    assert violated(altered) == {rule}
    dropped = yaml.safe_load(yaml.safe_dump(good))
    del dropped["interfaces"]["public_programmatic_surfaces"]
    assert violated(dropped) == {rule}


@pytest.mark.parametrize(
    "mutate",
    [
        lambda e: {**e, "implementation_ref": "pkg/api.py::Api"},
        lambda e: {k: v for k, v in e.items() if k != "contract_ref"},
        lambda e: {k: v for k, v in e.items() if k != "id"},
    ],
    ids=["extra_key", "missing_contract_ref", "missing_id"],
)
def test_a_malformed_surface_entry_is_never_lowered_truncated_or_completed(
    tmp_path, mutate
):
    """The audited v2 rule: such an entry is an unresolved realization, never lowered."""
    entry = mutate(_w2_surfaces()[0])
    with pytest.raises(UnsatisfiedPrecondition) as refused:
        _gated(tmp_path, [entry])
    (found,) = refused.value.diagnostics["entries"]
    assert found["index"] == 0
    assert found["missing"] or found["extra"]
    # The validator names the rule for any IR that would carry such an entry.
    args, product, candidate, built = _gated(tmp_path / "good", _w2_surfaces())
    manifest = yaml.safe_load(yaml.safe_dump(product.product_manifest))
    manifest["interfaces"]["public_programmatic_surfaces"] = [entry]
    rules = {
        v["rule"]
        for v in implementation_ir_violations(
            built.implementation_ir,
            manifest=manifest,
            resolved=product.resolved,
            authority=candidate.authority,
            repo_root=Path(args["repository_path"]).parent,
        )
    }
    assert (
        "a_manifest_public_programmatic_surface_entry_lacking_id_capability_ref_or_contract_ref"
        "_or_carrying_any_other_key_is_an_unresolved_realization_and_is_never_lowered"
        "_truncated_or_completed"
    ) in rules


def test_v2_emission_is_byte_deterministic(tmp_path):
    first = _gated(tmp_path / "a", _w2_surfaces())[3]
    second = _gated(tmp_path / "b", _w2_surfaces())[3]
    assert yaml.safe_dump(first.implementation_ir) == yaml.safe_dump(
        second.implementation_ir
    )
    assert yaml.safe_dump(first.receipt) == yaml.safe_dump(second.receipt)


# ─────────────────────────────────────────────────────────────────────────────
# C1: the opt-in is off by default and fails closed
# ─────────────────────────────────────────────────────────────────────────────


def test_c1_gate_is_off_by_default(tmp_path, capsys):
    args = _state(tmp_path)
    _declare(args, _w2_surfaces())
    assert _cli(args, tmp_path / "out") == 0
    report = yaml.safe_load(capsys.readouterr().out)
    assert report["status"] == "realizable" and "pending_admission" not in report
    ir = yaml.safe_load((tmp_path / "out/implementation-ir.yaml").read_text())
    assert ir["schema"] == IMPLEMENTATION_IR_SCHEMA


@pytest.mark.parametrize(
    "gate",
    [
        "l9.semantic-compiler.gate/membership-closure-pending-foundation-admission@1",
        IMPLEMENTATION_IR_V2_PENDING_ADMISSION_GATE + " ",
        "",
    ],
    ids=["other_named_gate", "near_miss", "empty"],
)
def test_c1_unknown_gate_fails_closed(tmp_path, capsys, gate):
    args = _state(tmp_path)
    root, revision = _candidate_store(tmp_path)
    assert _cli(args, tmp_path / "out", *_gate_args(root, revision, gate)) == 2
    report = yaml.safe_load(capsys.readouterr().out)
    assert report["typed_failure"] == "l9.semantic-compiler.error/INVALID_REQUEST"
    assert not (tmp_path / "out/implementation-ir.yaml").exists()
    with pytest.raises(InvalidRequest):
        _candidate(args, root, revision, gate)


def test_c1_candidate_inputs_without_the_gate_are_refused(tmp_path, capsys):
    args = _state(tmp_path)
    root, revision = _candidate_store(tmp_path)
    for extra in (
        ("--candidate-authority-revision", revision),
        ("--candidate-authority-root", str(root)),
    ):
        assert _cli(args, tmp_path / "out", *extra) == 2
        report = yaml.safe_load(capsys.readouterr().out)
        assert report["typed_failure"] == "l9.semantic-compiler.error/INVALID_REQUEST"
        assert not (tmp_path / "out/implementation-ir.yaml").exists()


def test_c1_gate_without_an_exact_candidate_fails_closed(tmp_path):
    args = _state(tmp_path)
    root, revision = _candidate_store(tmp_path)
    for bad_root, bad_revision in ((None, revision), (root, None), (root, "HEAD")):
        with pytest.raises(InvalidRequest):
            _candidate(args, bad_root, bad_revision)
    wrong = _V2_SCHEMA_TEXT.replace(
        "artifact_id: l9.schema/implementation-ir@2",
        "artifact_id: l9.schema/implementation-ir@3",
    )
    other_root, other_revision = _candidate_store(
        tmp_path / "wrong", schema=wrong.encode()
    )
    with pytest.raises(InvalidSpec):
        _candidate(args, other_root, other_revision)


# ─────────────────────────────────────────────────────────────────────────────
# C2: every output under the gate is labelled pending admission
# ─────────────────────────────────────────────────────────────────────────────


def test_c2_every_gated_output_is_labelled_pending_admission(tmp_path, capsys):
    args = _state(tmp_path)
    _declare(args, _w2_surfaces())
    root, revision = _candidate_store(tmp_path)
    assert _cli(args, tmp_path / "out", *_gate_args(root, revision)) == 0
    report = yaml.safe_load(capsys.readouterr().out)
    assert report["status"] == "pending_admission"
    assert (
        report["pending_admission"]["status"] == IMPLEMENTATION_IR_V2_PENDING_ADMISSION
    )
    assert report["pending_admission"]["admitted"] is False
    receipt = yaml.safe_load(
        (tmp_path / "out/implementation-ir.receipt.yaml").read_text()
    )
    label = receipt["governing_coordinates"]["pending_admission"]
    assert label["status"] == IMPLEMENTATION_IR_V2_PENDING_ADMISSION
    assert label["gate"] == IMPLEMENTATION_IR_V2_PENDING_ADMISSION_GATE
    assert label["admitted"] is False
    assert label["candidate_authority_revision"] == revision
    assert {c["authority_status"] for c in label["candidate_catalogs"]} == {"candidate"}
    assert (
        receipt["governing_coordinates"]["authority_status"] == "candidate_not_admitted"
    )
    assert receipt["output"]["ref"] == IMPLEMENTATION_IR_V2_SCHEMA
    ir = yaml.safe_load((tmp_path / "out/implementation-ir.yaml").read_text())
    assert ir["authority"]["authority_revision"] == f"Quantum-L9/.github@{revision}"


# ─────────────────────────────────────────────────────────────────────────────
# C3: the admitted revision pin (575ed15e since SCE-REL AUTHORITY-REPIN) is never moved
# ─────────────────────────────────────────────────────────────────────────────


def test_c3_the_admitted_pin_is_never_moved(tmp_path):
    assert _CANONICAL_AUTHORITY_REVISION == _ADMITTED_PIN
    args = _state(tmp_path)
    lock_before = Path(args["authority_lock_path"]).read_bytes()
    _, _, candidate, _ = _gated(tmp_path / "gated", _w2_surfaces())
    assert product_compiler._CANONICAL_AUTHORITY_REVISION == _ADMITTED_PIN
    assert candidate.label["admitted_authority_revision"] == _ADMITTED_PIN
    assert candidate.label["manifest_authority_revision"] == _ADMITTED_PIN
    assert (
        implementation_authority(args["authority_lock_path"]).revision == _ADMITTED_PIN
    )
    assert Path(args["authority_lock_path"]).read_bytes() == lock_before
    assert Path("semantics.lock.yaml").read_text().count(_ADMITTED_PIN) > 0


def test_c3_a_candidate_that_changes_an_admitted_catalog_is_refused(tmp_path):
    args = _state(tmp_path)
    changed = (
        _ADMITTED_GITHUB / "technology_capabilities.yaml"
    ).read_bytes() + b"# changed\n"
    root, revision = _candidate_store(tmp_path, technology=changed)
    with pytest.raises(RevisionMismatch):
        _candidate(args, root, revision)


# ─────────────────────────────────────────────────────────────────────────────
# C4: REVISION_MISMATCH outside the opt-in stays a refusal; the existing test is unchanged
# ─────────────────────────────────────────────────────────────────────────────


def test_c4_candidate_revision_outside_the_gate_stays_revision_mismatch(tmp_path):
    from test_product import _derived_state

    from l9_semantic_compiler.product.compiler import generate_product_lock

    args = _derived_state(tmp_path, generate=False)
    with pytest.raises(RevisionMismatch) as refused:
        generate_product_lock(
            topology_path=args["topology_path"],
            repository_path=args["repository_path"],
            workflow_path=args["workflow_path"],
            authority_root=args["authority_root"],
            authority_revision=_CANDIDATE_HEAD,
            lock_path=args["authority_lock_path"],
        )
    assert refused.value.diagnostics == {
        "requested_revision": _CANDIDATE_HEAD,
        "verified_revision": _ADMITTED_PIN,
    }
    assert not Path(args["authority_lock_path"]).exists()


def test_c4_the_existing_revision_mismatch_test_is_unchanged():
    import test_product

    source = inspect.getsource(
        test_product.test_the_replaced_authority_revision_is_no_longer_admitted
    )
    assert hashlib.sha256(source.encode()).hexdigest() == (
        "a4056a9d46c8df9d3b2585a6fc6ac2034cee8560f1d4c41e6b101c6d2129443d"
    )


# ─────────────────────────────────────────────────────────────────────────────
# C5: no consumer path can read the output as admitted
# ─────────────────────────────────────────────────────────────────────────────


def test_c5_no_consumer_reads_candidate_output_as_admitted(tmp_path):
    args, product, _, built = _gated(tmp_path, _w2_surfaces())
    out = tmp_path / "out"
    write_implementation_build(built, out)
    with pytest.raises(UnsatisfiedPrecondition):
        verify_implementation_build(out)
    with pytest.raises(UnsatisfiedPrecondition):
        compile_node(
            product,
            built,
            authority_lock_path=args["authority_lock_path"],
            repository_path=args["repository_path"],
            packaging_mode="reference",
        )
    # A v1-shaped IR is refused too while its receipt carries the label.
    with pytest.raises(UnsatisfiedPrecondition):
        refuse_pending_admission(
            {**built.implementation_ir, "schema": IMPLEMENTATION_IR_SCHEMA},
            built.receipt,
        )
    # The admitted path is unaffected.
    _, admitted = _compile(_state(tmp_path / "admitted"))
    refuse_pending_admission(admitted.implementation_ir, admitted.receipt)


# ─────────────────────────────────────────────────────────────────────────────
# C6: nothing claims operational realization
# ─────────────────────────────────────────────────────────────────────────────


def test_c6_nothing_claims_operational_realization(tmp_path, capsys):
    _, _, candidate, built = _gated(tmp_path, _w2_surfaces())
    assert candidate.label["operational_realization"] == "not_claimed"
    label = built.receipt["governing_coordinates"]["pending_admission"]
    assert label["operational_realization"] == "not_claimed"
    args = _state(tmp_path / "cli")
    root, revision = _candidate_store(tmp_path / "cli")
    _cli(args, tmp_path / "out", *_gate_args(root, revision))
    report = yaml.safe_load(capsys.readouterr().out)
    assert report["status"] in {"pending_admission", "pending_admission_unresolved"}
    assert report["status"] != "realizable"
    assert report["pending_admission"]["operational_realization"] == "not_claimed"
