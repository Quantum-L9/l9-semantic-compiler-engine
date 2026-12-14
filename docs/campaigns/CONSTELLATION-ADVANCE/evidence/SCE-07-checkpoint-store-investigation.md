# SCE-07: can existing State capabilities and admitted contracts remove the product path's recomputation?

- **Package:** SCE-07 (CONSTELLATION-ADVANCE, CTO directive CA-DIR-A46-SCE / master MC-A46). This is an investigation note only: no integration is implemented, and no satisfied obligation is reopened.
- **Subject:** limitation L9 of the A3 continuation witness ([SCE-A3-continuation-witness.md](SCE-A3-continuation-witness.md) line 68). The product realization path (`birth-closure`, `node-build`) has no stage checkpoint store, so a State realization resumes by full deterministic recomputation.
- **Question:** can existing State capabilities and admitted contracts remove the unnecessary recomputation without improper coupling? Improper coupling means either a Compiler→State dependency or a State-specific case in the compiler.
- **Revisions read:**
  - compiler `Quantum-L9/l9-semantic-compiler-engine@af0dfb87400634806b51d1c19d686f3f7c2784dd`;
  - State `Quantum-L9/l9-state@ca91dad7aecc39c36f7f031199c52a31f2ed1d82`, read-only;
  - Foundation `Quantum-L9/.github@56e0bb2` (origin/main) and PR #416 head `7939e35`.
- **Status:** implemented (note only). Nothing is released, deployed or operationally demonstrated.

## Answer

**No.** No existing State capability or admitted contract can serve as the product path's checkpoint store without improper coupling.

What the measurements show:

- **In-attempt recomputation is large.** 59% of a State `birth-closure` is YAML parsing. Within a single attempt, the product build runs twice and the target contract index is built three times.
- **Cross-attempt reuse could save almost everything.** Proving currentness costs about 0.02 s of byte reads and digests, so digest-keyed reuse could skip up to about 9.5 s of 9.6 s for an unchanged product (INFERRED upper bound).
- **The existing store reuses slower than it recomputes.** On the A3 fixture, the compiler's own content-addressed checkpoint store makes reuse about 3.3× slower than recomputation.

None of these savings needs State. They are compiler-only and generic, and need no Foundation change.

**Recommendation: not-worth-it** for a State-backed checkpoint store. Instead, take two generic compiler changes in a later package, described in (e).

## (a) What could carry checkpoints

| Candidate | What it is | Evidence |
|---|---|---|
| Compiler `StageCheckpointStore` / `StageCheckpointSession` | Immutable content-addressed stage evidence store on a local directory (`store_root`, default `.l9/compiler/stages`). Reuse is P3–P10 of the semantic-spec path only. | [`stages.py:16`](../../../../src/l9_semantic_compiler/engine/stages.py) `DEFAULT_STAGE_LEDGER_ROOT`; `:28-37` `REUSABLE_STAGE_REFS`; `:76-79` store docstring ("Checkpoints remain derived evidence. Reuse authority comes only from a valid l9.receipt/compiler-stage@1"); `:287` `StageCheckpointSession`; `:344` `store_root`. Wired only into the engine `SemanticCompiler` ([`engine/compiler.py:769-781`](../../../../src/l9_semantic_compiler/engine/compiler.py), `:796` `try_reuse`). The product path builds no session: `compile_product` [`product/compiler.py:2443`](../../../../src/l9_semantic_compiler/product/compiler.py), `compile_implementation` `:3304`, `compile_node` `:3595` and `compile_birth_closure` [`birth_closure.py:387`](../../../../src/l9_semantic_compiler/product/birth_closure.py) take no `resume_profile`. |
| Admitted resumable-stage contract | `l9.contract/semantic-compiler-resumable-stage@1`, receipt family `l9.receipt/compiler-stage@1`. It defines when a stage may be reused, not where checkpoints live. | [`authority/admitted/semantic-compiler-foundation/semantics/semantic_compiler.yaml:54-57`](../../../../authority/admitted/semantic-compiler-foundation/semantics/semantic_compiler.yaml) (ids); `:70-114` (definition, reuse predicate, rules, including `checkpoint_presence_is_not_reuse_authority` and `checkpoint_store_is_not_semantic_authority` at `:104-105`). |
| State keyed durable records | `state.create` / `state.get` / `state.transition`: revisioned JSON records keyed by `(scope_ref, object_id)`, with compare-and-set on `expected_revision` / `expected_state_digest`, idempotent receipts keyed by `operation_id`, and atomic commit units. | l9-state `product-topology.yaml:285-297` (action list, each `capability_ref: l9.capability/state`); `src/l9_state/models.py:67-97` (create/read/transition requests); `contracts/STATE_OPERATION_SEMANTICS.yaml:40` (all-or-nothing commit), `:84-86` (idempotency, replay). |
| State "checkpoint" | Only the journal consumer cursor, which is unrelated to stage outputs. | l9-state `contracts/STATE_OPERATION_SEMANTICS.yaml:54` (`records: [consumer checkpoint, ack receipt]`); `src/l9_state/ports.py:276` `get_consumer_cursor`. |
| State content digest | `state_digest` is a version digest checked on write, not an address. There is no lookup by digest and no digest check on read. | l9-state `src/l9_state/digests.py:17-27`; `src/l9_state/service.py:390-425` (read returns stored ref and payload without recomputing). |
| Generic durable-reference port | Only the abstract `storage_port` node of an admitted persistence pattern. It is scoped to a semantic owner's own persistence and has no operations, no schema and no compiler binding. | `.github@56e0bb2` `semantics/architecture_patterns.yaml:426-441` (`l9.pattern/provider-neutral-persistence@1`). |
| Stage-state pattern | Admitted guarantee that a stage can resume from proof-carrying state. It is a pattern, not a store, port or operation. | `.github@56e0bb2` `semantics/architecture_patterns.yaml:610-623` (`l9.pattern/proof-carrying-stage-state@1`, guarantee `stage_can_resume_without_conversation_history` at `:623`). |

## (b) Admitted or candidate

| Item | Status | Evidence |
|---|---|---|
| Resumable-stage contract and stage receipt | **ADMITTED** | Vendored under `authority/admitted/semantic-compiler-foundation/` (see (a)). |
| Compiler `StageCheckpointStore` | Compiler implementation of the admitted contract on a local directory; **not** a Foundation artifact. | (a) |
| `proof-carrying-stage-state@1`, `provider-neutral-persistence@1` | **ADMITTED** patterns (canonical `l9.architecture-patterns/global@1`) | `.github@56e0bb2` `semantics/architecture_patterns.yaml:426, 610`; present unchanged at 88f6f96c, c4037484 and a30491ef. |
| A checkpoint vocabulary (`checkpoint_store`, `StageCheckpoint`, durable ref, content-addressed artifact store) | **ABSENT** at origin/main | `git grep` over `semantics/` and ADRs at `56e0bb2`: no match. |
| PR #416 (CA11, the G8 profiles) | **CANDIDATE**. It adds no checkpoint term. Its one semantic change registers four `l9.fixture-profile/authoritative-state-*@1` references whose bodies live in l9-conformance. | `.github` PR #416 head `7939e35`, `semantics/projection_profiles.yaml:115-134`; packet README: "not admitted, not to be merged by an agent". Whether those profile bodies mention checkpoints is **UNKNOWN** from `.github`. |
| State's operations as admitted capabilities | **NOT ADMITTED**. `l9.capability/state` is product-owned, the operation contracts are State-local `urn:l9:state:*` ids, and the repository's generated contracts are `candidate_not_admitted`. | l9-state `product-topology.yaml:526-528` ("capability is product-owned; the global capability ledger admits no capabilities"); `.l9/repo-contracts.json:2`. |

The CTO's framing names "the parked 'checkpoint' vocabulary". #416 does not carry it, so admitting #416 does not create a contract the compiler could bind a checkpoint store to.

## (c) Coupling direction

- **Compiler side.** The compiler owns the resumable-stage contract and explicitly does not own durable state: `semantic_compiler.yaml:45` lists `durable_state_semantics` under `does_not_own`. Its store is a local directory chosen by `resume_profile.store_root`; it is not a port to another product.
- **State side.** State is reachable only through its own Gate action set. Consumers "interact with State only through Gate; State holds no peer product references" (l9-state `product-topology.yaml:371`; inbound port `urn:l9:state:port:GateActions:1.0` at `:307`). The client is State-specific: `src/l9_state/client.py:37-50` `StateClient` wraps `GateClient.execute(action=…)`. State's provider-neutral `StateStorePort` (`src/l9_state/ports.py:116`) is internal, and its schema says hard erase is "never Gate-routable" (`contracts/schemas/StateStorePort.schema.json`, boundary section). Payloads must name an admitted schema and retention policy (`src/l9_state/catalog.py:24-45`).
- **No admitted edge.** The Foundation records no dependency edge between the two: `semantics/repository_registry.yaml` registers both repositories with no edges, and `dependency_archetypes.yaml` has no such edge.

Using State as the store would therefore mean one of the following:

- **A compiler-side `state.*` adapter.** This is a Compiler→State dependency on State-local contracts, which is improper coupling.
- **A State-specific mode in the compiler.** This is improper coupling too.
- **A new generic Foundation contract** (a durable artifact or reference port) that State then realizes. That is a Foundation-vocabulary need: it is not in origin/main and not in #416, so per the campaign rules it is a CTO-BLOCKER class item, not something the compiler works around.

None of these is available today without improper coupling.

## (d) Recompute cost actually avoided (measured)

**Environment:** this container, 4 CPUs, Python 3.13.18, compiler at `af0dfb87`. Times are wall clock from `time.perf_counter()` and per-function cumulative time from `cProfile`; profiling adds overhead, so treat absolute numbers as relative. The measurement scripts were run from the scratchpad and are not committed; the methods are described with each table.

### Engine staged recovery, on the A3 fixture

This is the A3 witness's staged-recovery subject (`tests/test_sce_a3_continuation_witness.py:36-71` `_request`): one spec, two outputs, on a fresh store per round. After one warm-up compile, each of 5 rounds ran a cold compile (`record_only`) and then a warm compile (`reuse`) on the same store.

| Round | Cold, s (stages reused) | Warm, s (stages reused) |
|---|---|---|
| 1 | 0.2066 (0) | 0.6693 (8: P3–P10) |
| 2 | 0.1955 (0) | 0.6783 (8) |
| 3 | 0.1986 (0) | 0.6579 (8) |
| 4 | 0.2168 (0) | 0.6804 (8) |
| 5 | 0.1990 (0) | 0.6726 (8) |

Warm reuse skips all 8 reusable stages and is still about 3.3× **slower** than recomputing them. The profile of a warm compile explains why:

- `try_reuse` takes 2.18 s of 2.89 s profiled time, `candidates_for` 2.43 s cumulative, and `load_all` 2.73 s cumulative.
- `candidates_for` ([`stages.py:281-284`](../../../../src/l9_semantic_compiler/engine/stages.py)) calls `load_all` (`:107`) on every stage lookup.
- `load_all` re-reads, re-parses and re-verifies the digest of every checkpoint object in the store (24 objects after one round).
- `attempt_chain` (`:227`) does the same.

Reuse cost therefore grows as stages × stored objects, which is wrong in the store's index, independent of any backing service. A remote store, State included, would add a network round trip to each of those reads.

### Product path: State `birth-closure`

This is the A3 State subject: the `l9-state-354a177` specimen prepared exactly as the A3 witness does, with `test_harness_data_files._prepared` and `test_fixture_ir_v2._birth`. Two independent runs took 9.96 s and 10.05 s wall. Run 1, profiled:

| Function | Cumulative, s | Calls |
|---|---|---|
| `compile_birth_closure` ([`birth_closure.py:387`](../../../../src/l9_semantic_compiler/product/birth_closure.py)) | 9.64 | 1 |
| `safe_load_yaml` ([`engine/loader.py:18`](../../../../src/l9_semantic_compiler/engine/loader.py)): YAML/JSON parsing of inputs | 5.66 | 54 |
| `_target_contract_index` ([`product/compiler.py:951`](../../../../src/l9_semantic_compiler/product/compiler.py)) | 5.11 | **3** |
| `compile_product` (`:2443`) | 4.06 (1.97 + 2.05) | **2** |
| `implementation_authority` (`:3128`) | 0.67 | |
| `compile_node` (`:3595`) | 0.75 | 1 |
| `lower_fixture_ir` ([`fixture_lowering.py:326`](../../../../src/l9_semantic_compiler/passes/fixture_lowering.py)) | 0.75 | |
| `compile_implementation` (`:3304`) | 0.26 | 1 |
| `write_birth_closure` (`birth_closure.py:728`) | 0.07 | 1 |

What these numbers show:

- **The dominant cost is in-attempt recomputation, mostly input parsing.** `pstats` callers show the redundant work:
  - **`compile_product` runs twice in one attempt:** once from `compile_birth_closure` (1.97 s) and once from `rehearse` ([`product/rehearsal.py:408`](../../../../src/l9_semantic_compiler/product/rehearsal.py), 2.05 s).
  - **The target contract index is built three times:** once inside each `compile_product` run ([`product/compiler.py:2651`](../../../../src/l9_semantic_compiler/product/compiler.py)), and once more directly by `rehearse` through the public wrapper ([`product/rehearsal.py:563`](../../../../src/l9_semantic_compiler/product/rehearsal.py), `product/compiler.py:1013-1015`). Each build is about 1.7 s, because it parses every contract source the target declares; for State, that is its JSON Schemas.
  - **All three builds use the same inputs:** the same `repository` and `repo_root`.

  Building the product once per attempt and passing it to the rehearsal would remove about 2.0 s, and reusing that build's index about 1.7 s more: roughly 3.7 s of 9.6 s, or about 38%. A cross-attempt checkpoint store would not remove this. A successor attempt must still read and digest the same inputs to prove currentness (resumable-stage reuse predicate `exact_input_refs_and_digests_match`, `semantic_compiler.yaml:82-96`).
- **Cross-attempt reuse could skip almost the whole run.** Proving currentness needs only the exact input bytes and their digests. `load_document_bytes` binds the digest to the bytes, not to the parse ([`engine/loader.py:47-48`](../../../../src/l9_semantic_compiler/engine/loader.py)), and the reuse predicate requires matching input refs and digests, not a reparse (`semantic_compiler.yaml:82-96`). In the same profile:
  - byte reads (`read_bytes`) took 0.014 s over 377 calls, and `digest_bytes` 0.005 s over 282 calls;
  - parsing (`safe_load_yaml`) took 5.58 s over 54 calls, and `load_document_bytes` 5.59 s over 135 calls.

  So the mandatory currentness cost is about 0.02 s. A digest-keyed reuse of the parsed documents, the contract index and the product build could skip up to about 9.5 s of 9.6 s for an unchanged product. That figure is an INFERRED upper bound (L2). It does not count a store's own lookup cost, which on today's engine store is the dominant cost; see the A3 measurement above. Codex review on this PR corrected an earlier, lower estimate of about 4 s, which wrongly treated all parsing as mandatory.

### Non-State control: `content-to-record` `product-build`

The specimen is `tests/specimens/content-to-record`, compiled as `tests/test_content_to_record_specimen.py:85-133` `_compile` does. Wall time was 1.34 s:

- `safe_load_yaml` took 1.09 s over 37 calls;
- `compile_product` took 0.67 s;
- `_target_contract_index` was built once.

The parsing share is the same pattern at smaller scale. The double product build and triple index build belong to the birth-closure rehearsal path, not to State: they fire for any product that goes through `birth-closure`.

## (e) Recommendation

| Option | Verdict | Why |
|---|---|---|
| Back the product path's checkpoints with State | **not-worth-it** | (b): no admitted contract carries it. (c): it requires a Compiler→State adapter on State-local contracts, or a State-specific mode. (d): the potential saving is large, but nothing about it needs a remote service. A digest-keyed store local to the compiler captures the same reuse with no coupling, while a remote store adds a round trip to every lookup on a store whose lookups already cost more than recompute. |
| Wait for #416 | **after-#416 changes nothing here** | #416 adds no checkpoint vocabulary; it registers authoritative-state fixture profiles only. |
| A generic durable artifact-store port in the Foundation, realized by State | **Foundation-vocabulary need, not requested** | It would be the only coupling-clean way to put checkpoints in State. Nothing measured here justifies it, so I am not raising it as a blocker. |
| Generic compiler-only fixes | **do-now, as a separate generic package** (not this note) | 1. **Index the checkpoint store by `compilation_key`** (and by `checkpoint_digest` for `attempt_chain`), loading and verifying each object once per session rather than once per lookup, so reuse stops costing more than recomputation (engine path, `stages.py:107, 227, 281`). 2. **Build the product and its target contract index once per attempt.** `rehearse` would take the `ProductBuild` that `compile_birth_closure` already computed, rather than calling `compile_product` again and rebuilding the index. That removes about 3.7 s of 9.6 s on the State birth-closure (`product/compiler.py:2651`, `product/rehearsal.py:408, 563`). Both are generic, need no State and no Foundation change, and leave every obligation as it stands. Witnesses would run on ≥2 fixtures, one non-State. 3. **Afterwards, product-path stage receipts** (L9's original remedy), on the compiler's own local store under the admitted resumable-stage contract. The potential saving is large (up to about 9.5 s, (d)), but it pays off only once (1) makes lookups cheap. |

## STATE builder's input, verified

The STATE builder's view came read-only through the CTO (CA-ANS-SCE-7). It is evidence, not a decision. The quotes below are its claims; each is checked against l9-state `ca91dad7`.

| Claim | Verified |
|---|---|
| "State is Gate-mediated (STATE-GATE-001)" | Yes. l9-state `invariants.yaml:41`: `STATE-GATE-001`, "All inter-node traffic is Gate-mediated." It agrees with `product-topology.yaml:371` in (c). |
| "and not deployed" | Yes. l9-state `docs/campaigns/state-first/OPQ/STATE-0.1.0-QUALIFICATION.md:141`: "No deployed l9-state exists". |
| "the compiler would need a Gate client, credentials and a running node at compile time, which breaks offline determinism" | Consistent with the measurements here. Every compile measured in (d) reads only local bytes: the vendored authority, the specimen and a local stage store. Moving reuse lookups to a networked service would add a runtime dependency and a failure mode that the 0.02 s digest check does not have. That consequence is INFERRED; no Gate-backed store exists to measure. |
| "State could hold opaque payloads (STATE-DOMAIN-001, STATE-SCHEMA-001), but only as a deployed service" | Yes. l9-state `invariants.yaml:27`: `STATE-DOMAIN-001`, "State core contains no domain-specific WorkItem/agent/business branches"; `:31`: `STATE-SCHEMA-001`, "schema meaning remains external". Each payload must still name an admitted schema and retention policy (`src/l9_state/catalog.py:24-45`), so a compiler checkpoint schema would have to be admitted first. |
| "A compile-resume checkpoint belongs in the compiler's own output dir, content-addressed." | Agrees with (e). The compiler already has that shape: `StageCheckpointStore` is an immutable content-addressed directory store whose root is chosen by `resume_profile.store_root` ([`stages.py:76-79, 344`](../../../../src/l9_semantic_compiler/engine/stages.py)). What it lacks is the index fix, (e) step 1, and product-path wiring, step 3. |

Both investigations reach the same conclusion: State is not the right carrier, and the remedy is compiler-local.

## Evidence sources

- **Compiler:** read and measured by me in this session.
- **Measurements:** run in this container from scratchpad scripts (method stated with each table).
- **State and `.github` findings:** gathered by two read-only helper agents (audit helpers: file reads and `git grep` only). I re-checked the load-bearing citations myself:
  - l9-state `product-topology.yaml:285-286, 297, 307, 371, 526-528`, `.l9/repo-contracts.json:2`, `contracts/STATE_OPERATION_SEMANTICS.yaml:54`, `src/l9_state/digests.py:17-27`, `src/l9_state/ports.py:116, 276`;
  - `.github@56e0bb2` `semantics/architecture_patterns.yaml:426, 610, 623`;
  - PR #416 `semantics/projection_profiles.yaml:115-120`.
- **Not consulted:** the STATE builder's findings. Any of them would come only through the CTO.

## Limitations

| # | Limitation |
|---|---|
| L1 | Timings come from one container and one Python (3.13.18) under `cProfile`. Ratios, such as reuse 3.3× slower and parsing 59% of birth-closure, are the claim, not absolute seconds. |
| L2 | The "≈9.5 s upper bound" for what cross-attempt product reuse could skip is INFERRED from cumulative times: total run less byte reads and digests. No product-path store exists to measure, and a store's own lookup cost is not counted. |
| L3 | Whether the l9-conformance bodies of the four #416 fixture profiles mention checkpoints is UNKNOWN; `.github` holds only their digests. |
| L4 | State was read at `ca91dad7`, its main at the time of reading. The A3 subject is the vendored specimen `l9-state-354a177`. |
