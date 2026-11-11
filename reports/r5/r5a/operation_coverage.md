# R5-A Behavioral Authority — State operation coverage

Read-only extraction. No repository was modified.

## Coordinates and abbreviations

| Key | Value |
|---|---|
| State source | `Quantum-L9/l9-wip@ce0c4973af31aa68741014febef1364ba58f3e3f`, root `l9-state/l9-state-FULL-WORK-PACK-HANDOFF-READY/l9-state` (in-file provenance in `product-topology.yaml`, `repository-spec.yaml` and `workflow-spec.yaml` names `node-l9-state@d246afe0f8af84aedac76f5515e691b678e7b26e`) |
| Global semantics | `Quantum-L9/.github@dcd9d0092740756c19ac681d399bd438409bdc52` (`semantics/`) |
| Compiler | `l9-semantic-compiler-engine@eeac5d28f9f1a44e72287190b9087d06aeb4d574` |
| `svc` | `src/l9_state/service.py` |
| `mem` | `src/l9_state/adapters/memory.py` (`InProcessStateStore`; docstring L46: "Tests only; not a runtime provider") |
| `mdb` | `src/l9_state/adapters/mongodb.py` (`MongoStateStore`) |
| `gate` | `src/l9_state/bindings/gate.py` |
| `topo` | `product-topology.yaml`; `wf` = `workflow-spec.yaml`; `ERR` = `contracts/ERRORS_AND_REASON_CODES.yaml`; `INV` = `invariants.yaml` |
| semantic_owner (all records) | `l9-state` (`topo` L10; `repository-spec.yaml` L10) |

### Pinned authority mismatch

| File | Pinned global authority |
|---|---|
| `INV` L4-L7 | `.github@08912f39…` |
| `topo` provenance | `.github@976eedb5…` |
| This comparison | `.github@dcd9d009` |

The repository spec lists these State sources as authoritative (`repository-spec.yaml` L75-95):
- `product-topology.yaml`
- `workflow-spec.yaml`
- `contracts/schemas/`
- `ERR`
- `INV`
- `repository-spec.yaml`

`docs/*.md`, `fixtures/` and the code are **not** authoritative surfaces. `implementation_must_not_become_semantic_authority` applies (L95).

## Classification key

| Class | Meaning |
|---|---|
| A | An existing admitted global construct (`.github@dcd9d009`) expresses the behavior. |
| B | Existing State-owned authoritative surfaces determine the behavior well enough. |
| C | The behavior is determined only by code or non-authoritative docs. A State-owned detail is missing. |
| D | A generic language or binding construct is missing. |

Each record shows a **primary** class. D appears only where an irreducible generic gap was found; see `sufficiency_and_irreducibility.md`.

## Admitted realization path for every action

- `topo` declares inbound port `urn:l9:state:port:GateActions:1.0` with `implementation_ref: src/l9_state/service.py::StateService` (`topo` L319-320).
- The compiler classifies an action as `bound` when its inbound port is `bound` (`passes/implementation.py` L517-520). A `behavior_contract_ref` is always `unresolved` ("behavior-contract coordinate kind is not admitted", L505-515).
- The ImplementationIR schema admits `bound` (`implementation_ir.schema.yaml` L23-29, L303).
- The admitted Gate shell binding is `binding_catalog.yaml` L120-153 (`l9.binding/python-gate-node@1`). It maps:
  - each action to a registered handler;
  - each consequential operation to a Gate idempotency requirement;
  - each forbidden action to an absent registration.
- That binding also states `behavior_code_is_emitted_only_where_an_admitted_behavior_contract_determines_it` (L146).
- So for every action, realization is A (registration, idempotency and `bound`), but **behavior is never compiler-determined**.

Coordinate verification of `implementation_ref` was not run here: **Unknown**.

## Shared code path for all 8 mutation actions

| Step | Behavior | Evidence |
|---|---|---|
| M1 | Parse into a Pydantic `StrictModel` with extra fields forbidden. Failure returns non-durable `StateProblem INVALID_REQUEST`, retry `no`. | `gate::_parse_request` L132-148, `gate::_invalid_request_problem` L114-129 |
| M2 | `packet.header.idempotency_key` must equal `request.operation_id`. Failure returns non-durable `INVALID_REQUEST`. | `gate::_require_operation_identity` L109-111 |
| M3 | Runtime config must require idempotency for exactly `STATE_MUTATION_ACTIONS`, or app creation fails. | `gate` L39-50, `gate::_validate_gate_runtime_config` L284-291 |
| M4 | Build `CallerContext` from the trusted packet: tenant=`tenant.org_id`, principal=`tenant.actor`, `authorization_ref`=`state.authz.tenant-base:<sha256(policy,tenant,actor,on_behalf_of,originator,user_id,delegation_chain)>`, causation=`packet_id`, budget=`ExecutionBudget.start(header.timeout_ms)`. | `gate::_caller` L94-106, `gate::_tenant_base_authorization_ref` L73-91 |
| M5 | Authorize. Without a `ScopeAuthorizationPort`, any principal in the tenant is allowed, and a `consumer_ref` must equal the principal or `SCOPE_FORBIDDEN` is returned. With a port, a denial or empty `authorization_ref` returns `decision.reason_code`, default `SCOPE_FORBIDDEN`, retry `no`. Infrastructure failure maps by effect. This runs **before** exact-retry replay. | `svc::_authorize` L106-145 |
| M6 | `request_digest` = SHA-256 of RFC 8785 JCS of `{action, domain_request minus operation_id}`. `create`, `claim`, `renew`, `release` and `ack` use `model_dump(mode="json")`. `transition`, `tombstone` and `restore` add `exclude_none=True`. | `digests.py::request_digest` L30-33; `svc` L283, L432, L549, L594, L639, L683, L726, L945 |
| M7 | Look up the OperationKey `(tenant, scope_ref, operation_id)`. The same action and digest returns the stored receipt unchanged. A different action or digest returns non-durable `IDEMPOTENCY_COLLISION`, retry `no`. The store repeats this check inside its atomic boundary. | `svc::_existing_operation` L213-226; `mem::_resolve_existing_operation` L74-82; `mdb::_resolve_existing` L263-270 |
| M8 | Store infrastructure failure maps to `StateProblem`. Mutations get `same_operation`, except `OUTCOME_UNKNOWN`, which gets `inspect_then_same_operation`. A **store-raised** `StateConflict` other than `IDEMPOTENCY_COLLISION` is re-raised uncaught. `acknowledge` is the exception: it also maps `ACK_REGRESSION` (`svc` L1016-1022). | `svc::_problem` L83-104; per-action `except` blocks |
| M9 | Budget gate: start the mutation only if remaining time minus reserves (reconciliation 500 ms, return 100 ms) is at least 50 ms. Otherwise `DEADLINE_EXCEEDED`. | `execution.py::ExecutionBudgetPolicy` L12-32, `::require_mutation_start` L88-96; `mem` per op; `mdb::_run_mutation` L473-606 |
| M10 | A logical outcome (`StateConflict` or `ContractRefused` raised inside the atomic boundary) is persisted as a durable terminal receipt (`conflict` or `refused`, `reason_codes=(code,)`, no `state_ref` or `event_ref`) under the OperationKey, in the same atomic boundary. | `outcomes.py` L12-71; `mem::_persist_*` L183-281; `mdb::_run_mutation` L514-531 |

## Records — the 13 Gate actions

### 1. `state.create`

| Field | Value |
|---|---|
| operation_ref | `state.create` (`topo` L283; effect `state_mutation`; consequential `topo` L417) |
| source_file_and_symbol | `svc::StateService.create` L273-385; `mem::create` L323-383; `mdb::create` L644-720; `gate::state_create` L158-165 |
| existing_contract_refs | `StateCreateRequest.schema.json` → `StateReceipt.schema.json` \| `StateProblem.schema.json` |

**Required behavior**
- M1-M9 apply.
- The catalog validates `(schema_ref, schema_digest, payload)`, then `(retention_policy_ref, retention_policy_digest)` (`catalog.py` L24-45).
- A `ContractRefused` from the catalog is recorded as a durable **refused** receipt through `record_operation` (`svc::_record_state_refusal` L228-271). The possible codes are:
  - `SCHEMA_NOT_ADMITTED`
  - `SCHEMA_DIGEST_MISMATCH`
  - `INVALID_REQUEST`
  - `RETENTION_POLICY_NOT_ADMITTED`
- The service then builds:
  - revision 0, lifecycle `active`;
  - `state_digest` = JCS-SHA256 of `{schema_ref, schema_digest, lifecycle, payload}` (`digests.py` L17-27);
  - a committed receipt with `receipt_id=receipt.<uuid4>`;
  - an event of kind `created` with `prior_revision=null`, `event_id=event.<uuid4>` and placeholder `journal_seq=1`.
- In the store, atomically:
  - if the StateKey exists and is `tombstoned` or `erased`: refused `OBJECT_ID_REUSE_FORBIDDEN`;
  - if it exists and is active: conflict `OBJECT_ALREADY_EXISTS`;
  - otherwise allocate the scope `journal_seq` (counter +1), insert the revision and current projection, initialize claim lineage (`highest_fence=0`, inactive), insert the event, and insert the operation receipt (`mem` L351-383; `mdb` L668-705).
- `issued_at` and `committed_at` come from the service clock `datetime.now(UTC)`, not storage time.

| Field | Value |
|---|---|
| existing_admitted_representation | Registration and idempotency: `python-gate-node@1` maps (A). The law statement: `l9.pattern/atomic-state-receipt-journal-outbox@1` and `immutable-revisioned-state@1` (`architecture_patterns.yaml` L386-425). The operation algorithm: none. |
| missing_behavior_detail | Check order and precedence (catalog before existence). `INVALID_REQUEST` as a durable refused reason is **absent** from `ERR` `terminal_receipt_recovery` (`ERR` L40-112 lists it only as a problem code, L19). Claim-lineage initialization is not in any authoritative surface. Receipt and event id minting. The clock authority for `issued_at`. Journal-sequence allocation. All of these exist only in code or `docs/MONGODB_RUNTIME.md` L89-98. |
| classification | **C** (D1 needed only for `generable`) |
| proposed_owner | l9-state |
| proposed_minimal_change | A State-owned behavior specification for `create`: ordered guards with reason codes, the effect set, and the clock source. Add `INVALID_REQUEST` to `ERR.terminal_receipt_recovery`, or change the catalog to raise a catalog code. Owner decision. |
| admission_requirement | State topology or contract revision, and re-digest in `repository-spec.yaml` L17. Global D1 if `generable` is wanted. |
| validation_witness | `tests/test_service.py`: `test_create_get_named_revision_and_exact_retry` L77, `test_idempotency_collision_is_canonical_problem_and_has_no_effect` L92, `test_catalog_refusal_is_durable_terminal_operation` L183, `test_create_conflict_is_durable_and_does_not_mutate_state` L201. `tests/test_lifecycle.py::test_hard_erase_scrubs_payload_preserves_fence_and_makes_identity_terminal` L194 (`OBJECT_ID_REUSE_FORBIDDEN` L313). **Memory store only.** |
| resolution_status | behavior `unresolved` (no behavior-contract kind); realization `bound`-eligible |

### 2. `state.get`

| Field | Value |
|---|---|
| source_file_and_symbol | `svc::get` L387-420; `mem::get_revision` L283-290; `mdb::get_revision` L235-261 |
| existing_contract_refs | `StateReadRequest` → `StateReadResult` (`payload_law`, `models.py` L223-230) \| `StateProblem` |

**Required behavior**
- M5 runs with effect `read`.
- Fetch the current revision, or the named `revision`.
- A missing object returns `OBJECT_NOT_FOUND`, retry `no`, non-durable.
- A **current** read of a `tombstoned` object returns `OBJECT_NOT_FOUND` (L406-410). A named revision read is not suppressed.
- An `erased` current revision is **not** suppressed. It returns `payload_status=erased` with no payload.
- `observed_at` = service clock.
- No receipt is written (STATE-READ-001).
- An infrastructure failure returns `StateProblem` with retry `later`.

| Field | Value |
|---|---|
| existing_admitted_representation | Registration (A). Behavior: none. |
| missing_behavior_detail | The tombstone-suppression rule and the asymmetric erased handling exist only in code and `docs/RETENTION_LIFECYCLE.md` L91. Whether a non-current revision of an object that is now tombstoned may be read is not stated (code: yes). |
| classification | **C** |
| proposed_owner | l9-state |
| proposed_minimal_change | State behavior spec for read visibility by lifecycle and by named or current revision. |
| admission_requirement | State contract revision |
| validation_witness | `test_service.py::test_create_get_named_revision_and_exact_retry` L77, `::test_transition_cas_full_replacement_and_inspect` L113; `test_lifecycle.py::test_tombstone_blocks_current_read_and_restore_creates_new_active_revision` L63 |
| resolution_status | behavior `unresolved`; `bound`-eligible |

### 3. `state.transition`

| Field | Value |
|---|---|
| source_file_and_symbol | `svc::transition` L422-537; `mem::transition` L385-482, `mem::_guard_transition` L108-143, `mem::_assert_supplied_claim` L88-106; `mdb::transition` L722-830, `mdb::_guard_transition_claim` L339-378, `mdb::_classify_claim_failure` L286-337 |
| existing_contract_refs | `StateTransitionRequest` (`claim_pair` validator, `models.py` L75-80) → `StateReceipt` \| `StateProblem` |

**Required behavior**
- M1-M9 apply.
- The catalog validates the payload against the *expected* schema. A refusal becomes a durable refused receipt.
- The new `StateRef` has revision = `expected_revision+1`, lifecycle `active`, and a full-replacement payload.
- Guards are applied in this order, inside the atomic boundary:
  1. missing object: `OBJECT_NOT_FOUND` (conflict)
  2. `tombstoned`: `OBJECT_TOMBSTONED` (refused)
  3. `erased`: `OBJECT_ERASED` (refused)
  4. revision mismatch: `REVISION_CONFLICT`
  5. digest mismatch: `STATE_DIGEST_CONFLICT`
  6. schema ref mismatch: `SCHEMA_BINDING_IMMUTABLE` (refused)
  7. schema digest mismatch: `SCHEMA_DIGEST_MISMATCH` (refused)
  8. claim guard
- The claim guard has two cases:
  - **No claim supplied.** An active, unexpired claim gives `CLAIM_REQUIRED`.
  - **Claim supplied.** The possible outcomes are:
    - `CLAIM_NOT_FOUND`
    - `CLAIM_STALE_FENCE` (wrong `claim_id` or fence)
    - `CLAIM_HOLDER_MISMATCH` (refused)
    - `CLAIM_NOT_FOUND` (released)
    - `CLAIM_EXPIRED`
- The guard **writes** claim lineage: `guard_version+1`, plus `guarded_at=$$NOW` in Mongo (`mongodb_contract.py` L185-193).
- Effects:
  - inherit the retention binding from the current revision;
  - CAS-update the projection (`mdb` L790-802, filter on revision, digest, schema ref and schema digest);
  - allocate `journal_seq`;
  - insert the revision, the `transitioned` event (`transition_label` required) and the receipt.
- Expiry time: memory uses the injected clock; Mongo uses server `$$NOW`.

| Field | Value |
|---|---|
| existing_admitted_representation | `immutable-revisioned-state@1` rules `expected_revision_required_for_transition`, `historical_revision_immutable` (law only). Registration (A). |
| missing_behavior_detail | The guard order and reason precedence when several fail. The claim-guard side-effect write. **Adapter divergence:** in Mongo, a logical failure raised *after* the guard write (CAS `matched_count!=1` → `REVISION_CONFLICT`, `mdb` L801-802) is committed together with the terminal receipt, so `guard_version` persists (`mdb::_run_mutation` L514-531). The memory adapter persists no claim change on logical failure (`mem` L457-460). `docs/MONGODB_RUNTIME.md` L110 forbids revision and event effects on negative outcomes but is silent on claim-lineage writes. |
| classification | **C** |
| proposed_owner | l9-state |
| proposed_minimal_change | State behavior spec: the ordered guard list with codes, and whether a negative terminal outcome may carry a claim-lineage `guard_version` effect (decide, then align one adapter). |
| admission_requirement | State contract revision. Conformance across both adapters. |
| validation_witness | `test_service.py::test_transition_cas_full_replacement_and_inspect` L113, `::test_revision_conflict_and_schema_refusal_are_durable_receipts` L151, `::test_revision_conflict_remains_sticky_after_world_changes` L217. `test_claims.py::test_active_claim_blocks_claimless_transition_and_exact_claim_allows` L112, `::test_renew_preserves_fence_and_holder_is_transport_derived` L157, `::test_expired_holder_cannot_write_after_reassignment` L202. `test_lifecycle.py` L63 (`OBJECT_TOMBSTONED` L125). There is no concurrent-CAS-writer test, although `fixtures/SEMANTIC_CASES.yaml` L9-10 expects `exactly_one_commit`. |
| resolution_status | behavior `unresolved`; `bound`-eligible |

### 4. `state.tombstone`

| Field | Value |
|---|---|
| source_file_and_symbol | `svc::tombstone` L539-582; `lifecycle.py::build_tombstone_artifacts` L16-79; `mem::tombstone` L484-578; `mdb::tombstone` L832-958 |
| existing_contract_refs | `StateTombstoneRequest` (`claim_pair`) → `StateReceipt` \| `StateProblem` |

**Required behavior**
- M1-M9 apply. There is no catalog call.
- Guards, inside the atomic boundary:
  1. missing: `OBJECT_NOT_FOUND`
  2. already tombstoned: `OBJECT_TOMBSTONED`
  3. erased: `OBJECT_ERASED`
  4. `REVISION_CONFLICT`
  5. `STATE_DIGEST_CONFLICT`
  6. claim guard, as for `transition`
- Effects:
  - revision+1 with lifecycle `tombstoned`;
  - **payload retained** (copied from current);
  - digest recomputed with lifecycle `tombstoned`;
  - schema and retention bindings inherited;
  - `tombstoned` event with `prior_revision`;
  - receipt.
- `request.reason_code` is part of the request digest. It is not persisted on the event or the receipt (`lifecycle.py` L43-69).
- Logical receipt time: memory uses the clock; Mongo uses `logical_issued_at=datetime.now(UTC)` taken **before** the transaction (`mdb` L846).

| Field | Value |
|---|---|
| existing_admitted_representation | Registration (A). The lifecycle is State-owned (`StateRef.lifecycle` enum `models.py` L39; STATE-LIFECYCLE-001). |
| missing_behavior_detail | Guard order. Payload retention on tombstone. The fate of `reason_code`, which is accepted but not recorded. Mongo claim-guard write on logical failure (as in `transition`). Logical `issued_at` source. |
| classification | **C** |
| proposed_owner | l9-state |
| proposed_minimal_change | Tombstone behavior spec, including whether `reason_code` is recorded. |
| admission_requirement | State contract revision |
| validation_witness | `test_lifecycle.py::test_tombstone_blocks_current_read_and_restore_creates_new_active_revision` L63 |
| resolution_status | behavior `unresolved`; `bound`-eligible |

### 5. `state.restore`

| Field | Value |
|---|---|
| source_file_and_symbol | `svc::restore` L584-627; `lifecycle.py::build_restore_artifacts` L82-144; `mem::restore` L580-691; `mdb::restore` L960-1106 |
| existing_contract_refs | `StateRestoreRequest` → `StateReceipt` \| `StateProblem` |

**Required behavior**
- M1-M9 apply.
- Guards:
  1. missing: `OBJECT_NOT_FOUND`
  2. erased: `OBJECT_ERASED`
  3. current not tombstoned: **`OBJECT_ALREADY_EXISTS` (conflict)**
  4. `REVISION_CONFLICT`
  5. `STATE_DIGEST_CONFLICT`
  6. `source_revision >= current`: `RESTORE_SOURCE_UNAVAILABLE` (refused, `mem` L621-625)
  7. source revision missing or payload `None`: `RESTORE_SOURCE_UNAVAILABLE`
  8. source schema differs from object binding: `SCHEMA_BINDING_IMMUTABLE`
  9. claim guard
- Effects:
  - revision+1 with lifecycle `active` and the payload of the source;
  - `restored` event with `transition_label`;
  - receipt.

| Field | Value |
|---|---|
| existing_admitted_representation | Registration (A). Law STATE-RESTORE-001 is State-owned (B for the statement). |
| missing_behavior_detail | Using `OBJECT_ALREADY_EXISTS` for "restore on active" is not stated in `ERR` (its guidance there is `inspect_existing_object`). "Retained" is defined only as the source revision existing with a non-null payload. Guard order. |
| classification | **C** |
| proposed_owner | l9-state |
| proposed_minimal_change | Restore behavior spec: the code for an active object and the definition of "retained". |
| admission_requirement | State contract revision |
| validation_witness | `test_lifecycle.py` L63, `::test_restore_requires_retained_prior_revision` L161 (asserts L190), `::test_hard_erase_scrubs_payload…` L194 (restore after erase → `OBJECT_ERASED` L309) |
| resolution_status | behavior `unresolved`; `bound`-eligible |

### 6. `state.claim`

| Field | Value |
|---|---|
| source_file_and_symbol | `svc::claim` L629-671; `mem::claim` L819-910; `mdb::claim` L1229-1335; `mongodb_contract.py::acquire_claim_filter` L97-101, `::acquire_claim_pipeline` L148-166 |
| existing_contract_refs | `StateClaimRequest` → `StateClaimReceipt` (`claim_metadata_law` `models.py` L194-213) \| `StateProblem` |

**Required behavior**
- M1-M9 apply. The service mints `claim_id=claim.<uuid4>`.
- Guards:
  1. missing: `OBJECT_NOT_FOUND`
  2. erased: `OBJECT_ERASED`
  3. `current_revision != expected_revision`: `REVISION_CONFLICT`
  4. lineage missing: `CLAIM_NOT_FOUND`
  5. active and unexpired: `CLAIM_ACTIVE` (`mem` L858-859)
- A **tombstoned object is claimable**. Only erased is refused.
- Effects:
  - `fence = highest_fence+1` (monotonic, never reset);
  - `holder_ref = principal_ref` (transport-derived);
  - `expires_at = now + ttl_seconds` (1..3600; Mongo uses `$$NOW + ttl`);
  - lineage updated;
  - claim receipt with status `claimed`.
- There is no journal event and no revision.

| Field | Value |
|---|---|
| existing_admitted_representation | Registration (A). No global lease or fencing construct exists at `dcd9d009`. A search for "lease" and "fenc" over `semantics/*.yaml` found none. |
| missing_behavior_detail | Claimability of a tombstoned object (Unknown whether intended). The claim atomic unit is lineage plus receipt, with no event. The `atomic-state-receipt-journal-outbox` atomic unit (`state_revision`, `operation_receipt`, `journal_event`, `outbox_intent`) does not fit it. The authority for server time versus service time. |
| classification | **C** |
| proposed_owner | l9-state |
| proposed_minimal_change | Claim behavior spec: lifecycle precondition, fence arithmetic, time authority, atomic unit. |
| admission_requirement | State contract revision |
| validation_witness | `test_claims.py::test_claim_exact_retry_release_and_reacquire_monotonic_fence` L73, `::test_simultaneous_acquire_yields_one_holder` L250 (asyncio.gather, memory lock only), `::test_claim_operation_inspection_uses_claim_receipt_schema` L277, `::test_claim_conflict_is_sticky_and_changed_world_retry_requires_new_operation` L309 |
| resolution_status | behavior `unresolved`; `bound`-eligible |

### 7. `state.renew`

| Field | Value |
|---|---|
| source_file_and_symbol | `svc::renew` L673-714; `mem::renew` L912-998; `mdb::renew` L1337-1429; `mongodb_contract.py::renew_claim_pipeline` L169-178 |
| existing_contract_refs | `StateRenewRequest` → `StateClaimReceipt` \| `StateProblem` |

**Required behavior**
- M1-M9 apply.
- Guards (`_assert_supplied_claim`):
  1. lineage or claim missing: `CLAIM_NOT_FOUND`
  2. id or fence mismatch: `CLAIM_STALE_FENCE`
  3. holder differs: `CLAIM_HOLDER_MISMATCH` (refused)
  4. released: `CLAIM_NOT_FOUND`
  5. expired: `CLAIM_EXPIRED`
- No object lifecycle or existence check is made beyond claim lineage.
- Effects: `expires_at = now + ttl`, fence unchanged, receipt with status `renewed`.

| Field | Value |
|---|---|
| existing_admitted_representation | Registration (A) |
| missing_behavior_detail | Renewing after the object is erased is unreachable, because hard erase deactivates the claim (`mem` L796-809). That is not stated. Guard order. Time authority. |
| classification | **C** |
| proposed_owner | l9-state |
| proposed_minimal_change | Renew behavior spec |
| admission_requirement | State contract revision |
| validation_witness | `test_claims.py::test_renew_preserves_fence_and_holder_is_transport_derived` L157 (`CLAIM_HOLDER_MISMATCH` L198) |
| resolution_status | behavior `unresolved`; `bound`-eligible |

### 8. `state.release`

| Field | Value |
|---|---|
| source_file_and_symbol | `svc::release` L716-757; `mem::release` L1000-1085; `mdb::release` L1431-1523; `mongodb_contract.py::release_claim_pipeline` L181-182 |
| existing_contract_refs | `StateReleaseRequest` → `StateClaimReceipt` \| `StateProblem` |

**Required behavior**
- Guards: the same as `renew`.
- Effects: `active=false`, `released_at=now`, fence lineage preserved, receipt with status `released`.

| Field | Value |
|---|---|
| existing_admitted_representation | Registration (A) |
| missing_behavior_detail | Release of an expired claim returns `CLAIM_EXPIRED`, not a successful release. That is not stated. |
| classification | **C** |
| proposed_owner | l9-state |
| proposed_minimal_change | Release behavior spec |
| admission_requirement | State contract revision |
| validation_witness | `test_claims.py::test_claim_exact_retry_release_and_reacquire_monotonic_fence` L73 |
| resolution_status | behavior `unresolved`; `bound`-eligible |

### 9. `state.list`

| Field | Value |
|---|---|
| source_file_and_symbol | `svc::list_states` L759-842; `cursor.py::filter_digest` L155-161; `mem::list_state_refs` L1091-1119; `mdb::list_state_refs` L1539-1575 |
| existing_contract_refs | `StateListRequest` → `StateListPage` (`coverage_cursor_law` `models.py` L338-344) \| `StateProblem` |

**Required behavior**
- M5 runs with effect `read` and `consumer_ref`.
- `filter_digest` = compact SHA-256 of sorted `schema_refs` and `lifecycle`.
- On the first page, capture `resume_seq = current_journal_seq` **before** enumeration.
- On later pages, decode a `list` cursor. Scope, consumer and filter must match, and `resume_seq` must be present, otherwise `CURSOR_INVALID`, `CURSOR_SCOPE_MISMATCH` or `CURSOR_CONSUMER_MISMATCH`.
- Enumeration seeks by `object_id` ascending, fetches `limit+1`, and filters on schema ref and exact lifecycle.
- The page always returns a consumer-bound `resume_event_cursor` at the captured `resume_seq`.
- `next_cursor` is returned only when there are more results.
- `coverage` is `bounded` or `complete`.
- No receipt is written.

| Field | Value |
|---|---|
| existing_admitted_representation | Registration (A) |
| missing_behavior_detail | The cold-resume protocol and cursor claims exist only in code and `docs/CURSOR_RUNTIME.md` L37-45, which is not authoritative. The list is "not a globally transactional directory snapshot" (doc L46). |
| classification | **C** |
| proposed_owner | l9-state |
| proposed_minimal_change | A State cursor contract (claims per purpose, binding inputs, size bound) and list-resume semantics. |
| admission_requirement | State contract revision |
| validation_witness | `test_journal.py::test_cold_resume_list_then_events_catches_mid_enumeration_mutation` L102; `test_cursor.py::test_cursor_purpose_is_bound_and_list_filter_digest_is_order_independent` L34, `::test_maximum_v1_list_cursor_stays_within_public_bound` L55 |
| resolution_status | behavior `unresolved`; `bound`-eligible |

### 10. `state.events`

| Field | Value |
|---|---|
| source_file_and_symbol | `svc::events` L844-929; `mem::read_events` L1121-1134; `mdb::read_events` L1586-1618 |
| existing_contract_refs | `StateEventReadRequest` → `StateEventPage` (`event_cursor_law` `models.py` L358-365) \| `StateProblem` |

**Required behavior**
- The start position comes from the cursor if one is supplied. Otherwise it is the durable consumer checkpoint. A brand-new consumer starts at 0.
- `after_seq > high_water` returns `CURSOR_INVALID`.
- If `after_seq < retained_from-1`:
  - with a prior position (cursor or checkpoint): a page with `coverage=resync_required`, no events and no cursor;
  - for a brand-new consumer: start at `retained_from-1`.
- `next_cursor` is always returned on success, even for an empty page, and is ackable.
- `coverage` is `bounded` if `position < high_water`, otherwise `complete`.
- Mongo reads `high_water` from the counter, then events `<= high_water` at majority read. These are separate reads, not one snapshot (`mdb` L1596-1610).

| Field | Value |
|---|---|
| existing_admitted_representation | Registration (A) |
| missing_behavior_detail | **Contradiction.** `ERR` L25 defines the problem code `CURSOR_RESYNC_REQUIRED` (`cold_resync`), and `fixtures/SEMANTIC_CASES.yaml` L17-18 expects it. The code never emits it; resync is page data (`coverage=resync_required`), and a grep finds no emitter in `src/`. The brand-new-consumer rule exists only in a code comment (`svc` L903-905). Retention of journal events is not implemented in either adapter; only the test helper `mem::_trim_events_before_for_test` L1204-1213 exists. |
| classification | **C** |
| proposed_owner | l9-state |
| proposed_minimal_change | Decide whether resync is a problem code or page coverage, then remove or align the other. Specify the start-position rule. |
| admission_requirement | State contract revision |
| validation_witness | `test_journal.py`: `::test_event_cursor_is_consumer_bound_and_successful_empty_page_is_ackable` L156, `::test_retention_beyond_event_cursor_requires_cold_resync` L274, `::test_brand_new_consumer_after_retention_starts_at_earliest_retained_event` L443, `::test_stale_durable_ack_after_retention_requires_resync` L465, `::test_consumer_ref_cannot_impersonate_another_principal` L348, `::test_explicitly_authorized_delegated_consumer_is_isolated_to_its_own_cursor` L364 |
| resolution_status | behavior `unresolved`; `bound`-eligible |

### 11. `state.ack`

| Field | Value |
|---|---|
| source_file_and_symbol | `svc::acknowledge` L931-1023; `mem::acknowledge` L1142-1176; `mdb::acknowledge` L1640-1707 |
| existing_contract_refs | `StateAckRequest` → `StateAckReceipt` (`committed_has_cursor` `models.py` L309-313) \| `StateProblem` |

**Required behavior**
- M1-M8 apply with `consumer_ref` authorization.
- Exact retry returns the stored receipt **before** cursor decoding (L946-960). A receipt-family mismatch returns `IDEMPOTENCY_COLLISION`.
- The cursor is then decoded (`events` purpose; scope and consumer must match).
- `position > current_journal_seq` returns non-durable `CURSOR_INVALID`.
- In the store: `cursor_seq < checkpoint` returns `ACK_REGRESSION`. This is a **non-durable** problem (`logical_receipt_factory=None`, `mdb` L1705). Equal is allowed.
- Effects: upsert the checkpoint `{journal_seq, cursor}` and insert the ack receipt with `committed_cursor`, atomically.
- There is no journal event.

| Field | Value |
|---|---|
| existing_admitted_representation | Registration (A) |
| missing_behavior_detail | `ACK_REGRESSION` is a non-durable problem while other state-dependent negatives are durable receipts. The rationale exists only implicitly in `ERR` L26. The ack atomic unit is checkpoint plus receipt. Cursor-key rotation leaves exact retry valid, because replay happens before decode. |
| classification | **C** |
| proposed_owner | l9-state |
| proposed_minimal_change | Ack behavior spec, including why `ACK_REGRESSION` is non-durable. |
| admission_requirement | State contract revision |
| validation_witness | `test_journal.py::test_ack_is_exact_retry_monotonic_and_regression_is_non_durable_problem` L218, `::test_exact_ack_retry_survives_cursor_key_rotation` L410 |
| resolution_status | behavior `unresolved`; `bound`-eligible |

### 12. `state.history`

| Field | Value |
|---|---|
| source_file_and_symbol | `svc::history` L1025-1100; `mem::read_history` L1178-1202; `mdb::read_history` L1709-1754 |
| existing_contract_refs | `StateHistoryRequest` → `StateHistoryPage` (`history_cursor_law` `models.py` L379-385) \| `StateProblem` |

**Required behavior**
- The history is event-backed, revision ordered, for one StateKey.
- The cursor (`history` purpose) must match the scope binding and the object binding.
- A missing object returns `OBJECT_NOT_FOUND`.
- `history_unavailable` is returned if:
  - `after_revision < oldest_available-1`; or
  - there are no events and `after_revision < latest`.
- Otherwise `bounded` with a cursor at `max(0, position)`, or `complete`.

| Field | Value |
|---|---|
| existing_admitted_representation | Registration (A) |
| missing_behavior_detail | Coverage rules exist only in code and `docs/CURSOR_RUNTIME.md` L64-72. History is read from journal events, so it inherits journal retention, which is unimplemented. |
| classification | **C** |
| proposed_owner | l9-state |
| proposed_minimal_change | History coverage rules in a State contract |
| admission_requirement | State contract revision |
| validation_witness | `test_journal.py::test_history_pages_are_revision_ordered_and_retention_is_explicit` L307, `::test_missing_history_is_canonical_object_not_found_problem` L502 |
| resolution_status | behavior `unresolved`; `bound`-eligible |

### 13. `state.operation.inspect`

| Field | Value |
|---|---|
| source_file_and_symbol | `svc::inspect_operation` L1102-1135 |
| existing_contract_refs | `StateOperationInspectRequest` → `StateOperationInspectResult` (`found_has_receipt` `models.py` L241-248) \| `StateProblem` |

**Required behavior**
- Authorize as a read on the scope.
- Fetch the OperationKey. The result is `not_found`, or `found` with `request_digest`, `receipt_schema_ref` and the receipt as JSON.
- An infrastructure failure returns a problem with retry `later`, never `not_found`.

| Field | Value |
|---|---|
| existing_admitted_representation | Registration (A). The recovery principle in `error_taxonomy.yaml` L69-70 (`unknown_outcome … must_not_be_collapsed … without authoritative reconciliation`). |
| missing_behavior_detail | Visibility: any authorized principal in the scope can inspect another principal's receipt. That is not stated. |
| classification | **B** (residual C: the visibility rule) |
| proposed_owner | l9-state |
| proposed_minimal_change | State the inspect visibility rule |
| admission_requirement | State contract revision |
| validation_witness | `test_infrastructure_problems.py::test_storage_unavailable_inspection_is_problem_not_not_found` L76; `test_service.py::test_current_authorization_gates_exact_retry_and_operation_inspection` L256 |
| resolution_status | behavior `unresolved` (no behavior-contract kind) but mostly specified; `bound`-eligible |

## Forbidden actions

### F1. `state.hard_erase`, `state.hard_delete`

| Field | Value |
|---|---|
| source_file_and_symbol | `topo` forbidden_actions L296-298. Absent from `gate::bind_handlers` L155-281. |
| existing_contract_refs | none, by design |
| required_behavior | Never registered with Gate. Not exposed by `client.py`. |
| existing_admitted_representation | **A**: `binding_catalog.yaml` L135 `forbidden_action: absent_registration`, L144 rule; `implementation_ir.schema.yaml` L131-134, L300 |
| classification | **A** |
| validation_witness | `test_architecture.py::test_hard_erase_is_private_and_not_gate_routable` L93, `::test_gate_runtime_idempotency_contract_covers_exact_mutation_action_set` L131 |
| resolution_status | resolved (absent registration) |

### F2. Internal hard-erase mechanics (`state.internal.hard_erase`)

| Field | Value |
|---|---|
| source_file_and_symbol | `retention.py::prepare_hard_erase_plan` L37-125; `internal_models.py::HardEraseReceipt` L11-30; `mem::hard_erase` L693-817, `mem::_guard_hard_erase` L145-181; `mdb::hard_erase` L1108-1227, `mdb::_guard_hard_erase_claim` L380-408 |

**Required behavior**
- Guards:
  1. `OBJECT_NOT_FOUND`
  2. `OBJECT_ERASED`
  3. `REVISION_CONFLICT`
  4. `STATE_DIGEST_CONFLICT`
  5. retention binding mismatch: `RETENTION_POLICY_NOT_ADMITTED`
  6. revision ≠ current+1: `REVISION_CONFLICT`
  7. candidate not erased or has a payload: `OBJECT_ERASED`
  8. schema change: `SCHEMA_BINDING_IMMUTABLE`
  9. claim/fence guard **without the holder check**
- Effects:
  - scrub the payload of **all** revisions of the object (`mem` L782-793; `mdb` `update_many`);
  - erased revision+1;
  - deactivate the claim while preserving the fence;
  - `erased` event;
  - private receipt.

| Field | Value |
|---|---|
| existing_admitted_representation | none |
| missing_behavior_detail | **Material Unknown.** The external retention-decision contract is unresolved (`topo` unknown `RETENTION_EXECUTION_POLICY_INTERFACE`, owner external). Prior revisions keep their `state_digest`, which was computed over the scrubbed payload. Whether that is acceptable under STATE-ERASE-001 is Unknown. |
| classification | **C** (activation blocked by an external, non-State owner) |
| proposed_owner | l9-state (mechanics); external retention authority (decision contract) |
| validation_witness | `test_lifecycle.py` L194, L361, L392, L418; `test_mongodb_contract.py::test_hard_erase_exact_claim_fence_filter_excludes_holder_identity` L103 |
| resolution_status | `unresolved` for activation; mechanics implemented |

## Shared concerns

| Concern | Source (file::symbol) | Required behavior (as implemented) | Admitted global representation | Missing detail | Class | Witness | Status |
|---|---|---|---|---|---|---|---|
| Transaction / atomicity | `mem` single `asyncio.Lock` per op (L49); `mdb::_run_mutation` L473-606 (snapshot read concern, majority write concern, primary, `max_commit_time_ms`, explicit `start_transaction` and `commit_transaction`, no `with_transaction`) | Payload or lifecycle ops commit revision, projection, event, receipt and lineage effects together. Claim ops commit lineage and receipt. Ack commits checkpoint and receipt. Refusals commit the receipt only. | `atomic-state-receipt-journal-outbox@1` (L405-425; `Commit ⇒ StateRevision ∧ OperationReceipt ∧ JournalEvent ∧ OutboxIntent`). It is *recommended* for the archetype (`node_archetypes.yaml` L112-114) and *required* by `topo` L239-244. | Atomic units for claim and ack ops do not fit the pattern. Mapping JournalEvent to OutboxIntent (STATE-JOURNAL-001 says the journal *is* the outbox) is not declared. Provider isolation and durability requirements are not stated in any State contract. | **C** + **D2** | `test_mongodb_contract.py::test_mongo_adapter_uses_explicit_budgeted_transactions_and_reconciliation` L58 is **static source-text only**. No live replica-set test exists; `docs/MONGODB_RUNTIME.md` L138-155 lists these as outstanding. | unresolved (unproven) |
| Idempotency / operation receipts | M2, M6, M7, M10; `ports.py::StoredOperation` L50-55; `MutationReceipt` L27; unique index `uq_state_operation` (`mongodb_contract.py` L29-34) | OperationKey = (tenant, scope, operation_id). Exact replay is sticky. Collision is non-durable. The receipt family is checked. | `python-gate-node@1` `consequential_operation: gate_runtime_idempotency_requirement` (L133, L143); `product_manifest.schema.yaml` L172 | The domain-request projection for the digest (`operation_id` removed; `exclude_none` per action) exists only in code and `fixtures/DIGEST_VECTORS.json`. The invariants (B) state the law. | **B** (law) / **C** (digest projection) | `test_service.py` L77, L92; `test_claims.py` L309; `test_digests.py::test_digest_vectors` L7 | law resolved State-side; projection unresolved |
| Journal | `mem::_next_seq` L69-72; `mdb::_next_journal_seq` L272-284 (`state_scope_counters`); `uq_scope_journal_seq` | A per-(tenant, scope) counter starts at 1, allocated in-transaction. The placeholder `journal_seq=1` is overwritten. Events are immutable. | `immutable-revisioned-state@1` structure node `journal` (law only) | Allocation and gap semantics. Retention (not implemented). | **B** (STATE-JOURNAL-001, STATE-EVENT-001) / **C** | `test_claims.py::test_scope_journal_sequence_is_scope_global_not_revision_derived` L300; `test_journal.py` L102 | partially resolved |
| Cursor | `cursor.py::CursorCodec` L34-152, `::CursorClaims` L22-31 | An HMAC-SHA256 opaque token (secret ≥32 bytes) with compact 16-byte binding digests and purpose `list`, `events` or `history`. Payload: `v`, `p`, `b`, `n`, `c`, `o`, `f`, `r`, `l`. ≤512 chars, fail-closed. | none | The token claims, binding digest inputs and secret-rotation policy are only in code and `docs/CURSOR_RUNTIME.md`. Cursor canonicalization uses `json.dumps(sort_keys)`, not JCS (`cursor.py` L69-72). | **C** | `test_cursor.py` L20, L34, L55; `test_journal.py` L410 | unresolved |
| Budget | `execution.py` L12-96; `gate::_caller` L101; `mdb::_reconcile_after_commit` L432-471 | Gate `timeout_ms` is the total. Reserves: reconciliation 500 ms, return 100 ms. Minimum mutation start 50 ms. Poll 25 ms. A callback or commit timeout before commit gives `DEADLINE_EXCEEDED`. | none (Gate timeout ownership is in `wf` L176-183) | Reserve values are "private runtime policy" (`execution.py` L14). Whether they are semantic or configuration is undeclared. | **B** (STATE-BUDGET-001/002) / **C** (partition policy) | `test_execution_budget.py` L18, L34; `test_architecture.py::test_gate_timeout_is_bound_to_provider_neutral_execution_budget` L36; `test_infrastructure_problems.py` L97 | partially resolved |
| Tenant scoping | `gate::_caller` L97-98; every `mem` key (L51-57); every Mongo unique index except `uq_event_id` (`mongodb_contract.py` L41, global) | Tenant comes only from the packet. Request models reject `tenant_org_id` (strict). The base policy is `l9.state.authorization/tenant-base@1` (`gate` L38). | `gate-sdk` capability `TransportPacket` (`technology_capabilities.yaml` L253-265); no tenant semantics | The policy coordinate `l9.state.authorization/tenant-base@1` is minted in code and appears in no State or global ledger. Event-id uniqueness is global, not tenant-scoped. | **B** (STATE-TENANT-001) / **C** | `test_models.py::test_authority_fields_rejected` L34; `test_architecture.py::test_authorization_boundary_is_explicit_and_packet_id_is_not_authorization_evidence` L117. **No cross-tenant isolation behavior test.** | partially resolved |
| Ambiguous-commit recovery | `mdb::_run_mutation` L572-594; `mdb::_reconcile_after_commit` L432-471; `mdb::_is_ambiguous_commit` L416-417 | A commit timeout or `UnknownTransactionCommitResult` triggers majority-read OperationKey polling until the reconciliation budget is spent. Found returns the exact receipt. Not found returns `OUTCOME_UNKNOWN` with `inspect_then_same_operation`. | `error_taxonomy.yaml` L193-194 (principle) | Which provider signals mean "commit may have occurred" is defined only in adapter code (Mongo labels). | **B** (law: STATE-AMBIGUITY-001, STATE-RECOVERY-001, `ERR` L36-38) / **C** / **D2** (signal semantics) | `test_infrastructure_problems.py::test_ambiguous_commit_maps_to_typed_problem_not_receipt` L67 (stubbed store); `test_mongodb_contract.py::test_commit_error_labels_distinguish_retry_from_ambiguity_reconciliation` L93 (static) | unresolved (unproven live) |
| Provider transaction guarantees | `mdb` L79-81, L95 (`retryWrites=True`), L548-551 (`DuplicateKeyError` retried as transient), L595-598 | The design relies on MongoDB multi-document ACID transactions on a replica set, snapshot isolation, write-conflict detection on the shared lineage document (`docs/MONGODB_RUNTIME.md` L114), `$$NOW` server time, and unique indexes. | **None determines it.** `technology_capabilities.yaml` L228-239 lists the bare tokens `transactions`, `conditional_updates`, `unique_indexes`, `document_storage` and `change_notifications`, with no defined semantics. No `class: provider` binding exists in `binding_catalog.yaml`; the family is declared at L12-13 with 0 entries. | Every required provider guarantee | **D2** | none live | unresolved |
