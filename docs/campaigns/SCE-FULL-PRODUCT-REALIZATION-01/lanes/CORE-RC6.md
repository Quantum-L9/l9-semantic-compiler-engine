# CORE-RC6: what a strict closure says about a service

Brief-SHA256: 49273f0aaada9dcefe9899ca898fcb0ef5ba5bd6cf6043da39c81f1fa0835ab1

Finding RC-6. The decision and what it supersedes is
[ADR-0044](../../../adr/0044-the-strict-closure-of-a-service-lists-its-requirements.md).

`birth-closure --birth-ready` on a service lists every requirement the admitted rules state for it, with a verdict,
and refuses. It never says that a service is ready.

## Census

Read at `Quantum-L9/.github@d00784301547a2e3fd97ff2fbb36b22093d7deff` (v3.67.1), directory `semantics/`. A script looked
up each quotation at that revision and found all of them. It also compared the table with the complete lists of the kind
(requires, forbidden, identity dimensions), and read every line of `semantics/` that names a service. What the table leaves out of
those lines states no requirement: names of files and stages, definitions, examples, the exception of the hosted Memory product,
which is a dependency, and rules about the catalogs themselves. No pattern is required of a service.

**The binding has 28 rules.** Six leave something open that the product or another repository closes, and eight refuse a product.
These fourteen are in the table. The other fourteen bind what the compiler generates, such as
`rendering_is_deterministic_and_semantically_noncreative`, and ask nothing of a product. A test holds both halves against the
admitted catalog.

"Every entry" stands for the 18 predicates of the gate and the 4 obligations of the effect rule.

**No file of `semantics/` or `policies/` says when a service is ready for birth**, or that these requirements are all of
them. The words "birth ready", "strict closure" and "birth closure" occur in none of them.

| Applies to | File, path | Quotation | Judged here | From what, or why not | Who supplies or answers it |
|---|---|---|---|---|---|
| service | `product_kinds.yaml`, `kinds.service.consumption_model` | `direct_service_invocation` | yes | `consumption.model` | the product |
| service | `contracts.yaml`, `contracts[l9.contract/product-kind@1].guarantees` | `service_means_direct_service_invocation_plus_independent_runtime_outside_the_constellation` | yes | as the kind's consumption model; its other halves are the deployment model and the non-participation | the product |
| service | `vocabulary.yaml`, `terms.direct_service_invocation.rules` | `product_kind_service_declares_this_value_and_never_remote_invocation` | yes | as the kind's consumption model | the product |
| service | `product_kinds.yaml`, `kinds.service.deployment_model` | `independent_runtime` | yes | `deployment.model` | the product |
| service | `product_kinds.yaml`, `kinds.service.identity_dimensions` | `product_identity` | yes | `identity.dimensions.product` | the product |
| service | `product_kinds.yaml`, `kinds.service.identity_dimensions` | `release_identity` | yes | `identity.dimensions.release`, and no other dimension has that identity | the product |
| service | `product_kinds.yaml`, `kinds.service.identity_dimensions` | `runtime_identity` | yes | `identity.dimensions.runtime` | the product |
| service | `product_kinds.yaml`, `kinds.service.identity_contract_ref` | `l9.contract/identity-topology@1` | yes | `identity.identity_contract_refs` | the product |
| service | `product_kinds.yaml`, `kinds.service.requires` | `independent_runtime_identity` | yes | `identity.dimensions.runtime.identity_ref`, and no other dimension has that identity | the product |
| service | `product_kinds.yaml`, `kinds.service.requires` | `independent_health_and_readiness` | partly | the package answers `/health` and `/ready`; that a declared contract asks for no more is in the contract's text | the product |
| service | `product_kinds.yaml`, `kinds.service.requires` | `declared_operated_endpoint` | yes | `consumption.public_entry_modes` | the product |
| service | `product_kinds.yaml`, `kinds.service.requires` | `declared_authentication_contract` | yes | `security.authentication_contract_refs`, each under `contracts` | the product |
| service | `product_kinds.yaml`, `kinds.service.requires` | `explicit_constellation_non_participation` | yes | `communication.constellation_boundary_required` is `false` | the product |
| service | `product_kinds.yaml`, `kinds.service.requires` | `no_independent_constellation_identity` | yes | no `identity.dimensions.constellation` | the product |
| service | `product_kinds.yaml`, `kinds.service.requires` | `every_invoked_l9_product_is_a_declared_relationship` | no | own source may call any address; ADR-059 leaves it to a reviewer | a reviewer |
| service | `product_kinds.yaml`, `kinds.service.requires` | `actor_identity_when_consequential_authorship_exists` | partly | met when `identity.dimensions.actor` is declared; no field states whether authorship exists | the product |
| service | `product_kinds.yaml`, `kinds.service.requires` | `surface_identity_when_multiple_execution_surfaces_exist` | partly | met when `identity.dimensions.surface` is declared; no field counts the execution surfaces | the product |
| service | `product_kinds.yaml`, `kinds.service.forbidden` | `implicit_gate_registration` | yes | no Gate transport contract, no `gate_action` entry mode, no Gate file in the birth package | the product |
| service | `product_kinds.yaml`, `kinds.service.forbidden` | `independent_constellation_identity_as_service` | yes | as `no_independent_constellation_identity` | the product |
| service | `product_kinds.yaml`, `kinds.service.forbidden` | `direct_invocation_of_a_node_capability` | no | no single file shows it (ADR-059) | a reviewer |
| service | `product_kinds.yaml`, `kinds.service.forbidden` | `gate_admitted_capability_offered_at_a_direct_endpoint` | no | no single file shows it (ADR-059) | a reviewer |
| service | `product_kinds.yaml`, `kinds.service.forbidden` | `provider_identity_as_product_identity` | no | no field says which identities are a provider's | the product |
| service | `architecture_rules.yaml`, `rules[l9.arch-rule/product-kind-service@1].derive.architecture_obligations` | `direct_service_invocation` | yes | as the kind's consumption model | the product |
| service | `architecture_rules.yaml`, `rules[l9.arch-rule/product-kind-service@1].derive.architecture_obligations` | `independent_runtime` | yes | as the kind's deployment model | the product |
| service | `architecture_rules.yaml`, `rules[l9.arch-rule/product-kind-service@1].derive.architecture_obligations` | `independent_runtime_identity` | yes | as the kind's requirement | the product |
| service | `architecture_rules.yaml`, `rules[l9.arch-rule/product-kind-service@1].derive.architecture_obligations` | `independent_health_and_readiness` | partly | as the kind's requirement | the product |
| service | `architecture_rules.yaml`, `rules[l9.arch-rule/product-kind-service@1].derive.architecture_obligations` | `declared_authentication_contract` | yes | as the kind's requirement | the product |
| service | `architecture_rules.yaml`, `rules[l9.arch-rule/product-kind-service@1].derive.architecture_obligations` | `no_independent_constellation_identity` | yes | as the kind's requirement | the product |
| every kind | `product_topology.schema.yaml`, `semantic_rules` | `identity_dimensions_must_not_be_collapsed` | yes | no two of `identity.dimensions` name one identity | the product |
| service | `product_topology.schema.yaml`, `semantic_rules` | `a_product_of_kind_service_declares_communication_constellation_boundary_required_as_false_and_an_absent_value_is_invalid_never_read_as_false` | yes | as `explicit_constellation_non_participation` | the product |
| service | `product_topology.schema.yaml`, `semantic_rules` | `a_product_of_kind_service_declares_at_least_one_consumption_public_entry_mode` | yes | as `declared_operated_endpoint` | the product |
| service | `product_topology.schema.yaml`, `semantic_rules` | `a_product_of_kind_service_declares_at_least_one_security_authentication_contract_ref_and_each_names_a_contract_the_topology_declares_under_contracts` | yes | as `declared_authentication_contract` | the product |
| service | `product_topology.schema.yaml`, `semantic_rules` | `the_authentication_contract_of_a_product_of_kind_service_names_every_deliberately_public_path` | no | it is in the contract's text, which the topology does not hold (ADR-059) | the product |
| service | `product_topology.schema.yaml`, `semantic_rules` | `a_product_of_kind_service_names_every_l9_product_it_invokes_in_relationships_products_with_relation_invoke_and_its_contract` | no | as `every_invoked_l9_product_is_a_declared_relationship` | a reviewer |
| service | `service_archetypes.yaml`, `archetypes[l9.service-archetype/standalone-service@1].requires.conformance_classes` | `core` | yes | `conformance.required_classes` | the product |
| service | `service_archetypes.yaml`, `archetypes[l9.service-archetype/standalone-service@1].requires.conformance_classes` | `runtime` | yes | `conformance.required_classes` | the product |
| service | `service_archetypes.yaml`, `archetypes[l9.service-archetype/standalone-service@1].properties` | `bounded_capability` | yes | `capabilities.provides` | the product |
| service | `service_archetypes.yaml`, `archetypes[l9.service-archetype/standalone-service@1].properties` | `independent_runtime_identity` | yes | as the kind's requirement | the product |
| service | `service_archetypes.yaml`, `archetypes[l9.service-archetype/standalone-service@1].properties` | `independent_health_and_readiness` | partly | as the kind's requirement | the product |
| service | `service_archetypes.yaml`, `archetypes[l9.service-archetype/standalone-service@1].properties` | `independent_release_identity` | yes | as the kind's identity dimension | the product |
| service | `service_archetypes.yaml`, `archetypes[l9.service-archetype/standalone-service@1].forbidden` | `implicit_gate_registration` | yes | as the kind's prohibition | the product |
| service | `service_archetypes.yaml`, `archetypes[l9.service-archetype/standalone-service@1].forbidden` | `provider_becomes_semantic_owner` | partly | `providers.provider_independence_required`; ownership itself is no field | the product |
| service under this binding | `binding_catalog.yaml`, `bindings[l9.binding/python-http-service@1]` | `a_public_programmatic_surface_without_generable_behavior_is_an_unresolved_realization_and_is_never_routed` | yes | the package's `unresolved_realizations` | the product |
| service under this binding | `binding_catalog.yaml`, `bindings[l9.binding/python-http-service@1]` | `every_outbound_port_that_generated_behavior_calls_is_bound_or_generated_and_otherwise_the_surface_is_unresolved` | yes | as the rule above | the product |
| service under this binding | `binding_catalog.yaml`, `bindings[l9.binding/python-http-service@1]` | `a_surface_whose_behavior_does_not_meet_the_authentication_boundary_is_refused` | yes | the package build refuses it | the product |
| service under this binding | `binding_catalog.yaml`, `bindings[l9.binding/python-http-service@1]` | `a_declared_health_or_readiness_contract_that_asks_for_more_than_the_mapped_answer_is_an_unresolved_realization` | no | it is in the contract's text; the package lists it as open | the product |
| service under this binding | `binding_catalog.yaml`, `bindings[l9.binding/python-http-service@1]` | `the_asgi_server_is_a_runtime_dependency_the_product_declares_and_is_never_added_by_this_binding` | yes | `packaging.runtime_dependencies` names `uvicorn`, the server the compiler knows; any other leaves it open | the product |
| service under this binding | `binding_catalog.yaml`, `bindings[l9.binding/python-http-service@1]` | `final_conformance_is_required_before_generated_artifacts_count_as_realized` | no | the closure is what the runner judges next | Quantum-L9/l9-conformance |
| service under this binding | `binding_catalog.yaml`, `bindings[l9.binding/python-http-service@1]` | `consumes_only_l9_implementation_ir_v4_lowered_from_a_manifest_satisfying_the_resolved_manifest_gate` | yes | a package was built; the build refuses against it | the product |
| service under this binding | `binding_catalog.yaml`, `bindings[l9.binding/python-http-service@1]` | `applies_only_to_a_resolved_manifest_of_product_kind_service_and_every_other_kind_is_refused` | yes | a package was built; the build refuses against it | the product |
| service under this binding | `binding_catalog.yaml`, `bindings[l9.binding/python-http-service@1]` | `a_surface_id_that_is_not_one_rfc_3986_path_segment_of_unreserved_characters_or_equals_health_or_ready_is_refused_and_never_renamed` | yes | a package was built; the build refuses against it | the product |
| service under this binding | `binding_catalog.yaml`, `bindings[l9.binding/python-http-service@1]` | `an_implementation_ir_without_authentication_contract_refs_or_runtime_identity_ref_is_refused` | yes | a package was built; the build refuses against it | the product |
| service under this binding | `binding_catalog.yaml`, `bindings[l9.binding/python-http-service@1]` | `a_behavior_with_an_input_from_context_is_refused_because_this_binding_has_no_verified_context` | yes | a package was built; the build refuses against it | the product |
| service under this binding | `binding_catalog.yaml`, `bindings[l9.binding/python-http-service@1]` | `every_other_outbound_port_and_adapter_implementation_is_bound_by_manifest_implementation_ref_and_verified_not_regenerated` | yes | a package was built; the build refuses against it | the product |
| service under this binding | `binding_catalog.yaml`, `bindings[l9.binding/python-http-service@1]` | `unresolved_contract_port_adapter_or_implementation_ref_fails_closed` | yes | a package was built; the build refuses against it | the product |
| service under this binding | `binding_catalog.yaml`, `bindings[l9.binding/python-http-service@1]` | `is_selected_only_when_named_explicitly_and_is_never_the_implied_choice_of_a_product_that_names_no_target_binding` | yes | a package was built; the build refuses against it | the product |
| every kind | `product_manifest.schema.yaml`, `resolved_manifest_gate.all_of` | every entry | yes | the gate of the ProductManifest, one verdict per predicate | the product |
| every kind, consequential effect | `architecture_rules.yaml`, `rules[l9.arch-rule/consequential-capability@1].derive.architecture_obligations` | every entry | no | no admitted rule names the field that states it | Quantum-L9/.github |
| every kind | `conformance_model.yaml`, `global_rules` | `unresolved_semantics_do_not_compile_to_false_conformance` | yes | the closure is refused when a case is unresolved | the product |
| later stage | `contracts.yaml`, `contracts[l9.contract/product-release@1].requires` | `applicable_product_kind_requirements_are_resolved` | no | a requirement on the release, after conformance | the product |
| later stage | `product_kinds.yaml`, `kinds.service.admission_model.rule` | `deploying it does not self-admit it` | no | admission is a decision of its authority | Quantum-L9/.github |
| node only | `product_kinds.yaml`, `kinds.node.requires` | `canonical_constellation_communication` | not asked of a service |  |  |
| node only | `product_kinds.yaml`, `kinds.node.requires` | `gate_routed_inter_product_work` | not asked of a service |  |  |
| node only | `product_kinds.yaml`, `kinds.node.requires` | `runtime_admission` | not asked of a service |  |  |
| node only | `product_kinds.yaml`, `kinds.node.required_patterns` | `l9.pattern/runnable-node@1` | not asked of a service |  |  |
| node only | `product_kinds.yaml`, `kinds.node.required_patterns` | `l9.pattern/semantic-core-gate-adapter@1` | not asked of a service |  |  |
| dependency only | `product_kinds.yaml`, `kinds.dependency.requires` | `installable_artifact` | not asked of a service |  |  |
| dependency only | `product_kinds.yaml`, `kinds.dependency.requires` | `public_programmatic_contract` | not asked of a service |  |  |
| dependency only | `product_kinds.yaml`, `kinds.dependency.requires` | `consumer_owned_process_lifecycle` | not asked of a service |  |  |
| dependency only | `product_kinds.yaml`, `kinds.dependency.required_patterns` | `l9.pattern/dependency-package@1` | not asked of a service |  |  |

The nine rows of a node and of a dependency are here to show that they were read and not carried over.

## From the census to the output

- A rule that stands in several files is one entry, which names all its sources.
- "Partly" is fulfilled only where a declaration settles it. Otherwise the entry is not decidable.
- What only a reviewer can judge names the question and the rule. It is never counted as fulfilled.
- A rule of the kind that the locked authority states and the table does not know is listed as not decidable.
- Birth files, open values, deployment values and the checks of ADR-0010 and ADR-0014 come from this repository. They
  stand in a list of their own.

## Acceptance

Tests: `tests/test_service_requirements.py` for each verdict, `tests/test_service_strict_closure.py` for the command, and
`tests/test_service_requirement_proof.py` for what must not read as fulfilled.

- **AC-1** The census above. The tests compare the table in `product/service_readiness.py` with the admitted catalogs in
  `authority/admitted/`, so a pin that brings a new rule of the kind, the archetype, the topology or the binding fails them. The product
  contract, the vocabulary and the effect rule are not in that folder, so only the census covers them.
- **AC-2** `test_no_requirement_is_dropped_wherever_the_closure_stops` and
  `test_an_empty_store_refuses_and_the_requirements_are_listed`: the same list, whether the closure stops at the binding, the
  declarations, the product, the package, the cases or not at all. What the earlier stages refused stays and comes first.
  One limit: a file that is no YAML, or a source root without the files a command needs, leaves nothing to judge.
- **AC-3** `test_a_service_that_fulfils_all_that_can_be_judged_is_still_not_ready` and `test_no_input_makes_it_ready`. In the
  second every check is made to say fulfilled, and the closure is refused for the one reason that is left.
- **AC-4** Codes `service_requirement_missing` and `service_requirement_not_decidable`; the second states the question and who
  answers it, and has no field. This repository's own requirements have codes of their own (`service_birth_requirement_*`).
- **AC-5** `birth-closure` of a service, of a service without cases and of two dependencies was run with and without the option by
  the compiler before and after the change. Exit code, both outputs and every file are the same bytes, but for the two strict
  closures of a service. A node never enters the changed code and was not compared; its own tests pass unchanged.
- **AC-6** `test_a_birth_ready_claim_is_not_defined_for_a_service` needed no change: the closure is still refused, and with the same
  code. No other existing assertion changed.
- **AC-7** Each of the 53 checks was made to say fulfilled once, and each of the 12 places that hand evidence over or print the
  result was taken out once. A test fails every time.

## What the synthetic service is told

It compiles and its closure is complete. Nothing admitted is missing. 17 questions are open: 8 for the product, 3 for a reviewer,
5 for `Quantum-L9/.github` and 1 for l9-conformance. Seven values or files of this repository's
own list are missing, among them Repo.mk, the validation command, the mission summary and the deployment.

## From the audit of #294

- **F294-1. The server.** Any dependency counted as one. Now only `uvicorn` does, the server this compiler starts an image with
  (`passes/node_deploy.py`), by its distribution name and without an environment marker. Any other dependency leaves the question
  open and is named in it.
- **F294-2. Effects nobody can read.** They dropped four requirements. The four are now listed as not decidable. When a product
  declares no consequential operation, `not_applicable` says that they were considered. It says the same of the rules of a binding
  the product does not use.
- **F294-3. Two rules.** Both are in the census and the table, in the entry on the consumption model. Every line that names a
  service was read again for more, and the 28 rules of the binding were sorted; nine of them are new in the table.
- **F294-4. One identity for several dimensions.** An identity that another dimension has is not one of its own. This holds for
  the release, the runtime, the actor and the surface. `identity_dimensions_are_not_collapsed` is a new entry.
- **Found while looking for more of the same.** A section nobody can read does not show that something is absent: the
  constellation identity, a Gate transport contract, a `gate_action` entry mode.

- **F294-5. A dimension that names no identity.** It was listed as one with an identity of its own, and two of them as sharing one. Now
  the entry stays open and names the dimension. Two readable dimensions that share an identity are still reported as missing beside it.
- **The other entries, for the same gap.** One entry nobody can read no longer passes unseen: in the authentication contracts, the
  entry modes, the transport contracts and the capabilities. Without a readable product identity, no other identity is shown to be
  independent of it. Tests: `tests/test_service_requirement_entries.py`.
- **The word `Unknown`.** The topologies of known nodes write it where they know no identity. It names nothing here either: not an
  identity, a contract, an entry mode or a capability.
- **Every declaration was made unreadable once**, in 2,496 ways. This found one fault more: `conformance.required_classes` as a number ended
  the list itself in a traceback. After its repair no change ends in one, and no entry stays fulfilled on a declaration it cannot read.

Not in this lane: the gate of the ProductManifest does not see a collapsed identity either.

The other side of this entry: the same contract forbids `string_equality_used_as_identity_equivalence`, so the entry is one reading and
refuses nothing by itself (R36 in FOUNDATION-REQUESTS.md).

## Found on the way

A `security` block that is a text ends in a traceback in `_missing_kind_declarations` (`product/compiler.py`), with and without
the option, before this change too. It is outside this lane's paths.
