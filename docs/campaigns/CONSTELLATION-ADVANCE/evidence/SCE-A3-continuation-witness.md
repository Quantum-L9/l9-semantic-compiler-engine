# SCE-A3: bounded continuation witness

- **Campaign:** CONSTELLATION-ADVANCE, master plan MC-M09 (approved MC-A23)
- **Lane:** SCE
- **Base:** main `4909a67c60849a25d9184a1c18e26a2ae084f103`, package `0.22.0`
- **Authority pin:** `Quantum-L9/.github@88f6f96c2c1d7b61d7be3ede05df603f2174110b`

**Question:** can interrupted compiler work resume independently of the session, account or provider that started it?

**Result label: qualified.** The witness is executed by the committed test `tests/test_sce_a3_continuation_witness.py`, 8 tests. It is not released, deployed or operationally demonstrated.

## What is witnessed, and what is not

**Witnessed.** The only continuation machinery the compiler actually executes is its own staged compilation:

- workflow `l9.workflow/semantic-compilation` (`src/l9_semantic_compiler/engine/stages.py:22-23`);
- content-addressed stage checkpoints with stage receipts under a durable `store_root` (`stages.py:88-105`, `:192-221`);
- reuse of `REUSABLE_STAGE_REFS`, P3-P10 (`stages.py:28-37`);
- the `recovery_frontier` report (`stages.py:711-772`).

**Not witnessed: product workflow continuation.** A product WorkflowSpec is validated and then carried as a raw payload (`l9.workflow-ir/v1`, `src/l9_semantic_compiler/product/compiler.py:3082-3086`). No runtime evaluator exists (`SCE-A2-workflow-continuation.md`). No step of a product workflow is resumed here, and none is simulated.

**Session model.** Each "session" is a fresh `SemanticCompiler` instance, which gets a fresh `attempt_identity` (`stages.py:307-309`). Only the durable store directory is shared. No in-memory state, environment variable, account or provider identity passes between sessions.

**Fixture.** `examples/semantic-spec.yaml` with one yaml and one json output. It is the smallest existing request (`tests/test_recovery.py:22-57`).

**Interruption.** The first session dies at P11 rendering. `_render_transactionally` raises `OSError`, after P3-P10 are checkpointed and before any output is written.

## Results

| # | Property | Test | Observed |
|---|---|---|---|
| 1 | Deterministic realization, identical digests twice | `test_realization_is_deterministic_across_independent_stores` | Two independent stores, same output root: every stage checkpoint digest, both output files and the compilation receipt digest are identical |
| 1b | Location independence of reusable evidence | `test_reusable_stages_do_not_depend_on_where_outputs_are_written` | P3-P10 digests are identical across output roots. Only P10.5-P16 bind the output root, by design |
| 2 | Interruption | `test_interruption_leaves_durable_checkpoints_and_no_partial_output` | No output file exists. The frontier is `deepest_reusable_stage_ref: P10.artifact_planning`, `authoritative_reuse_eligible: true`, `cache_grants_authority: false`. All eight P3-P10 checkpoints are durable |
| 3 | Restore from durable refs | `test_new_session_restores_from_durable_store_and_reaches_the_same_successor` | A new session with a new `attempt_identity` reuses exactly P3-P10 from the store |
| 4 | Reuse of valid evidence | same test | Reused checkpoint digests equal an uninterrupted baseline's. Stored history is byte-unchanged |
| 5 | Selective invalidation after one input change | `test_one_binding_change_invalidates_only_its_dependents` | Changing one binding (`json/v1`) reuses P3-P7 and recomputes P8-P10. `a.yaml` is unchanged, `b.json` changes |
| 6a | Refusal on corrupted evidence | `test_corrupted_evidence_is_refused` | A tampered checkpoint raises `InternalFailure` ("stage checkpoint … digest mismatch", `stages.py:125-154`) and is never consumed |
| 6b | Stale evidence | `test_stale_evidence_after_authority_change_is_not_consumed` | After an authority revision change, nothing is reused. Stale evidence is **skipped and recomputed, not refused** (limitation L4) |
| 6c | Missing evidence | `test_missing_evidence_restores_nothing_and_recomputes` | An empty store restores nothing (`stage_reuse_count: 0`) and the successor recomputes |
| 7 | Successor equivalence independent of the session | `test_new_session_restores_from_durable_store_and_reaches_the_same_successor` | The resumed session's outputs and compilation receipt digest equal the uninterrupted baseline's |

### The State subject (MC-M12: one realized subject for the coupled loop)

The State specimen `tests/specimens/l9-state-354a177` is prepared offline, exactly as `tests/test_harness_data_files.py` prepares it, and realized through `birth-closure`.

The product realization path has no stage checkpoint store, so on this path continuation is deterministic recomputation (limitation L9).

| # | Property | Test | Observed |
|---|---|---|---|
| S1 | Successor equivalence | `test_state_successor_session_reaches_a_byte_identical_closure` | Two independent sessions, each with its own copy and output directory, produce byte-identical `conformance/` trees: closure, conformance IR, fixture IR, suite and node artifact |
| S2 | Invalidation after one input change, with no stale evidence surviving | `test_state_one_input_change_moves_its_dependents_and_nothing_stale_survives` | One semantic input change (the fixture document declares `l9.fixture-ir/v2`) moves `fixture-ir.json` and `closure.json`, and both `fixture_ir_digest` and `product_manifest_closure_digest` change. No file of the new closure still contains the old product-closure digest |

## Named limitations

Each limitation names its semantic owner and the smallest candidate correction. Nothing here was changed. No defect was found that blocks an admitted capability, so `src/` is untouched.

| # | Limitation | Owner | Smallest candidate correction |
|---|---|---|---|
| L1 | Product workflows are not continued. WorkflowSpec is validated and carried raw; there is no step graph, gate, frontier or evaluator | Runtime, with a compiler lowering prerequisite | Define a lowering of WorkflowSpec steps into an executable IR consumed by a runtime evaluator. That is a new capability and needs admission. Not proposed here |
| L2 | P0-P2 and P10.5 onward always re-run, and P11 rendering is all-or-rollback, so it cannot resume part-way | Compiler (by design, `stages.py:26-27`) | None needed. Rendering is cheap and transactional |
| L3 | Reuse is keyed by `compilation_key`, which includes the outputs and the observation profile (`stages.py:329-341`). A successor with a different output set reuses nothing | Compiler | Key P3-P8 checkpoints on the semantic subject only. Not needed for this witness |
| L4 | Stale evidence is skipped and recomputed rather than refused. The calculus rule `stale_predecessor_evidence_must_not_be_consumed` is met, because nothing stale is consumed, but staleness is not surfaced as a refusal | `.github` vocabulary (whether "must not be consumed" means "refuse") | Have the `.github` workflow calculus state whether recomputation satisfies the rule |
| L5 | The authority revision of the compiler's own runs is a constructor string, compared by equality (`engine/compiler.py:590`, `stages.py:560`), not a resolved admitted revision | Compiler | Bind it to `_CANONICAL_AUTHORITY_REVISION`. This is part of the SCE-06 convergence |
| L6 | Resume is reachable only through the request document's `resume_profile`; there is no CLI flag (`cli.py:649`, `:690`) | Compiler | Add a `--resume-profile` CLI option. Not needed for the witness |
| L7 | The self-host proof uses its own `.l9/compiler/` store, which is not committed. A different machine restores only what it is given | Runtime / operations | Ship the store as a build artifact when cross-machine resume is wanted |
| L9 | The product realization path (`birth-closure`, `node-build`) has no stage checkpoint store or `resume_profile`. A State realization resumes by full deterministic recomputation, not by reusing completed product stages | Compiler | Route the product compile through the same `StageCheckpointSession` with product-stage receipts. That is a generic capability for any node, and it is not needed for correctness, which S1 shows |

## Run

`python -m pytest tests/test_sce_a3_continuation_witness.py`: 10 passed in 17.3 s. The State subject compiles the specimen three times, so the module is registered in `REPO_TEST_SLOW` with its expense, and it runs in `repo-test`. `tests/test_ci_selection_guard.py` and `tests/test_repo_test_fast_insertion_only.py` pass. ruff is clean.
