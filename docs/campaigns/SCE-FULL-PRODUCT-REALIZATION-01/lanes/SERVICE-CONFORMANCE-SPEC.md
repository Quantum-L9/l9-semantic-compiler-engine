# What l9-conformance has to check before a service can be born

A proposal for `Quantum-L9/l9-conformance`, written from the compiler's side. Nobody builds it yet, and nothing here is filed there.
The owner of that repository decides names, verification classes and criteria. Nothing here changes a meaning of the Foundation.

| | |
| --- | --- |
| Compiler | `e26a7396593b12860ec466cfc14bc4f4fb64c878` (0.27.0) |
| l9-conformance `main`, read and run on 2027-01-01 | `6b7bd9680024998123077c9cd5d072b33b6ac74e` |
| Foundation | `Quantum-L9/.github@d00784301547a2e3fd97ff2fbb36b22093d7deff` (v3.67.1), the revision both pin. Files are under `semantics/` |
| Source of the requirements | the 53 that `birth-closure --birth-ready` lists for a service (ADR-0044) |
| Example | the synthetic order service of `tests/synthetic_http_service.py`, closed over a synthetic pricing package. No real product was used |

## 1. The answer

1. **Two profiles are needed**, one of class `core` and one of class `runtime`, because the archetype of a service asks for both. One
   obligation is enough for `core` and five for `runtime`.
2. **One proof for each port is needed**, because the gate of l9-conformance asks for it. Of the 53 requirements only one asks about
   a port at run time: the sign-in port has to conform to the authentication contract. The rest of the rule is l9-conformance's own (its
   ADR-003, section 5).
3. **No service can pass today, whatever evidence it brings.** `composed_birth_gate` in `l9_conformance/receipt.py` adds the reason "no
   runtime evidence" for every port without looking at any evidence, and receipt `@4` allows a port no verdict but `unresolved`. So a
   successor of the receipt is part of the smallest set.
4. **7 of the 53 are covered here, 34 elsewhere, and 12 stay open.** Section 6 has each one.

## 2. Words

An obligation that replay cannot prove never becomes a `pass` in l9-conformance. It stays `unresolved` and gets a qualification. So this
document says:

| Here | In the receipt | Meaning |
| --- | --- | --- |
| pass | `qualified` | every rule of the criteria was judged on bound evidence, and none has a finding |
| fail | `failed` | at least one rule has a finding |
| not decidable | `unqualified` | there is no evidence, or no criteria for this law |
| not decidable | `error` | the evidence is broken, or is about another package. It says nothing about the product |

Only `qualified` lets the gate open. An environment that cannot observe is refused before it writes evidence, as the install probe does
now. It is never counted against the product.

**The joined tree.** The files a service runs from: the compiled package and the product's own source, joined as its repository holds
them.

**The service run.** One new observation that gives the evidence for all five `runtime` obligations. A probe, outside the fixture
harness:

1. verifies the closure and builds the joined tree;
2. installs it, its consumed packages and its locked dependencies into an empty environment;
3. starts the generated entrypoint as a process of its own, with the declared environment names and nothing else;
4. asks it over HTTP, stops it, and writes what it saw. It writes no verdict.

Its evidence document binds the digest of the package manifest, of the joined tree, of each consumed package and of the lock. It also
holds the tool versions, every request without its secret, every status, and the body of each answer that the criteria read. This is the
pattern of `installation-evidence@1` and `site-build-evidence@1`.

## 3. The profiles

### 3.1 Class `core`: one obligation

**C1. The service does not register with Gate.**

| | |
| --- | --- |
| Covers | `no_implicit_gate_registration` |
| Source | `product_kinds.yaml`, `kinds.service.forbidden.implicit_gate_registration`; `service_archetypes.yaml`, `standalone-service@1`, `forbidden.implicit_gate_registration` |
| Checked | every Python file of the bound subject, product source included, by its syntax tree. Nothing is run |
| Pass | no import of a Gate SDK, no name of a Gate registration, no import under a name computed at run time |
| Fail | one of these. Example: `import constellation_node_sdk` in an adapter |
| Not decidable | a file that is not the bound one or cannot be parsed |
| Evidence | the list of files with their digests, the rules, the findings |
| l9-conformance today | has these rules for a dependency (`static-inspection-criteria/dependency@1`). Run by hand on the 8 files of the synthetic service they have no finding. For the kind `service` it publishes none, so the result is `unqualified` |
| Missing | a criteria file for the kind, with the law and its statement |
| Compiler delivers | the subject with a digest for each file, and which files it generated. It refuses Gate exposure in the declarations before that |

### 3.2 Class `runtime`: five obligations

**R1. It runs by itself.**

| | |
| --- | --- |
| Covers | `independent_runtime` |
| Source | `product_kinds.yaml`, `kinds.service.deployment_model`; `architecture_rules.yaml`, `product-kind-service@1`, `independent_runtime`; the meaning in `vocabulary.yaml`, `independent_runtime` |
| Checked | steps 2 to 4 of the service run |
| Pass | it installs from the lock, the installed files are the bound ones, the process starts from the generated entrypoint, serves, and ends when it is told to |
| Fail | it does not install, holds other files, does not start with everything declared given, or does not end in time |
| Not decidable | no lock, or a distribution of the lock that the probe cannot get |
| Evidence | exit codes, the distributions found, the digests of the installed files, the start and the end |
| l9-conformance today | has an install probe. On the synthetic service it records a **failed** installation: "No matching distribution found for uvicorn>=0.30". It allows no package index, and the binding makes every service declare its server itself |
| Missing | the probe has to install from a lock, by hash. Its rule "exactly the bound distributions" has to allow those of the lock. It has to install the joined tree: the compiled package alone installs and then does not start, because the product's own adapter is not in it. And it has to start the process |
| Compiler delivers | `pyproject.toml`, the entrypoint `asgi.py`, the subject. The `Dockerfile` installs from `uv.lock` by hash. Missing here: one digest for the joined tree, and the lock in the closure |

**R2. It says which runtime it is.**

| | |
| --- | --- |
| Covers | `independent_runtime_identity` |
| Source | `product_kinds.yaml`, `kinds.service.requires.independent_runtime_identity`; `binding_catalog.yaml`, `python-http-service@1`, `runtime_identity` |
| Checked | the answer to `GET /health` |
| Pass | its `product_ref`, `runtime_identity_ref` and `version` are those of the closure and of the installed distribution |
| Fail | one differs or is absent. Example: version `0.2.0` from a package built as `0.3.0` |
| Not decidable | the process did not serve. R1 says why |
| Evidence | the body of the answer |
| l9-conformance today | nothing reads it |
| Missing | the service run and this rule |
| Compiler delivers | the answer is generated. On the synthetic service it was `{"product_ref": "example.order-service", "runtime_identity_ref": "example.order-service.runtime", "version": "0.3.0"}` |

**R3. It says whether it lives and whether it is ready.**

| | |
| --- | --- |
| Covers | `independent_health_and_readiness`, for what the binding maps |
| Source | `product_kinds.yaml`, `kinds.service.requires.independent_health_and_readiness`; `binding_catalog.yaml`, `python-http-service@1`, `health`, `readiness` and `process_entrypoint` |
| Checked | both paths after the start. Then a start without one required variable |
| Pass | both answer 200 after the start, and without the variable no process serves |
| Fail | another status, or a process that serves without the variable |
| Not decidable | the 503 of `/ready` before the start is complete and during the stop, when the probe is too slow to see it. It is recorded as not seen, and is no reason to fail |
| Evidence | each status with its time, the exit code of the second start |
| l9-conformance today | nothing |
| Missing | the service run and this rule |
| Compiler delivers | both answers and the refusal to start. Its own tests cover the 503 in the application itself (`tests/test_http_service_runtime.py`) |
| Not covered | a health contract of the product that asks for more. That is in the text of the contract, and the product answers it |

**R4. It serves what it declares, and nothing else.**

| | |
| --- | --- |
| Covers | `declared_operated_endpoint` |
| Source | `product_kinds.yaml`, `kinds.service.requires.declared_operated_endpoint`; `binding_catalog.yaml`, `python-http-service@1`, rule `the_routed_surfaces_are_exactly_the_implementation_ir_interfaces_public_programmatic_surfaces` |
| Checked | every declared surface by its own path, with `GET`, with a body that is no JSON, and with a complete request. One path nobody declared. The route table of the application |
| Pass | each surface answers on its path (405, 400, then an outcome of its behavior), the other path answers 404, and the table holds the surfaces, `/health`, `/ready` and nothing more |
| Fail | a declared surface answers 404, or a further route exists |
| Not decidable | the application has no readable route table. Then "nothing more" is not shown |
| Evidence | each request without its secret, each status, the list of routes |
| l9-conformance today | nothing |
| Missing | the service run and this rule |
| Compiler delivers | the routes are generated from the same list. On the synthetic service the answers were 405, 400, 422 and 200, and 404 on another path |

**R5. Nobody gets through without a valid sign-in.**

| | |
| --- | --- |
| Covers | `every_surface_meets_the_authentication_boundary`, together with the proof of the sign-in port in section 4.2 |
| Source | `binding_catalog.yaml`, `python-http-service@1`, `authentication_boundary` and rule `a_surface_whose_behavior_does_not_meet_the_authentication_boundary_is_refused` |
| Checked | for every surface one complete request, once with a credential the contract calls valid and then with each one it does not |
| Pass | the valid one is answered 200, and no other one is. 200 stands for the outcome classes `success` and `replay` |
| Fail | an invalid credential is answered 200 |
| Not decidable | the valid request is not answered 200 either. Then the refusals prove nothing. This happened in the first run for this document: with a region the contract does not know, the stranger and the customer both got 422 |
| Evidence | each request by its name, the kind of credential and never its value, each status |
| l9-conformance today | replays cases in process. Both cases of the synthetic service pass, one of them "nobody orders without a valid session". It asks nothing over HTTP |
| Missing | the service run, this rule, and where the valid request comes from: the product's declared cases |
| Compiler delivers | it refuses to build a surface that asks anything before the sign-in, so the order of the calls needs no second proof |

**The gate itself.** `final_conformance` is not an obligation of a profile. It is fulfilled when the closure was
executed, the product's own cases passed, and no reason is left. `binding_catalog.yaml`, `python-http-service@1`, rule
`final_conformance_is_required_before_generated_artifacts_count_as_realized`, states it.

## 4. The proof of a port

### 4.1 Which ports there are

One proof does not fit all. What stands behind the port decides:

| Behind the port | Who knows it | Proof |
| --- | --- | --- |
| a sign-in | `security.authentication_contract_refs` of the topology | 4.2 |
| a compiled package the service consumes | `composition` of the adapter | 4.3 |
| a provider that is only read | the class of every operation is `read` | 4.4 |
| a store that is written, or an effect outside | an operation of class `commit` or `external` | 4.5, only with effects |
| nobody yet | a document `l9.unbound-port/v1` | 4.6 |

An inbound port is the HTTP side of the service. R4 covers it, and the receipt does not list it.

Two rules hold for all of them:

- **A stand-in is never evidence about a provider.** `technology_capabilities.yaml` says so for stores:
  `in_memory_or_fake_store_evidence_never_satisfies_a_runtime_probe`. A server the probe started is a real one, and not the deployed one.
  The evidence says which it was.
- **What a port must answer comes from the behavior contract**, `behavior_contract.schema.yaml`, `operation_classes` and
  `parameter_roles`, and not from the probe.

Evidence for every port: `port_ref`, the digest of its contract and of the adapter's file, the kind of proof, the server and its version, and
for each operation what was asked and which outcome came back. No address and no secret.

### 4.2 The sign-in port

| | |
| --- | --- |
| Covers | the second half of `every_surface_meets_the_authentication_boundary`: "conformance with that contract stays an obligation of the port" |
| Checked | the port itself, with credentials the probe makes: a valid one, and one for each way to be invalid that the authentication contract names |
| Pass | true for the valid one, and for no other. With the issuer stopped and no key read before, true for none |
| Fail | true for an invalid one |
| Not decidable | the contract does not name what makes a credential valid in a form a program can read, or the probe cannot make a valid one. This is the normal case for a sign-in the product wrote itself |
| l9-conformance today | nothing. Both cases of the synthetic service run against the product's own class |
| Missing | the probe. And a readable statement of what is valid, see Q5 |
| Compiler delivers | for a **generated** sign-in the declaration: issuer, audience, signed access token, the verified subject as the caller. `tests/register_probe.py` tries twenty-three tokens that are not genuine. That is this compiler's own test and no independent proof, but its list can be the start |

### 4.3 A port a consumed package answers

| | |
| --- | --- |
| Source | `binding_catalog.yaml`, `python-http-service@1`, `generated_outbound_adapter`, and the rule `the_generated_adapter_adds_no_condition_default_retry_or_outcome_the_composition_does_not_state` |
| Checked | nothing new is run. The receipt is read: the package was imported from its bound bytes in a case that passed, the adapter is a generated file, and a case called each operation of the port |
| Pass | all three, and the package has a birth-passable receipt of its own |
| Fail | a case that called the port failed |
| Not decidable | an operation no case called, or a package without a receipt |
| l9-conformance today | does the first part and asks for the package's receipt. Then it still says "port example.port/pricing: no runtime evidence", although no provider exists behind that port |
| Missing | a record of which port operations a case called, and a port verdict that can follow from it |
| Compiler delivers | the composition, the digest of the package, and which file is generated |

This kind costs the least and removes the most: for a service built on its own core it needs no server and no probe.

### 4.4 A port that only reads a provider

| | |
| --- | --- |
| Source | `behavior_contract.schema.yaml`, `operation_classes.read`: "Observes and changes nothing." |
| Checked | every operation against a real server of the declared provider and version: once with something to find, once with nothing, and once with the server stopped |
| Pass | the first two end in a declared outcome of class `returned` with every field of its sort. The third is `unavailable` or no answer. The data is unchanged after all three |
| Fail | an undeclared outcome, a field of another sort, an answer while the server is stopped, or changed data |
| Not decidable | no server of that provider can be started where the probe runs. This is so for a service of somebody else |
| l9-conformance today | nothing for a service. For one State product it judges recorded times of attempts (`runtime-evidence@1`) |
| Missing | the probe, and criteria written from the contract and not for one product |
| Compiler delivers | the contract of every port with its digest. For a generated store also the schema, the provider, and the package manifest's list of operations |

### 4.5 A port that writes, or causes an effect outside

Only for a service with such operations. In addition to 4.4:

| Checked | Pass | Source in `behavior_contract.schema.yaml` |
| --- | --- | --- |
| a commit that breaks off before its end | none of its writes is there | `commit`: "Applies every declared write of the one call or none of them." |
| the same identity twice, and twice at the same moment | one effect; the second is `already_applied`, or the outcome the contract gives | `identity`: "The operation takes effect at most once per value, decided inside the operation." |
| a condition that no longer holds | `not_committed`, and nothing is written | `condition`: "A failed condition is a not_committed outcome." |
| the connection is lost while it commits | no outcome that claims to know. The repeat shows what happened | `unknown`: "It is not established whether the effect happened." |
| a value the port could not return | `not_committed` | `commit`: "The port refuses, with an outcome of class not_committed, a write it could not later return as an answer" |
| an effect outside | the same for identity and for the lost connection, at a test account of the provider | `external`: "Nothing can roll it back." |

A fail is any other result. It is not decidable whether one tenant can get another's answer by an equal identity, because nothing says within
what an identity counts (R10). The evidence is a list of these attempts with the outcome of each and the rows before and after. l9-conformance
has nothing for it. The compiler has the same attempts as its own test on PostgreSQL (`tests/test_port_realization_postgres.py`), and they
pass.

### 4.6 A port nobody provides yet

Checked: every operation is called. Pass: each call raises, so the behavior answers as if nobody had answered, and nothing is caused. Fail:
any outcome. The compiler generates this adapter and lists its operations. Whether a service may be **born** with such a port is not said
anywhere (Q1). Until it is, the port is not decidable and the gate stays closed.

## 5. What is enough, and in which order

### 5.1 The smallest set for a first service without consequential effects

Such a service has a sign-in port, and for the rest consumes compiled packages or only reads.

| | Needed | From this document |
| --- | --- | --- |
| 1 | the profile of class `core` with C1 | 3.1 |
| 2 | the service run, and the profile of class `runtime` with R1 to R5 | 3.2 |
| 3 | the proof of the sign-in port, and of the port of a consumed package | 4.2, 4.3 |
| 4 | the proof of a reading port, only if the service has one. A first service can be chosen that has none | 4.4 |
| 5 | criteria for the kind `service`, each with the exact statement of its law | 3 |
| 6 | a successor of receipt `@4` in which a port has a verdict, and a gate that reads it | 1, point 3 |
| 7 | each consumed package born first, with its own receipt. `core@2` is admitted since v3.67.1, for the archetype `l9.dependency-archetype/semantic-subsystem@1` only. A package of that archetype can have it today, one of another archetype cannot | |

The `canonical` grade needs no step of its own. The closure of the synthetic service already states `admitted`; its grade is
`candidate_authority_rehearsal` only because it binds no profile.

### 5.2 What a service with consequential effects needs on top

1. The proof of 4.5 for every port that writes or causes an effect.
2. An answer to R37: where the service states its authority boundary, its receipts, its failure meaning and how it handles an unknown
   result. Without it four of the 53 stay open.
3. If an action needs an authorization, an answer to the second half of R21.
4. A case may import what a store needs. Today a case that imports any package that is not bound ends in `error` ("imported from outside
   every bound package"), and a generated store imports a database driver. This also holds for a service that only reads from a generated
   store.

### 5.3 Order

| Step | What | Who | After |
| --- | --- | --- | --- |
| 1 | decide the verification class of C1 and R1 to R5, and the names of the two profiles | l9-conformance | |
| 2 | put the lock, and one digest of the joined tree, into the closure of a service | compiler | 1 |
| 3 | the criteria for C1 | l9-conformance | 1 |
| 4 | the service run with R1 to R5, tried on the synthetic service and on one broken version of it for each rule | l9-conformance | 2 |
| 5 | record which port operations a case calls; the proof of 4.3 | l9-conformance | 1 |
| 6 | the proof of 4.2 for a generated sign-in | l9-conformance | 4 |
| 7 | the successor of the receipt, and the gate | l9-conformance | 4, 5, 6 |
| 8 | the two profiles as candidates in the catalog, and a full run of the synthetic service | l9-conformance, compiler | 3, 7 |
| 9 | admit both profiles | Foundation | 8 |
| 10 | record that Foundation release, and release l9-conformance | l9-conformance | 9 |
| 11 | move the pins: the compiler's authority, and the tools that create a repository. They also have to run the probe, where the service can reach itself and a server the probe started, and nothing else | compiler, the owner of those tools | 10 |
| 12 | name both profiles, and declare their laws in the document with its cases | the product | 11 |
| 13 | 4.4 and 4.5, when the first service needs them | l9-conformance | 7 |

Steps 3 and 5 can run beside steps 2 and 4. No effort was measured for any step.

One choice for step 1: `core@2` pins the case document of every product in l9-conformance's own catalog, so each new product needs a release
of l9-conformance. The profiles of a service can leave that out. Then the cases are bound by the closure alone. Who may vouch for the cases of a
product is the question behind it.

## 6. The 53 requirements, each once

<!-- register:start -->

### Covered here: 7

| Requirement | By |
| --- | --- |
| `no_implicit_gate_registration` | C1 |
| `independent_runtime` | R1 |
| `independent_runtime_identity` | R2. The declaration is checked by the compiler before |
| `independent_health_and_readiness` | R3, for what the binding maps. More is in the text of the product's contract |
| `declared_operated_endpoint` | R4. The declaration is checked by the compiler before |
| `every_surface_meets_the_authentication_boundary` | R5 and the proof of 4.2 |
| `final_conformance` | the gate |

### Covered elsewhere: 34

The compiler judges these from declarations and from its own build. A second proof would only repeat it.

| Requirement | Where |
| --- | --- |
| `direct_service_invocation` | compiler, the declaration |
| `product_identity` | compiler, the declaration |
| `release_identity` | compiler, the declaration |
| `identity_dimensions_are_not_collapsed` | compiler, the declaration. Two dimensions with one name are R36 |
| `identity_contract` | compiler, the declaration |
| `declared_authentication_contract` | compiler, the declaration |
| `explicit_constellation_non_participation` | compiler, the declaration |
| `no_independent_constellation_identity` | compiler, the declaration |
| `conformance_classes` | compiler, the declaration. The gate asks for a profile of each |
| `bounded_capability` | compiler, the declaration |
| `source_product_topology_valid` | compiler, gate of the ProductManifest |
| `product_kind_resolved` | compiler, gate of the ProductManifest |
| `product_archetype_resolved` | compiler, gate of the ProductManifest |
| `product_kind_exception_absent_or_exactly_bound_and_admitted` | compiler, gate of the ProductManifest |
| `governance_profile_separate_from_identity` | compiler, gate of the ProductManifest |
| `identity_resolution_contract_resolved` | compiler, gate of the ProductManifest |
| `identity_topology_resolved` | compiler, gate of the ProductManifest |
| `hard_requirements_resolved` | compiler, gate of the ProductManifest |
| `capability_closure_resolved` | compiler, gate of the ProductManifest |
| `architecture_obligations_resolved` | compiler, gate of the ProductManifest |
| `required_ports_resolved` | compiler, gate of the ProductManifest. It shows that each port has an adapter, not that the adapter works. Section 4 is about that |
| `required_adapters_resolved` | compiler, gate of the ProductManifest. The same |
| `product_relationships_resolved` | compiler, gate of the ProductManifest |
| `provider_bindings_admissible` | compiler, gate of the ProductManifest |
| `admission_requirements_resolved` | compiler, gate of the ProductManifest |
| `conformance_requirements_resolved` | compiler, gate of the ProductManifest |
| `authority_boundaries_valid` | compiler, gate of the ProductManifest |
| `unresolved_hard_semantic_gaps_empty` | compiler, gate of the ProductManifest |
| `conformance_cases_are_resolved` | compiler, the closure |
| `the_binding_refuses_nothing` | compiler, the package build |
| `every_public_surface_is_realized` | compiler, the package build. R4 sees it again in the running service |
| `asgi_server_is_declared` | compiler, the RepositorySpec. R1 sees it again |
| `product_release_requirements` | judged at the release, by the product |
| `product_release_admission` | judged after the release. It cannot be a condition of the birth |

### Open: 12

No profile should carry these yet. A profile that did would have to invent the rule or the answer.

| Requirement | What is open | Who answers |
| --- | --- | --- |
| `explicit_authority_boundary` | where a service states it (R37). Only with consequential effects | Foundation |
| `receipt_support` | the same | Foundation |
| `failure_semantics` | the same | Foundation |
| `reconciliation_or_unknown_handling` | the same. The attempts of 4.5 show what the port does, not what was declared | Foundation |
| `authentication_contract_names_every_public_path` | R4 finds which paths are open: `/health` and `/ready`. Whether the contract names them is in its text (Q5) | the product |
| `actor_identity_when_consequential_authorship_exists` | whether there is such authorship; no field states it | the product |
| `surface_identity_when_multiple_execution_surfaces_exist` | whether there are several; no field states it | the product |
| `provider_does_not_become_semantic_owner` | whether a provider decides a meaning of the product | the product |
| `provider_identity_is_not_the_product_identity` | which identities are a provider's; no field states it | the product |
| `every_invoked_l9_product_is_a_declared_relationship` | whether the product's own source calls another one. Code can be searched for connections, and a search cannot say that a call goes to an L9 product | a reviewer |
| `no_direct_invocation_of_a_node_capability` | the same | a reviewer |
| `no_gate_admitted_capability_at_a_direct_endpoint` | whether an operation is also offered through Gate. Nothing in the service shows it | a reviewer |

<!-- register:end -->

None of the twelve closes the gate of l9-conformance, which knows only its profiles, its cases, its packages and its ports. Each should stand in
the profile's list of laws it does not carry, as `core@2` and `core@3` do with theirs. Who has to answer them before a birth is R24.

## 7. Questions for the Foundation

R numbers are requests in [FOUNDATION-REQUESTS.md](../FOUNDATION-REQUESTS.md). No answer is assumed here.

| | Question | Where it is asked | What waits |
| --- | --- | --- | --- |
| Q1 | When is a service ready, and who answers what no program sees? May it be born with a port nobody provides yet, or with a port proved only on a server the probe started? | R24 asks the first sentence, R38 the second | the meaning of a closed gate; 4.6 |
| Q2 | Where does a consequential effect state its four obligations? | R37 | four of the 53 |
| Q3 | Which receipt makes a provider `runtime_qualified`, and how does it reach a build? | R29 | whether the proofs of 4.4 and 4.5 can also serve there |
| Q4 | Within what does an identity count? | R10 | one attempt of 4.5 |
| Q5 | In which form does an authentication contract say what a valid credential is, and name the paths that are public on purpose? | R39. It may be the product's or the compiler's to answer, as a product contract has no admitted form | 4.2 for a handwritten sign-in; one of the 53 |
| Q6 | May a case that is code stand in an admitted case document? | R5 | services whose own cases need ports |
| Q7 | Where does a permission for an action come from? | R21, second half | services whose actions need one |
| Q8 | May a product leave `final_conformance_required` out, or set it to `false`, when its archetype requires conformance classes? | R40 | how the field is to be read |

The verification class of a law is no question for the Foundation: its conformance model gives executable conformance to l9-conformance.
Only the admission of the two profiles is the Foundation's.

## 8. What was run, and what was not

Run on 2027-01-01 with the synthetic service, which declares one consequential operation:

- its closure through the runner of l9-conformance: both cases pass, and the gate gives seven reasons. One: no profile declares an
  obligation. One: the grade. Two: no profile for `core` and none for `runtime`. One: the consumed package has no receipt. Two: no evidence
  for its two ports;
- the install probe: recorded as a failed installation, because of `uvicorn`;
- the Gate rules for a dependency on its files: no finding;
- the compiled package alone, installed with its dependencies: it does not start, `No module named 'example_order.adapters'`;
- the joined tree, installed and started with `uvicorn`: the answers in R2 to R5; without its required variable it does not start.

These ran with the release candidate of 0.27.0, whose compiler sources are those of the named commit.

Not run: a profile for a service, in any form; whether the compiler carries the laws of such a profile into a closure of a service as it does
for a dependency; R4's route table; every proof of section 4 but the first part of 4.3; a real product. That a case with a further package ends in `error`
comes from l9-conformance's own test.
