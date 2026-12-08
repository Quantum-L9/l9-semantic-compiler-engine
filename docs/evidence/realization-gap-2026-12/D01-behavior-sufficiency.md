# D01 — State-owned behavior concerns C1–C18: operation law, compiler binding, lowering sufficiency

This record maps each State-owned behavior concern C1–C18 to five facts:

- the State rule that governs it;
- the compiler binding that consumes it;
- the expected observable;
- a counterexample that would falsify a lowering;
- a sufficiency verdict.

The concerns are listed in
`reports/r5/r5a/candidates/STATE-owned-behavior-handoff.md:7-26`. This record is research only and
changes no code.

Every citation is a repo-relative `path:line` on `main` at publication. Paths inside a specimen's
`source.tar.gz` are written `<specimen>/source.tar.gz!<member>:<line>`. Anything this repository
cannot prove is **Unknown**, with its owner named.

## 1. Which State snapshot governs

All State evidence in this repository is a copy carried under `tests/specimens/`. The candidates are
ordered by what this repository records about them.

| Specimen | Source revision (l9-wip) | Carries operation semantics? | Order evidence |
|---|---|---|---|
| `l9-state` | `ce0c4973` (#27) | no (contracts subset only, `l9-state/SPECIMEN.yaml:13-24`) | first carried revision |
| `l9-state-implementation` | `ce0c4973` (#27) | no (20 `src/` files only, `l9-state-implementation/SPECIMEN.yaml:17-25`) | same revision as `l9-state` |
| `l9-state-281712e` | `281712e4` (#39) | yes | "State before A9" (`tests/test_rehearsal_state.py:3`) |
| `l9-state-202a630` | `202a6304` (#39) | yes | "State after A9" (`tests/test_rehearsal_state.py:4`) |
| **`l9-state-711da68`** | **`711da684`** (#39) | **yes** | "State after A10" (`tests/test_rehearsal_state.py:7`) |
| `l9-state-ae0c3f8` | `ae0c3f89` | no (topology, specs, authority only) | added 2026-11-14 |
| `l9-state-ec92985` | `ec92985b` (#40) | no (topology, specs, authority only) | added 2026-11-14 |
| `l9-state-9c97188` | `9c97188f` | no (`repository-spec.yaml` only, `l9-state-9c97188/SPECIMEN.yaml:20`) | added 2026-11-19 |

**Binding.** This record is bound to `tests/specimens/l9-state-711da68`. It is the newest specimen
that carries `contracts/STATE_OPERATION_SEMANTICS.yaml`. That file has git blob `079960d9…`
(`l9-state-711da68/SPECIMEN.yaml:29`) and sha256
`042e4ca09a69bd219268b03633c283f368b6594728778529d2703d66a38be493`. The specimen's source archive
has sha256 `afb9ac30…76c8` (`l9-state-711da68/SPECIMEN.yaml:22-24`).

- The three #39 snapshots carry three different blobs of this file. 711da68 is the latest of the
  three (A10 after A9).
- The later specimens ae0c3f8, ec92985 and 9c97188 carry no contracts. Their topologies still name
  the same contract identity `urn:l9:state:contract:OperationSemantics:1.0`
  (`l9-state-ec92985/product-topology.yaml:278`, `:329`). Whether its content changed after 711da68
  is **Unknown**, and the owner is `Quantum-L9/l9-state`.
- The older snapshots, and the `ce0c4973` specimen the first version of this record used, are
  history only.

**Status of the governing rule.** `STATE_OPERATION_SEMANTICS.yaml` declares the following
(`l9-state-711da68/contracts/STATE_OPERATION_SEMANTICS.yaml:3-17`):

- `status: candidate`;
- `authority: state_owned_product_semantics`;
- owner `Quantum-L9/l9-state`;
- every rule names a realizing symbol and a witness;
- it "closes R5-A handoff items C1-C18".

The decision records are dated 2026-11-11 and say "No decision is pending" (`:9`, `:488-491`).
Every specimen in this repository is evidence, not semantic authority
(`l9-state-711da68/SPECIMEN.yaml:7-10`). So no row below upgrades a candidate rule to admitted law.

Below, `SOS` = `tests/specimens/l9-state-711da68/contracts/STATE_OPERATION_SEMANTICS.yaml` and
`SRC` = `tests/specimens/l9-state-711da68/source.tar.gz`. Fixture witnesses are the cases in
`l9-state-711da68/fixtures/conformance/STATE_FIXTURE_CASES.yaml`. Every `state.*.*` case id that
SOS names exists in that file. Witnesses named `tests/*.py` are not carried
(`l9-state-711da68/SPECIMEN.yaml:21`) and are Unknown here.

## 2. The compiler side of every row

Three facts hold for every row.

- **Generation: none.** No behavior-contract kind is admitted at the revision this compiler pins
  (`src/l9_semantic_compiler/passes/implementation.py:56-58`). The Python target's behavior table
  is empty by authority (`src/l9_semantic_compiler/passes/python_node.py:317-323`). The binding
  emits behavior code only where an admitted behavior contract determines it
  (`authority/admitted/.github/binding_catalog.yaml:146`). The compiler emits no behavior code for
  any C-item.
- **Realization: bound.** Each rule is realized by a State symbol inside the specimen's own source,
  reached through the product's `implementation_ref`
  (`l9-state-711da68/product-topology.yaml:322`). Section 3 lists each symbol with a line number.
  Each one was verified by parsing `SRC`, not by executing it.
- **Verification: compiled.** The fixture cases are compiled into conformance obligations by the
  Stage 8/12 passes (`src/l9_semantic_compiler/passes/fixture_ir.py:792-795`). The 711da68 rehearsal
  produces 0 refusals (`tests/test_rehearsal_state.py:7-10`). The suite itself runs outside the
  compiler.

The verdicts mean the following.

- **specified (candidate), bound.** State specifies the behavior and realizes it in its own source,
  and the compiler binds and verifies it. Generating that behavior would still need an admitted
  behavior-contract kind, so generation stays "needs authority".
- **provider-bound.** The rule cannot be decided mechanically until the global datastore capability
  model exists.

## 3. C1–C18

| id | Governing rule (SOS, candidate) | Realizing symbol (SRC) and compiler binding | Expected observable | Falsifying counterexample | Verdict |
|---|---|---|---|---|---|
| C1 | Ordered guards. The first failing guard decides; the common mutation and read prefix, then per-action guards, `SOS:77-192` (`common_prefix` `:81-97`, `claim_guard` `:174-186`). | `StateService` `SRC!src/l9_state/service.py:64`; `_parse_request` `SRC!src/l9_state/bindings/gate.py:131`; `InProcessStateStore` `SRC!src/l9_state/adapters/memory.py:46`; `MongoStateStore` `SRC!src/l9_state/adapters/mongodb.py:67`. Bound; witnessed by the fixture cases. | For each action, the reason code of the first failing guard in declared order. | A request that fails both scope and replay returns `IDEMPOTENCY_COLLISION` where `SCOPE_FORBIDDEN` is declared first (`SOS:85-86`). | specified (candidate), bound; generation needs authority |
| C2 | Atomic units: payload_lifecycle, claim, ack and terminal_refusal; all records commit or none. The journal is the outbox. `SOS:39-75`. | `_run_mutation` `SRC!src/l9_state/adapters/mongodb.py:584` (one transaction per unit); memory adapter single lock section. Bound. | Each unit's record set present in full, or entirely absent. | A committed revision without its journal event or receipt. Live-Mongo fault injection is recorded as external debt (`SOS:75`). | specified (candidate), bound; live atomicity provider-bound (C16) |
| C3 | `request_digest = SHA-256(JCS({action, domain_request}))`, with the null-omission and principal-exclusion rules, `SOS:195-212`; `state_digest`, `SOS:214-217`. | `request_digest` `SRC!src/l9_state/digests.py:30`; `state_digest` `SRC!src/l9_state/digests.py:17`; `prepare_hard_erase_plan` `SRC!src/l9_state/retention.py:38`. Bound; `fixtures/DIGEST_VECTORS.json` is carried. | The digest vectors reproduce byte for byte. | A null optional field changes the digest, against `SOS:198`. | specified (candidate), bound; **deterministically lowerable** once a behavior kind is admitted |
| C4 | Cursor format: HMAC-SHA256 over canonical claims; secret ≥ 32 bytes; no rotation in v1; max length 512; purposes and binding digests, `SOS:220-238`. | `CursorCodec` `SRC!src/l9_state/cursor.py:34`. Bound; `fixtures/CURSOR_VECTORS.json` is carried. | The cursor vectors round-trip; a tampered cursor gives `CURSOR_INVALID`. | A 513-character cursor is accepted. | specified (candidate), bound; lowerable except the secret, which is runtime configuration |
| C5 | Event start position, decision C5 = `A_page`: a retention gap is page coverage, and `CURSOR_RESYNC_REQUIRED` is removed, `SOS:241-252`, `:492-496`. | `StateService.events` `SRC!src/l9_state/service.py:851`. Bound; witnesses `state.events.retention_gap_requires_cold_resync`, `state.events.new_consumer_starts_at_retained_floor`. | A new consumer starts at the retained floor; a gap is a coverage value, not a problem. | A retention gap raises a `CURSOR_RESYNC_REQUIRED` problem. | specified (candidate), bound |
| C6 | History coverage predicates over `after_revision`, `oldest_available_revision` and `latest_revision`, `SOS:255-262`. | `StateService.history` `SRC!src/l9_state/service.py:1036`. Bound; three witness cases. | Coverage is `complete`, `bounded` or `history_unavailable`, exactly per the predicates. | A gap below the oldest available revision reports `bounded`. | specified (candidate), bound |
| C7 | Read visibility for current reads, named-revision reads and lists, including tombstoned and erased objects, `SOS:265-275`. | `StateService.get` `SRC!src/l9_state/service.py:389`. Bound; three witness cases. | A tombstone suppresses the current read only; an erased object keeps identity with its payload scrubbed. | A named-revision read of a tombstoned object is refused. | specified (candidate), bound |
| C8 | Claims: fence = highest + 1; TTL 1–3600 s; storage-authoritative time; expiry rules; tombstoned objects claimable (decision C8 = `A_claimable`), `SOS:278-290`, `:512-516`. | `InProcessStateStore.claim` `SRC!src/l9_state/adapters/memory.py:890`; `MongoStateStore.claim` `SRC!src/l9_state/adapters/mongodb.py:1410`. Bound; five witness cases. | The first fence is 1; reassignment increments it; an expired renew or release gives `CLAIM_EXPIRED`. | A fence that decreases after release. | specified (candidate), bound; time authority provider-bound (C16) |
| C9 | Reason-code catalogue `l9.state.reason-codes/v3`, dual register (decision C9 = `A_dual_register`), `SOS:170-173`, `:497-501`. | Catalogue `l9-state-711da68/contracts/ERRORS_AND_REASON_CODES.yaml`; guards in `StateService`. Bound; four witness cases. | `INVALID_REQUEST` is durable for a schema-rejected payload on create/transition and non-durable otherwise. | A schema-rejected create returns a non-durable problem. | specified (candidate), bound |
| C10 | A terminal refusal commits the receipt only; effect writes are discarded (decision C10 = `A_receipt_only`), `SOS:54-63`, `:502-507`. | `_persist_terminal_receipt` `SRC!src/l9_state/adapters/mongodb.py:543`; `_persist_state_terminal` `SRC!src/l9_state/adapters/memory.py:190`. Bound; the witness `tests/test_mongodb_terminal_receipts.py` is not carried. | A conflict receipt with no claim-lineage guard write. | A refused mutation that advanced `guard_version`. The live replica set is external debt (`:507`). | specified (candidate), bound; live behavior provider-bound |
| C11 | Execution budget: Gate `timeout_ms` is the sole budget; the partition is runtime configuration (C11a); driver retries are allowed only inside the budget (C11b); all store reads are bounded (F03), `SOS:293-330`, `:517-526`, `:539-544`. | `ExecutionBudget` `SRC!src/l9_state/execution.py:36`; `_bounded_read` `SRC!src/l9_state/adapters/mongodb.py:225`; `_run_mutation` `:584`. Bound; five read-deadline witness cases. | A read timeout is `DEADLINE_EXCEEDED` with `retry_class later`; no wait runs outside the budget. | A driver retry that outlives `timeout_ms`. | specified (candidate), bound; live timing provider-bound (`:526`) |
| C12 | Authorization base policy `l9.state.authorization/tenant-base@1`; authorization precedes replay; cross-principal replay visibility is accepted current semantics with a v2 revisit, `SOS:333-347`, `:535-538`. | `StateService._authorize` `SRC!src/l9_state/service.py:105`; `TENANT_BASE_AUTHORIZATION_POLICY` `SRC!src/l9_state/bindings/gate.py:38`. Bound; four witness cases. The binding catalog emits no auth logic (`authority/admitted/.github/binding_catalog.yaml:149`). | An unauthorized exact retry gets `SCOPE_FORBIDDEN`, never the stored receipt. | A stored receipt is returned to an unauthorized principal. | specified (candidate), bound; auth generation is out of compiler scope by binding rule |
| C13 | Clock authority per timestamp: service clock for `issued_at`, `committed_at`, `recorded_at` and `observed_at`; storage `$$NOW` for claims; monotonic clock for the budget, `SOS:350-357`. | `StateService._now` `SRC!src/l9_state/service.py:79`; `execution.py`; `adapters/mongodb_contract.py`. Bound; no witness is named. | Each timestamp is taken from its declared clock. | A claim expiry computed from the caller's clock. | specified (candidate), bound; **no named witness** |
| C14 | `reason_code` is part of the tombstone request digest only, not persisted (decision C14 = `A_digest_only`), `SOS:360-362`, `:527-530`. | Request digest `SRC!src/l9_state/digests.py:30`. Bound; no witness is named. | Two tombstones differing only in `reason_code` are distinct OperationKeys; no event carries it. | A tombstone event carrying `reason_code`. | specified (candidate), bound; **no named witness** |
| C15 | Effect classes: `state_mutation` (8 actions plus internal hard erase) and `read_observation` (5 actions), `SOS:20-36`. | Consumed by the compiler: effect-class membership is validated and `effect_class`/`consequential` are emitted (`src/l9_semantic_compiler/passes/implementation.py:513-523`, `:735-736`). Witness `state.read.observations_create_no_receipt`. | Reads create no receipt, event or checkpoint. | A read that writes a receipt. | specified (candidate); **already consumed deterministically** (see §4) |
| C16 | StateStorePort required capabilities, `status: declared_pending_D2`; until D2 the check is "evaluated by live conformance only, never mechanically", `SOS:388-411`. | Mongo and memory realizations are described at `SOS:404-411`. The compiler's pinned catalogs register bare datastore tokens only (`authority/admitted/.github/technology_capabilities.yaml:61-72`). | RequiredCapabilities ⊆ ProviderCapabilities. | A provider lacking `commit_outcome_unknown_signal` is accepted. | **provider-bound**. The provider-side semantics need A03 (`.github` stage projection) and the B02 consumer. |
| C17 | Not a SOS section. Resolved in the specimen's own pins: invariants re-pinned to `.github@dcd9d009` (v3.36.0) from `08912f39` (`l9-state-711da68/invariants.yaml:5-9`); topology `semantic_authority` is the same revision (`l9-state-711da68/product-topology.yaml:493`); legacy aliases L9-008/009/010 retired (`l9-state-711da68/invariants.yaml:16-24`); no `calculus_ref` remains in `workflow-spec.yaml`. | The compiler now pins `.github@acbd296b` (v3.46.0, `src/l9_semantic_compiler/product/compiler.py:131`); the prior pin dcd9d009 still resolves only as a historical replay (`authority/replay/dcd9d009/`, `src/l9_semantic_compiler/engine/registry.py`). | One authority revision across invariants, topology and compiler. | Invariants and topology pinning a `.github` revision the compiler no longer admits as current. | re-opened by A04b: the compiler pin moved to acbd296b; the 711da68 specimen still pins dcd9d009, which now resolves only as a historical replay |
| C18 | Hard-erase residue: `state_digest` is a one-way commitment, not retained payload (decision C18 = `A_commitment_not_payload`). The low-entropy guessing risk is accepted by the operator, with a salted v2 deferred, `SOS:365-375`, `:531-534`. | `prepare_hard_erase_plan` `SRC!src/l9_state/retention.py:38`; `state_digest` `SRC!src/l9_state/digests.py:17`. Bound; witness `state.erase.scrubs_payload_preserves_identity_and_replay`. | Prior revisions keep their `state_digest` while their payload bytes are scrubbed. | Payload bytes recoverable from storage after erase. | specified (candidate), bound; accepted residual risk recorded |

## 4. Deterministic pilot

**C15.** Its meaning, as this compiler consumes it, is fully determined by repository facts. The
compiler already validates effect-class membership and emits `effect_class` and the derived
`consequential` flag (`src/l9_semantic_compiler/passes/implementation.py:513-523`, `:735-736`). The
partition is fixed in State's candidate rule (`SOS:20-36`) and in the topology
(`l9-state-711da68/product-topology.yaml:284-297`, `:416`).

**C3** is the strongest candidate for the first *generated* behavior. Its rule is a closed formula
with carried test vectors (`SOS:195-217`, `fixtures/DIGEST_VECTORS.json`). It still needs an
admitted behavior-contract kind, and its rule is a candidate.

## 5. D1 — historical statement only

The D1 candidate (`reports/r5/r5a/candidates/D1-behavior-contract-kind.candidate.md`) records that
no behavior-contract kind was admitted when it was written. This repository proves the same for the
revision the compiler pins (`implementation.py:56-58`, `python_node.py:317-323`). Whether a kind has
been admitted anywhere since is **Unknown**, and the owner is `Quantum-L9/.github`.

## 6. Unknowns and owners

- Changes to `STATE_OPERATION_SEMANTICS` after `711da684`, and its promotion beyond
  `status: candidate`: owner `Quantum-L9/l9-state`.
- The witnesses named as `tests/*.py`, which are not carried: owner `Quantum-L9/l9-state`.
- Live MongoDB behavior for C2, C10 and C11, which SOS itself records as external validation debt:
  owner `Quantum-L9/l9-state` together with the provider.
- Datastore capability token semantics and the stage provider-binding projection (C16): owner
  `Quantum-L9/.github` (A03).
- Admission of a behavior-contract kind (§5): owner `Quantum-L9/.github`.

## 7. Revision binding

All `authority/admitted/.github/**` citations describe the bytes this compiler pins (`.github`
`acbd296b`, v3.46.0, `src/l9_semantic_compiler/product/compiler.py:131`), not current `.github`
main. The same holds for the A02 delta D2 and the B01 citations. The prior pin `dcd9d009` (v3.36.0)
is preserved verbatim under `authority/replay/dcd9d009/` and resolves only as a historical replay,
never as current authority. acbd296b's technology catalog admits the D2 capability definitions and
provider-compatibility tiers, so the per-token semantics the previous revision left on current main
are now consumed through the pin.
