"""W2-RG02: dependency-package selection and lowering behind the pending-admission candidate route.

Spec: docs/campaigns/scu-2026-12/W2-RG02.spec.md (acceptance A1-A7).

CANDIDATE, not admitted: l9.binding/python-dependency-package@1 is read from the candidate binding
catalog of Quantum-L9/.github#316 at the exact head consumed, _CANDIDATE_HEAD (26b0ba5c...). That
catalog is carried byte-exact below (_CANDIDATE_BINDING_CATALOG, git blob _CANDIDATE_BINDING_BLOB), as
IMPL-IR-V2 carries its v2 schema. To rebind a later #316 head, replace these three together.
"""

from __future__ import annotations

import ast
import copy
import hashlib
from pathlib import Path

import pytest
import yaml
from test_implementation import _compile, _state
from test_scu_impl_ir_v2_candidate import (
    _V1_IR_SHA256,
    _V1_RECEIPT_SHA256,
    _blob,
    _candidate,
    _candidate_store,
)

from l9_semantic_compiler.engine.errors import (
    InvalidTargetBinding,
    TargetCapabilityInsufficient,
)
from l9_semantic_compiler.passes import declared_selection as ds
from l9_semantic_compiler.passes.implementation import (
    IMPLEMENTATION_IR_V2_SCHEMA,
    select_declared_binding,
)
from l9_semantic_compiler.product.compiler import (
    _CANONICAL_CATALOG_PINS,
    compile_implementation,
    compile_product,
    write_implementation_build,
)

ROOT = Path(__file__).resolve().parents[1]
# CANDIDATE, not admitted (Quantum-L9/.github#316). The exact head consumed, and the catalog blob there.
_CANDIDATE_HEAD = "26b0ba5cae3176c6dfb90df15ad9bf1f9596ba33"
_CANDIDATE_BINDING_BLOB = "454e3187b6ce46bd5669452b3f3bf844e97bf8fc"
_CANDIDATE_LABEL = "candidate_not_admitted"
_DEPENDENCY_BINDING = "l9.binding/python-dependency-package@1"
_PYTHON = "technology_capabilities.yaml#technologies[python]"
_PRODUCT_KINDS = yaml.safe_load(
    (ROOT / "authority/admitted/.github/product_kinds.yaml").read_text("utf-8")
)

_CANDIDATE_BINDING_CATALOG = r"""schema: l9.binding-catalog/v1
artifact_id: l9.binding-catalog/global@1
canonical: true
authority:
  owner: Quantum-L9/.github
  scope: l9_global_binding_catalog
  authority_class: canonical
canonical_source:
  format: yaml
  artifact: binding_catalog.yaml
binding_families:
  provider:
    purpose: Map an abstract semantic port or capability requirement onto a concrete implementation provider.
  target:
    purpose: Map semantic or intermediate-representation concepts onto a concrete target artifact, runtime,
      language, framework, protocol, or execution environment.
  validation:
    purpose: Map a validation contract onto a mechanically checkable validator implementation without
      changing validation semantics.
bindings:
- id: l9.binding/json-schema-2020-12@1
  class: target
  source_ir: structural_requirements_ir
  target_ir: json_schema_ir
  target:
    technology: json-schema
    version: 2020-12
  schema_uri: https://json-schema.org/draft/2020-12/schema
  semantic_type_map:
    string:
      type: string
    integer:
      type: integer
    number:
      type: number
    boolean:
      type: boolean
    object:
      type: object
    array:
      type: array
    semantic_digest:
      type: string
      pattern: ^sha256:[0-9a-f]{64}$
    reference:
      type: string
      minLength: 1
    any: {}
  rules:
  - required_contract_field_maps_to_required_json_schema_field
  - enum_maps_to_enum
  - descriptions_may_be_preserved
  - unknown_semantic_type_fails_closed
  - binding_does_not_invent_field_type
- id: pytest/v1
  class: target
  source_ir: fixture_ir
  target_ir: pytest_ir
  target:
    technology: pytest
  maps:
    fixture_case: pytest_test_function
    given: setup_phase
    when.operation: system_under_test_call
    expect: pytest_assertions
  rules:
  - binding_declares_mapping
  - binding_does_not_perform_lowering
- id: pytest/v2
  class: target
  source_ir: fixture_ir
  target_ir: pytest_ir
  target:
    technology: pytest
  successor_of: pytest/v1
  maps:
    fixture_case: pytest_test_function
    given: setup_phase
    given.steps.interface_action: setup_system_under_test_call
    given.steps.port_fixture: setup_port_fixture
    given.steps.harness_control: setup_harness_control
    given.steps.precondition: setup_precondition_error_not_failure
    when.operation: system_under_test_call
    when.steps.sequence: ordered_system_under_test_calls
    when.steps.parallel: concurrently_issued_system_under_test_calls
    context: gate_invocation_context
    expect: pytest_assertions
    expect.observations.interface_action: post_call_observation_call
    expect.observations.harness_observation: post_call_harness_observation
    disposition.unresolved: unresolved_case_reported_never_passed
    expect.observations.context: gate_invocation_context_of_the_observation_call
    expect.group.count_where: exact_count_of_group_member_results_satisfying_every_where_clause
    expect.presence: path_resolution_check_where_absence_is_a_value_not_an_error
  rules:
  - binding_declares_mapping
  - binding_does_not_perform_lowering
  - unresolved_case_never_renders_as_a_passing_or_skipped_success
  - parallel_group_renders_as_concurrently_issued_calls_without_ordering_guarantee
  - setup_precondition_failure_renders_as_error_never_as_assertion_failure
  - value_references_resolve_from_recorded_step_results_only
  - harness_controls_and_observations_render_only_through_the_product_declared_harness_surface
  - context_renders_as_the_gate_invocation_context_of_its_step_and_never_as_request_payload
- id: l9.binding/repository-operations-pyproject@1
  class: target
  source_ir: repository_operations_ir
  target_ir: target_ir
  target:
    technology: toml
    artifact: pyproject.toml
    semantic_profile: python_project_metadata
  maps:
    package_identity: project_identity
    version_declaration: project_version_or_dynamic_version
    description: project_description
    python_runtime_constraint: project_requires_python
    dependency_intent: project_dependencies
    optional_dependency_groups: project_optional_dependencies
    cli_entrypoints: project_scripts
    build_system: build_system
    package_layout: package_discovery_configuration
  rules:
  - applies_only_when_python_ecosystem_is_resolved
  - package_identity_must_resolve_from_authoritative_repository_or_product_input
  - version_declaration_must_resolve_from_authoritative_versioning_intent
  - build_backend_and_build_requirements_must_be_authoritatively_resolved
  - dependency_ranges_and_groups_must_be_authoritatively_resolved
  - observed_imports_must_not_invent_dependency_constraints
  - projected_cli_entrypoint_must_be_authorized_and_observed_or_declared_build_output
  - unresolved_required_project_metadata_fails_closed
  - existing_pyproject_bytes_have_no_authority_or_preservation_privilege
  - rendering_is_deterministic_and_semantically_noncreative
- id: l9.binding/repository-operations-makefile@1
  class: target
  source_ir: repository_operations_ir
  target_ir: target_ir
  target:
    technology: makefile
    artifact: Makefile
    semantic_profile: repository_operator_facade
  maps:
    build: build
    test: test
    validate: validate
  rules:
  - first_binding_version_renders_only_build_test_validate
  - operation_must_be_resolved_and_applicable_before_target_is_emitted
  - recipe_must_come_from_resolved_repository_operation_realization
  - makefile_must_not_contain_unique_business_or_product_logic
  - make_target_name_does_not_create_operation_semantics
  - missing_unknown_blocked_or_not_applicable_operation_omits_target
  - dummy_success_targets_are_forbidden
  - existing_makefile_bytes_have_no_authority_or_preservation_privilege
  - additional_operator_targets_require_a_successor_binding_version
- id: l9.binding/python-gate-node@1
  class: target
  source_ir: implementation_ir
  target_ir: target_ir
  target:
    technology: python
    transport_technology: gate-sdk
    semantic_profile: gate_node_shell
  applies_to:
    product_kind: node
  maps:
    inbound_interface_action: gate_sdk_registered_action_handler
    action_request_contract: handler_request_validation_against_the_declared_contract
    consequential_operation: gate_runtime_idempotency_requirement
    forbidden_action: absent_registration
    inbound_port_implementation: bound_implementation_reference
    outbound_port: bound_port_interface_reference
    adapter_requirement: bound_adapter_implementation_reference
    composition_root: gate_sdk_node_app_factory
  rules:
  - consumes_only_implementation_ir_lowered_from_a_manifest_satisfying_the_resolved_manifest_gate
  - every_registered_action_is_exactly_one_manifest_interfaces_action_and_every_manifest_action_is_registered
  - registered_actions_are_reached_only_through_gate_sdk_transport
  - every_manifest_effects_consequential_operation_requires_gate_runtime_idempotency
  - forbidden_actions_are_never_registered
  - port_and_adapter_implementations_are_bound_by_manifest_implementation_ref_and_verified_not_regenerated
  - behavior_code_is_emitted_only_where_an_admitted_behavior_contract_determines_it
  - unresolved_action_contract_effect_port_adapter_or_implementation_ref_fails_closed
  - optional_port_without_a_declared_adapter_is_not_given_an_invented_adapter
  - binding_emits_no_http_route_authentication_peer_url_or_routing_logic
  - generated_artifacts_are_derived_and_never_semantic_authority
  - final_conformance_is_required_before_generated_artifacts_count_as_realized
  - existing_target_bytes_have_no_authority_or_preservation_privilege
  - rendering_is_deterministic_and_semantically_noncreative
- id: l9.binding/python-dependency-package@1
  class: target
  source_ir: implementation_ir
  target_ir: target_ir
  target:
    technology: python
    semantic_profile: dependency_package
  applies_to:
    product_kind: dependency
  maps:
    public_programmatic_surface: package_public_api_surface
    inbound_port_implementation: bound_implementation_reference
    outbound_port: bound_port_interface_reference
    adapter_requirement: bound_adapter_implementation_reference
    installable_artifact: l9.binding/repository-operations-pyproject@1
  selection:
    phase: selection
    rule: Selection reads only declared paths of the resolved ProductManifest and admitted catalogs. It demands nothing
      that only realization produces. An undecidable predicate is a typed unknown with an owner, never a selection.
    product_kind:
      path: product.kind
      selected_when: equals dependency
      otherwise: refused
    kind_exception:
      path: product.kind_exception_ref
      selected_when: absent
      otherwise: not_selected
      protected_requirements_remain: Every product_kinds.yaml#kind_exception_model.protected_requirements entry the binding
        maps (installable_artifact, public_programmatic_contract) stays in force as an unresolved realization; not
        selecting this binding never discharges it.
    gate_exposure:
      grounded_in: product_kinds.yaml#kinds.dependency.forbidden
      forbidden: implicit_gate_registration
      selection_path: none
      carried_as: unresolved_realization
      protected_requirements_remain: No admitted ProductTopology path declares Gate registration (interfaces.actions is a
        plain interface_entry_list), so Gate exposure is not a selection predicate. The dependency kind's forbidden
        implicit_gate_registration stays in force on every outcome that is not refused, as an unresolved realization
        requirement that only realization conformance discharges.
    python_ecosystem:
      resolved_when_any:
      - path: technology.language_constraints
        contains: technology_capabilities.yaml#technologies[python]
      - path: build.target_binding_refs
        contains: l9.binding/python-dependency-package@1
      incompatible_when_any:
      - path: technology.language_constraints
        contains_a_technology_ref_other_than: technology_capabilities.yaml#technologies[python]
      - path: build.target_binding_refs
        contains_a_binding_other_than_this_one_whose_source_ir_is: implementation_ir
      incompatible_result: incompatible_until_resolved
      otherwise: unknown
      unknown_code: python_ecosystem_unresolved
      unknown_owner: identity.semantic_owner
      not_resolved_by:
      - deployment.artifact_forms
      - deployment.deployment_unit
      - distribution.artifact_forms
      - consumption.public_entry_modes
      not_resolved_by_reason: Free strings with no admitted vocabulary. Reading an ecosystem from them would be inference
        from labels; they are carried as evidence only.
    distribution_form:
      status: unknown
      unknown_code: artifact_form_vocabulary_unadmitted
      unknown_owner: Quantum-L9/.github
      reason: No admitted artifact-form vocabulary exists, so a declared artifact form neither selects nor refuses this
        binding.
  rules:
  - consumes_only_l9_implementation_ir_v2_lowered_from_a_manifest_satisfying_the_resolved_manifest_gate
  - applies_only_to_a_resolved_manifest_of_product_kind_dependency_and_every_other_kind_is_refused
  - the_package_public_api_surface_is_exactly_the_implementation_ir_interfaces_public_programmatic_surfaces
  - installable_package_metadata_is_rendered_only_through_l9_binding_repository_operations_pyproject_at_1
  - installable_artifact_is_realized_only_through_exactly_l9_binding_repository_operations_pyproject_at_1_and_only_when_this_bindings_python_ecosystem_predicate_resolves_otherwise_it_is_an_unresolved_realization
  - selection_is_not_realization_and_no_operational_realization_is_claimed_before_independent_conformance
  - emits_no_composition_root_process_entrypoint_or_lifecycle_control_because_the_consumer_owns_the_process_lifecycle
  - emits_no_gate_sdk_transport_gate_registration_or_constellation_runtime_identity
  - the_dependency_kinds_forbidden_implicit_gate_registration_stays_an_unresolved_realization_requirement_on_every_outcome_that_is_not_refused
  - port_and_adapter_implementations_are_bound_by_manifest_implementation_ref_and_verified_not_regenerated
  - behavior_code_is_emitted_only_where_an_admitted_behavior_contract_determines_it
  - unresolved_contract_port_adapter_or_implementation_ref_fails_closed
  - optional_port_without_a_declared_adapter_is_not_given_an_invented_adapter
  - binding_emits_no_http_route_authentication_peer_url_or_routing_logic
  - generated_artifacts_are_derived_and_never_semantic_authority
  - final_conformance_is_required_before_generated_artifacts_count_as_realized
  - existing_target_bytes_have_no_authority_or_preservation_privilege
  - rendering_is_deterministic_and_semantically_noncreative
- id: l9.binding/provider/mongodb@1
  class: provider
  provider:
    technology: mongodb
    semantic_ownership:
      implied: false
  fact_source:
    kind: vendor_documentation
    documentation: MongoDB Database Manual, https://www.mongodb.com/docs/manual/ (version selector "Version 9.0 (current)")
    retrieved: '2026-11-11'
    quotes_rematched_against_raw_page_html: '2026-11-12'
  server_version_range:
    min_inclusive: '9.0'
    max_exclusive: '9.1'
    basis: >
      Every fact below was read from the manual's current line, labelled Version
      9.0 on the retrieval date. Other server lines are Unknown until their own
      documentation is cited; deployments outside the range are
      incompatible_until_resolved for every token.
  deployment_profiles:
    - standalone
    - replica_set
    - sharded_cluster
  rules:
    - provider_does_not_become_semantic_owner
    - every_fact_names_a_defined_token_or_alias
    - a_provided_fact_cites_vendor_documentation_with_a_verbatim_quote
    - an_inferred_fact_is_labelled_inference_from_vendor_statements
    - a_fact_without_vendor_citation_is_unknown
    - runtime_qualification_is_a_separate_obligation_and_never_part_of_the_fact
  facts:
    transactions:
      status: provided
      fact_basis: vendor_statement
      requires_deployment: [replica_set, sharded_cluster]
      preconditions:
        - featureCompatibilityVersion at least 4.0 on a replica set and 4.2 on a sharded cluster
        - a transaction runs for less than transactionLifetimeLimitSeconds (60 s by default) or is aborted
      citations:
        - url: https://www.mongodb.com/docs/manual/core/transactions/
          quote: MongoDB supports distributed transactions, including transactions on replica sets and sharded clusters.
        - url: https://www.mongodb.com/docs/manual/core/transactions-production-consideration/
          quote: MongoDB standalone deployments do not support transactions.
        - url: https://www.mongodb.com/docs/manual/core/transactions-production-consideration/
          quote: the featureCompatibilityVersion for all members of the deployment must be at least
      runtime_qualification_obligation:
        probe_id: l9.probe/datastore/transactions@1
        deployment_profiles: [replica_set]
        status: not_executed
    conditional_updates:
      status: provided
      fact_basis: vendor_statement
      requires_deployment: []
      caveats:
        - the predicate must include the expected current value; a filter on the identifier alone loses concurrent updates
      citations:
        - url: https://www.mongodb.com/docs/manual/core/write-operations-atomicity/
          quote: In MongoDB, write operations are atomic on the single-document level, even if modifying multiple values.
        - url: https://www.mongodb.com/docs/manual/core/write-operations-atomicity/
          quote: include the expected current value in the update filter
        - url: https://www.mongodb.com/docs/manual/reference/command/findAndModify/
          quote: When modifying a single document, both findAndModify and the updateOne() method atomically update the document.
      runtime_qualification_obligation:
        probe_id: l9.probe/datastore/conditional-updates@1
        deployment_profiles: [replica_set]
        status: not_executed
    snapshot_isolation:
      status: provided
      fact_basis: inference_from_vendor_statements
      inference: >
        The vendor does not use the term snapshot isolation. Snapshot reads of
        majority-committed data at one point in time, together with a write
        conflict abort when a document modified outside the transaction is
        later modified inside it, match the token's guarantee.
      requires_deployment: [replica_set, sharded_cluster]
      preconditions:
        - transaction read concern "snapshot"
        - the transaction commits with write concern "majority"
      citations:
        - url: https://www.mongodb.com/docs/manual/reference/read-concern-snapshot/
          quote: provides its guarantees only if the transaction commits with write concern "majority"
        - url: https://www.mongodb.com/docs/manual/reference/read-concern-snapshot/
          quote: returns majority-committed data as it appears across shards from a specific single point in time in the recent past.
        - url: https://www.mongodb.com/docs/manual/core/transactions-production-consideration/
          quote: the transaction aborts because of a write conflict
      runtime_qualification_obligation:
        probe_id: l9.probe/datastore/snapshot-isolation@1
        deployment_profiles: [replica_set]
        status: not_executed
    serializable_isolation:
      status: unknown
      fact_basis: none
      note: >
        The vendor claims serializability only for single-document operations on
        a replica set in the absence of rollback, and states nothing about
        multi-document transactions or write skew.
      citations:
        - url: https://www.mongodb.com/docs/manual/core/read-isolation-consistency-recency/
          quote: is serializable only in the absence of a rollback
      runtime_qualification_obligation:
        probe_id: l9.probe/datastore/serializable-isolation@1
        deployment_profiles: [replica_set]
        status: not_executed
    replicated_durable_commit:
      status: provided
      fact_basis: vendor_statement
      requires_deployment: [replica_set, sharded_cluster]
      preconditions:
        - write concern "majority" set at the transaction level, not per operation
      caveats:
        - 'j: true alone does not prevent rollback after a primary failover'
        - 'w: 1 writes can be rolled back if the primary steps down before replication'
      citations:
        - url: https://www.mongodb.com/docs/manual/reference/write-concern/
          quote: have durably written the change to their local oplog
        - url: https://www.mongodb.com/docs/manual/reference/write-concern/
          quote: you set the write concern at the transaction level, not at the individual operation level
        - url: https://www.mongodb.com/docs/manual/core/transactions/
          quote: 'applies w: "majority" as the write concern when retrying'
      runtime_qualification_obligation:
        probe_id: l9.probe/datastore/replicated-durable-commit@1
        deployment_profiles: [replica_set]
        status: not_executed
    commit_outcome_unknown_signal:
      status: provided
      fact_basis: vendor_statement
      requires_deployment: [replica_set, sharded_cluster]
      provider_signal:
        ambiguous_commit: error label UnknownTransactionCommitResult
        retryable_abort: error label TransientTransactionError
      caveats:
        - the core transaction API retries neither label; the callback API may retry and run the callback more than once
      citations:
        - url: https://www.mongodb.com/docs/manual/core/transactions-in-applications/
          quote: To retry the commit operation if the commit encounters an UnknownTransactionCommitResult error.
        - url: https://www.mongodb.com/docs/manual/core/transactions-in-applications/
          quote: associated with the label "TransientTransactionError"
        - url: https://www.mongodb.com/docs/languages/python/pymongo-driver/current/crud/transactions/
          quote: this method may retry the commit or the entire transaction, which may invoke the callback multiple times by a single call to with_transaction().
      runtime_qualification_obligation:
        probe_id: l9.probe/datastore/commit-outcome-unknown-signal@1
        deployment_profiles: [replica_set]
        status: not_executed
    server_authoritative_time_in_update_expressions:
      status: provided
      fact_basis: vendor_statement
      requires_deployment: []
      citations:
        - url: https://www.mongodb.com/docs/manual/reference/aggregation-variables/
          quote: returns the same value for all members of the deployment
        - url: https://www.mongodb.com/docs/manual/tutorial/update-documents-with-aggregation-pipeline/
          quote: The operation uses the aggregation variable NOW for the current datetime.
        - url: https://www.mongodb.com/docs/manual/reference/method/db.collection.updateOne/
          quote: The aggregation variable NOW resolves to the current datetime value and remains the same throughout the pipeline.
      runtime_qualification_obligation:
        probe_id: l9.probe/datastore/server-time-update-expressions@1
        deployment_profiles: [replica_set]
        status: not_executed
    server_authoritative_time_in_query_filters:
      status: unknown
      fact_basis: none
      note: >
        No vendor page read shows the server time variable inside a query filter
        through $expr. It stays Unknown until a vendor citation or a passing
        live receipt is recorded.
      runtime_qualification_obligation:
        probe_id: l9.probe/datastore/server-time-query-filters@1
        deployment_profiles: [replica_set]
        status: not_executed
    unique_key:
      status: provided
      fact_basis: vendor_statement
      requires_deployment: []
      provider_signal:
        duplicate_key: error code 11000 DuplicateKey
      citations:
        - url: https://www.mongodb.com/docs/manual/core/index-unique/
          quote: A unique index ensures that the indexed fields do not store duplicate values
        - url: https://www.mongodb.com/docs/manual/reference/error-codes/
          quote: 11000 DuplicateKey
        - url: https://www.mongodb.com/docs/manual/reference/command/findAndModify/
          quote: Upserts can create duplicate documents, unless there is a unique index to prevent duplicates.
      runtime_qualification_obligation:
        probe_id: l9.probe/datastore/unique-key@1
        deployment_profiles: [replica_set]
        status: not_executed
    change_notifications:
      status: provided
      fact_basis: vendor_statement
      requires_deployment: [replica_set, sharded_cluster]
      citations:
        - url: https://www.mongodb.com/docs/manual/changestreams/
          quote: 'Change streams are available for replica sets and sharded clusters:'
      runtime_qualification_obligation:
        probe_id: l9.probe/datastore/change-notifications@1
        deployment_profiles: [replica_set]
        status: not_executed
    document_storage:
      status: unknown
      fact_basis: none
      note: No vendor citation was recorded for this token.
      runtime_qualification_obligation:
        probe_id: l9.probe/datastore/document-storage@1
        deployment_profiles: [replica_set]
        status: not_executed

validation_binding_families:
- LocalSATBinding
- GraphConstraintBinding
- SchemaBinding
- FixtureBinding
- ConformanceBinding
compatibility:
  provider: RequiredCapabilities ⊆ ProviderCapabilities
  target: RequiredTargetCapabilities ⊆ TargetCapabilities
  unknown_capability: incompatible_until_resolved
  optimization_permitted_only_after_compatibility: true
  provider_does_not_become_semantic_owner: true
  binding_selection_does_not_transform_source_ir: true
"""
_CATALOG = yaml.safe_load(_CANDIDATE_BINDING_CATALOG)


def _binding(catalog=None) -> dict:
    (found,) = [
        b for b in (catalog or _CATALOG)["bindings"] if b["id"] == _DEPENDENCY_BINDING
    ]
    return found


def _select(manifest, binding=None, catalog=None):
    return ds.evaluate_selection(
        manifest,
        binding_ref=_DEPENDENCY_BINDING,
        binding=binding or _binding(catalog),
        binding_catalog=catalog or _CATALOG,
        product_kinds=_PRODUCT_KINDS,
    )


@pytest.fixture(scope="module")
def self_build():
    """The compiler's own product (the E1-WITNESS self-host lock), compiled from the repository."""
    mp = pytest.MonkeyPatch()
    mp.chdir(ROOT)
    try:
        yield compile_product()
    finally:
        mp.undo()


def _gated_self(tmp_path, self_build, monkeypatch):
    monkeypatch.chdir(ROOT)
    root, revision = _candidate_store(
        tmp_path, binding=_CANDIDATE_BINDING_CATALOG.encode()
    )
    candidate = _candidate(
        {"authority_lock_path": "semantics.lock.yaml"}, root, revision
    )
    return compile_implementation(
        self_build,
        authority_lock_path="semantics.lock.yaml",
        repository_path="repository-spec.yaml",
        target_binding=_DEPENDENCY_BINDING,
        candidate=candidate,
    ), candidate


def test_the_carried_candidate_catalog_is_the_audited_blob():
    """The carried bytes are the #316 catalog blob at _CANDIDATE_HEAD.

    At 575ed15e that blob was a candidate and the admitted catalog did not carry the dependency
    binding. SCE-REPIN re-baseline: admitted v3.55.0 at 88f6f96c carries exactly this blob, so the
    admitted catalog was byte-identical to the carried candidate and named the binding.

    v3.62.0 pin (218057b0, docs/adr/0012): the admitted catalog moved on (a transport id rename
    in python-gate-node@1 and one added validation binding), so the carried blob is now the
    88f6f96c replay copy. The dependency binding entry itself is unchanged: the admitted catalog
    still names it exactly once, identical to the carried candidate's entry.
    """
    from l9_semantic_compiler.product.compiler import _HISTORICAL_REPLAY_CATALOG_PINS

    assert _blob(_CANDIDATE_BINDING_CATALOG.encode()) == _CANDIDATE_BINDING_BLOB
    assert len(_CANDIDATE_HEAD) == 40
    replay_raw = (ROOT / "authority/replay/88f6f96c/binding_catalog.yaml").read_bytes()
    assert _blob(replay_raw) == _CANDIDATE_BINDING_BLOB
    prior_pin = "88f6f96c2c1d7b61d7be3ede05df603f2174110b"
    assert (
        _HISTORICAL_REPLAY_CATALOG_PINS[prior_pin]["binding_catalog.yaml"][1]
        == _CANDIDATE_BINDING_BLOB
    )
    admitted_raw = (
        ROOT / "authority/admitted/.github/binding_catalog.yaml"
    ).read_bytes()
    assert _blob(admitted_raw) == _CANONICAL_CATALOG_PINS["binding_catalog.yaml"][1]
    assert _blob(admitted_raw) != _CANDIDATE_BINDING_BLOB
    admitted = yaml.safe_load(admitted_raw)
    assert [b["id"] for b in admitted["bindings"]].count(_DEPENDENCY_BINDING) == 1
    carried = yaml.safe_load(_CANDIDATE_BINDING_CATALOG)

    def entry(catalog):
        (found,) = [b for b in catalog["bindings"] if b["id"] == _DEPENDENCY_BINDING]
        return found

    assert entry(admitted) == entry(carried)


# ── A1: the E1-WITNESS self-host lock ──────────────────────────────────────────


E1_SELECTION = {
    "binding": _DEPENDENCY_BINDING,
    "phase": "selection",
    "result": "selected",
    "predicates": {
        "product_kind": {"status": "resolved", "path": "product.kind"},
        "kind_exception": {"status": "resolved", "path": "product.kind_exception_ref"},
        "python_ecosystem": {
            "status": "unresolved",
            "reason": "python_ecosystem_unresolved",
            "owner": "Quantum-L9/l9-semantic-compiler",
            "owner_path": "identity.semantic_owner",
        },
        "distribution_form": {
            "status": "unresolved",
            "reason": "artifact_form_vocabulary_unadmitted",
            "owner": "Quantum-L9/.github",
        },
    },
    "carried": [
        {
            "clause": "gate_exposure",
            "requirement": "forbidden:implicit_gate_registration",
            "grounded_in": "product_kinds.yaml#kinds.dependency.forbidden",
            "status": "unresolved",
            "carried_as": "unresolved_realization",
        }
    ],
    "unresolved_realizations": [
        {
            "realization": "installable_artifact",
            "status": "unresolved",
            "reason": "python_ecosystem_unresolved",
        }
    ],
}


def test_e1_witness_kind_only_selects_and_the_rest_stays_unresolved(
    tmp_path, self_build, monkeypatch
):
    manifest = self_build.product_manifest
    assert manifest["product"]["kind"] == "dependency"
    assert "kind_exception_ref" not in manifest["product"]
    built, candidate = _gated_self(tmp_path, self_build, monkeypatch)
    assert built.implementation_ir["schema"] == IMPLEMENTATION_IR_V2_SCHEMA
    recorded = dict(built.receipt["verification_basis"]["binding_selection"])
    # Labelled CANDIDATE, never admitted, and pinned to the exact candidate revision consumed.
    assert recorded.pop("binding_authority_status") == _CANDIDATE_LABEL
    assert recorded.pop("candidate_revision") == candidate.authority.revision
    assert recorded == E1_SELECTION
    assert built.receipt["result"] == "unresolved"
    assert "pending_admission" in built.receipt["governing_coordinates"]
    # The gated writer re-reads and accepts its own labelled output.
    write_implementation_build(built, tmp_path / "out")


def test_two_gated_runs_are_byte_identical(tmp_path, self_build, monkeypatch):
    first, _ = _gated_self(tmp_path / "a", self_build, monkeypatch)
    second, _ = _gated_self(tmp_path / "b", self_build, monkeypatch)
    for key in ("implementation_ir", "receipt"):
        assert yaml.safe_dump(getattr(first, key), sort_keys=True) == yaml.safe_dump(
            getattr(second, key), sort_keys=True
        )


# ── A2: the ecosystem resolves only from declared, non-free-string paths ───────


def _with(manifest, path, value):
    out = copy.deepcopy(manifest)
    node = out
    *parents, leaf = path.split(".")
    for part in parents:
        node = node.setdefault(part, {})
    node[leaf] = value
    return out


def _without(manifest, path):
    out = copy.deepcopy(manifest)
    node = out
    *parents, leaf = path.split(".")
    for part in parents:
        if not isinstance(node, dict) or part not in node:
            return out
        node = node[part]
    if isinstance(node, dict):
        node.pop(leaf, None)
    return out


def test_a_declared_python_language_constraint_resolves_the_ecosystem(self_build):
    manifest = _with(
        self_build.product_manifest, "technology.language_constraints", [_PYTHON]
    )
    outcome = _select(manifest)
    assert outcome["predicates"]["python_ecosystem"] == {"status": "resolved"}
    assert outcome["unresolved_realizations"] == []
    # distribution_form and gate exposure still block realization.
    assert ds.selection_blocks_realization(outcome)


def test_naming_this_binding_as_a_target_binding_ref_resolves_the_ecosystem(
    self_build,
):
    manifest = _with(
        self_build.product_manifest, "build.target_binding_refs", [_DEPENDENCY_BINDING]
    )
    assert _select(manifest)["predicates"]["python_ecosystem"] == {"status": "resolved"}


@pytest.mark.parametrize(
    ("path", "value"),
    [
        (
            "technology.language_constraints",
            ["technology_capabilities.yaml#technologies[typescript]"],
        ),
        ("build.target_binding_refs", ["l9.binding/python-gate-node@1"]),
    ],
)
def test_another_technology_or_implementation_binding_is_incompatible(
    self_build, path, value
):
    outcome = _select(_with(self_build.product_manifest, path, value))
    assert outcome["predicates"]["python_ecosystem"] == {
        "status": "unresolved",
        "reason": "incompatible_until_resolved",
    }
    assert (
        outcome["unresolved_realizations"][0]["reason"] == "incompatible_until_resolved"
    )


@pytest.mark.parametrize(
    "path",
    [
        "deployment.artifact_forms",
        "distribution.artifact_forms",
        "consumption.public_entry_modes",
    ],
)
def test_free_string_evidence_never_resolves_the_ecosystem(self_build, path):
    outcome = _select(_with(self_build.product_manifest, path, ["python_package"]))
    assert outcome["predicates"]["python_ecosystem"]["reason"] == (
        "python_ecosystem_unresolved"
    )


# ── A3: refusal by the declared otherwise ──────────────────────────────────────


def test_a_non_dependency_kind_is_refused(self_build):
    with pytest.raises(ds.SelectionRefused) as refused:
        _select(_with(self_build.product_manifest, "product.kind", "node"))
    assert refused.value.outcome["result"] == "refused"
    assert refused.value.outcome["clause"] == "product_kind"


def test_a_kind_exception_is_not_selected_and_names_the_protected_requirements(
    self_build,
):
    manifest = _with(
        self_build.product_manifest, "product.kind_exception_ref", "some-exception"
    )
    with pytest.raises(ds.SelectionRefused) as refused:
        _select(manifest)
    outcome = refused.value.outcome
    assert outcome["result"] == "not_selected"
    assert (
        outcome["protected_requirements_remain"]
        == (_PRODUCT_KINDS["kind_exception_model"]["protected_requirements"])
    )
    assert "installable_artifact" in outcome["protected_requirements_remain"]


def test_stage_14_turns_a_refusal_into_a_typed_error(tmp_path, self_build, monkeypatch):
    _, candidate = _gated_self(tmp_path, self_build, monkeypatch)
    manifest = _with(self_build.product_manifest, "product.kind_exception_ref", "x")
    with pytest.raises(TargetCapabilityInsufficient) as error:
        select_declared_binding(
            manifest,
            # W2-3: the self-host is unresolved on the post-build realization gate alone; claim its own value.
            resolved=self_build.resolved,
            authority=candidate.authority,
            binding_ref=_DEPENDENCY_BINDING,
            product_kinds=_PRODUCT_KINDS,
        )
    assert error.value.diagnostics["selection"]["result"] == "not_selected"


# ── A4: an undeclared predicate is never a selection ──────────────────────────


def _mutated(mutate):
    catalog = copy.deepcopy(_CATALOG)
    mutate(_binding(catalog)["selection"])
    return catalog


@pytest.mark.parametrize(
    ("mutate", "code"),
    [
        (lambda s: s.update(phase="realization"), "selection_phase_not_declared"),
        (
            lambda s: s.update(mystery={"path": "product.kind"}),
            "selection_clause_undeclared:mystery",
        ),
        (
            lambda s: s["product_kind"].update(selected_when="matches dependency"),
            "product_kind_condition_undeclared",
        ),
        (
            lambda s: s["gate_exposure"].update(forbidden="not_in_the_kind_list"),
            "gate_exposure_ungrounded",
        ),
    ],
)
def test_an_undeclared_selection_form_is_never_a_selection(self_build, mutate, code):
    catalog = _mutated(mutate)
    with pytest.raises(ds.SelectionUndeclared) as error:
        _select(self_build.product_manifest, catalog=catalog)
    assert error.value.code == code


def test_stage_14_refuses_an_undeclared_selection_as_an_invalid_binding(self_build):
    catalog = _mutated(lambda s: s.update(phase="realization"))

    class _Authority:
        emits_v2 = carries_public_surfaces = True
        binding_catalog = catalog

        def binding(self, ref):
            return _binding(catalog)

    with pytest.raises(InvalidTargetBinding) as error:
        select_declared_binding(
            self_build.product_manifest,
            # W2-3: the self-host is unresolved on the post-build realization gate alone; claim its own value.
            resolved=self_build.resolved,
            authority=_Authority(),
            binding_ref=_DEPENDENCY_BINDING,
            product_kinds=_PRODUCT_KINDS,
        )
    assert error.value.diagnostics["selection"] == "selection_phase_not_declared"


@pytest.mark.parametrize(
    "mutate",
    [
        lambda s: s["python_ecosystem"]["resolved_when_any"].append(
            {"path": "distribution.artifact_forms", "contains": "python"}
        ),
        lambda s: s["python_ecosystem"]["resolved_when_any"].append(
            {"path": "technology.language_constraints", "starts_with": "python"}
        ),
    ],
)
def test_an_undeclared_or_non_resolving_ecosystem_predicate_stays_unresolved(
    self_build, mutate
):
    manifest = _with(
        self_build.product_manifest, "technology.language_constraints", [_PYTHON]
    )
    outcome = _select(manifest, catalog=_mutated(mutate))
    assert outcome["predicates"]["python_ecosystem"] == {
        "status": "unresolved",
        "reason": "python_ecosystem_predicate_undeclared",
    }


# ── A5: v1 identity; the admitted path never evaluates a selection ────────────


def test_v1_emission_is_byte_identical_and_carries_no_selection(tmp_path):
    _, built = _compile(_state(tmp_path))
    ir = yaml.safe_dump(built.implementation_ir, sort_keys=True, allow_unicode=True)
    receipt = yaml.safe_dump(built.receipt, sort_keys=True, allow_unicode=True)
    assert hashlib.sha256(ir.encode()).hexdigest() == _V1_IR_SHA256
    assert hashlib.sha256(receipt.encode()).hexdigest() == _V1_RECEIPT_SHA256
    assert "binding_selection" not in built.receipt["verification_basis"]


def test_the_admitted_authority_never_evaluates_a_selection(self_build):
    class _Admitted:
        emits_v2 = carries_public_surfaces = False

        def binding(self, ref):  # pragma: no cover - must not be reached
            raise AssertionError("the admitted path read a selection")

    assert (
        select_declared_binding(
            self_build.product_manifest,
            resolved=True,
            authority=_Admitted(),
            binding_ref=_DEPENDENCY_BINDING,
            product_kinds=_PRODUCT_KINDS,
        )
        is None
    )


# ── unknown-owner refusal: an unresolvable owner is never a selection ─────────


def test_an_absent_semantic_owner_is_refused(self_build):
    manifest = _without(self_build.product_manifest, "identity.semantic_owner")
    with pytest.raises(ds.SelectionRefused) as refused:
        _select(manifest)
    outcome = refused.value.outcome
    assert outcome["result"] == "refused"
    assert outcome["code"] == "python_ecosystem_unknown_owner_unresolved"
    assert "owner" not in outcome


@pytest.mark.parametrize("owner", ["", "  "])
def test_a_blank_semantic_owner_is_refused(self_build, owner):
    manifest = _with(self_build.product_manifest, "identity.semantic_owner", owner)
    with pytest.raises(ds.SelectionRefused) as refused:
        _select(manifest)
    outcome = refused.value.outcome
    assert outcome["result"] == "refused"
    assert outcome["code"] == "python_ecosystem_unknown_owner_unresolved"
    assert "owner" not in outcome


def test_a_non_string_semantic_owner_is_refused(self_build):
    manifest = _with(self_build.product_manifest, "identity.semantic_owner", 7)
    with pytest.raises(ds.SelectionRefused) as refused:
        _select(manifest)
    outcome = refused.value.outcome
    assert outcome["result"] == "refused"
    assert outcome["code"] == "python_ecosystem_unknown_owner_unresolved"
    assert "owner" not in outcome


def test_a_non_string_unknown_owner_declaration_is_refused(self_build):
    catalog = _mutated(lambda s: s["python_ecosystem"].update(unknown_owner=7))
    with pytest.raises(ds.SelectionRefused) as refused:
        _select(self_build.product_manifest, catalog=catalog)
    outcome = refused.value.outcome
    assert outcome["result"] == "refused"
    assert outcome["code"] == "python_ecosystem_unknown_owner_unresolved"
    assert "owner" not in outcome


def test_a_non_blank_owner_with_surrounding_spaces_is_carried_verbatim(self_build):
    manifest = _with(self_build.product_manifest, "identity.semantic_owner", "  Acme  ")
    outcome = _select(manifest)
    assert outcome["result"] == "selected"
    assert outcome["predicates"]["python_ecosystem"]["owner"] == "  Acme  "
    assert (
        outcome["predicates"]["python_ecosystem"]["reason"]
        == "python_ecosystem_unresolved"
    )


# ── A7: product- and binding-neutral ───────────────────────────────────────────


def test_the_evaluator_names_no_product_kind_or_binding():
    """No string literal in the evaluator's code (docstrings excluded) names a kind or binding."""
    tree = ast.parse(Path(ds.__file__).read_text("utf-8"))
    docstrings = {
        id(node.body[0].value)
        for node in ast.walk(tree)
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.ClassDef))
        and node.body
        and isinstance(node.body[0], ast.Expr)
        and isinstance(node.body[0].value, ast.Constant)
    }
    literals = [
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and id(node) not in docstrings
    ]
    assert literals
    for literal in literals:
        assert literal not in ("dependency", "node", "service"), literal
        assert "l9.binding/" not in literal, literal
        assert "semantic-compiler" not in literal, literal
