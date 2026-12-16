# MIC-D-ENF — lane spec

Brief-SHA256: edfadeac23d1176cfa234342380ed7a4063a78ae3e1d2864fdf4b2d2c010309a

The digest is the sha256 of the brief as sent, which follows verbatim between the rules below.
The realization section after it is the builder's record.

---

Brief-Kind: builder

# MI-ACTIVATION-CLOSURE, builder C4, lane MIC-D-ENF (gap G-D: Stage 7 enforcement in resolution)

CTO: master session_0144YsS2LFjbsxeV43XGghwv. Brief authored by the SCE sub-CTO session_0144YsS2MugzBLYzUnZYQ6VD (source sha256 eac4691f…). Launched from the master because the classifier refused session creation in the sub-CTO's session. Campaign cg-drain-12-16, decisions DR1, DR3, DR5.

**The gap.** `product/compiler.py` computes `stage_verdicts` (~:2931) but derives `resolved` from `required_checks` only (~:2936). Make applicable mandatory stage outcomes control resolution and qualification, as the admitted semantics define them.

## REPOSITORIES
- Write (push): Quantum-L9/l9-semantic-compiler-engine (add_repo push, clone, register_repo_root).
- Read only: Quantum-L9/.github (only through the sanctioned org .github reader), Quantum-L9/l9-state, Quantum-L9/l9-conformance. Never draft, push, comment on or open anything in those three.

## LANE
Branch from compiler main d3b87e5, or the latest origin/main. Then:

1. Read the admitted semantics for which stages are applicable and mandatory: the compilation profile and stage-receipt schema the engine already admits. Do not invent a mandatory list.
2. A mandatory stage whose result is `fail` (for example a violated mandatory law at Stage 7) blocks `resolved` and qualification, and is named among the failures. `unknown` is never counted as pass: it is recorded as not qualified, with its unknown_reason.
3. **Decision Q-MIC1** (master session_0144YsS2LFjbsxeV43XGghwv, 2026-12-16; record it in the PR body as the decision):
   - a Stage 7 FAIL blocks `resolved`;
   - a mandatory Stage 7 UNKNOWN is recorded as not-qualified and leaves `resolved` unchanged;
   - unknown is never PASS, and it never fails every build while the binding is unadmitted.
4. Tests use synthetic stage verdicts; this lane owns the plumbing, not the encoder. Cover:
   - fail blocks;
   - unknown is not pass;
   - a non-mandatory stage does not block;
   - existing products' resolved results and manifest digests are unchanged unless the semantics require otherwise.

## SPEC
Spec file: docs/campaigns/MI-ACTIVATION-CLOSURE/lanes/MIC-D-ENF.md, carrying `Brief-SHA256:` of this brief.

Acceptance criteria:
- A mandatory applicable stage with result `fail`, a violated mandatory Stage 7 law included, blocks `resolved` and qualification and is named among the failures. Proven by a test.
- A mandatory Stage 7 `unknown` is recorded as not-qualified with its unknown_reason and leaves `resolved` unchanged. Proven by a test.
- `unknown` is never counted as pass anywhere in resolution or qualification. Proven by a test.
- A non-mandatory stage does not block. Existing products' resolved results and manifest digests are unchanged unless the admitted semantics require otherwise; any such change is quoted to its clause in the PR body.
- Merge class: ADMISSION-INDEPENDENT candidate (plumbing only, no unadmitted coordinate). Confirm or refute this in the PR.

## SCOPE
Write paths:
- `src/l9_semantic_compiler/product/compiler.py`: the resolution and qualification block after the `judge_product_build(` call. Do not change the call's arguments; C3 owns them.
- Verdict-classification helpers in `src/l9_semantic_compiler/product/stage_validation.py` or `engine/solver_profile.py`.
- `tests/**` for this lane.
- The spec file.

Non-goals: authority (C1), the encoder (C2) and registry wiring (C3). All three are parked until .github #418 is admitted (DR3).

## PUBLISH
`PR_REMEDIATE=1 make pr`, after `l4_local.py authorize-release`, as two separate tool calls. Subscribe to the PR, fix every failing check (fix-first: a red check is a defect to fix, never accepted), resolve the threads, then write `CTO-STATUS: ready-to-merge <pr> <head>`. Never merge. Never rebase or force-push; to catch up, merge main in.

## RULES
- Campaign MI-ACTIVATION-CLOSURE continues MI-ACTIVATION (docs/campaigns/MI-ACTIVATION/, #215, v0.23.0). It is not a new solver project.
- No new reasoning engine, no parallel solver registry, no competing LawIR and no ad-hoc solver selection. Validation-only authority. Founder-reserved admission is preserved.
- UNKNOWN is never PASS.
- No Docker or compose, workflow, deploy, release or C1-server change. Stage only paths you authored, with explicit pathspecs.
- Report with CTO-STATUS, CTO-QUESTION and CTO-BLOCKER lines. A compiler defect outside your lane is reported as a CTO-STATUS finding and not fixed in this PR. The confirmed G-C defect (registry_from_lock builds the registry without local_sat) is C3's.

---

## Realization (builder C4)

**Mandatory set.** Read from the admitted profile only: `compilation_profiles.yaml`
`profiles[id=l9.compilation/product-build@1].stages[*].validation.required`, carried on
`StageSolver.required` (`engine/solver_profile.py`). At the pinned bytes (blob 248b2bc7) every one of
the 15 stages is `required: true`. No list is kept in code.

**Blocking results.** `fail` and `invalid`. The profile commits a stage only `iff Receipt = PASS`
(`stage_rules.commit`) and `failed_stage_blocks_downstream_advancement: true`; `fail` and `invalid`
are the decided non-pass results of `l9.schema/compiler-stage-receipt@1`. `unknown` never blocks
and never qualifies.

**Decision Q-MIC1** (master session_0144YsS2LFjbsxeV43XGghwv, 2026-12-16):
- a Stage 7 FAIL blocks `resolved`;
- a mandatory Stage 7 UNKNOWN is recorded as not-qualified and leaves `resolved` unchanged;
- unknown is never PASS, and it never fails every build while the binding is unadmitted.

**Plumbing.**
- `stage_validation.resolve_stage_outcomes(profile, verdicts, failed_checks=)` returns a
  `StageResolution`: `blocking`, `newly_named`, `not_qualified` (stage, result, unknown_reason),
  `qualified`.
- `compile_product`: `resolved = not failed_checks and not stage_resolution.blocking`. A blocking
  stage that no failed gate check of the same build already names is added to the failures as
  `stage_verdict:<stage_id>` (manifest `unresolved` and `ProductBuild.unresolved`). A failure is
  named once: a gate-decided stage failure is already named by its `resolved_manifest_gate:<check>`.
- `ProductBuild.stage_qualification` carries the qualification record beside the build, never in
  the ProductManifest or its digest (the Lane A rule that verdicts are evidence beside the build).
- The mandatory set is read by `profile_from_lock` from the same pinned bytes as
  `registry_from_lock`, so the `judge_product_build(` call's arguments (C3's) are untouched.

**Existing products.** Today every gate-decided stage fails only when one of its gate checks fails,
Stage 11 fails only when `provider_bindings_admissible` (a gate check) is false, and Stages 8/12
fail only on `refused`, which adds gate checks. Stage 7 is `unknown` (`solver_unregistered`) in
every build. So no existing build changes `resolved`, and no manifest digest changes.

**Qualification of stages 14 and 15.** They are mandatory in the profile and not executed by
`compile_product` (`unknown`, `inputs_unresolved`), so `qualified` is false for every
`compile_product` build. That is the conservative reading (unknown is never pass); narrowing
applicability to the stages a build executes would need an admitted applicability clause.
