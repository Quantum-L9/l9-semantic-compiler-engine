# HANDOFF to `l9-state` owner: missing State-owned behavioral detail (category C)

> **Status: CANDIDATE handoff. NOT authored into State. No authority.**
> State source is read-only under contract L9-SCE-R5-AB-001 §8.1. Each item below must be decided and written by the State owner, in State's own authoritative surfaces (`repository-spec.yaml` L75-95), at a new State revision with a re-digested `product_binding.topology.digest`.
> Source: `Quantum-L9/l9-wip@ce0c4973`. Full evidence is in `../sufficiency_and_irreducibility.md` §2 and `../operation_coverage.md`.

| id | Decision needed | Acceptance witness (State test, owner-authored) |
|---|---|---|
| C1 | Ordered guards with reason-code precedence for all 13 actions plus internal erase | A table-driven test asserting the first failing guard's reason code for each action |
| C2 | Four atomic units (payload/lifecycle, claim, ack, refusal); JournalEvent realizes OutboxIntent | Each unit commits all of its records or none, on a fault injected between writes |
| C3 | Request-digest projection: fields and null-omission per action | `fixtures/DIGEST_VECTORS.json` covers every action |
| C4 | Cursor contract: purposes, claims, HMAC-SHA256, canonicalization (code uses `json.dumps(sort_keys)`, not JCS) | Vectors for each cursor purpose |
| C5 | **Contradiction:** `CURSOR_RESYNC_REQUIRED` problem (ERR L25) vs `coverage=resync_required` page (`service.py` L898). Choose one | A test pinning the chosen representation |
| C6 | History coverage predicates (`complete` / `bounded` / `history_unavailable`) | One test per predicate |
| C7 | Read visibility by lifecycle state | Get on tombstoned, erased and named revisions |
| C8 | Claim semantics: whether a tombstoned object can be claimed; fence = highest+1; TTL 1-3600 s; time authority; expired release | Claim on tombstoned; expired-release outcome |
| C9 | Terminal-receipt catalogue: `INVALID_REQUEST` durable refused, `OBJECT_ALREADY_EXISTS` on restore, `ACK_REGRESSION` non-durable rationale | Catalogue ⇔ emitted-reason set equality test |
| C10 | **Adapter disagreement:** whether a negative terminal receipt may carry a claim-lineage guard write (Mongo does, memory does not) | The same scenario on both adapters gives identical persisted state |
| C11 | Budget partition: is it runtime config or semantics? Are driver `retryWrites` permitted under STATE-BUDGET-002? | Budget exhaustion gives a typed problem with no extra retry |
| C12 | Authorization policy coordinate `l9.state.authorization/tenant-base@1`; whether auth comes before replay; who may inspect whose receipt | Unauthorized replay is refused; cross-principal inspect |
| C13 | Clock authority per timestamp | Timestamps sourced as declared |
| C14 | Tombstone `reason_code` is hashed but never persisted: persist it or declare it digest-only | Round-trip test |
| C15 | Definitions of effect classes `state_mutation` and `read_observation` | — (semantic definition) |
| C16 | StateStorePort `required_capabilities` (requirement side of D2) | — (semantic declaration) |
| C17 | Re-pin global authority (`08912f39` vs `976eedb5` vs current); retire legacy aliases L9-008/009/010; remove or re-point the dangling `calculus_ref: l9.workflow-calculus/global@1` | Lock verification at one revision |
| C18 | Hard-erase residue: does a `state_digest` over scrubbed payload count as retained bytes? | Erase test asserting the chosen rule |

Witness gaps (tests only): cross-tenant isolation; reads create no receipt; concurrent CAS writers; a claim holder without scope authorization is refused; live MongoDB obligations.

Not State-owned: the retention-decision contract (`RETENTION_EXECUTION_POLICY_INTERFACE`), which belongs to the external retention authority.
