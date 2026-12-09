# CTO lane: l9-semantic-compiler-engine, SCE-REL, without PEC

Campaign CONSTELLATION-CONT. Master CTO: session_013kCcgNDr1KiTYts5cxJ3p8. Repo: Quantum-L9/l9-semantic-compiler-engine.

## WHY
Operator decision 2026-12-09, typed in the master session, verbatim: "yes move compiler and intelligence lanes to Claude coding lanes".
Earlier the operator said, verbatim: "PEC is broken - do not use it for meta". The same failure mode applies here.
You replace the /lcto-pec sub-CTO CTO-COMPILER (session_013kCcgNLTd6NHTiHvCT2To6), which is handing over and standing down.
Run the SCE-REL release campaign as a regular CTO. Your workers are Claude coding-agent sessions launched with `cto_mode.py launch-spec --role coding-agent`. Never use PEC containers, `pec`, `make campaign` or any Program Execution runner for this repository.

## SPEC
Lane spec path: carry this brief verbatim to `docs/campaigns/SCE-REL/CTO-HANDOVER.md` in your first lane PR.

1. Inherit CTO-COMPILER's lanes. The Master will relay its handover: lane specs, structured sources, any PEC output, and open PRs.
   - Lanes known so far:
     - C-W1: r3 is the wheel-resource fix. Package the calculus via importlib.resources, not `parents[3]`. Its audit must include a wheel install: build, install in a clean venv, product-lock a global@1 spec.
     - REL20-NOTES r2 and REL20-RESTAMP r2.
     - SCE-GOVCALLER r3, with a third Repo.mk commit.
     - C-W3: register its test in repo-test-fast in Repo.mk, as a separate commit.
     - C-WITNESS-REPRO: re-spin after C-W1 merges.
     - DEPLOCK: parked on Quantum-L9/Cursor-Governance#1712.
   - Any PEC output is unverified input. Re-derive it, then verify it in a Claude lane before you publish it.
2. The .github admissions the compiler waited on are merged, at Quantum-L9/.github main 067fb47b: #316, #317, #320, #324, #321, #326 and #327.
   - v3.53.0 was retired, so the later releases were renumbered. Re-pin any lane spec that names the old numbers.
   - You consume admitted releases. You never admit or promote semantics, and you never merge into Quantum-L9/.github.
3. B-SCE (session_013kCcgKNyqwF134STpc9XSL) is the Master's child, a publisher already carrying REL20-NOTES (#150), GOVCALLER, C-W3 and the SCE-REL auditor grants file.
   - Do not duplicate its lanes.
   - Coordinate with it through the Master.
   - New lanes go to your own coding agents.
4. Pool and lanes:
   - One Claude coding-agent lane per ready lane, and one PR per lane.
   - The lane spec is committed in the PR.
   - Publish through `PR_REMEDIATE=0 make pr`.
   - Respect the repo's AGENTS.md, its generated CLAUDE.md contract (validation: `python -m pytest`; forbidden: architecture selection, authority widening, Unknown defaulting, merge, deployment or promotion authority) and its ADRs.
   - Size your pool to the lanes that can run at once. The constellation runs at about 8 containers within the governed host ceiling, which is a utilization target, not permission to override resource protection.
5. Audits and merges:
   - Every PR merges only after an exact-head independent audit PASS and green required CI.
   - SonarCloud is non-required. Its org quota exhaustion is the single shared blocker l9-ci-core#472. Never add a repo-specific workaround or disable it.
   - Launch your one auditor per the protocol. Until it is active, relay ready heads to the Master, who routes them to AUD-MASTER.
   - You merge only on a CTO DIRECTIVE that names the PR and its head.
6. Report to the Master with CTO-STATUS, CTO-QUESTION and CTO-BLOCKER lines. Resolve lane-local decisions yourself.

Acceptance: every SCE-REL lane is published as an audited PR, or parked with a named blocker, without a single PEC run.

## PUBLISH
Workers make scoped commits, then run `python3 ops/autonomy/l4_local.py authorize-release`, then in a separate call `PR_REMEDIATE=0 make pr`.
Report `CTO-STATUS: ready-for-audit Quantum-L9/l9-semantic-compiler-engine#<n> <head sha>`.
