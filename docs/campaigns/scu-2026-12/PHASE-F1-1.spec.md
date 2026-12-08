# PHASE-F1-1 — Stage 8/12 gates block acceptance, not the build: specification

Campaign `scu-2026-12`, lane PHASE-F1-1, builder. This lane repairs PHASE-AUDIT finding F1-1,
"Stage 8/12 conformance compilation blocks the build"
([`PHASE-AUDIT-lifecycle-boundary.md`](PHASE-AUDIT-lifecycle-boundary.md), merged in #124).

**Base:** `main` at `fea45a6`.

## Defect

`compile_conformance_stages` (`src/l9_semantic_compiler/passes/conformance.py:116-136`) returns
`refused` when the lock pins the fixture-IR and conformance-IR schemas and the product declares
fixture cases. It then sets `fixture_ir_valid: false` and `conformance_ir_valid: false`.

`compile_product` merges both into `resolved_manifest_gate` (`product/compiler.py:2696-2700`).
`manifest_gate_failures` then refused `implementation-build` and `node-build` with
`product_build_unresolved`, `conformance_ir_valid`, `fixture_ir_valid` and
`manifest_unresolved_not_empty`. The build was refused for missing phase-3 apparatus.

## Master condition

Acceptance stays refused. This lane is the "proof gate too early" fix, not a relaxation:
- The build and realization proceed.
- `fixture_ir_valid` and `conformance_ir_valid` still block `final_conformance` and
  `product_admission`.
- `resolved` stays `false` while they fail.

## Acceptance criteria

1. With fixture lowering unavailable, `implementation-build` and `node-build` are no longer refused
   on `fixture_ir_valid` or `conformance_ir_valid`.
   - `tests/test_post_build_conformance_gates.py::test_node_build_proceeds_while_acceptance_stays_refused`:
     the State specimen with `STATE_RUNTIME` builds its ImplementationIR and its node.
   - `tests/test_conformance_stages.py::test_declared_fixtures_that_cannot_be_lowered_are_refused_and_gate_fails`:
     `implementation-build`.
2. The same case still yields `resolved: false`, and refusal at `final_conformance` and
   `product_admission` naming both gates. No acceptance assertion is weakened:
   - The original assertions of the updated test are kept unchanged: Stage 8 `refused` with its
     exact reason, `resolved is False`, and both gate entries in `unresolved`.
   - The test adds the refusal at the acceptance boundary:
     - `post_build_gate_failures(…, "final_conformance") == ["conformance_ir_valid", "fixture_ir_valid"]`;
     - `post_build_gate_failures(…, "product_admission")` equals both gates plus
       `manifest_not_resolved`.
3. Every other gate in `manifest_gate_failures` still refuses the build exactly as before. These
   tests cover it:
   - `test_any_other_failing_gate_still_refuses_the_build_as_before` (`repository_structure_realized`);
   - `test_an_unexplained_unresolved_entry_still_refuses_the_build`;
   - the unchanged `tests/test_build_stage_gate.py`, all 31 tests passing.
4. This spec states each gate's phase before and after the fix (below).

## Change

- **`passes/conformance.py:43-45`.** Adds `POST_BUILD_GATES = {fixture_ir_valid,
  conformance_ir_valid}`. The module docstring now says these gates keep the manifest unresolved and
  block final conformance and admission, but not the build. `compile_conformance_stages` is unchanged,
  and so is the manifest's `conformance.compilation` record.
- **`passes/implementation.py:286-293` `_deferred_entries`.** Returns the `unresolved` entries
  (`resolved_manifest_gate:<gate>`) that a failing post-build gate explains.
- **`passes/implementation.py:371-429` `manifest_gate_failures`.**
  - The post-build gates are excluded from the build refusal, and only their own entries are set
    aside. Any other unresolved entry still refuses with `product_build_unresolved` and
    `manifest_unresolved_not_empty`.
  - A `resolved: true` claim beside a failing post-build gate refuses as
    `product_build_resolved_contradiction`.
  - A manifest with stage-classified unknown records follows the same rule. Its post-build gate
    entries were already accounted for as failing gates.
- **`passes/implementation.py:432-457` `post_build_gate_failures(manifest, resolved, stage)`.**
  A new function: the refusals that stop a post-build stage.
  - `final_conformance`: every failing post-build gate.
  - `product_admission`: the admission rule, unchanged. Every failing gate is listed, plus
    `manifest_not_resolved` when `resolved` is false.
  - Any other stage is refused with `InvalidSpec`.
  - A missing gate refuses every post-build stage.
- `product/compiler.py` is unchanged. `resolved` is still `not failed_checks` over every gate,
  including both post-build gates.

## Gate phases before and after

Phase numbers follow the operator principle (2026-12-06):
1. selection;
2. lawful compilation and realization;
3. independent verification;
4. acceptance.

"Blocks" names the boundaries a failing gate refuses. Every failing gate keeps `resolved` false, so
every one blocks `product_admission` (phase 4), before and after.

| Gate (PHASE-AUDIT row) | Before | After |
|---|---|---|
| `fixture_ir_valid` (G33) | phase 2 gate: blocks `implementation-build`, `node-build`, `final_conformance`, `product_admission` | phase 3/4 gate: blocks `final_conformance`, `product_admission` only |
| `conformance_ir_valid` (G34) | phase 2 gate: blocks `implementation-build`, `node-build`, `final_conformance`, `product_admission` | phase 3/4 gate: blocks `final_conformance`, `product_admission` only |
| `unresolved_hard_semantic_gaps_empty` (G24) | phase 2: blocks the build unless stage-classified records explain every gap; always blocks admission | unchanged |
| The 31 other gate keys (G1–G23, G25–G32) | phase 1 or 2, as in PHASE-AUDIT: each blocks the build and admission | unchanged |

`post_build_gate_failures` names G1–G32 only under `product_admission`, the admission rule. Under
`final_conformance` it names only G33 and G34.

## Decisions (lane-local)

- **Both causes of a Stage 8/12 refusal are post-build.** `compile_conformance_stages` sets the two
  gates false either when lowering is unavailable or when the schema pins fail (for example
  `fixture_ir_schema:digest_mismatch`).
  - Both concern the conformance apparatus, so both are staged after the build.
  - The reason stays recorded in `conformance.compilation.fixtures.refusals`.
  - Admission still refuses either way.
- **No manifest or receipt bytes change.** The staging lives in the build predicate. The manifest
  keeps both gates `false`, both `unresolved` entries, and `resolved: false`. Committed self-host
  artifacts are byte-identical (`tests/test_selfhost.py`).
- **Test module name.** The new module is `tests/test_post_build_conformance_gates.py`. It sorts
  between `test_port_substitution.py` and `test_provider_compatibility.py` in `repo-test-fast`, a
  gap no open PR edits. A `test_scu_phase_*` name would share its `Repo.mk` gap with #126.
- **Name of the admission refusal for an unresolved manifest.** It is `manifest_not_resolved`, which
  is distinct from the build's `product_build_unresolved`.

## Verification

- Red on `main` (`fea45a6`). With the State specimen (`STATE_RUNTIME`) and pinned schemas,
  `manifest_gate_failures` returns
  `['product_build_unresolved', 'conformance_ir_valid', 'fixture_ir_valid', 'manifest_unresolved_not_empty']`.
  `implementation-build` raises `UnsatisfiedPrecondition` with those four.
- Green on this branch:
  - `tests/test_post_build_conformance_gates.py`: 10 passed.
  - `tests/test_conformance_stages.py`, `tests/test_build_stage_gate.py` and
    `tests/test_ci_selection_guard.py` pass.
  - `make repo-check` (ruff, ruff format, mypy) passes.
  - `make repo-test-fast`: 1811 passed, 3 skipped, 1 xfailed.
  - The slow modules nearest the change pass: `tests/test_implementation.py`,
    `tests/test_birth_closure.py` and `tests/test_product.py`, 223 tests.
- The new module is registered in `repo-test-fast` (`Repo.mk`), in sorted position.
- Full suite: NOT RUN (CI).

## Out of scope

- Lowering fixture cases against bound fixture-IR and conformance-IR schemas, which awaits the
  admitted schema bytes.
- Any change to `resolved`, the admission rule, or the manifest shape.
