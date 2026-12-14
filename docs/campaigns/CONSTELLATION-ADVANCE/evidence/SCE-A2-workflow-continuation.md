# SCE-A2: qualification of workflow calculus, WorkflowSpec and recovery-frontier semantics

- **Campaign:** CONSTELLATION-ADVANCE, master plan MC-M09 (approved MC-A23)
- **Lane:** SCE
- **Scope:** read-only
- **Compiler:** `Quantum-L9/l9-semantic-compiler-engine@4909a67c60849a25d9184a1c18e26a2ae084f103` (`0.22.0`)
- **Authority checkout:** `Quantum-L9/.github@56e0bb2570e32f45c9df3828348212e1e48f4dcd`
- **Compiler authority pin:** `88f6f96c2c1d7b61d7be3ede05df603f2174110b`

**Question:** can interrupted work resume independently of session, account or provider? This record states, for seven continuation capabilities, how far the compiler goes: declared, validated, compiled, lowered, realized or actually executed. Two subjects are kept apart:

- **(A)** the compiler's own staged compilation;
- **(B)** product workflow semantics the compiler compiles.

**Result label: qualified (read-only).** Every line reference below was read at the revisions above. Where a reference was gathered by a read-only helper, the builder re-read it. The qualification of (A) rests on tests already on main at `4909a67c`: `tests/test_recovery.py` and `tests/test_incremental.py`. The SCE-A3 witness, `tests/test_sce_a3_continuation_witness.py` (10 tests), is **pending**. It is not on main; it is in Quantum-L9/l9-semantic-compiler-engine#203 at head `0331dd7f2033e453bce9a84890598e67684e8923`, which is held unmerged until CA9.

## Verdict

**Executed:**

- **(A)** The compiler's own compile runs restore durable stage checkpoints, verify predecessor stage receipts, invalidate changed dependencies and reuse P3-P10 across sessions. This is executed.
- **(B)** For product workflows, the compiler validates the WorkflowSpec and resolves its `calculus_ref`, then carries the spec as a raw payload.

**Not executed:**

- For product workflows, there is no lowering, no realization and no execution. **No runtime evaluator of a workflow calculus exists in this repository.**
- Nothing takes a WorkflowSpec or workflow IR plus state and advances it. The only "workflow" that runs is the compiler's own fixed pass list (`src/l9_semantic_compiler/engine/compiler.py` `_compile_impl`, from `:759`). That list is hard-coded and does not read any WorkflowSpec.
- No `run_workflow`, `advance`, scheduler, interpreter or executor exists under `src/`. The only `evaluate*` functions are unrelated: fixture assertions (`passes/fixture_ir.py:220`, `:232`, `:241`), `passes/provider_compatibility.py:120` and `passes/declared_selection.py:244`.

## Vocabulary

The packaged `src/l9_semantic_compiler/resources/workflow_calculus.yaml` and `resources/workflow_spec.schema.yaml` are byte-identical (`cmp`) to `semantics/workflow_calculus.yaml` and `semantics/workflow_spec.schema.yaml` in `.github@56e0bb25`. The calculus declares:

- `recovery_frontier`: "Deepest workflow point whose required prior evidence remains current for a declared continuation contract" (`workflow_calculus.yaml:38-39`);
- the `composition.graph` rule: a step executes only when every required dependency is satisfied (`:43-44`);
- `currentness`: `material_input_change: invalidate_affected_transitive_dependents`, `profile_change`, `governing_authority_change: reevaluate_affected_steps`, `historical_results_are_immutable` (`:45-49`);
- `recovery.generic_rules`: completed history is not rewritten; continuation requires current predecessor evidence; stale predecessor evidence must not be consumed; the frontier is evidence-derived and creates no authority (`:50-55`).

The WorkflowSpec schema requires a `recovery` block (`workflow_spec.schema.yaml:20`) but types it only as `type: object` (`:66-67`). It defines no structure for frontiers, obligations or continuation.

## (B) Product workflow semantics

| # | Capability | Level reached | Evidence |
|---|---|---|---|
| 1 | Restore durable state | **Declared only** | The `recovery` block is required but never read (`workflow_spec.schema.yaml:20`, `:66-67`) |
| 2 | Resolve authority | **Validated** | `calculus_ref` must equal the packaged calculus `artifact_id` (`passes/validate.py:402`); required and non-blank fields are checked (`validate.py:339-364`, `:367-416`) |
| 3 | Retrieve current predecessor evidence | **Declared only** | `workflow_calculus.yaml:52-54` |
| 4 | Identify satisfied obligations | **Not present** | Only material Unknowns are listed (`product/compiler.py:2556-2561`); there is no obligation model for workflow steps |
| 5 | Identify invalidated dependencies | **Declared only** | `workflow_calculus.yaml:45-48` |
| 6 | Compute the remaining frontier | **Declared only** | `workflow_calculus.yaml:38-39` |
| 7 | Continue without repeating unaffected steps | **Declared only** | `workflow_calculus.yaml:43-44`, `:50-55` |

**What "compiled" means for (B).** The spec is wrapped as `{"schema": "l9.workflow-ir/v1", "source_digest", "payload": <spec>}` (`product/compiler.py:3082-3086`) and emitted as `workflow-spec.ir.yaml` (`product/compiler.py:4441`). Pass ordinals must be monotonic (`validate.py:464-468`). Nothing outside `product/compiler.py` reads the workflow IR. There is no step graph, gate or frontier in it, and nothing lowers it into a target artifact.

## (A) The compiler's own staged compilation

The workflow is `l9.workflow/semantic-compilation` (`engine/stages.py:22-23`). It is enabled through `CompilationRequest.resume_profile` (`engine/compiler.py:121-136`).

| # | Capability | Level reached | Evidence |
|---|---|---|---|
| 1 | Restore durable state | **Executed** | `StageCheckpointStore.load_all` verifies each checkpoint's digest, payload digest and receipt binding (`stages.py:107-156`); `try_reuse` (`stages.py:615-651`) |
| 2 | Resolve authority | **Executed, weakly** | P2 `resolve_dependency_set` (`passes/resolve.py:292`); the run's `authority_revision` is a constructor string (`compiler.py:590`) compared by equality (`stages.py:558-562`), not a resolved admitted revision |
| 3 | Retrieve current predecessor evidence | **Executed** | Stage receipts chain to the predecessor receipt digest (`stages.py:600-605`); receipts are emitted at `stages.py:358-429` |
| 4 | Identify satisfied obligations | **Partial** | A stage counts as satisfied when a valid pass receipt matches its inputs (`stages.py:543-613`); there is no obligation model beyond stages |
| 5 | Identify invalidated dependencies | **Executed** | `_changed_dependencies` (`engine/incremental.py:116-127`) and invalidation reasons (`incremental.py:130-213`); reuse requires matching input digest, closure, profile, subject, authority revision and compiler version (`stages.py:543-613`) |
| 6 | Compute the remaining frontier | **Executed, reported only** | `report()["recovery_frontier"]` (`stages.py:711-772`), attached to failures (`compiler.py:752-756`). Reuse does not start from the frontier: each stage is looked up separately |
| 7 | Continue without repeating unaffected steps | **Executed, partially** | P3-P10 are reused (`REUSABLE_STAGE_REFS`, `stages.py:28-37`); P10.5 no-change planning (`compiler.py:1146-1160`); render touches only affected outputs (`_render_transactionally`, `compiler.py:477-580`). P0-P2 and P10.5 onward always run (`stages.py:26-27`) |

Existing tests that execute (A):

- `tests/test_recovery.py:155` (identical reuse), `:178` (dependency invalidation), `:245`/`:266` (tampering refused), `:291` (authority change), `:319-350` (frontier on failure), `:418` (binding change, selective invalidation);
- `tests/test_incremental.py:109`, `:136`, `:198`;
- pending: the SCE-A3 witness in #203 at head `0331dd7f2033e453bce9a84890598e67684e8923` (not on main).

## Named limitations

| # | Limitation | Semantic owner | Smallest candidate correction |
|---|---|---|---|
| L1 | No runtime evaluator: product WorkflowSpec continuation (capabilities 1 and 3-7 in (B)) is declared only | Runtime, with compiler lowering as a prerequisite | Define a lowering of WorkflowSpec steps, gates and the frontier into an executable IR for a runtime evaluator. That is a new capability requiring admission, so it is not proposed as a compiler change here |
| L2 | The WorkflowSpec `recovery` block has no schema structure (`workflow_spec.schema.yaml:66-67`) | `.github` vocabulary | Give `recovery` a typed continuation contract: frontier declaration, required predecessor evidence and currentness keys |
| L3 | The workflow IR is a raw payload copy (`product/compiler.py:3082-3086`) | Compiler | Only meaningful after L2. Until then, carrying the payload is the honest representation |
| L4 | Stale evidence is skipped and recomputed, not refused (`incremental.py:144-145`, `stages.py:638-639`). Nothing stale is consumed | `.github` vocabulary | State in the calculus whether recomputation satisfies `stale_predecessor_evidence_must_not_be_consumed` |
| L5 | The authority revision of compiler runs is a constructor string, not the resolved admitted pin (`compiler.py:590`) | Compiler | Bind it to `_CANONICAL_AUTHORITY_REVISION` (SCE-06 convergence) |
| L6 | Resume has no CLI flag; it is reachable only through the request document (`cli.py:649`, `:690`) | Compiler | A `--resume-profile` option |
| L7 | Stale code: `product/compiler.py:3087-3092` and the docstring at `validate.py:389-398` describe an optional `calculus_ref`. The admitted schema requires it (`workflow_spec.schema.yaml:37`), and `tests/test_workflow_spec_seed_schema.py:70` confirms the refusal | Compiler | Remove the unreachable `not_declared` branch and correct the docstring |
| L8 | P11 rendering is all-or-rollback and cannot resume part-way | Compiler (by design) | None needed |

## Labels

| Item | Label |
|---|---|
| (A) staged recovery | **implemented** and **qualified** (`tests/test_recovery.py`, `tests/test_incremental.py` on main; the SCE-A3 witness is pending in #203); **released** in v0.22.0 (tag at `a44887207b2aa2b7b27acfd88984f68a23fc82c4`); **not deployed**; **not operationally demonstrated** outside tests |
| (B) product workflow continuation | **not implemented** beyond validation and payload carriage |
