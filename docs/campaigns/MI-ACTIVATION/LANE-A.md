# MI-ACTIVATION Lane A — compiler activation I0

Campaign MI-ACTIVATION, Lane A (A1–A4 + Stage 7 seam). Base `origin/main` @ `1e332de5`.
Authority read: `Quantum-L9/.github` @ `56e0bb25` (read-only); the engine's admitted revision is
`88f6f96c` (`semantics.lock.yaml`). Coding-agent projection `l9.projection/coding-agent-execution@1`,
bundle `acbd296b0714`, ADMITTED_AND_CURRENT.

## Objective

Per-stage validation identity comes from the admitted profile; every stage receipt carries a
truthful verdict and the solver/constraint identity it was judged by; Stage 11 runs provider
compatibility. A formal solver can later bind to Stage 7 (`logic-sat/v1`) without new nouns.

## What changed (observed)

| Item | Where | Change |
|---|---|---|
| A1 resolver | `src/l9_semantic_compiler/engine/solver_profile.py` | `resolve_solver_profile` projects `l9.compilation/product-build@1` into 15 `StageSolver`s; refuses a solver the catalog does not register for that stage, a missing global rule, or a non-profile selection source. `load_pinned_catalogs` reads both catalogs only from lock-bound bytes matching compiler pins (blob, sha256, semantic digest) at `88f6f96c`. |
| A1 registry | same | `SolverRegistry.register` accepts only ids the profile projects (`compiler_must_not_select_solver_ad_hoc`); `judge` runs the validator under the stage's own solver or returns `unknown`/`solver_unregistered`. |
| A2 verdicts | same; `engine/stages.py` | `StageVerdict.result` ∈ {pass, fail, invalid, unknown} (compiler-stage receipt enum). Receipts gain `validation` with `validator_or_solver_ref`, `_version`, `validation_profile_or_ruleset_digest`, `applicable_constraint_refs`, `unknown_reason`, `evidence`. `"result": "pass"` literal removed; reuse requires `receipt_is_genuine_pass`. Non-pass checkpoints get `reuse_blocker: stage_result_not_pass`. |
| A4 / Stage 4, 11, 7 | `src/l9_semantic_compiler/product/stage_validation.py` | Groups `resolved_manifest_gate` checks under the 15 stages. Stage 4 = `unknown`/`inputs_unresolved` (no closure solved). Stage 11 = `provider_compatibility.evaluate` when all inputs are present, else `unknown`/`inputs_unresolved` naming BLK-1; independence false = `fail`. Stage 7 has no registered validator → `unknown`/`solver_unregistered` naming `logic-sat/v1`. |
| Wiring | `product/compiler.py` | `ProductBuild.stage_verdicts` (15 verdicts, `compare=False`). Not written into the ProductManifest. |
| A3 | `tests/test_mi_activation_lane_a.py` | Pins `python_node.TRANSPORT_TECHNOLOGY` to the admitted mirror's `python-gate-node@1` token. |

## Decisions (lane-local, recorded)

1. **Unknown vocabulary.** The brief's "unavailable"/"unresolved" are emitted as `result: unknown` plus
   `unknown_reason` (`solver_unregistered`, `inputs_unresolved`, `profile_unresolved`,
   `stage_not_in_profile`). Reason: `compiler_stage_receipt.schema.yaml` `result` enum and
   `error_taxonomy.yaml` `result_domains.validation`; `solver_catalog.yaml`
   `result_is_in_validation_result_domain`, `unknown_is_not_pass`.
2. **Engine passes (P0–P15).** They run under `l9.workflow/semantic-compilation` with profiles that are
   not entries of `compilation_profiles.yaml`, so no solver is projected and none is named
   (`validator_or_solver_ref: null`). Their result is computed from the pass's own mechanical checks
   (which raise on failure) and the verified output digest; the basis is recorded as
   `compiler_operation_checks`. Raised to the CTO (CTO-QUESTION 4).
3. **No manifest change.** Verdicts are evidence beside the build; `resolved_manifest_gate`,
   `resolved`, `unresolved` and the manifest digest are unchanged, so nothing State consumes changes.
   Replacing the `provider_bindings_admissible` gate entry is raised to the CTO (CTO-QUESTION 5).
4. **Catalog admission pending.** The two catalogs are not yet in `semantics.lock.yaml`, so in the
   repository today `registry_from_lock` is unresolved and every product-build stage verdict is
   `unknown`/`profile_unresolved` — honest, and inert for State. Once the lock carries them
   (CTO-QUESTION 2), the same code resolves.

## Output changes

- Engine stage receipts (local checkpoint store `.l9/compiler/stages`): new `validation` block, so
  receipt and checkpoint digests change. Pre-I0 receipts lack it and are no longer reused (the stage
  recomputes). Honesty change; no compiled artifact digest changes.
- ProductManifest and compiled artifacts: unchanged.

## Out of scope

No Z3 or other solver dependency; no reasoning-plane import; no edits to `semantics.lock.yaml`,
`authority/admitted/**`, `.l9/**`, workflows or dependencies; no Foundation edits.
