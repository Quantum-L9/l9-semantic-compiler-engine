Brief-SHA256: a06fc0be73e9da5c3c344a3a4371fd48a0656c397abfd903563e862a7bd38d53
Brief-Kind: builder
Campaign: SCE-REL (operator SPRINT, 2026-12-09)
Lane: TEST-COGEN-R2 (Claude lane; re-scope of closed PR #62, master ruling MR15)
CTO: session_013kCcgMFvzjZpM1hPMizSwq (CTO-COMPILER2)

# Lane TEST-COGEN-R2: traceable, law-grounded generated test suite (static and compile-time only)

## Why
Closed PR #62 (head 020c6304, branch kept) was a plan-only DevPack whose tasks are disposed on main by `docs/evidence/realization-gap-2026-12/E01-pr62-disposition.md`. This lane realizes the DevPack's measurable core: TASK-004 (traceable suite), TASK-005 (per-law assertion table), TASK-006 (derivation identity) and TASK-009 (law-grounded assertions). It works on the admitted pin 575ed15e and the subject `tests/specimens/l9-state-354a177`.

## Base and stacking
The admitted pin comes from AUTHORITY-REPIN #154 (branch `claude/sce-rel-authority-repin-r2`). Branch from `origin/claude/sce-rel-authority-repin-r2` and publish with `PR_STACK=auto PR_REMEDIATE=0 make pr`, stacked on #154. If #154 has merged when you publish, branch from main instead. Merge only, never rebase.

## Measure first
The D1 denominators for 354a177 are NOT RUN (per MR15). Before writing code, count:
- total rendered `test_*` in the 354a177 birth-closure suite,
- the `fixture_replay` laws in its `law_index`,
- the fixture-ir case ids.

Record these counts in REPORT.md. They are the baselines the acceptance criteria refer to.

## SPEC
Spec file: docs/campaigns/SCE-REL/TEST-COGEN-R2.spec.md (this brief verbatim, preceded by one first line `Brief-SHA256: <hex>` with the sha256 the CTO sends you).
Acceptance:
- Every rendered `test_*` in the 354a177 birth-closure suite carries a case id that resolves in `fixture-ir.json` (traced == total).
- The emitted per-law table covers each `fixture_replay` law in 354a177's `law_index` with an assertion or a typed disposition (D1_accounted = 1.0). D1_asserted is reported, not gated.
- Two runs give a byte-identical suite and table.
- The existing birth-closure and harness tests pass unchanged, with no skip or xfail added.
- The closure stays `candidate_authority_rehearsal`. Nothing claims a conformance pass or a mutant kill.

## Write paths
`src/l9_semantic_compiler/passes/pytest_suite.py`, `src/l9_semantic_compiler/passes/conformance_ir.py`, `src/l9_semantic_compiler/passes/fixture_lowering.py`, one new `tests/test_generated_suite_traceability.py`, its `Repo.mk` repo-test-fast line (separate commit), `docs/campaigns/SCE-REL/TEST-COGEN-R2.spec.md`, `docs/campaigns/SCE-REL/TEST-COGEN-R2/REPORT.md`. If a needed change falls outside these paths, raise a CTO-QUESTION.

## Non-goals
Out of scope:
- TASK-003/008/010 runtime replay
- D3 mutation
- .github or l9-conformance changes
- profile admission (W5)
- TASK-013 topology constraints
- CHANGELOG changes

Never use PEC.

## PUBLISH
1. Make scoped commits.
2. Run `authorize-release`, then in a separate call `PR_STACK=auto PR_REMEDIATE=0 make pr`.
3. Drive CI green. SonarCloud #472 is exempt (D11). There is no audit and no merge (SPRINT, D13).
4. Report `CTO-STATUS: published <pr> <head>`, then `ready-to-merge`, then `idle`.

## OPERATOR DECISIONS
(The binding decision ledger SCEREL-D2..D13 follows in the CTO's first message.)
