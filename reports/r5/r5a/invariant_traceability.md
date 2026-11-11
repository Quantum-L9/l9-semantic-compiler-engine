# R5-A — State invariant traceability

Read-only extraction.

**Sources**
- State: `invariants.yaml` (schema `l9.state.invariants/v2`, status LOCKED, owner `Quantum-L9/l9-state`), lines 18-48. It contains **31 invariants** and 3 legacy aliases (L13-16).
- State extraction: `Quantum-L9/l9-wip@ce0c4973`.
- Global semantics compared against: `.github@dcd9d009`.
- Abbreviations follow `operation_coverage.md`. Test paths are under `tests/`.

## Columns

| Column | Meaning |
|---|---|
| Det | Is the realization **deterministically determined by admitted global semantics**? **Y** = yes, mechanically from an admitted construct. **P** = the admitted construct states the law, or determines part of it, but not the realization. **N** = no. |
| Class | A, B, C or D, as defined in `operation_coverage.md`. |
| owner | `l9-state` unless stated otherwise. |

Every behavioral test below runs on `InProcessStateStore` (`src/l9_state/adapters/memory.py`, "Tests only; not a runtime provider", L46). Mongo coverage in `test_mongodb_contract.py` is static source text and filter shape only. Under `L9-CORRECTNESS-001` (`.github/semantics/invariants.yaml` L165), these product-authored tests cannot by themselves establish correctness. No admitted conformance profile covers this node: see `topo` unknown `STATE_CONFORMANCE_PROFILE`.

## Traceability table

| # | id | Statement (summary) | Realizing code (file::symbol) | Witnessing tests | Class | Det | Disposition |
|---|---|---|---|---|---|---|---|
| 1 | STATE-ATOMIC-001 | A mutation commits projection, revision, event and receipt atomically. | `mem` per-op `async with self._lock` (L49); `mdb::_run_mutation` L473-606 plus each callback (create L656-705, transition L742-816) | `test_service.py::test_create_conflict_is_durable_and_does_not_mutate_state` L201; `test_mongodb_contract.py::test_mongo_adapter_uses_explicit_budgeted_transactions_and_reconciliation` L58 (static) | B law; realization C+D2 | P (`l9.pattern/atomic-state-receipt-journal-outbox@1` states the law; no provider semantics) | Keep. Add a State-owned atomic-unit spec per op family (payload/lifecycle, claim, ack, refusal). Provider proof is D2 plus live conformance (`docs/MONGODB_RUNTIME.md` L138-155, open). |
| 2 | STATE-DOMAIN-001 | No WorkItem, agent or business branches in the core. | Absence: `service.py` and `ports.py` take no domain parameters | `test_architecture.py::test_no_provider_or_peer_transport_in_core` L6 (forbidden tokens: `workitem`, `agent_profile`, `customer_order`) | B | N | Keep. The witness is a token denylist, not proof that branches are absent. The global `packet_catalog.yaml` L113-124 `StateChangePacket` (`work_item`, `from_phase`, `to_phase`) is domain-shaped and must **not** be adopted for State. |
| 3 | STATE-FENCE-001 | Fence lineage is monotonic. A stale claim never authorizes a mutation. | `mem::claim` (fence `highest_fence+1`, L873), `mem::_assert_supplied_claim` L88-106, `mem::_guard_transition` L108-143; `mongodb_contract.py::acquire_claim_pipeline` L148-166, `::exact_claim_filter` L104-119; `mdb::_guard_transition_claim` L339-378 | `test_claims.py` L73, L112, L202, L250; `test_lifecycle.py` L361, L418 | B law; C details (fence arithmetic, holder check exemption for erase) | N (no global lease or fence construct) | Keep State-owned. Specify fence arithmetic and claim-time authority in a State contract. |
| 4 | STATE-IDEMP-001 | One scoped `operation_id` binds exactly one action and request digest. | `gate::_require_operation_identity` L109-111; `svc::_existing_operation` L213-226; `digests.py::request_digest` L30-33; `mem::_resolve_existing_operation` L74-82; `mdb::_resolve_existing` L263-270; index `uq_state_operation` | `test_service.py` L77, L92; `test_architecture.py::test_gate_ingress_validation_returns_canonical_invalid_request_problem` L204, `::test_gate_runtime_idempotency_contract_covers_exact_mutation_action_set` L131 | A (Gate idempotency requirement) + B (law) + C (digest projection) | P (`binding_catalog.yaml` L133, L143 decide *that* idempotency is required; the digest projection is not determined) | Keep. Add the request-digest projection rule (which fields, `exclude_none`) to a State contract. |
| 5 | STATE-REV-001 | Revision starts at 0 and increments by exactly 1. Object identity is never reused. | `svc::create` (revision 0, L329), `svc::transition` (`expected_revision+1`, L475); `lifecycle.py` L32, L101; `retention.py` L75; `mem::create` reuse refusal L351-364; `mdb::create` L668-678 | `test_service.py` L77, L113; `test_lifecycle.py` L194 (`OBJECT_ID_REUSE_FORBIDDEN`, L313) | B | P (`immutable-revisioned-state@1`: `historical_revision_immutable`, `correction_creates_new_revision`; not "starts at 0" or "+1") | Keep State-owned. |
| 6 | STATE-SCHEMA-001 | The v1 schema binding is immutable per object. Schema meaning is external. | `mem::transition` L437-446; `mdb::transition` L765-772; restore L630-636 (`mem`); `catalog.py::ConfiguredContractCatalog` via `ContractCatalogPort` | `test_service.py::test_revision_conflict_and_schema_refusal_are_durable_receipts` L151, `::test_catalog_refusal_is_durable_terminal_operation` L183 | B | N | Keep. `ConfiguredContractCatalog` is an in-process conformance stub. The real catalog adapter is Unknown (`topo` integration adapter names `catalog.py`). |
| 7 | STATE-PROVIDER-001 | Public contracts contain no provider syntax. | `contracts/schemas/*`; models are `StrictModel` (`models.py` L12-28); provider code is confined to `adapters/` | `test_architecture.py` L6, L16, L27; `test_models.py::test_authority_fields_rejected` L34 | A (law) + B | P (`L9-SEM-001`; `provider-neutral-persistence@1` guarantees `public_contract_is_provider_neutral`; the check over State schemas is State-side) | Keep. Covered by admitted law. |
| 8 | STATE-JOURNAL-001 | The canonical journal is the sole event and outbox source. | `mem` `_events` (L54); `mdb` `state_events` collection; no outbox collection exists | `test_journal.py::test_cold_resume_list_then_events_catches_mid_enumeration_mutation` L102 | B | P (`atomic-state-receipt-journal-outbox@1` names `JournalEvent` and `OutboxIntent` separately; identifying them is not declared) | Keep. Add a State-owned statement that `JournalEvent` realizes `OutboxIntent`, or obtain a pattern clarification. |
| 9 | STATE-CURSOR-001 | Public cursors are State-issued and provider-independent. | `cursor.py::CursorCodec` L34-152; `svc::_decode_cursor` L180-211 | `test_cursor.py` L20, L34, L55; `test_journal.py` L156, L410 | B law; C (token claims) | N | Keep. Promote the cursor claims and binding rules from `docs/CURSOR_RUNTIME.md` into a State contract. |
| 10 | STATE-CLAIM-001 | Claims coordinate writers but do not grant business authority. | `svc::_authorize` runs before any claim logic (L106-145); claims only gate CAS writes | `test_claims.py::test_renew_preserves_fence_and_holder_is_transport_derived` L157 (indirect) | B | P (`L9-AUTH-002`: capability does not confer authority) | Keep. No direct test that a claim holder without scope authorization is refused: **witness gap**. |
| 11 | STATE-TENANT-001 | Tenant identity is transport-derived and present in every persistence key. | `gate::_caller` L97-98; `mem` keys (L51-57, L60-67); `mongodb_contract.py::REQUIRED_INDEXES` L16-60 | `test_models.py::test_authority_fields_rejected` L34 | B | N | Keep. **Witness gap:** no cross-tenant isolation test. **Exception:** `uq_event_id` (L41) is globally unique, not tenant-scoped. `event_id` is State-minted (`event.<uuid4>`), so this is likely harmless, but the invariant text says "every persistence key". Owner decision. |
| 12 | STATE-READ-001 | Reads create no durable mutation receipts. | `svc::get`, `list_states`, `events`, `history` and `inspect_operation` call no write port | No dedicated test (indirect: `test_infrastructure_problems.py::test_definite_precommit_deadline_is_same_operation_problem_not_receipt` L97) | B | N | Keep. **Witness gap.** |
| 13 | STATE-RETENTION-001 | TTL is never semantic authority for leases, operations, tombstones or erasure. | No TTL index (`REQUIRED_INDEXES` are all unique, none has `expireAfterSeconds`); claim expiry evaluated by predicate (`mongodb_contract.py` L79-94) | `test_mongodb_contract.py::test_required_mongodb_collections_and_unique_indexes_are_explicit` L16, `::test_claim_predicates_use_server_authoritative_now` L40 | B | N | Keep. |
| 14 | STATE-RECOVERY-001 | Ambiguous completion is reconciled through the operation receipt before retry. | `mdb::_reconcile_after_commit` L432-471; `svc::_problem` (`OUTCOME_UNKNOWN` → `inspect_then_same_operation`, L89-90); `svc::inspect_operation` L1102-1135 | `test_infrastructure_problems.py` L67, L76; `test_mongodb_contract.py` L93 (static) | B + A (principle) | P (`error_taxonomy.yaml` L193-194 `unknown_outcome` rule) | Keep. Live proof is outstanding. |
| 15 | STATE-EVENT-001 | Journal order is total within a scope only. | `mem::_next_seq` L69-72; `mdb::_next_journal_seq` L272-284; `uq_scope_journal_seq` | `test_claims.py::test_scope_journal_sequence_is_scope_global_not_revision_derived` L300 | B | N | Keep. |
| 16 | STATE-GATE-001 | All inter-node traffic is Gate-mediated. | `gate::bind_handlers` L155-281; `gate::create_app` L294-303; no outbound client in core | `test_architecture.py::test_no_provider_or_peer_transport_in_core` L6 | A | **Y** for the inbound shell (`python-gate-node@1` rules L142, L149; `l9.pattern/semantic-core-gate-adapter@1`) | Covered by the admitted binding and pattern. |
| 17 | STATE-BIRTH-001 | `l9-state` never owns repository or node birth machinery. | Absence | none | B | N | Keep. **Witness gap** (absence only). |
| 18 | STATE-EVENT-OPT-001 | Push and change-stream execution are deferred. Correctness uses durable journal polling. | No `watch(` or change stream in `mdb` | `test_mongodb_contract.py` L58 (asserts no `watch(` or `change_stream`) | B | N (the `mongodb` capability lists `change_notifications`, which is permissive only) | Keep. |
| 19 | STATE-BUDGET-001 | Gate timeout is the sole budget authority. State may shrink it, never extend it. | `gate::_caller` L101; `execution.py::ExecutionBudget.start` L48-64 | `test_architecture.py::test_gate_timeout_is_bound_to_provider_neutral_execution_budget` L36; `test_execution_budget.py` L18 | B | N | Keep. |
| 20 | STATE-BUDGET-002 | Provider retries, transaction retries, commits and reconciliation never outlive the budget. | `mdb::_run_mutation` L473-606 (`asyncio.timeout`, `max_commit_time_ms`, `can_start_mutation` before each retry); `mdb::_reconcile_after_commit` L432-471 | `test_execution_budget.py` L18, L34; `test_mongodb_contract.py` L58 (static) | B law; C (reserve values) | N | Keep. **Unknown residual:** `from_uri(retryWrites=True)` (`mdb` L95) enables driver-level retries, and `serverSelectionTimeoutMS=5000` is not budget-bound. Whether these can outlive the budget is not proven. |
| 21 | STATE-OUTCOME-001 | An admitted OperationKey has at most one durable terminal receipt. | Unique `uq_state_operation`; `mem` dict key; replay paths (M7) | `test_service.py` L151, L183, L201 | B | N | Keep. |
| 22 | STATE-OUTCOME-002 | `committed`, `conflict` and `refused` are terminal; expected outcomes are data. | `outcomes.py::terminal_status` L12-17; `mem::_persist_*` L183-281; `mdb::_run_mutation` L514-531 | `test_service.py` L151, L183, L201; `test_claims.py` L309 | B | N | Keep. **Exceptions in code:** `ACK_REGRESSION` and `CURSOR_INVALID` on ack are non-durable problems. A catalog `INVALID_REQUEST` becomes a durable *refused* receipt with a code absent from `ERR.terminal_receipt_recovery`. Reconcile in State contracts. |
| 23 | STATE-OUTCOME-003 | A terminal OperationKey is never re-evaluated. | Replay before re-evaluation (M7) | `test_service.py::test_revision_conflict_remains_sticky_after_world_changes` L217; `test_claims.py::test_claim_conflict_is_sticky_and_changed_world_retry_requires_new_operation` L309 | B | N | Keep. |
| 24 | STATE-AMBIGUITY-001 | Once a commit may have occurred, only reconciliation is allowed. | `mdb::_run_mutation` L572-594 → `_reconcile_after_commit` (no re-execution) | `test_infrastructure_problems.py` L67 (stub); `test_mongodb_contract.py` L93 (static) | B + D2 (provider ambiguity signals) | P (`error_taxonomy.yaml` L193-194) | Keep. Provider signal semantics are D2. Live proof is outstanding. |
| 25 | STATE-PROBLEM-001 | `StateProblem` is never persisted as an operation receipt. | `ports.py::MutationReceipt` L27 excludes `StateProblem` | `test_architecture.py::test_state_problem_is_not_a_stored_operation_receipt_family` L83; `test_infrastructure_problems.py` L97; `test_journal.py` L218 | B | N | Keep. |
| 26 | STATE-RETRY-001 | `retry_class` describes retry safety, not workflow recovery. | `svc::_problem` L83-104; `ERR` L10-38 | `test_architecture.py::test_retry_taxonomy_matches_public_problem_schema_and_separates_recovery_guidance` L62, `::test_infrastructure_retry_documentation_is_effect_aware` L183 | B | N | Keep. |
| 27 | STATE-RETRY-002 | Recovery after a terminal receipt is reason-code guidance and uses a new operation identity. | `ERR.terminal_receipt_recovery` L40-112 (data only; no code consumes it) | `test_claims.py` L309; `test_service.py` L217 | B | N | Keep. |
| 28 | STATE-LIFECYCLE-001 | v1 lifecycle is active → tombstoned → active (by restore). Erased is terminal. | `models.py::StateRef.lifecycle` L39; guards in `mem` and `mdb` tombstone, restore and transition | `test_lifecycle.py` L63, L194 | B | N (`lifecycle.yaml` covers only artifact families) | Keep. **Gaps:** a tombstoned object is claimable (`mem::claim`, erased check only). Transition into `erased` is internal only. Both are unstated. |
| 29 | STATE-RESTORE-001 | Restore needs a retained prior revision of the same tombstoned object and always creates a new active revision. | `mem::restore` L609-646; `lifecycle.py::build_restore_artifacts` L82-144; `mdb::restore` L960-1106 | `test_lifecycle.py` L63, L161 | B | N | Keep. Define "retained" (code: the revision exists and its payload is not null). |
| 30 | STATE-ERASE-001 | Hard erase scrubs payload bytes and preserves identity, revisions, fence, journal metadata and replay safety. | `mem::hard_erase` L693-817 (scrub L782-793; claim deactivate L796-809); `mdb::hard_erase` L1108-1227; `retention.py::prepare_hard_erase_plan` L37-125 | `test_lifecycle.py` L194, L361, L392, L418 | B law; C detail | N | Keep. **Unknown:** prior revisions keep `state_digest` values computed over the now-scrubbed payload. Is a payload digest a "retained payload byte"? Owner decision. |
| 31 | STATE-RETENTION-002 | State runs hard-erase mechanics only from external authorized retention decisions. | `retention.py` docstring L16-23 and L49-53; no `RetentionExecutor`; not registered with Gate | `test_architecture.py::test_hard_erase_is_private_and_not_gate_routable` L93 | B + A (forbidden registration) | P (`binding_catalog.yaml` L135, L144 decide non-registration; the decision contract is external and unresolved) | Keep. Activation is blocked on an external owner (`topo` unknown `RETENTION_EXECUTION_POLICY_INTERFACE`). |

## Legacy aliases (`invariants.yaml` L13-16)

| Alias | Target | Global status at `.github@dcd9d009` | Disposition |
|---|---|---|---|
| L9-008 | STATE-ATOMIC-001 | No global invariant `L9-008` exists. Global ids are named, for example `L9-AUTH-001` and `L9-SEM-001` (`semantics/invariants.yaml` L13-301). | Stale alias. Origin Unknown (likely an older Dev Pack numbering). Owner: l9-state. Retire or annotate. |
| L9-009 | STATE-DOMAIN-001 | Same | Same |
| L9-010 | STATE-FENCE-001 | Same | Same |

## Totals

**Dispositions:** 31 of 31 invariants are dispositioned. All 31 are retained as State-owned law, and none is retired. The 3 legacy aliases are dispositioned as stale.

**Determinism by admitted global semantics (Det column):**

| Det | Count | Invariants |
|---|---|---|
| Y | 1 | GATE-001 |
| P | 9 | ATOMIC-001, IDEMP-001, REV-001, PROVIDER-001, JOURNAL-001, CLAIM-001, RECOVERY-001, AMBIGUITY-001, RETENTION-002 |
| N | 21 | all others |

**Primary classification:**

| Class | Count | Invariants |
|---|---|---|
| A | 1 | GATE-001 |
| B | 30 | the law statement is State-owned and sufficient |

Of the 30 B invariants, **11** also have missing C realization detail:
- ATOMIC
- FENCE
- IDEMP
- JOURNAL
- CURSOR
- TENANT
- BUDGET-002
- OUTCOME-002
- LIFECYCLE
- RESTORE
- ERASE

**2** depend on D2 for provider realization: ATOMIC-001 and AMBIGUITY-001.

**Witness gaps** (no behavioral test):
- TENANT-001 (cross-tenant)
- READ-001
- BIRTH-001
- CLAIM-001 (direct)
- concurrent CAS writers for REV-001 and ATOMIC-001 (`fixtures/SEMANTIC_CASES.yaml` L9-10 is not consumed by any test)
- any live-provider execution of ATOMIC, RECOVERY, AMBIGUITY and BUDGET-002
