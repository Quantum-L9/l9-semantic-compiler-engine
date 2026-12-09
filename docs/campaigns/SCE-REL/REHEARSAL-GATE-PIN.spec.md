Brief-SHA256: f526a4eb41fd8655ab50f723c6e0dbe364131a5dcb5626352490e12de67e236d
Brief-Kind: builder
Campaign: SCE-REL (operator SPRINT, 2026-12-09)
Lane: REHEARSAL-GATE-PIN (Claude lane; adopted from B-SCE)
CTO: session_013kCcgMFvzjZpM1hPMizSwq (CTO-COMPILER2)

# Lane REHEARSAL-GATE-PIN: pin the rehearsal product_gate stage in both directions

## Why
A post-hoc audit of compiler commit 9294e4e ("fix(rehearsal): report pre-build product gate separately") recorded a coverage gap: no test pins the rehearsal `product_gate` stage in both directions. Both directions must be covered: the stage reports a passing product gate as passed, and a failing product gate as failed and separate from the build.

## Input you must NOT trust
Treat the earlier PEC work as unverified input. It lives in Quantum-L9/Cursor-Governance PR #1758 (fetch `pull/1758/head`):
- `docs/roadmap/end-session-briefs/session_013kCcgNLTd6NHTiHvCT2To6/handover/specs/REHEARSAL-GATE-PIN.campaign-source.yaml`
- `.../handover/patches/REHEARSAL-GATE-PIN.patch`

Re-derive every test yourself. Check it against `tools/rehearse_product.py` and the 9294e4e diff.

## Repositories
- Lane repository (push): Quantum-L9/l9-semantic-compiler-engine. Base: fetched origin/main.
- Never use PEC.
- Never write to .github (D6).

## SPEC
Spec file: docs/campaigns/SCE-REL/REHEARSAL-GATE-PIN.spec.md. Its content is this brief verbatim, preceded by one first line `Brief-SHA256: <hex>` with the sha256 the CTO sends you.
Acceptance:
- A test fails if the rehearsal stops reporting a passing pre-build product gate as its own passed stage.
- A test fails if a failing product gate is not reported as failed, separately from, and before, the build stage.
- Each new test is shown failing against a deliberately reverted 9294e4e behaviour (local proof, recorded in REPORT.md) and passing on main's code.
- The new tests are registered in `repo-test-fast` in `Repo.mk`, as a separate commit.
- Every check is green except the SonarCloud #472 quota failure (exempt under D11).

## Write paths
- `tests/test_rehearse_product*.py` (new or extended)
- `Repo.mk` (the fast-list line only)
- `docs/campaigns/SCE-REL/REHEARSAL-GATE-PIN.spec.md`
- `docs/campaigns/SCE-REL/REHEARSAL-GATE-PIN/REPORT.md`

## Non-goals
- No change to `tools/` or `src/`. If a test exposes a real defect, raise it as a CTO-QUESTION.
- No CHANGELOG change.

## PUBLISH
Make scoped commits. Then run `authorize-release` and, as a separate call, `PR_REMEDIATE=0 make pr` against main. Drive CI green. There is no audit and no merge (SPRINT, D13). Report `CTO-STATUS: published <pr> <head>`, then ready-to-merge, then idle.

## OPERATOR DECISIONS
(The binding decision ledger SCEREL-D2..D13 follows in the CTO's first message.)
