Brief-SHA256: a22469987707f3c09d10bd3615229a2687643fd91efaea3aff1083a51940e843
Brief-Kind: builder
Campaign: SCE-REL (CONSTELLATION-CONT)
Lane: C-W1 (r4, Claude lane; supersedes PEC r3)
CTO: session_013kCcgMFvzjZpM1hPMizSwq (CTO-COMPILER2)

# Lane C-W1: the compiler stops requiring workflow.calculus_ref (operator ruling: "Compiler over-reaches")

## Why
Witness finding W1: compiler main refuses the unmodified l9-state 354a177 witness at Stage 1 (validate_seed) with INVALID_SPEC, field `workflow.calculus_ref`, rule required. The requirement exists only in the compiler's vendored bundle `authority/admitted/semantic-compiler-foundation/semantics/workflow_spec.schema.yaml`. No ADMITTED Quantum-L9/.github revision has a WorkflowSpec schema: v3.55.0 (which has one) is an "ADDITIVE SUCCESSOR CANDIDATE (not admitted)"; only v3.48.0 is admitted (ADR-045, `575ed15e534530ae9f94af3b50fbdd37a12535dc`). The operator ruled the requirement an over-reach, and master ruling MR13 revived this lane (decision SCEREL-D4 below).

## Repositories
- Lane repository (push): Quantum-L9/l9-semantic-compiler-engine.
- Read-only: Quantum-L9/.github (authority checkout `$HOME/.l9/authority/.github`, at origin/main), and Quantum-L9/Cursor-Governance PR #1758 (`git fetch origin pull/1758/head`) for the prior PEC output.
- Never use PEC, `pec`, `make campaign` or any Program Execution runner.

## Input you must NOT trust
The PEC r3 output is input only, unverified: `docs/roadmap/end-session-briefs/session_013kCcgNLTd6NHTiHvCT2To6/handover/patches/C-W1.patch` (sha256 prefix 586cbd2a) and `handover/specs/C-W1.campaign-source.yaml` in Cursor-Governance #1758 head 843b6f37; also branch `campaign/state-witness-c-w1-r3` @07b3029 in the compiler repo. Re-derive every change yourself, read every hunk, keep only what you can justify against the target state below, and verify each blob. Do not import its `pec:` commit messages; write your own.

## Base and stacking
AUTHORITY-REPIN (another builder in this pool) moves the compiler's pin to `575ed15e` and merges BEFORE this lane. Start from fetched origin/main. As soon as the AUTHORITY-REPIN PR exists (branch `claude/sce-rel-authority-repin`; the CTO will send you its number and head as a GATE), merge that branch into yours (never rebase) and publish stacked on it with `PR_STACK=auto PR_REMEDIATE=0 make pr`. If it has already merged when you publish, merge origin/main instead and publish against main. Any witness or test pinned to an authority revision must name the repinned current revision `575ed15e`, never 95015fcb or 067fb47b.

## Target state
1. `workflow.calculus_ref` is optional in both the vendored bundle schema and the digest-bound packaged copy `src/l9_semantic_compiler/resources/workflow_spec.schema.yaml`; keep the two byte-consistent per whatever digest binding the repo enforces.
2. Absent: passes Stage 1 and is surfaced explicitly as not declared wherever the compiler reports the WorkflowSpec; never fabricate a value.
3. Present and resolving (`l9.workflow-calculus/global@1`): behaves exactly as today.
4. Present but unknown: refused with a typed failure naming the field and the rule `calculus_ref_must_resolve`. Blank: still refused.
5. Wheel-safe packaging: the workflow calculus the compiler resolves against is loaded with `importlib.resources` from the installed package, never via a `Path(__file__).parents[N]` walk into the source tree.
6. The bundle README records the operator ruling as the basis.
7. Tests: update the tests that encoded the retired requirement (never weaken an unrelated assertion); `tests/test_witness_state_unmodified.py` proves the unmodified 354a177 specimen builds birth-ready twice byte-identically; register new tests in `repo-test-fast` in `Repo.mk` as a SEPARATE commit.
8. Wheel proof (mandatory, the auditor repeats it): build the wheel, install it into a clean venv outside the checkout, and from the installed package run `product-lock` on a global@1 spec plus one compile that exercises calculus_ref resolution. Record commands and outputs in `docs/campaigns/SCE-REL/C-W1/REPORT.md`.

## Write paths
`authority/admitted/semantic-compiler-foundation/semantics/workflow_spec.schema.yaml`, `authority/admitted/semantic-compiler-foundation/README.md`, `src/l9_semantic_compiler/resources/workflow_spec.schema.yaml`, `src/l9_semantic_compiler/resources/workflow_calculus.yaml`, `src/l9_semantic_compiler/passes/validate.py`, `src/l9_semantic_compiler/product/compiler.py` (calculus loading and reporting only), `pyproject.toml` (package-data only, if required for the resource), `tests/test_workflow_spec_seed_schema.py`, `tests/test_witness_state_unmodified.py`, other `tests/**` only where a test encoded the retired requirement, `Repo.mk` (fast-list line only), `docs/campaigns/SCE-REL/C-W1/REPORT.md`, `docs/campaigns/SCE-REL/C-W1.spec.md`, `CHANGELOG.md` (one Unreleased entry).

## Non-goals
No `semantics.lock.yaml` or `authority/admitted/.github/**` change (AUTHORITY-REPIN owns those). No specimen edits under `tests/specimens/**`. No State repo edits (the State calculus_ref line is DROPPED per SCEREL-D4). No .github edits. No version bump.

## Validation
`python -m pytest` targeted: the two named tests, every test you touch, tests/test_product.py, tests/test_rehearse_product.py and `make repo-test-fast` if the gate allows it. Report the full suite as NOT RUN (gate) and give CI's result.

## SPEC
Spec file: docs/campaigns/SCE-REL/C-W1.spec.md (this brief verbatim, preceded by one first line `Brief-SHA256: <hex>` with the sha256 the CTO gives in your launch message).
Acceptance:
- A WorkflowSpec seed without `workflow.calculus_ref` passes Stage 1 and the compiled report marks it not declared.
- A seed with `calculus_ref: l9.workflow-calculus/global@1` compiles exactly as on origin/main.
- A seed with an unknown `calculus_ref` is refused with a typed failure naming `workflow.calculus_ref` and `calculus_ref_must_resolve`; a blank one is refused.
- The unmodified l9-state 354a177 specimen builds birth-ready twice byte-identically (tests/test_witness_state_unmodified.py).
- No `parents[` path walk remains in calculus loading; the installed wheel in a clean venv runs `product-lock` on a global@1 spec and a calculus-resolving compile successfully.

## PUBLISH
Scoped commits with explicit pathspecs. Then `python3 ops/autonomy/l4_local.py authorize-release` and, in a separate call, `PR_REMEDIATE=0 make pr` (with `PR_STACK=auto` when stacking on AUTHORITY-REPIN, per Base and stacking). Subscribe to the PR. When CI is green and threads are resolved, write `CTO-STATUS: ready-for-audit Quantum-L9/l9-semantic-compiler-engine#<n> <head sha>`; after the auditor's PASS at that head, `CTO-STATUS: ready-to-merge <pr> <head>` then `CTO-STATUS: idle`. Never merge.

## OPERATOR DECISIONS
OPERATOR DECISIONS (verbatim from decisions.json; binding on this lane; a superseded decision is omitted):
SCEREL-D2 [2026-12-09T01:38:04Z] Lane ownership split with B-SCE
  Answer: A — B-SCE keeps #150, C-W3, GOVCALLER, grants file, REHEARSAL-GATE-PIN; CTO-COMPILER2 takes AUTHORITY REPIN first and all new lanes; DEPLOCK parked on CG#1712; #148/#62 untouched; #63/#64 close after GOVCALLER
  Note: Master rulings R2-R5, 2026-12-09. Rebasing a B-SCE lane onto the repin is sequenced by the master on request.
SCEREL-D3 [2026-12-09T02:38:58Z] AUTHORITY-REPIN target: 067fb47b carries v3.49-v3.55 only as candidates (not admitted); only v3.48.0 admitted (ADR-045, 575ed15e)
  Answer: A — pin 575ed15e (admitted v3.48.0), pure relabel
  Note: Settled downstream by the campaign brief rule 'You consume admitted releases. You never admit or promote semantics.' Verified at .github 067fb47b and main 2dc0210: v3.49.0-v3.55.0 READMEs say ADDITIVE SUCCESSOR CANDIDATE (not admitted); v3.48.0 RELEASE_VALIDATION: 'the meaning of v3.49.0 and later is not admitted by ADR-045'. Rule: pin only to an admitted revision; a merged .github PR is not an admission.
SCEREL-D4 [2026-12-09T02:40:34Z] C-W1 after MR13: R1 premise false (v3.55.0 is a candidate)
  Answer: A — revive C-W1 r3: calculus_ref optional, resolve-when-present, wheel-safe packaged calculus; re-pin witness to 575ed15e; my lane via AUD-SCE-REL; merges after AUTHORITY-REPIN; State calculus_ref line dropped
  Note: Master ruling MR13 (session_013kCcgNDr1KiTYts5cxJ3p8, 2026-12-09), verified by master at .github main 2dc02100; operator's original W1 ruling 'Compiler over-reaches' governs. SCEREL-D3 endorsed. l9-state#8 parked. Revisit only if the operator admits v3.55.0.
  Supersedes: SCEREL-D1

## CTO ASSIGN CW1-R (RESUME adoption)
Quoted from the CTO's ASSIGN (session_013kCcgMFvzjZpM1hPMizSwq, 2026-12-09), which hands this unpublished branch (@ f17a8f114ee20e775e62320efc58c5beef383b20) to a new builder after the original one was archived:

> Steps:
> 1. Fetch the branch, then merge origin/main into it (never rebase). main now contains #151's Repo.mk line, so resolve the repo-test-fast conflict by keeping both lines in sorted order: `…projection_not_declared`, then `…unmodified`. Re-run the targeted tests, `make repo-test-fast` and the wheel proof (build, clean venv outside the checkout, product-lock a global@1 spec, plus a calculus-resolving compile). Record all of them in REPORT.md.
> 2. Do not publish yet unless #154 has merged. When I GATE you with #154's merge, merge origin/main again. Then add the C-W1 entry to `docs/release/v0.20.0/RELEASE-NOTES.md` and to CHANGELOG `## 0.20.0`, with no Unreleased section (SCEREL-D5 / MR14). Then publish against main: authorize-release, then in a separate call `PR_REMEDIATE=0 make pr`. No PR_OVERLAP waiver is needed or allowed (D9 supersedes D7).
> 3. Add a section "CTO ASSIGN CW1-R (RESUME adoption)" to the spec quoting these steps.
>
> Ready rule (SCEREL-D11): a SonarCloud cancel or failure caused by plan quota (l9-ci-core#472) is the named shared blocker. Every other check must be green, and your ready line quotes the ready-check refusal. .github stays read-only (D6), and no PEC.

Step 2 supersedes this spec's "Base and stacking" section (publish against main after #154 merges; no stacking) and its write path `CHANGELOG.md (one Unreleased entry)`: the C-W1 entry goes under `## 0.20.0` and into `docs/release/v0.20.0/RELEASE-NOTES.md`.
