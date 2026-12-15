# SCE-08: stage checkpoint store lookups cost O(lookups)

- **Package:** SCE-08 (CONSTELLATION-ADVANCE, CTO ASSIGN SCE-08). Compiler-first, generic and compiler-owned. There is no State coupling, no new primitive and no Foundation vocabulary.
- **Origin:** the SCE-07 measurement ([SCE-07-checkpoint-store-investigation.md](SCE-07-checkpoint-store-investigation.md), Quantum-L9/l9-semantic-compiler-engine#206). Warm staged reuse was about 3.3× slower than cold recompute, because `candidates_for` and `attempt_chain` called `load_all` on every lookup.
- **Base:** `origin/main@066260f4d19b52cb4ea29aeb0fd1f277f4bba4d6`.
- **Status:** implemented, with tests. Not released.

**Compiler capability gained:** a reusing compile now skips work instead of paying for it. Warm staged reuse is about 25% faster than recompute on both fixtures (before: 3.2–3.8× slower). A reusing session reads only its own compilation's checkpoints, each verified once, and stores written before this change keep working.

## (1) The fix ([`engine/stages.py`](../../../../src/l9_semantic_compiler/engine/stages.py), `StageCheckpointStore`)

| Change | What it does | What it keeps |
|---|---|---|
| Per-session memo of verified objects (`_verified_path`) | Each object is parsed and digest-verified on first read. It is verified again only when its `(mtime_ns, ctime_ns, size, inode)` changes. `ctime` is included because a process can restore `mtime` but not `ctime`: a same-length in-place rewrite with its `mtime` restored is still seen (Codex review on #207; regression witness `test_same_length_rewrite_with_restored_mtime_is_verified_again_and_refused`). | Every check in `_verify_object` is the pre-SCE-08 loop body, unchanged: checkpoint digest, payload digest, receipt family and digest, and the receipt binding. A refusal is never memoized, so an invalid object fails on every read. Public results (`load_all`, `candidates_for`, `attempt_chain`) are deep copies, so a caller cannot alter the memo. |
| Lookup index `index/<compilation key>/<stage ref digest>/<checkpoint>` | `write()` adds one immutable marker after each object. `candidates_for(key, stage_ref)` verifies only that stage's checkpoints for that compilation. `attempt_chain` reads only the objects its links name, by content address. | The index is a hint, not authority. Membership is still decided by each verified object's own `compilation_key` and `stage_ref`, and a file whose verified digest is not the one its link names is "missing", as before. |
| Full-scan fallback (`_indexed`) | A store with any object lacking a marker uses the memoized full scan. That covers stores written before SCE-08 and an interruption between an object and its marker. | Nothing in an older store becomes invisible. |
| libyaml safe loader for checkpoint objects | Parsing uses `yaml.CSafeLoader` when present; PyYAML 6.0.4 ships it. | Same safe resolver. The digests verified right after parsing bind the parsed document to the digest recorded at write time, so any parse difference would be a refusal, never a wrong reuse. |

Behaviour kept exactly:
- tampered objects are refused (`InternalFailure`);
- stale evidence is not consumed (A3 6b);
- a missing object is absent and its stage is recomputed (A3 6c). The index skips a marker whose object is gone rather than adding a new refusal.

## (2) Witnesses ([`tests/test_sce08_stage_store_index.py`](../../../../tests/test_sce08_stage_store_index.py), 13 tests)

There are two non-State fixtures:
- **light:** `examples/semantic-spec.yaml`, the A3 staged-recovery subject;
- **heavy:** a generated spec of 150 items, whose P3–P10 do real work.

| Witness | Fixtures | Kind |
|---|---|---|
| `test_warm_reuse_is_faster_than_cold_median_of_five` | light, heavy | positive: median of 5 rounds, warm < cold, 8 stages reused every warm run |
| `test_warm_session_reads_only_its_own_compilation_and_each_object_once` | light, in a store that also holds heavy | positive: no object of the other compilation is read, and no unchanged object is verified twice |
| `test_a_store_written_before_the_index_still_reuses` | light, heavy | positive: a store with no index still reuses all 8 stages |
| `test_tampered_object_is_refused` | light, heavy | negative: refused |
| `test_object_rewritten_after_its_first_read_is_verified_again_and_refused` | light | negative: a mid-session rewrite is re-verified and refused, twice (refusal not memoized) |
| `test_a_deleted_object_named_by_the_index_is_not_consumed` | light | negative: absent, recomputed |
| `test_stale_evidence_is_not_consumed` | light, heavy | negative: authority change, no reuse |
| `test_no_reuse_across_specs` | light then heavy, one store | negative: heavy reuses nothing of light, then reuses only its own |

**Local runs:**
- 13 passed (20.9 s);
- the existing stage, recovery and A3 suites: 54 passed (`test_recovery`, `test_incremental`, `test_sce_a3_continuation_witness`, `test_hardening`, `test_failures`);
- `test_ci_selection_guard`: 18 passed;
- the full suite was not run locally (the gate refuses it); CI runs it.

The module is in `REPO_TEST_SLOW` with its expense, like the A3 witness.

### Measured: before vs after, median of 5

**Method:** each fixture was compiled once to warm up. Then 5 rounds ran, each a cold compile (`record_only`, fresh store) followed by a warm compile (`reuse`, same store). "Before" imports the unmodified `src/` of main `066260f4`; "after" imports this branch. Both use the same fixtures, the same request builder from the test module, this container (4 CPUs) and Python 3.13.18.

| Fixture | Before: cold / warm (warm÷cold) | After: cold / warm (warm÷cold) | Stages reused per warm run |
|---|---|---|---|
| light | 0.2204 s / 0.7001 s (3.18) | 0.1099 s / 0.0830 s (**0.755**) | 8, 8, 8, 8, 8 |
| heavy (150 items) | 2.4559 s / 9.2097 s (3.75) | 0.9666 s / 0.7165 s (**0.741**) | 8, 8, 8, 8, 8 |

Cold compiles also got faster, because a recording session's report (`inspect`, `attempt_chain`) loaded the whole store too.

## (3) Evaluation, not code: route the product path through a local `StageCheckpointSession` (limitation L9)?

This is evaluation only; no product-path code is changed. All figures are measured on this branch, unprofiled. (SCE-07's 9.6 s birth-closure was under `cProfile`, which inflates it about 3×.)

| Quantity | Measured |
|---|---|
| State birth-closure, `l9-state-354a177`, 3 runs | 2.894 / 3.020 / 3.010 s, median **3.01 s** on this branch; **3.025 s** on unmodified main (product path unchanged by SCE-08) |
| Its outputs | 47 artifacts, 974,965 bytes |
| Verifying that volume as checkpoints would be (read, parse with C loader or json, canonical digest), median of 5 | **0.0146 s** |
| Recording that volume with the store's current writer (`yaml.safe_dump`, pure Python), median of 3 | **0.497 s** |
| The same with libyaml's `CSafeDumper` | **0.072 s** |
| Mandatory currentness cost: input byte reads and digests (SCE-07, profiled) | about **0.02 s** |

**Estimate, INFERRED: no product-path store exists to measure.**
- **Unchanged product, all stages reused.** A warm birth-closure would cost about 0.02 s of input digests, plus about 0.015 s of checkpoint verification, plus rendering and writing the closure. Writing the closure was 0.07 s under the profiler in SCE-07, so call it about 0.1–0.15 s against 3.0 s: roughly 20× faster.
- **Partly changed product.** It saves less: only the stages upstream of the change are reused.
- **Cost on every cold run.** Recording adds about 0.50 s (about +17%) with the current pure-Python writer, or about 0.07 s (about +2%) with the C dumper.

**Verdict: worthwhile after this fix, as its own package.** It pays off where the same product is compiled repeatedly unchanged: CI, self-host, rehearsal and re-runs.
- **Prerequisite:** first switch the store's writer to the C dumper. The digest binds the document, not the bytes, so that is safe. Without it, every cold compile pays about +17%.
- **Coupling and vocabulary:** it needs no State coupling. INFERRED: no Foundation vocabulary either, since the admitted resumable-stage contract (`l9.contract/semantic-compiler-resumable-stage@1`, [`semantic_compiler.yaml:70-114`](../../../../authority/admitted/semantic-compiler-foundation/semantics/semantic_compiler.yaml)) defines stage identity generically (`workflow_ref`, `stage_id`, `operation`, `subject_ref`). Product stages would be new stage ids in compiler code, with their own receipts.
- **Effect on A3 limitation L9:** none yet. L9 stays as recorded until that package lands.

## Limitations

| # | Limitation |
|---|---|
| L1 | The timing witness is a wall-clock median of 5 in one process. Its margin is about 25% on both fixtures; the structural witness (own compilation only, each object once) is the deterministic one. |
| L2 | The product-path saving in (3) is INFERRED from measured components. No product checkpoint store exists to measure end to end. |
| L3 | Checkpoints are still written with the pure-Python `yaml.safe_dump`. Switching to the C dumper is recommended in (3) and not done here, to keep this package to lookup cost. |
| L4 | The index is a per-store-root directory. A concurrent writer that crashes between an object and its marker leaves the store on the full-scan fallback, which is slower but still correct, until no unmarked object remains. |
