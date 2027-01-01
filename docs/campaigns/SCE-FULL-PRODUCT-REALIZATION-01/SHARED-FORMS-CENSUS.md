# Which shared forms exist for what a service still writes by hand

Census for work package C5, findings CG-4 to CG-7. Taken 2026-12-31. It implements nothing.

| Source | Revision |
| --- | --- |
| Foundation, the revision this compiler pins | `Quantum-L9/.github@d00784301547a2e3fd97ff2fbb36b22093d7deff` (v3.67.1) |
| Foundation `main` that day | `5d390a219ad8abec7e9824e110fc28b5094cc183`. The topology, binding, archetype, behavior and port files quoted here are the same there. |
| This compiler | `a9287feb85d33df2d36b6c508ee3794c3e6f86e1` |
| l9-conformance | `6b7bd9680024998123077c9cd5d072b33b6ac74e` |

"Measured" means: the synthetic service of `tests/synthetic_http_service.py` was built with the declaration and without it, by
`package-build` and `birth-closure`, and the outputs were compared.

## Result

| Finding | Admitted form | What the compiler does with it today | Result | Owner of the next step |
| --- | --- | --- | --- | --- |
| CG-4 schedules | none | copies the path of the file into the product model, says nothing | needs a form | `Quantum-L9/.github` |
| CG-5 measures and correlation | names only, `observability` | copies the block into the product model, says nothing | needs a form | `Quantum-L9/.github` |
| CG-5 configuration | names only, `configuration` | the same | needs a meaning for three lists | `Quantum-L9/.github` |
| CG-5 that nobody is told | not needed | no report names either block | realizable now | this compiler, with CG-3 |
| CG-6 another L9 product in the same process | `composition` | generates the adapter | done (ADR-0031) | none |
| CG-6 an interface that is JSON over HTTPS under a published contract | none, and none is needed to begin | the adapter is product source, or the port is declared as having no provider | realizable now, for one narrow shape | this compiler |
| CG-6 a provider with a library, a sign-in flow or rules of its own | excluded on purpose | the same | belongs to the product | the product |
| CG-7 the thin call module | the convention is l9-conformance's | the product writes it and names it | realizable now | this compiler |

## CG-4: a declared schedule

**Admitted form.** None, and the gap is stated:

- `semantics/binding_catalog.yaml`, `l9.binding/python-http-service@1`, rule `emits_no_schedule_worker_or_trigger`.
- `docs/adr/ADR-061-compositional-product-realization.md`, "Not covered": "Schedules, workers and triggers of a service."
- `docs/adr/ADR-059-service-product-kind.md`, "Not covered": "A scheduled job that nobody calls. It has no endpoint, so its kind
  stays an explicit Unknown."
- `semantics/product_topology.schema.yaml` has no field for a period, a job or a trigger.

**Today.** A schedule is a file among the sources of RepositorySpec. Measured: its path is in `repository-spec.ir.yaml` and
nowhere else, `birth-closure` writes the same files as without it, and no report names it.

**What already works.** An object of the product with `startup` and `shutdown` can be named in `node_runtime.lifecycle`, so a
handwritten runner can live in the process. That is the product's code, and nothing checks it.

**Why ADR-0036 does not carry it.** A store is behind a port whose contract says what a commit is. No contract says what a
period, a due item or a run is, so a declaration of this compiler would invent the meaning.

**Request to the Foundation.**

1. Does the kind `service` include work that starts without a request, or is that another product?
2. If it does, a form for one job: its id, its period, the read operation of a declared port that answers what is due, the
   public surface to call for each item, and where each member of that request comes from.
3. What a run is after each of the five outcome classes: done, to be repeated at the next period, or to be told to a person.
4. The longest time of one run, and that a scope whose run fails or hangs holds up no other scope.
5. Who the caller is. `python-http-service@1` generates a surface only when its first port call reads a credential that is an
   input of the request. A run without a request has none.
6. Whether several processes may run the same schedule. If they may, which existing guarantee makes a doubled run harmless.
7. A successor of `python-http-service@1` whose rule says what it emits, because the present rule forbids it.

## CG-5: observability and configuration

**Admitted form.** `semantics/product_topology.schema.yaml` has both blocks and gives them no meaning a compiler can carry out:

- `observability.capability_metrics` and `provider_metrics` are `semantic_ref_or_string_list`. A string says no kind, no unit and
  no event that is counted.
- `observability.correlation_identity_refs`, `logging_contract_refs`, `tracing_requirement_refs`, `audit_requirement_refs` and
  `slo_refs` are lists of references. No rule says what a reference has to resolve to.
- `configuration.required`, `optional` and `forbidden` are `string_list`. Nothing says that an entry is the name of an environment
  variable, of a setting or of something else.
- The bindings state the other side. `python-behavior@1`:
  `the_module_logs_nothing_and_exposes_no_request_port_or_result_value_except_as_mapped`. `python-http-service@1` maps health and
  readiness, and no measure.

**Today.** Measured: each block is in `product-topology.ir.yaml` and nowhere else. The generated code is the same, `birth-closure`
writes the same files, and no report says that nothing realizes the block. A name under `configuration.required` that the service
never reads is not noticed.

**What already works.** What a service needs at its start is realized through `node_runtime`: an object takes a value from a
named variable, and the generated entrypoint does not start without it (`python-http-service@1`, `process_entrypoint`). A store
declares the form of its settings (ADR-0036).

**Realizable now, without a form.** Name both blocks in the report as declared and not realized. That is the one list CG-3 asks
for, so it belongs to that work and not to a mechanism of its own.

**Request to the Foundation.**

1. An entry shape for a measure: id, kind, unit, and the event it counts. An event can be said with what exists, as a public
   surface and an outcome class, or an operation of a port and its outcome. A measure of a stored amount needs a read operation
   that answers it.
2. Which values may be a label. A reference to a person or a tenant must not become one by default.
3. Where the measures are offered, and whether that path is open. `python-http-service@1` closes every path but two.
4. For a correlation identity: the input of the request it comes from, and where it is written. The behavior module stays silent,
   so it can only be the boundary around it.
5. What an entry of `configuration.required`, `optional` and `forbidden` names. With "the environment variable of that name" the
   compiler can compare the lists with `node_runtime` and refuse what does not agree.

## CG-6: an interface outside the product

**Admitted form.**

- `composition` on an outbound adapter (`semantics/product_topology.schema.yaml`, `adapter_composition_resolution`) covers another
  L9 product in the same process. It excludes the rest: `composition_product_undeclared` refuses a product named with the relation
  `invoke`, and `composition_operation_not_read` refuses a commit or an external operation.
- `semantics/binding_catalog.yaml` has two provider bindings, MongoDB and PostgreSQL. Both state facts of a database.
- `semantics/port_catalog.yaml`: `provider_native_api_is_not_canonical_port_contract: true`.
- `semantics/behavior_contract.schema.yaml` gives the side of the port: an external operation has one identity, and its outcomes
  have a class for performed, already performed, not performed and unknown.

**Today.** The adapter is bound product source, or the port is `l9.unbound-port/v1` and answers as unavailable (ADR-0036).

**Realizable now, for one narrow shape.** The mechanism of ADR-0036 fits: a document under `port_realizations`, the adapter as
bound source, `authority_status: compiler_owned`. The shape is one HTTPS request for one operation, with JSON in both directions,
to an interface whose owner publishes a schema that the product pins by digest. The declaration would state the method, the path,
where each value of the request comes from, the pinned schema of the answer, and which value of which member means which outcome of
the port. The compiler can hold it to the port contract:

- every outcome is reachable, and each has the fields the contract requires;
- an answer that is late, cut off, too large, not of the schema or not named is of class `unknown` for an external operation and
  `unavailable` for a read. It is never `not_performed`;
- the identity of the call is sent, no redirect is followed, and the credential comes from a named secret variable.

One real adapter of this kind is known. A comparison of an answer with its request, which that adapter makes, is the part to
design with care. Until a second product needs it, its value is unproven (`MANUAL-IMPLEMENTATION.md` says the same of the HTTPS
request).

**Belongs to the product.** A provider with a library of its own, a sign-in flow, paging, rate rules or webhooks. ADR-0036 excludes
"any other provider's own rules", and this census found no reason to change that.

## CG-7: the thin module for calls with one mapping

**Admitted form.** Every fact it needs is stated:

- `l9.binding/python-behavior@1`, `callable`: "Its parameters are keyword-only and each is present only when the document uses it, in
  the order request, context, ports", and it returns a NamedTuple with `value`. It is `async def` only when the document declares a
  port.
- `l9.binding/python-dependency-package@2`: a generable surface is exported as one callable named by the surface id.
- l9-conformance `docs/adr/ADR-002-dependency-subject-and-in-process-suite-binding.md`, "Call convention": one argument, a copy of
  the request mapping, and a result that is plain JSON data.

**Today.** `passes/local_call_table.py` takes `local_call_surfaces: {<surface id>: <module>:<callable>}` from the fixture document of the
product and infers no link (ADR-0014, decision 4). So the product writes the module the entry names.

**Realizable now.** For a surface whose behavior reads the request only, the call is determined: one function for each surface
that passes `request`. The form of the answer is not: `value` alone, or the outcome beside it. ADR-0041 decides for
`{"outcome": ..., "value": ...}`, because two outcomes can have the same value. The module can be written like the adapters of ADR-0036: bound product source, written by a
command, checked for being current, and named by the product in `local_call_surfaces`. The link stays declared.

A surface that reads a context or calls a port is not determined. Its module chooses test doubles, and that is the product's.

**Open, and it blocks nothing.** ADR-0020 asks l9-conformance whether `local-call/v2` should call a generated function directly. If the
answer is yes, no module is needed at all.

## Order that follows

1. CG-7: small, and all facts exist.
2. CG-5, the report: with CG-3.
3. The two requests to the Foundation, CG-4 and CG-5. Nothing in the compiler waits for them.
4. CG-6, the narrow shape: when a second product needs it.

## Also found

ADR-0036 says of its declarations: "It goes back to the Foundation with a second reader, a second provider, or a second real
product." A second product now declares stores in this form. Whether a candidate that is not admitted counts is not for this
census to decide.
