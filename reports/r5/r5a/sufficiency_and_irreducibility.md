# R5-A — Sufficiency and irreducibility

Read-only extraction.

**Coordinates**
- State: `Quantum-L9/l9-wip@ce0c4973` (State root as in `operation_coverage.md`).
- Global: `Quantum-L9/.github@dcd9d009`.
- Compiler: `l9-semantic-compiler-engine@eeac5d28`.

## 0. Bottom line

1. **Realization without new semantics is possible.** Every one of the 13 actions, the three outbound ports and the provider adapters can take ImplementationIR disposition `bound`:
   - Every port and adapter carries an `implementation_ref` (`topo` L320-362).
   - The schema admits `bound` (`implementation_ir.schema.yaml` L26-27, L303).
   - The compiler binds an action when its inbound port is bound (`passes/implementation.py` L517-520).
   - `python-gate-node@1` already determines registration, the idempotency requirement, forbidden-action absence and the composition root.
   - Coordinate verification was not executed here: **Unknown**.
2. **Behavior is not compiler-determined, and cannot be at `dcd9d009`.** No behavior-contract coordinate kind is admitted (ADR-027, review findings L92-94). The compiler hard-codes the same verdict (`passes/implementation.py` L505-515). All operation behavior is therefore category **C** (State-owned detail living only in code or docs) layered on category **B** law (`invariants.yaml`, `ERR`, schemas).
3. **Strict D findings: two.** D1 is the behavior-contract kind. D2 is datastore transaction capability semantics and provider bindings. Both are irreducible **only for the goal "generable / mechanically provable"**. Neither blocks a `bound` realization.
4. **MongoDB multi-document transaction semantics are NOT determined by any admitted technology capability or binding at `dcd9d009`.** See §4.

## 1. Existing-calculus reuse assessment

| # | Admitted mechanism tested | Coordinate / evidence | What it determines for State | What it does not determine | Verdict |
|---|---|---|---|---|---|
| R1 | **Workflow calculus** | `l9.workflow-calculus/global@1` is **not present** in `.github@dcd9d009`: no `semantics/workflow_calculus.yaml`, no entry in `canonical_sources.yaml`, and `git log --all -- semantics/workflow_calculus.yaml` is empty. It exists only as the compiler-bundled file `l9-semantic-compiler-engine/authority/admitted/semantic-compiler-foundation/semantics/workflow_calculus.yaml` (61 lines). That file self-declares `owner: Quantum-L9/.github` and `canonical: true` and is part of an enrichment pack bound to baseline `.github@e24c0c2d` whose `patches/` are still to be applied (`README.md` "Existing files to patch"). Compiler `src/` never references it; the only calculi used are domain calculi in pass P5 (`engine/compiler.py` L895-925, `passes/expand.py`). | Nothing. State's `wf` L8 cites `calculus_ref: l9.workflow-calculus/global@1`, which is a **dangling reference** at `dcd9d009`. | Even if admitted, its primitives are control flow only: workflow, step, transition `{from,to,guard}`, results `success/failed/blocked/unknown`, and recovery frontier. There are no data predicates, effect sets, atomic units, idempotency or CAS. State's `wf` W4 is the opaque step `execute_typed_state_action`. | **Compiler-local candidate claiming a global coordinate; not globally admitted; a workflow calculus, not a behavior calculus.** Insufficient. |
| R2 | ImplementationIR | `implementation_ir.schema.yaml`; ADR-027 | Action identity, request and result contract, effect class, the `consequential` flag, port and adapter correspondence, and the dispositions `generable`, `bound` and `unresolved` | The content of behavior. `behavior_contract_ref` must resolve to an admitted behavior contract (rule L305), and none can exist. | Sufficient for `bound`. Insufficient for behavior. |
| R3 | SemanticIR / IR catalog | `ir_catalog.yaml` L19-104 (contract-ir, port-ir, provider-binding-ir, implementation-ir, fixture-ir, conformance-ir, …) | IR identities and purposes | No IR carries operation semantics (guards and effects). `l9.provider-binding-ir/v1` has no producing binding. | Insufficient. |
| R4 | Binding catalog | `binding_catalog.yaml` L120-153 `l9.binding/python-gate-node@1` | Handler registration per action; request validation against the declared contract; `consequential_operation → gate_runtime_idempotency_requirement`; `forbidden_action → absent_registration`; composition root; no peer URL or route | L146: behavior code only where an admitted behavior contract determines it. The **provider family is declared (L12-13) but has 0 bindings.** | Sufficient for the Gate shell (A). Insufficient for behavior and provider. |
| R5 | Technology capabilities / provider bindings | `technology_capabilities.yaml` L228-239 `mongodb.provides: [transactions, conditional_updates, unique_indexes, document_storage, change_notifications]`; L240-252 `postgresql` also lists `serializable_isolation`; rules L178-185 `missing_capability_is_not_assumed`, `unknown_capability_is_not_equivalent_to_supported` | That MongoDB is a registered datastore with a token named `transactions` | Token semantics: scope (single or multi-document), isolation, durability, commit-ambiguity signaling, server-time predicates, retry labels. MongoDB lists no isolation capability. | Insufficient (→ D2). |
| R6 | Schema / contract identity | `l9.binding/json-schema-2020-12@1`; State `contracts/schemas/*.schema.json` (`urn:l9:state:*`); `StateStorePort.schema.json` (signature-only; its own description says it "does not independently validate a Python implementation or its runtime behavior") | Request, result and port **shapes** (B) | Behavior | Sufficient for shape only. |
| R7 | Transition semantics | `lifecycle.yaml` (artifact families such as `product_topology`, `fixture`, `conformance_receipt`; "No universal state machine is imposed", L26-27); `packet_catalog.yaml` L113-124 `StateChangePacket` | Nothing for runtime entity lifecycle | The `active / tombstoned / erased` lifecycle. `StateChangePacket` is domain-shaped (`work_item`, `from_phase`, `to_phase`) and conflicts with STATE-DOMAIN-001. | Insufficient. Do not reuse. |
| R8 | Dependency / invalidation | `semantic_dependency_model.yaml` L132-140 (`implementation_ir` depends on `behavior_contract_refs`, `behavior_contract_digests` → `implementation_ir_and_target_artifacts_stale`); invalidation rules L148-156 | The mechanism by which a behavior change would invalidate generated artifacts | Inert until D1 exists | Mechanism present. No input. |
| R9 | Architecture patterns / archetype | `node_archetypes.yaml` L92-121; `architecture_patterns.yaml` L386-443 (`immutable-revisioned-state@1` required; `atomic-state-receipt-journal-outbox@1` and `provider-neutral-persistence@1` recommended, L720-728) | Law statements: expected revision required; historical revisions immutable; `Commit ⇒ StateRevision ∧ OperationReceipt ∧ JournalEvent ∧ OutboxIntent`; the database is not the semantic owner | Operation-level guards and effects; atomic units for claim and ack; the JournalEvent ↔ OutboxIntent identity | Law-level A or P only. |
| R10 | Error / resolution algebra | `error_taxonomy.yaml` L193-194 (`unknown_outcome`: not collapsed without authoritative reconciliation); `resolution_model.yaml` | The principle behind STATE-AMBIGUITY-001 and STATE-RECOVERY-001; the typed `unresolved` result | State reason codes or retry classes (State-owned `ERR`) | Principle-level A. |
| R11 | Port catalog / contracts | `port_catalog.yaml` (`ports: []`; entry requires `required_capabilities`, `effect_class`); `contracts.yaml` (31 contracts, none on idempotency, transactions, journals, cursors, leases or budgets); `capabilities.yaml` L122-140 (`effect_class_model`, `admitted_global_classes: []`, owner-scoped classes allowed) | That State's ports and effect classes are owner-scoped | Their content | Confirms State ownership (C, not D). |

## 2. Missing State-owned semantics (category C)

These are all owned by `l9-state`. The exact minimal additions below are proposals and are not authored.

Every C-item below can be closed by State-owned edits to State's own authoritative surfaces, as listed in `repository-spec.yaml` L75-95. None needs a global change. The edits are:
- new or extended `contracts/` files
- `ERR`
- `INV`
- `product-topology.yaml`
- `workflow-spec.yaml`

Each would need a State revision and a re-digest of `product_binding.topology.digest` (`repository-spec.yaml` L17).

| id | Missing detail (where it lives today) | Exact minimal State-owned addition |
|---|---|---|
| C1 | Ordered guards and reason-code precedence per action and for internal erase. Today: `mem`/`mdb` guard sequences only. | A per-action ordered guard list `[(predicate, terminal_status, reason_code)]` for the 13 actions plus `state.internal.hard_erase`, in one State contract file (for example `contracts/STATE_OPERATION_SEMANTICS.yaml`; the name is an owner decision). |
| C2 | Effect sets and atomic units per operation family. Today: `docs/MONGODB_RUNTIME.md` L89-114 (non-authoritative). | Declare four atomic units: payload/lifecycle (revision + projection + event + receipt + lineage guard); claim (lineage + receipt); ack (checkpoint + receipt); refusal (receipt only). State that the journal event realizes `OutboxIntent` (STATE-JOURNAL-001 vs pattern R9). |
| C3 | Request-digest projection. Today: `digests.py` L30-33 and per-action `model_dump(..., exclude_none=…)` in `svc`. | A rule: JCS-SHA256 of `{action, request minus operation_id}`, with the null-omission policy per action stated, bound to `fixtures/DIGEST_VECTORS.json`. |
| C4 | Cursor contract. Today: `cursor.py`, `docs/CURSOR_RUNTIME.md`. | Purposes; per-purpose claim set; binding inputs; HMAC-SHA256 with secret ≥32 bytes; 512-character bound; rotation policy. Decide the canonicalization: the code uses `json.dumps(sort_keys)`, not JCS. |
| C5 | Event start position and resync. **Contradiction:** `ERR` L25 `CURSOR_RESYNC_REQUIRED` and `fixtures/SEMANTIC_CASES.yaml` L17-18 against the implementation's `coverage=resync_required` page (`svc` L891-905). | Choose one representation and delete the other. State the brand-new-consumer rule (`retained_from-1`). |
| C6 | History coverage rules (`svc` L1060-1099). | `complete` / `bounded` / `history_unavailable` predicates |
| C7 | Read visibility by lifecycle (`svc` L402-420). | A current tombstoned object reads as `OBJECT_NOT_FOUND`. A current erased object reads as `payload_status=erased`. Named revisions are unrestricted. Confirm or amend each. |
| C8 | Claim semantics (`mem::claim` L819-910, `mdb::claim` L1229-1335). | Lifecycle precondition: a **tombstoned object is claimable** today. Fence `= highest+1`. TTL range 1-3600 s. Time authority (`$$NOW` / service clock). Release of an expired claim gives `CLAIM_EXPIRED`. |
| C9 | Terminal-receipt catalogue completeness (`ERR` L40-112). | Add or resolve these:<br>• `INVALID_REQUEST` as a durable refused reason (`catalog.py` L35 → `svc::_record_state_refusal`)<br>• `OBJECT_ALREADY_EXISTS` for restore on an active object<br>• the non-durable rationale for `ACK_REGRESSION` and ack-side `CURSOR_INVALID` |
| C10 | Side effects of a negative terminal outcome. Mongo commits the claim `guard_version` write together with a logical terminal receipt raised after the guard (`mdb::_run_mutation` L514-531 with `transition` L773-802, and likewise tombstone and restore). The memory adapter does not. | A rule saying whether a conflict or refused receipt may carry a claim-lineage guard write. Then align one adapter. |
| C11 | Budget partition policy (`execution.py` L12-32: 500/100/50/25 ms). Driver `retryWrites=True` and `serverSelectionTimeoutMS=5000` (`mdb` L91-96) are not budget-bound. | Classify reserves as runtime configuration or semantics. State whether driver-level retries are permitted under STATE-BUDGET-002. |
| C12 | Authorization semantics. | Register the policy coordinate `l9.state.authorization/tenant-base@1` (`gate` L38), which is minted in code and appears in no ledger. State that authorization precedes exact-retry replay (`svc` L277-296). State the `consumer_ref == principal` default (`svc` L118-122). State the inspect visibility rule. |
| C13 | Clock authority. | `issued_at`, `committed_at` and `observed_at` come from the service clock. Claim time comes from storage (`$$NOW`). Mongo logical `issued_at` is captured before the transaction (`mdb` L846 and peers). |
| C14 | Tombstone `reason_code` is hashed into the digest but persisted nowhere (`lifecycle.py` L43-69). | Persist it, or declare it digest-only. |
| C15 | Effect classes `state_mutation` and `read_observation` (`topo` L413-415) are declared but not defined. | Definitions (owner-scoped classes are allowed by `capabilities.yaml` L122-133). |
| C16 | StateStorePort required capabilities. Today: implicit in the Mongo adapter. | Declare the port's provider-neutral `required_capabilities`, following the `port_catalog.yaml` entry contract L22-35:<br>• atomic multi-record commit<br>• snapshot-consistent reads within the commit<br>• majority-durable commit<br>• conditional update<br>• unique constraint<br>• commit-outcome-unknown signal<br>• server-authoritative time in predicates<br><br>This is State's **requirement** side. The provider **fact** side is D2. |
| C17 | Hygiene of authority pins. | Pinned global revisions differ: `INV` `08912f39`, `topo` `976eedb5`, comparison `dcd9d009`. The legacy aliases `L9-008/009/010` have no global target. `wf` `calculus_ref` is dangling (R1). Re-pin, retire or annotate the aliases, and drop or re-point `calculus_ref`. |
| C18 | Hard-erase residue. Prior revisions keep a `state_digest` computed over the scrubbed payload (`mem` L782-793). | An owner decision under STATE-ERASE-001: whether digests count as retained payload bytes. |
| — | The external retention-decision contract (`topo` unknown `RETENTION_EXECUTION_POLICY_INTERFACE`). | **Not State-owned.** Owner: external retention authority. It blocks only RetentionExecutor activation. |

**Witness additions (State tests, not semantics):**
- a cross-tenant isolation test
- a test that reads create no receipt
- concurrent CAS writers (`SEMANTIC_CASES.yaml` L9-10, not consumed by any test)
- a test that a claim holder without scope authorization is refused
- live-provider runs of the obligations listed in `docs/MONGODB_RUNTIME.md` L138-155

## 3. Missing generic semantics (category D) — the 5-question test

### D1 — Behavior-contract coordinate kind

| Q | Answer |
|---|---|
| 1. Which representation was tested | R1 workflow calculus, R2 ImplementationIR `behavior_contract_ref`, R3 IR catalog (contract-ir, fixture-ir, conformance-ir), R4 the `python-gate-node@1` maps, the `contracts.yaml` entry shape (`requires`, `guarantees`, `forbidden`, `outcomes` token lists), R6 JSON Schema, and R9 patterns. |
| 2. Why insufficient | R2 only *references* an admitted behavior contract. ADR-027 L92-94 says the kind is undefined and every ref is unresolved. Contract entries are governance token lists with no ordered guards, effect sets or outcome-to-result mapping. R1 is unadmitted and control-flow only. R6 is shape only. `fixture_ir` and `conformance_ir` are witnesses, not definitions (`L9-CORRECTNESS-001`; `l9.pattern/reference-model-conformance@1`). |
| 3. Information lost without it | Guard order, effect set, atomic unit and outcome-to-reason-code mapping cannot enter compilation. Action behavior can be `bound` but never `generable`. The `semantic_dependency_model` edge `behavior_contract_digests → implementation_ir stale` (L132-140) never fires, so a change to State behavior does not invalidate generated artifacts mechanically. |
| 4. Owner | `Quantum-L9/.github` owns the kind, its `l9.schema-definition/v1` content schema, the admission and digest rule, and its listing under `generic_compiler_manifest.yaml#requires.artifact_schemas` (the ADR-027 mechanism). The **content** of each State behavior contract stays `l9-state` (C1, C2, C9). |
| 5. A materially different second Node, without State branching | Constructed test case, **hypothetical**: no second Node topology was examined, and whether such a product exists is Unknown. Take a Gate-routed fixture-admission Node exposing `fixture.admit`, which consumes `FixtureAdmissionPacket` semantics and emits an `AdmissionDecisionPacket` (`packet_catalog.yaml` L66-74, L105-112). Its behavior is typed request → ordered guards → effect → outcome-to-result mapping:<br>• guards: candidate digest matches → else `REJECTED`; authority evidence present → else `UNRESOLVED`<br>• effect: append an immutable decision<br>• outcome mapping: to the `fixture_admission` result domain in `error_taxonomy.yaml` L142-148<br>It needs no revision, claim, fence, journal or cursor concept. The same kind therefore serves it without any State-specific construct. |
| Minimal change | Admit one coordinate kind and one content schema. Its fields carry only generic constructs: `action_ref`, request and result `contract_ref`, an ordered guard list `{predicate over declared inputs and declared port reads, outcome, reason_code}`, effects over declared port operations, an atomic-boundary declaration, an idempotency binding and outcome mapping. Predicate and effect vocabulary must not contain State terms (revision, fence, journal). **The exact grammar is an owner decision; this file does not author it.** |
| Irreducibility scope | Irreducible for **generable** behavior. **Not** required for R5 realization via `bound`. |

### D2 — Datastore transaction capability semantics and provider bindings

| Q | Answer |
|---|---|
| 1. Which representation was tested | R5 technology capabilities, R4 provider binding family, R3 `l9.provider-binding-ir/v1` and `l9.port-ir/v1`, R11 port catalog, `l9.contract/technology-binding@1` (`contracts.yaml` L760-798), and R9 `provider-neutral-persistence@1`. |
| 2. Why insufficient | `transactions` and `conditional_updates` are undefined tokens. MongoDB lists no isolation or durability capability. No provider binding exists, so `technology-binding@1` can only reach outcome `unresolved: technology_capability_or_binding_facts_are_missing`. `binding_catalog.yaml` L162-164 and `technology_capabilities.yaml` L339-340 make an unknown capability `incompatible_until_resolved`. |
| 3. Information lost without it | `RequiredCapabilities(StateStorePort) ⊆ ProviderCapabilities(mongodb)` cannot be evaluated. Whether MongoDB realizes STATE-ATOMIC-001 and STATE-AMBIGUITY-001 cannot be decided mechanically. Commit-ambiguity signaling (Mongo labels `UnknownTransactionCommitResult` and `TransientTransactionError`, `mdb` L411-421) has no provider-neutral name. |
| 4. Owner | `Quantum-L9/.github` (`technology_capabilities.yaml` definitions; `binding_catalog.yaml` provider entries). State owns only its requirement side (C16). |
| 5. A materially different second Node, without State branching | Constructed and **hypothetical**. Take any Node persisting immutable decisions or revisions on `postgresql`, which is already registered with `transactions` and `serializable_isolation`. Examples are the fixture-admission Node in D1, or a Plan-Keeper Node: `L9-STRATEGY-001` names Plan Keeper as an owner, but its product kind and persistence are Unknown. It needs the same defined facts (atomic multi-record commit, commit-outcome-unknown signal, durable-commit level, server-time predicate) and none of State's semantics. |
| Minimal change | Define the meaning of the existing datastore capability tokens, and add the missing provider-neutral tokens: isolation level, durability level, commit-ambiguity signal, server-authoritative time. Admit at least one `class: provider` binding entry per datastore actually used. **Exact token set is an owner decision.** |
| Irreducibility scope | Irreducible for **mechanical provider compatibility proof and generable adapters**. **Not** required for a `bound` `MongoStateStore` (`topo` L348-353). Live conformance remains mandatory either way (`docs/MONGODB_RUNTIME.md` L138-155; `topo` `final_conformance_required: true`). |

### Candidates examined and NOT promoted to D (they remain C)

| Candidate | Reason it stays C |
|---|---|
| OperationKey idempotency and sticky terminal receipts | State-owned (`topo` boundary.owns L83-96). The global Gate idempotency *requirement* is already A (R4). |
| CAS revisions, fencing and leases, scope journal, consumer checkpoints, State cursors | State-owned (`topo` L83-96). Recurrence does not create global law (`L9-GLOBALIZATION-001`). No admitted second instance exists. |
| ExecutionBudget partition | A State runtime policy. Gate budget ownership is already declared in `wf` L176-183. |
| Ambiguous-commit reconciliation protocol | The principle is A (R10). The protocol is State's. Only the provider *signal* naming is D2. |
| Lifecycle `active / tombstoned / erased` | State-owned (`StateRef` enum, STATE-LIFECYCLE-001). The global lifecycle ledger deliberately imposes no universal state machine. |
| Workflow calculus admission | A generic artifact that already exists as a candidate. It is **not needed** for State behavior and would be insufficient for it (R1). The dangling `wf` reference is C17. |

## 4. Provider transaction semantics

At `.github@dcd9d009`, **no admitted technology capability or binding determines MongoDB multi-document transaction semantics.** The only admitted fact is the token `transactions` in `technology_capabilities.yaml` L231, which has no definition, scope, isolation, durability or failure-signal semantics. There are zero provider bindings.

Everything the State adapter relies on is stated only in State's adapter code and non-authoritative docs:
- snapshot read concern, majority write concern and primary read (`mdb` L79-81, L490-498)
- `max_commit_time_ms` bounded by budget
- whole-transaction retry on `TransientTransactionError` and `DuplicateKeyError` (L548-551, L595-598)
- reconciliation on commit timeout or `UnknownTransactionCommitResult` (L572-594)
- write-conflict detection on the shared claim-lineage document (`docs/MONGODB_RUNTIME.md` L114)
- `$$NOW` server time (`mongodb_contract.py` L79-193)

None of it has been executed against a live replica set: `docs/MONGODB_RUNTIME.md` L138-155 records it as an external, release-blocking obligation, and the only Mongo tests are static.
