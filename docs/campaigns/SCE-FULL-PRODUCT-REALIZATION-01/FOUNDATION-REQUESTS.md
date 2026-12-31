# Open requests of this compiler to the Foundation

For `Quantum-L9/.github`. Collected on 2026-12-31. Nothing here is filed, and nothing here changes a meaning: the owner decides.

| | |
| --- | --- |
| Quoted revision | `Quantum-L9/.github@d00784301547a2e3fd97ff2fbb36b22093d7deff` (v3.67.1), the one this compiler pins |
| Foundation `main` that day | `5d390a219ad8abec7e9824e110fc28b5094cc183` (v3.68.2). Every file quoted here has the same bytes there |
| This compiler | `8306225a35c22164384e7ea03831d9b68083dfde` |

**How to read a quotation.** `file`, place: "text". The file is under `semantics/` unless a path is given. Line breaks are not kept.

**How to read an example.** All names are synthetic. A field that no admitted schema has is a proposal, and its name is free.

## The requests in order

Ordered by what waits: first what cannot be compiled at all or is written by hand in every product, then what departs from an admitted
schema, then what is only reported. The order is a judgment about work, and no count of products stands behind it.

| | Request | What waits | Kind of answer | Changes who may do what |
| --- | --- | --- | --- | --- |
| [R1](#r1-an-adapter-of-a-dependency-can-be-generated) | An adapter of a dependency can be generated | the connecting code of every product built on layers | successor of a binding | no |
| [R2](#r2-a-composed-surface-may-need-a-port) | A composed surface may need a port | generated composition deeper than one package | a rule | no |
| [R3](#r3-work-that-starts-without-a-request) | Work that starts without a request | every schedule of a service | a kind decision, then a form | **yes**: a run has no authenticated caller |
| [R4](#r4-a-measure-and-a-correlation-identity) | A measure and a correlation identity | measures and correlation of every service | a form | no |
| [R5](#r5-a-witness-that-is-code) | A witness that is code | a closure with witnesses that satisfies the admitted schemas | successor of a schema | no |
| [R6](#r6-which-provider-a-dependency-means) | Which provider a dependency means | dependencies over two providers of one contract | one optional field | no |
| [R7](#r7-what-an-entry-of-configuration-names) | What an entry of `configuration` names | a check that declared and read settings agree | a rule | no |
| [R8](#r8-the-request-contract-of-a-surface) | The request contract of a surface | requests a service or package accepts against its contract | one map in two bindings | no |
| [R9](#r9-an-owned-capability-that-nothing-offers) | An owned capability that nothing offers | a refusal in place of a report | a rule | no |
| [R10](#r10-within-what-an-identity-counts) | Within what an identity counts | the second provider of a store | a rule | no |
| [R11](#r11-what-a-relation-says-about-a-package) | What a relation says about a package | topologies that use `integrate`: nobody can say whether a package is due | one sentence for each relation | no |
| [R12](#r12-the-package-of-a-service-inside-another-product) | The package of a service inside another product | nothing is blocked; it is accepted today | yes or no | no |
| [R13](#r13-where-a-consumed-package-comes-from) | Where a consumed package comes from | nothing is blocked; a forged package is accepted | which record proves it | **yes**: somebody attests a package |
| [R14](#r14-the-body-of-a-workflow-pass) | The body of a workflow pass | one open obligation for each pass | one optional field | no |
| [R15](#r15-a-port-that-serves-a-public-surface) | A port that serves a public surface | nothing; the reading is recorded | one sentence | no |
| [R16](#r16-the-words-for-an-artifact-form) | The words for an artifact form | one open entry in every dependency package | a vocabulary | no |

R1 and R2 help R6: a composition names its product. R3 needs R10 when several processes run one schedule.

## R1. An adapter of a dependency can be generated

- **From:** [COMPOSITION-CENSUS.md](COMPOSITION-CENSUS.md), sections 2 and 3; ADR-0031, decision 5.
- **Admitted today.**
  - `binding_catalog.yaml`, `l9.binding/python-dependency-package@2` rules:
    "port_and_adapter_implementations_are_bound_by_manifest_implementation_ref_and_verified_not_regenerated_except_a_generated_inbound_port".
  - `implementation_ir_v3.schema.yaml`, semantic_rules: "an_outbound_or_extension_port_and_its_adapters_are_never_generable".
  - `implementation_ir_v4.schema.yaml`, witness: "A Node and a dependency need no v4."
  - `product_topology.schema.yaml`, `adapter_composition_resolution.result`: "With neither, the adapter is completely determined and a
    target binding may generate it."
- **Why the compiler cannot decide it.** The declaration is judged for every kind, and with it the adapter is completely determined. The
  binding of the kind still forbids to write it.
- **Smallest answer.** A successor of `python-dependency-package@2` that consumes v4 and maps `generated_outbound_adapter` as
  `python-http-service@1` does. The package offers the generated class. It constructs nothing, because the consumer owns the process and
  injects the port at the call, as now.
- **Example.**

  ```yaml
  # Valid: kind dependency. Every outcome of the surface has an entry, and there is no implementation_ref.
  adapters:
    outbound:
    - adapter_ref: example.adapter/price
      realizes_port: example.port/price
      composition:
        product_ref: example/pricing
        operations:
        - operation: price_of
          surface: quote
          request: {record: {units: {parameter: units}}}
          outcomes:
          - {provider_outcomes: [priced], outcome: answered, fields: {amount: {member: [amount]}}}
          - {provider_outcomes: [malformed], outcome: declined}
  # Not valid: the same adapter with implementation_ref beside composition (composition_implementation_conflict, as today).
  ```

- **Until then.** The adapter stays an open obligation and the package is refused, or the product binds a handwritten one.
- **Waits for it.** The lines that connect two layers. They are not in the compiled package, so each consumer writes them again for
  every layer below it.

## R2. A composed surface may need a port

- **From:** [COMPOSITION-CENSUS.md](COMPOSITION-CENSUS.md), section 3.
- **Admitted today.** `product_topology.schema.yaml`, `adapter_composition_resolution.refusals.composition_surface_not_composable`: "The
  provider's behavior declares a port, an effect, or an input from context."
- **Why the compiler cannot decide it.** The refusal is explicit. A generated adapter would have to give the called surface its ports,
  and no field says which object that is.
- **Smallest answer.** A composition may name, for each port of the called surface, an outbound adapter of the consumer that realizes a
  port with the same operations. An effect and an input from context stay refused, and so does a cycle of such adapters.
- **Example.**

  ```yaml
  # Valid: `offer` of example/sales reads example.port/price, and the consumer says who answers it.
  composition:
    product_ref: example/sales
    ports: {example.port/price: example.adapter/price}
    operations: []  # as in R1
  # Not valid: without `ports`, or when example.adapter/price is given `offer` in turn (a cycle).
  ```

- **Until then.** Such a composition is refused by name.
- **Waits for it.** Generated composition over more than one package. By hand it works at every depth that was tried.

## R3. Work that starts without a request

- **From:** [SHARED-FORMS-CENSUS.md](SHARED-FORMS-CENSUS.md), CG-4.
- **Admitted today.**
  - `binding_catalog.yaml`, `l9.binding/python-http-service@1` rules: "emits_no_schedule_worker_or_trigger".
  - `docs/adr/ADR-061-compositional-product-realization.md`, Not covered: "Schedules, workers and triggers of a service."
  - `docs/adr/ADR-059-service-product-kind.md`, Not covered: "A scheduled job that nobody calls. It has no endpoint, so its kind stays an
    explicit Unknown."
  - `binding_catalog.yaml`, `python-http-service@1` `authentication_boundary.credential`: "At least one argument of that read is an input
    of the request."
- **Why the compiler cannot decide it.** No admitted contract says what a period, a due item or a run is. And a surface is generated only
  when a credential in the request is read first, which a run without a request does not have.
- **Smallest answer, in this order.**
  1. Does a `service` include work that starts without a request, or is that another product?
  2. If it does: who is the caller of such a run, and what lets it pass the authentication boundary? This is the part that changes who
     may do what.
  3. A form for one job: id, period, longest time of one run, the read operation that answers what is due, the public surface called
     for each item, and where each member of that request comes from.
  4. For each of the outcome classes `success`, `refusal`, `unavailable`, `unknown` and `replay`: is the item done, taken again at the
     next period, or told to a person? A run that fails or hangs holds up no other scope.
  5. May several processes run one schedule, and is the identity parameter of the effect what makes a doubled run harmless (R10)?
  6. A successor of the binding whose rule says what it emits.
- **Example.**

  ```yaml
  # Valid
  schedules:
  - id: expire_offers
    period_seconds: 300
    longest_run_seconds: 60
    due: {port_ref: example.port/offers, operation: due_offers}
    call: {surface: expire_offer, request: {offer: {member: [offer]}}}
    after: {success: done, replay: done, refusal: tell, unavailable: repeat, unknown: repeat}
  # Not valid: `due` names a commit, or `after` leaves out a class the surface can end in.
  ```

- **Until then.** A schedule is a file among the product's sources, and the product runs it by its own code. This compiler generates
  nothing for it.
- **Waits for it.** Every timed task of a service.

## R4. A measure and a correlation identity

- **From:** [SHARED-FORMS-CENSUS.md](SHARED-FORMS-CENSUS.md), CG-5.
- **Admitted today.**
  - `product_topology.schema.yaml`, `properties.observability.fields`: "capability_metrics: semantic_ref_or_string_list" and
    "correlation_identity_refs: semantic_ref_list". No rule gives an entry a meaning.
  - `binding_catalog.yaml`, `l9.binding/python-behavior@1` rules:
    "the_module_logs_nothing_and_exposes_no_request_port_or_result_value_except_as_mapped".
  - `binding_catalog.yaml`, `python-http-service@1` `authentication_boundary.open_paths`: "The health and the readiness path only."
- **Why the compiler cannot decide it.** A text such as `refused orders` names no kind, no unit and no event. Where a measure is offered
  is closed by the binding.
- **Smallest answer.** An entry shape with id, kind, unit and the event it counts, said with what exists: a surface and an outcome class,
  or an operation of a port and its outcome. Which values may be a label, with none by default. Where the measures are offered, and to
  whom. For a correlation identity: the input of the request it comes from, and that the boundary around the behavior writes it.
- **Example.**

  ```yaml
  # Valid
  observability:
    capability_metrics:
    - {id: orders_refused, kind: counter, unit: order, counts: {surface: order, outcome_class: refusal}}
    correlation: {input: [correlation_id], surfaces: [order]}
  # Not valid: `labels: [customer]` where the input is not released as a label, or `counts: refused orders`.
  ```

- **Until then.** The block is copied into the product model and nothing is generated from it. The build commands list it under
  `unread_sections` (ADR-0040).
- **Waits for it.** Measures and correlation of every service. Each product writes them, or has none.

## R5. A witness that is code

- **From:** [FOUNDATION-REQUEST-WITNESS.md](FOUNDATION-REQUEST-WITNESS.md), which holds the whole request and the answer the Foundation
  session gave on 2026-12-30: the gap is confirmed. This entry states only what is to be decided.
- **Admitted today.**
  - `fixture_ir.schema.yaml`, `properties.fixture_cases`: "min_items: 1". `fixture_ir_v2.schema.yaml` asks for the same.
  - `fixture_ir.schema.yaml`, semantic_rules:
    "every_when_operation_and_every_interface_action_setup_operation_is_an_interface_surface_action".
  - `conformance_ir.schema.yaml`, semantic_rules: "every_obligation_witness_names_a_fixture_case_of_the_consumed_fixture_ir".
- **Why the compiler cannot decide it.** A witness has no request and no expectation to declare, and an invented case would be false.
- **Smallest answer.** A successor of `l9.fixture-ir` with a case that is code: its id, the laws it cites and the digest of the module that
  holds it. It counts as `fixture_replay`, and as evidence with reference ports only. In the same successor a case may call a public
  programmatic operation, because a dependency has no action.
- **Example.**

  ```yaml
  # Valid
  fixture_cases:
  - {id: order.is_kept_once, source_law_refs: [ORDER-ONCE-001], code: {module: checks/orders.py, digest: "sha256:<of the file>"}}
  # Not valid: the same case without a law, or cited as evidence about a database.
  ```

- **Until then.** The compiler writes a fixture IR without a case and names it `fixture_ir_states_no_composed_witness` in the birth
  requirements. Nothing reports the document as valid against the admitted schema.
- **Waits for it.** Closures of products with ports that satisfy both schemas. They run today.

## R6. Which provider a dependency means

- **From:** [ADR-0042](../../adr/0042-products-that-do-not-compose-together.md), section "Request to Quantum-L9/.github".
- **Admitted today.**
  - `product_topology.schema.yaml`, `properties.capabilities.fields`: "requires: capability_requirement_list", and
    `properties.relationships.fields`: "products: product_relationship_list". Neither list has an item shape there, and no rule connects
    a capability with a product.
  - `vocabulary.yaml`, `terms.product_relationship.definition`: "Declared directed relationship between two L9 products preserving product
    boundaries, consumption direction, capability references, contract coordinates, and authority separation." The meaning has the
    capability; the schema has no field for it.
  - `product_topology.schema.yaml`, semantic_rules:
    "an_adapter_composition_states_no_operator_condition_default_or_retry_and_is_never_inferred_from_names_or_shapes".
- **Why the compiler cannot decide it.** When two consumed products provide one required contract, only a composition names a product for a
  call, and a dependency has no generated one (R1). What is left is the order of the packages, their names or the text of the product's
  source.
- **Smallest answer.** An optional `product_ref` on an entry of `capabilities.requires`. It equals the `product_ref` of exactly one entry of
  `relationships.products`, and the package of that product offers every contract of the entry. Without the field nothing changes. Or the
  other way round, which the definition above suggests: an optional `capability_refs` on an entry of `relationships.products`.
- **Example.**

  ```yaml
  # Valid: example/pricing and example/pricing-cache are both consumed and both offer the contract.
  capabilities:
    requires:
    - {capability_ref: example.capability/pricing, contract_refs: [example.contract/quote@1], product_ref: example/pricing-cache}
  # Not valid: product_ref names a product that relationships.products does not name.
  ```

- **Until then.** The build is refused and names both products.
- **Waits for it.** A dependency over a product and another one built on it that offers the same contract, such as a cache.

## R7. What an entry of `configuration` names

- **From:** [SHARED-FORMS-CENSUS.md](SHARED-FORMS-CENSUS.md), CG-5.
- **Admitted today.**
  - `product_topology.schema.yaml`, `properties.configuration.fields`: "required: string_list optional: string_list forbidden: string_list".
  - `binding_catalog.yaml`, `python-http-service@1` `process_entrypoint`: "It reads only the declared environment names and refuses to
    start when a required one has no value." These names stand in the RepositorySpec.
- **Why the compiler cannot decide it.** Nothing says that an entry of the first is a name of the second.
- **Smallest answer.** One sentence: for a product with a generated process entrypoint, an entry is the name of an environment variable.
  Then every required name is read, no forbidden one is, and a name that is read is required or optional.
- **Example.** Valid: `required: [ORDER_DATABASE]`, and the entrypoint takes `ORDER_DATABASE`. Not valid: `forbidden: [ORDER_DEBUG]`, and an
  object of the entrypoint takes `ORDER_DEBUG`.
- **Until then.** The lists are copied and never compared. The build commands list the block under `unread_sections` (ADR-0040).
- **Waits for it.** One check. The process itself already refuses to start without a declared value.

## R8. The request contract of a surface

- **From:** [lanes/NODE-C2B.md](lanes/NODE-C2B.md), SCE-1 and the last request.
- **Admitted today.**
  - `binding_catalog.yaml`, `l9.binding/python-gate-node@2` maps: "action_request_contract:
    handler_request_validation_against_the_declared_contract". The bindings `python-dependency-package@2` and `python-http-service@1` have
    no such map.
  - `binding_catalog.yaml`, `python-behavior@1` `input_binding.path`: "A key no input names is not read."
  - `binding_catalog.yaml`, `python-dependency-package@2` rules: "behavior_code_is_emitted_only_where_an_admitted_behavior_contract_determines_it".
- **Why the compiler cannot decide it.** An added check would answer a request the behavior answers today, and no map says with what.
- **Smallest answer.** The same map for a public programmatic surface in a successor of both bindings, and which answer a request gets that
  its contract refuses: the `invalid_input` outcome of the behavior, or for the service a status before the behavior.
- **Example.** The contract of `order` allows no other member than `units`. `{"units": 2}` is valid. `{"units": 2, "unit": 3}` is not, and
  is answered today as if `unit` were not there.
- **Until then.** Inputs are checked one by one, as the behavior contract states them. The rest of the request contract is not.
- **Waits for it.** The guarantee for packages and services that generated Node handlers have.

## R9. An owned capability that nothing offers

- **From:** [lanes/NODE-C2B.md](lanes/NODE-C2B.md), CG-8; addendum of ADR-0039, points 5 and 6.
- **Admitted today.** `product_topology.schema.yaml`, `properties.boundary.fields`: "owns: semantic_or_string_list". No rule relates an entry
  to a capability or an operation.
- **Why the compiler cannot decide it.** An entry can be prose. To find a missing operation behind it means to interpret it.
- **Smallest answer.** Two rules. An entry of `boundary.owns` that is a capability ref equals a `capability_ref` of `capabilities.provides`,
  and every other entry is not executable. Each provided capability is named by an interface entry, or stated as a gap; a website, whose
  bindings ask for no interface entry, is left out.
- **Example.** Valid: `owns: [example.capability/pricing, the wording of the price list]`, with `example.capability/pricing` under `provides`
  and named by the surface `quote`. Not valid: `owns: [example.capability/refunds]`, which `provides` does not name.
- **Until then.** A provided capability nothing reaches is reported as `capabilities_without_operation`. An entry of `boundary.owns` is not
  judged.
- **Waits for it.** A refusal where there is a report now.

## R10. Within what an identity counts

- **From:** ADR-0036, decision 5, which says that the Foundation has this on its list for the successor of the behavior contract. It is
  repeated here so that the list is whole.
- **Admitted today.** `behavior_contract.schema.yaml`, `parameter_roles.identity`: "The operation takes effect at most once per value, decided
  inside the operation. It is neither optional nor nullable."
- **Why the compiler cannot decide it.** Read strictly, one value counts once for all tenants, and then the answer of one tenant could be
  given to another. And nothing says who notices a repeated identity with other content.
- **Smallest answer.** An identity parameter may name the parameters it counts within. And one sentence on whose duty it is that one
  identity always has one content.
- **Example.**

  ```yaml
  # Valid
  parameters:
  - {name: tenant, role: value, sort: string, optional: false, nullable: false}
  - {name: order_id, role: identity, sort: string, optional: false, nullable: false, within: [tenant]}
  # Not valid: `within: [region]`, which is no parameter of the operation.
  ```

- **Until then.** A generated store counts an identity within the scope of the call and the fields its declaration adds, and compares no
  content. The package manifest says both for every commit. The declaration is this compiler's own form (`compiler_owned`).
- **Waits for it.** A second provider of a store, which would have to guess the same, and point 5 of R3.

## R11. What a relation says about a package

- **From:** the coordinating session of this campaign, 2026-12-31: whoever writes a topology has to leave it open today.
- **Admitted today.**
  - `vocabulary.yaml`, `terms.product_relationship.relations`: "invoke: Remote capability consumption of an independently running product.",
    "compose: Local composition of an installable product inside a consumer runtime." and "integrate: Explicit integration across a
    declared public contract without implying ownership transfer."
  - `product_topology.schema.yaml`, `adapter_composition_resolution.package`: "product_ref names one entry of relationships.products whose
    relation is not invoke, which is a remote call." So `integrate` is not excluded there.
- **Why the compiler cannot decide it.** `invoke` says remote and `compose` says local. `integrate` says neither. A product that states it may
  owe a package, or an address, or nothing that a build can check.
- **Smallest answer.** Does `integrate` mean that this product uses a package of the other one? One sentence settles it: a compiled package
  of the named product may be given, or must be, or may not, for each of the relations. Also whether another word than the listed ones is
  refused, because the topology schema gives an entry no shape.
- **Example, if `integrate` is no local use.** Valid: `{product_ref: example/pricing, relation: compose}` with the package of
  `example/pricing`. Not valid: `{product_ref: example/pricing, relation: integrate}` with it.
- **Until then.** The compiler accepts a package of every product that is named, whatever the relation is. Only a composition refuses
  `invoke`. See D3.
- **Waits for it.** A rule that says when a missing package is a gap, and whoever writes a topology.

## R12. The package of a service inside another product

- **From:** [COMPOSITION-CENSUS.md](COMPOSITION-CENSUS.md), section 6, question 1.
- **Admitted today.**
  - `product_kinds.yaml`, `kinds.service.definition`: "An independently deployed L9 product that a person, program or agent uses directly
    at an endpoint the product itself operates, and that is not a Constellation participant."
  - `product_kinds.yaml`, `kinds.service`: "consumption_model: direct_service_invocation". For a dependency it is "consumption_model:
    local_composition".
  - `vocabulary.yaml`, `terms.product_relationship.relations.compose`: "Local composition of an installable product inside a consumer
    runtime." A dependency requires an `installable_artifact`; the list for a service does not name one and does not forbid it.
- **Why the compiler cannot decide it.** The law says how a service is used and not that its package may be used in no other way.
- **Smallest answer.** Yes or no: may a product consume the compiled package of a `service` by local composition?
- **Example, if the answer is no.** Valid: relation `compose` to a product of kind `dependency`. Not valid: relation `compose` to one of kind
  `service`.
- **Until then.** It is accepted, and no report says so. See D1.
- **Waits for it.** Nothing.

## R13. Where a consumed package comes from

- **From:** [COMPOSITION-CENSUS.md](COMPOSITION-CENSUS.md), section 6, question 2.
- **Admitted today.**
  - `product_kinds.yaml`, `kinds.dependency.admission_model.rule`: "Dependency admission proves an exact release is an admissible L9
    Dependency; consumer binding separately proves that release is admissible for one consumer."
  - `product_kinds.yaml`, `kinds.dependency.admission_model.consumer_binding`: "select_admitted_release" is the first step.
  - `product_topology.schema.yaml`, `adapter_composition_resolution.package`: "The consumer's pinned distribution version, the digest of the
    package's manifest and the digest of each behavior document that manifest attests identify it."
  - `vocabulary.yaml`, `terms.release_identity.definition`: "Immutable realization coordinate for one exact released product artifact, binding
    product identity to version, source revision, artifact digest, public-contract coordinates, and applicable compatibility coordinates."
- **Why the compiler cannot decide it.** Digests identify a package. They do not say who made it: a package whose rule was edited and whose
  digests were all written again is whole. A release identity has an artifact digest, but nothing says that it is the digest of this
  manifest, or where a build finds the record.
- **Smallest answer.** Must a build check that a consumed package is an admitted release, and which record says so? A release identity whose
  artifact digest is the digest of the package manifest is enough. Who may write it is the part that changes the authority model.
- **Example.** Valid: the record for `example/pricing` 1.2.0 names the digest of the package that was given. Not valid: it names another
  digest, or there is no record.
- **Until then.** Every byte is checked against the package's own evidence, and the digest is recorded in the consumer. A forged package has
  another digest, so what was already built on the true one refuses it. See D2.
- **Waits for it.** Nothing is blocked. The first consumer of a package from outside its own build needs it.

## R14. The body of a workflow pass

- **From:** ADR-0020, open questions.
- **Admitted today.**
  - `workflow_spec.schema.yaml`, `properties.passes`: "type: array". An entry has no shape.
  - `workflow_calculus.yaml`, `decided_guard.applies_to`: "A declared transition with from, to and guard that also carries decided_by." This
    connects a behavior with a guard and not with a pass.
- **Why the compiler cannot decide it.** A pass and a behavior describe different operations. Equal names say nothing.
- **Smallest answer.** An optional key on a pass, in the manner of `decided_by`, that names one behavior document the product declares or one
  consumed package attests, and where each input of its request comes from.
- **Example.** Valid: pass `price` with `realized_by: {behavior: example.behavior/quote@1, request: {units: {input: units}}}`. Not valid: a
  behavior nobody declares, or a required input without a source.
- **Until then.** Every pass is an open `pass_body` obligation, and nothing is generated for it.
- **Waits for it.** Workflows whose residual list could become empty.

## R15. A port that serves a public surface

- **From:** ADR-0012, "The reading of the required-port rule".
- **Admitted today.** `implementation_ir_v3.schema.yaml`, semantic_rules:
  "a_port_is_required_unless_the_manifest_declares_no_adapter_and_no_inbound_action_for_it". v4 has the same rule.
- **Why the compiler cannot decide it.** A dependency has public surfaces and no actions. By the letter, its only public port is optional.
- **Smallest answer.** One sentence: a port that serves a public programmatic surface is required too.
- **Example.** Valid: `required: true` on the inbound port of the surface `quote`, without an adapter. Not valid: `required: false` on it.
- **Until then.** The compiler reads it so, on purpose: otherwise a package could be accepted whose only public port is not realized. ADR-0012
  records the reading.
- **Waits for it.** Nothing.

## R16. The words for an artifact form

- **From:** the Foundation's own open point; ADR-0012 names its effect.
- **Admitted today.** `binding_catalog.yaml`, `python-dependency-package@2` `selection.distribution_form`: "unknown_owner: Quantum-L9/.github"
  and "No admitted artifact-form vocabulary exists, so a declared artifact form neither selects nor refuses this binding."
- **Why the compiler cannot decide it.** The binding says that the owner is `Quantum-L9/.github`.
- **Smallest answer.** The admitted values of `distribution.artifact_forms`, and which of them this binding realizes.
- **Example.** Valid: `artifact_forms: [python_wheel]`. Not valid: `artifact_forms: [installer]`, which no binding realizes.
- **Until then.** The point is carried as unresolved wherever the selection is evaluated, and no artifact form decides anything.
- **Waits for it.** Nothing but that entry.

## What the compiler already assumes without saying so

A request must not hide such a case. These are defects of this repository, whatever the Foundation answers.

| | Defect | Owner |
| --- | --- | --- |
| D1 | The package of a service is consumed in process like any other, and no report names the kind of what was consumed (R12, OBS-5) | this repository, `product/consumed_packages.py` |
| D2 | The help of `--consumed-package` says that a package "is verified". It does not say that this shows integrity and not origin (R13, OBS-6) | this repository, `cli.py` |
| D3 | `resolve_consumed_packages` looks for the product in `relationships.products` and does not read the `relation`. So a package of a product that is named with `invoke` or `provide_to` is consumed as well (R11) | this repository, `product/consumed_packages.py` |

Another was repaired on this day by #286: until then no report said that `observability` and `configuration` are declared and nothing
realizes them (R4, R7).

Two readings are assumed and said: the scope of an identity (R10, in the package manifest and ADR-0036) and the required port (R15, in
ADR-0012).

## Dropped, with the reason

| Was asked in | Why it is not a request |
| --- | --- |
| `blockers.yaml`, SCE-FPR-B07, B10, B11, B16 and the first half of B17 | Answered by v3.66.0 (`docs/adr/ADR-061-compositional-product-realization.md`) |
| `blockers.yaml`, SCE-FPR-B08, B14, B17 and B22, open there | The owner is the product or the operator, not the Foundation |
| ADR-0036, whether the declared store needs an admission | Answered: it needs none (`Quantum-L9/.github#514`, closed). It goes back with a second reader, provider or real product |
| SHARED-FORMS-CENSUS.md, CG-6, an interface that is JSON over HTTPS | No admitted form is needed to begin; it would be this compiler's own form |
| SHARED-FORMS-CENSUS.md, CG-7, the module for plain calls | Every fact exists. The convention is l9-conformance's |
| ADR-0020, the first two open questions | The owner is l9-conformance |
| ADR-0014, a repository role for a dependency | The Foundation has no such term. `repository_classes.yaml` has classes and says "repository_class_is_not_inferred_from_product_kind: true". The role stands in a file whose form (`l9.architecture-spec/v1`) the Foundation does not define, so its owner has to be named here first |
| COMPOSITION-CENSUS.md, section 7, a closure without the package its code calls | Decided here (ADR-0025, point 3) |
