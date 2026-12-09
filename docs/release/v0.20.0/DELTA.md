# DELTA — v0.20.0

First-parent commits from `08e7f3422d4ab6a21e56cec21bea1d61cf84b325` (exclusive) through `9294e4ef50621e922fb3d68335c1f9d36a004a0a` (inclusive): 36 commits, listed newest first. Every fact below was re-derived from git output (`git log --first-parent`, `git show --stat`, `git rev-parse`, `git describe`).

Commit `9294e4ef50621e922fb3d68335c1f9d36a004a0a` is recorded with `PR none`: it was pushed directly to `main`.

## Tag state

- `git rev-parse HEAD` → `9294e4ef50621e922fb3d68335c1f9d36a004a0a`
- `git rev-parse 08e7f3422d4ab6a21e56cec21bea1d61cf84b325` → `08e7f3422d4ab6a21e56cec21bea1d61cf84b325` (range base, exclusive)
- `git rev-parse v0.19.0` → `9294e4ef50621e922fb3d68335c1f9d36a004a0a`
- `git describe --tags HEAD` → `v0.19.0`
- `git describe --tags 9294e4ef50621e922fb3d68335c1f9d36a004a0a` → `v0.19.0`
- `git describe --tags 08e7f3422d4ab6a21e56cec21bea1d61cf84b325` → fails: "No tags can describe" (exit 128)
- `git log --first-parent 08e7f342..9294e4e` → 36 commits (this range)

## Commits (newest first)

| # | Commit | Class | Subject | PR |
|---|---|---|---|---|
| 1 | `9294e4ef50621e922fb3d68335c1f9d36a004a0a` | behavior-admitted | fix(rehearsal): report pre-build product gate separately | none |
| 2 | `5fdd66d71675faf9e006db6ac09a014b334fdcfd` | docs-record | docs(scu-2026-12): CAND-EVIDENCE — candidate receipts CAND-C2 and CAND-F02 committed for independent audit | #146 |
| 3 | `736e17e63f5f233a30334c030045e3131aca51fd` | behavior-candidate-gated | W2-RG06: consume RepositorySpec projection_compilation behind a pending-admission gate; no node binding for a non-node product | #145 |
| 4 | `e689e6dafd029971d477399bc37f1b2fb1f4e8c0` | behavior-candidate-gated | feat(projection): SCU P3 — F1 successors consume reference_closure, independently checked; pinned to the v3.49.0 CANDIDATE (.github#315) | #126 |
| 5 | `a343e8e8b91a848b2041f787285edc68a0692d99` | receipt-semantics | W2-3: repository_structure_realized requires realization evidence (post-build gate, ruling c2) | #144 |
| 6 | `9bf65da8b44d001f8b9dc9d4e2e85983a7ced909` | docs-record | docs(scu-2026-12): W2-8 — Cog W2 measurement report with pinned compiler runs | #143 |
| 7 | `a162e9e8a1090c8baccef8a19a1d6d72068f68b1` | behavior-candidate-gated | feat(scu-2026-12): W2-RG02 — dependency-package binding selection behind the pending-admission candidate route | #142 |
| 8 | `9ce57a2358093005c1e7990bacf6aae9a32006ef` | build-test | fix(scu-2026-12): W2-U01 — product_ref equals the bound topology's product.id | #141 |
| 9 | `c74df1943119012e952277b23846273ed878dbaf` | docs-record | docs(scu-2026-12): W2-1c — label B05 and B02(d) INTERIM; record Foundation routing of UG-1..UG-4 | #140 |
| 10 | `c91dc78260fe16e66481b1558109604e0d8c8ff7` | behavior-admitted | W2-RG08: declared witnesses lowered to fixture cases; local-call pytest driver | #139 |
| 11 | `0217ba4d38cdeba53864335606831aaa5a6858b6` | behavior-candidate-gated | feat(scu-2026-12): IMPL-IR-V2 — candidate l9.implementation-ir/v2 behind a pending-admission gate (bound to .github#316 @ 26b0ba5c) | #138 |
| 12 | `d7252272266a22fe7141efe64d75cef543156928` | behavior-admitted | feat(scu-2026-12): W2-RG03 — generic Python distribution plan through the admitted pyproject binding | #135 |
| 13 | `2b646c41df67ddb25bbe8af1cc5bb25bf31d0641` | docs-record | docs(scu-2026-12): W2-1 — U-05/U-06 architecturally resolved (Foundation candidate in preparation, not admitted); ownership split and guardrails | #137 |
| 14 | `5283faae8e6a8a7091c8e34df5800a8cf661a677` | docs-record | W2-2: realization-hierarchy census for Cog W2 (compiler-first, D18 = B) | #133 |
| 15 | `081c9739d9155c81f179b321967a392fdbe1eb51` | behavior-admitted | feat(scu-2026-12): W2-RG0405 — non-node architecture file (RG-04) and product-neutral CLAUDE.md (RG-05) | #134 |
| 16 | `271b8a23c75b7abbc01b2d31297f6453d16d9667` | docs-record | docs(scu-2026-12): W2-1 — mission-demand behavior-contract closure | #131 |
| 17 | `ba84894fe54efe2e62f0a725f5fdac6e0249476b` | behavior-candidate-gated | feat(scu-2026-12): D22W-MAP — typed additional_properties value descriptor in candidate-v2 | #136 |
| 18 | `68315327f371d78cdc34dd5559c9aae4f7ac31ed` | docs-record | docs(scu-2026-12): W2-0 — Cog W2 dependency-closure census | #132 |
| 19 | `289ef2366a7401459b5bb95fea433f3991310664` | docs-record | docs(scu-2026-12): W2-RESOLVE — Cog W2 unknowns record, owner decisions, named dependencies | #130 |
| 20 | `2084aac547bfb3b2997e887eb54cae6e8080ade4` | receipt-semantics | fix(scu-2026-12): PHASE-F2 — receipts claim only what the producer witnessed (PHASE-AUDIT F2-1..F2-4) | #129 |
| 21 | `40a60d0ebfd15b078f171bdb4befd8404aeb7082` | docs-record | F04: close the realization-gap campaign with dispositions, counts and five verdicts | #125 |
| 22 | `09d1c372f03850d60443cec2c6399961e904d81f` | receipt-semantics | fix(scu-2026-12): PHASE-F1-1 — Stage 8/12 gates block acceptance, not the build | #128 |
| 23 | `5b59a663f6d5e726140bf2e7ce8b7d180e190ae2` | behavior-candidate-gated | fix(scu-2026-12): PHASE-F1-2 — named gate for the pending-admission closure operation | #127 |
| 24 | `fea45a69824713bb61d6c542436146b21f283752` | docs-record | docs(scu-2026-12): PHASE-AUDIT — compiler checks against the lifecycle boundary | #124 |
| 25 | `064cbf9e79e5fb0f6759abe520441228d7a184af` | behavior-admitted | feat(sce-gdr-01/E3): generic templated-text target and pinned opaque-asset passthrough | #123 |
| 26 | `daf7ad755d717a70babe75f89ee02b2190f2cd42` | receipt-semantics | fix(sce-gdr-01/GDR-E1): a missing declaration input is a typed refusal (F2) | #122 |
| 27 | `9cd1739afd0cb69e89734acaa583a2f4fb4dcd52` | docs-record | docs(sce-gdr-01): W1 baseline, authority closure and W2/W3 failure map | #121 |
| 28 | `094faae5bb39f28839d1c52c03d79e3135092e66` | behavior-candidate-gated | feat(projection): SCU P2 computed membership closure as the F1 candidate reference_closure operation | #117 |
| 29 | `91e1d79c75dd3eecbd70f072ce3491062e12d8f6` | behavior-candidate-gated | feat(scu-2026-12/A4): resolve derived port obligations against existing qualified bindings | #120 |
| 30 | `bdebb041aa1abfbe3db8a58e65e169d7dd502c95` | build-test | build(Repo.mk): repo-test-fast admits modules by pure line insertion (scu-2026-12/R2) | #119 |
| 31 | `9208b98626e2bd79a8d4b8d4b30d575545e93916` | behavior-candidate-gated | feat(scu-2026-12/A3): derive pending-admission port_obligation_ir from selected patterns | #118 |
| 32 | `1db2ac44240a311a9ee1df7ed3a8e3b172a2f0a5` | docs-record | docs(scu-2026-12): A0 pattern realization census | #112 |
| 33 | `4b14517fabb2787b1f6ae45f8053614da6bc82c9` | docs-record | docs(scu-2026-12): P1 selector/schema membership dependency census | #114 |
| 34 | `5ad6ec6fbf5dca671a3ad5a7cdada5f9794fbaba` | build-test | build(Repo.mk): list repo-test-fast modules one per line (scu-2026-12/R1) | #116 |
| 35 | `42d2f107fac8b05fdc3c8994206f4d338a62f7a1` | docs-record | docs(scu-2026-12/A5): comparative witness census for pattern-to-port derivation | #113 |
| 36 | `2b9ea51aa2d406d7209f5466e5cf454e13ffc130` | build-test | test(scu-p0): witness the auditor-admission membership regression | #115 |

## Class vocabulary

- `behavior-admitted` — changes compiler behaviour or output under admitted authority.
- `behavior-candidate-gated` — new behaviour reachable only through a pending-admission / candidate gate.
- `receipt-semantics` — changes what a receipt, gate or refusal claims or blocks.
- `build-test` — build wiring or tests only.
- `docs-record` — documentation, census or campaign records only.

## Class counts

| Class | Count |
|---|---|
| behavior-admitted | 5 |
| behavior-candidate-gated | 9 |
| receipt-semantics | 4 |
| build-test | 4 |
| docs-record | 14 |
| Total | 36 |

## Class justification (non-docs-record commits)

- `9294e4ef50621e922fb3d68335c1f9d36a004a0a` (behavior-admitted): `src/l9_semantic_compiler/product/rehearsal.py` separates the pre-build product gate from the post-build realization gate in the rehearsal stage summary.
- `736e17e63f5f233a30334c030045e3131aca51fd` (behavior-candidate-gated): `src/l9_semantic_compiler/passes/repository_projection.py` (with `cli.py`, `node_birth.py`, `node_docs.py`, `product/compiler.py`) consumes RepositorySpec projection_compilation only behind the pending-admission gate.
- `e689e6dafd029971d477399bc37f1b2fb1f4e8c0` (behavior-candidate-gated): `src/l9_semantic_compiler/passes/projection.py` (with `schema_candidate_synthesis.py`, `schema_synthesis_binding.py`) gates F1-successor reference_closure behind `MEMBERSHIP_CLOSURE_ADMISSION`, which is None while pending.
- `a343e8e8b91a848b2041f787285edc68a0692d99` (receipt-semantics): `src/l9_semantic_compiler/product/compiler.py` (with `conformance.py`, `validate.py`, `birth_ready.py`, `rehearsal.py`, `selfhost/reconcile.py`) makes `repository_structure_realized` a post-build gate whose resolved=false blocks final_conformance and admission rather than the build.
- `a162e9e8a1090c8baccef8a19a1d6d72068f68b1` (behavior-candidate-gated): `src/l9_semantic_compiler/passes/declared_selection.py` (with `implementation.py`, `product/compiler.py`) evaluates dependency-package binding selection only behind the pending-admission candidate route.
- `9ce57a2358093005c1e7990bacf6aae9a32006ef` (build-test): `tests/test_repository_spec_product_ref.py` (with `tests/test_nonnode_architecture_spec.py` and `Repo.mk`) verifies product_ref equals product.id for every vendored RepositorySpec; no compiler source changed.
- `c91dc78260fe16e66481b1558109604e0d8c8ff7` (behavior-admitted): `src/l9_semantic_compiler/passes/fixture_lowering.py` and `pytest_suite.py` lower declared witnesses to fixture cases and render the local-call pytest driver.
- `0217ba4d38cdeba53864335606831aaa5a6858b6` (behavior-candidate-gated): `src/l9_semantic_compiler/product/compiler.py` (with `cli.py`, `implementation.py`) emits l9.implementation-ir/v2 only behind the implementation-ir-v2 pending-admission gate.
- `d7252272266a22fe7141efe64d75cef543156928` (behavior-admitted): `src/l9_semantic_compiler/passes/distribution_plan.py` (with `product/compiler.py`) lowers a generic Python distribution plan through the admitted pyproject binding.
- `081c9739d9155c81f179b321967a392fdbe1eb51` (behavior-admitted): `src/l9_semantic_compiler/passes/node_birth.py` (with `engine/compiler.py`, `product/compiler.py`, `resources/bindings.yaml`) emits the non-node architecture file and product-neutral CLAUDE.md for non-node products.
- `ba84894fe54efe2e62f0a725f5fdac6e0249476b` (behavior-candidate-gated): `src/l9_semantic_compiler/passes/schema_candidate_v2.py` adds the typed additional_properties value descriptor in the candidate-v2 schema dialect.
- `2084aac547bfb3b2997e887eb54cae6e8080ade4` (receipt-semantics): `src/l9_semantic_compiler/engine/compiler.py` (with `incremental.py`, `obligation_binding_satisfaction.py`) makes receipts claim DECLARED rather than SATISFIED and record producer-derived reference_source and verification_mode.
- `09d1c372f03850d60443cec2c6399961e904d81f` (receipt-semantics): `src/l9_semantic_compiler/passes/conformance.py` and `implementation.py` move the Stage 8/12 gates to POST_BUILD_GATES so they block final_conformance and admission, not the build.
- `5b59a663f6d5e726140bf2e7ce8b7d180e190ae2` (behavior-candidate-gated): `src/l9_semantic_compiler/passes/projection.py` (with `cli.py`) exposes reference_closure only through the named membership-closure pending-admission gate.
- `064cbf9e79e5fb0f6759abe520441228d7a184af` (behavior-admitted): `src/l9_semantic_compiler/passes/templated_text.py` (with `engine/compiler.py`, `lower.py`, `render.py`, `structural.py`) adds generic templated-text and opaque-asset targets on the admitted compile path.
- `daf7ad755d717a70babe75f89ee02b2190f2cd42` (receipt-semantics): `src/l9_semantic_compiler/product/compiler.py` (with `cli.py`) turns a missing declaration input into a typed UNSATISFIED_PRECONDITION refusal instead of an untyped traceback.
- `094faae5bb39f28839d1c52c03d79e3135092e66` (behavior-candidate-gated): `src/l9_semantic_compiler/passes/projection.py` (with `engine/schema_grammar_projection.py`, `schema_candidate_synthesis.py`, `schema_synthesis_binding.py`) computes membership closure only behind the pending-admission switch.
- `91e1d79c75dd3eecbd70f072ce3491062e12d8f6` (behavior-candidate-gated): `src/l9_semantic_compiler/passes/obligation_binding_satisfaction.py` (with `cli.py`) resolves derived port obligations only behind the A3 pending-admission gate.
- `bdebb041aa1abfbe3db8a58e65e169d7dd502c95` (build-test): `Repo.mk` and `tests/test_repo_test_fast_insertion_only.py` sort the repo-test-fast module list for single-line insertion; no compiler source changed.
- `9208b98626e2bd79a8d4b8d4b30d575545e93916` (behavior-candidate-gated): `src/l9_semantic_compiler/passes/pattern_port_obligations.py` (with `cli.py`) derives pattern-to-port obligations only behind the pending-admission gate.
- `5ad6ec6fbf5dca671a3ad5a7cdada5f9794fbaba` (build-test): `Repo.mk` lists repo-test-fast modules one per line; build wiring only, no compiler source changed.
- `2b9ea51aa2d406d7209f5466e5cf454e13ffc130` (build-test): `tests/test_scu_p0_auditor_admission_witness.py` (with `tests/fixtures/scu_2026_12/auditor_admission/` and `Repo.mk`) witnesses the auditor-admission membership regression; no compiler source changed.
