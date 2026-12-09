Brief-SHA256: ca0f43899f52ba1860e062969c424ca25a616e74dd1d0b72382a6ddb6931b3e4
Brief-Kind: builder
Campaign: SCE-REL (CONSTELLATION-CONT)
Lane: AUTHORITY-REPIN
CTO: session_013kCcgMFvzjZpM1hPMizSwq (CTO-COMPILER2)

# Lane AUTHORITY-REPIN: move the compiler's admitted .github pin 95015fcb → 067fb47b

## Repositories
- Lane repository (push): Quantum-L9/l9-semantic-compiler-engine. Base: origin/main `9294e4ef50621e922fb3d68335c1f9d36a004a0a` (re-fetch; if main moved, branch from the fetched tip and say so).
- Read-only: Quantum-L9/.github at `067fb47bf59d70fe17042a6a84574adc3eb94ce1` (your authority checkout `$HOME/.l9/authority/.github` must be at origin/main; read blobs with `git -C <authority> cat-file` / `rev-parse 067fb47b:semantics/<name>`). Any other Quantum-L9 repo read-only as needed.
- Never use PEC, `pec`, `make campaign` or any Program Execution runner. You are a Claude coding lane.

## Goal
`_CANONICAL_AUTHORITY_REVISION` (`src/l9_semantic_compiler/product/compiler.py`, ~line 134) becomes `067fb47bf59d70fe17042a6a84574adc3eb94ce1`. The compiler then consumes the admitted .github main, which includes releases v3.48.0 through v3.55.0 (v3.53.0 was retired; later releases were renumbered — cite release numbers only as `.github` itself records them at 067fb47b, never from a brief).

Precedent to follow exactly in shape: compiler PR #88 (commit `11bc428`, "A04c: move the .github pin from acbd296b (v3.46.0) to admitted v3.47.0 (95015fcb)"). Read its commit message and diff first.

## Required work
1. **Catalog census (evidence first).** For every catalog the compiler pins (`_CANONICAL_CATALOG_PINS` and every entry under `semantics.lock.yaml` `current_global_sources`), compare `git hash-object authority/admitted/.github/<name>` with `git -C <authority> rev-parse 067fb47b:semantics/<name>`. Record the table (name, old blob, new blob, changed yes/no) in `docs/evidence/sce-rel/AUTHORITY-REPIN.md`.
2. **Byte-exact re-vendoring.** For each changed consumed catalog, replace `authority/admitted/.github/<name>` with the exact blob at 067fb47b (`git cat-file blob`), never a hand edit. Update its `blob_sha`, `sha256`, `semantic_digest` (computed by the compiler's own digest code, not by hand), `source_revision` and `admission_note` in `semantics.lock.yaml`; every pinned catalog names 067fb47b. Do NOT add newly admitted schemas the compiler does not yet consume (for example `workflow_spec.schema.yaml`, `repository_spec.schema.yaml`): that is consumption work for later lanes. List them in the evidence file as "admitted, not yet consumed" with their blob ids.
3. **Replays.** 95015fcb becomes a historical replay exactly as acbd296b did in #88 (a lock coherent at it resolves under its own revision, never as current). Keep existing replays unchanged unless a test proves they must move; if one must, explain why in the evidence file.
4. **Tests.** Move current-pin literals where tests assert the current pin. Re-generate embedded commit/root/semantics objects in test_product from real git objects (`git cat-file`), as #88 did. Any digest that moves gets a field-diff proof in the evidence file (only authority-revision fields and digests derived from them differ). Add `tests/test_authority_pin_move_v3_55.py` mirroring `tests/test_authority_pin_move_v3_47.py`, and register it in `repo-test-fast` in `Repo.mk` as a SEPARATE commit. If `tests/test_authority_pin_move.py` holds `_ADMITTED_REV`, move it to 067fb47b (one line).
5. **Behavior change is out of scope.** If a changed catalog breaks a compiler behavior (not just a literal), STOP and write CTO-QUESTION naming the catalog, the failing test and the minimal fix. Pending-admission/candidate gates (#315 v3.49.0 CANDIDATE, #316 implementation-ir v2, RG06 projection_compilation) are NOT promoted in this lane even if their semantics are now admitted: record each gate, the candidate SHA it binds and whether 067fb47b admits it, as a census table in the evidence file. Promotion is a later lane.
6. **Wheel proof.** Build the wheel, install it into a clean venv outside the checkout, and run `product-lock` on a global@1 spec from the installed package; record the command and result in the evidence file. (This proves the re-vendored catalogs ship in the wheel. It does not implement C-W1's importlib.resources packaging, which is a follow-up lane per SCEREL-D1.) If the installed wheel fails because of the known `parents[3]` resource path (C-W1's defect), record it as a finding and continue; do not fix packaging in this lane.
7. **Spec + handover in the PR.** Commit this brief verbatim as `docs/campaigns/SCE-REL/AUTHORITY-REPIN.spec.md` (it is the lane spec), preceded by one first line `Brief-SHA256: <hex>` with the sha256 the CTO gives in the launch message, and commit the text in the CTO-HANDOVER section below verbatim as `docs/campaigns/SCE-REL/CTO-HANDOVER.md`.

## Write paths
`src/l9_semantic_compiler/product/compiler.py` (the pin constant and pin tables only), `authority/admitted/.github/**`, `authority/replay/**`, `semantics.lock.yaml`, `tests/**` (pin literals, regenerated objects, new test), `Repo.mk` (fast-list line only), `docs/evidence/sce-rel/AUTHORITY-REPIN.md`, `docs/campaigns/SCE-REL/AUTHORITY-REPIN.spec.md`, `docs/campaigns/SCE-REL/CTO-HANDOVER.md`, `CHANGELOG.md` (one Unreleased entry). Regenerated evidence under `docs/evidence/**` only when a test requires it and only via the compiler CLI.

## Non-goals
No .github edits. No admission or promotion of semantics. No State repo edits (the State `calculus_ref` line is routed by the master). No C-W1 packaging fix, no C-W3, no GOVCALLER, no REL20 notes (B-SCE owns those). No version bump.

## Validation
`python -m pytest` targeted: the new pin-move test, test_product, test_seeds, test_implementation, test_acceptance_l9_state, test_content_to_record_specimen, test_rehearse_product, plus `make repo-test-fast` if the gate allows it. Report full suite as NOT RUN (gate) and give CI's result.

## PUBLISH
Scoped commits with explicit pathspecs. Then `python3 ops/autonomy/l4_local.py authorize-release` (governance clone) and, as a separate call, `PR_REMEDIATE=0 make pr` (governance `pr` target with `WS` = the compiler checkout). Subscribe to the PR. When CI is green and every thread resolved, write `CTO-STATUS: ready-for-audit Quantum-L9/l9-semantic-compiler-engine#<n> <head sha>`; after the auditor's PASS at that head, `CTO-STATUS: ready-to-merge <pr> <head>` then `CTO-STATUS: idle`. Never merge.

## OPERATOR DECISIONS
OPERATOR DECISIONS (verbatim from decisions.json; binding on this lane; a superseded decision is omitted):
SCEREL-D1 [2026-12-09T01:37:59Z] C-W1: .github v3.55.0 admits WorkflowSpec with calculus_ref required; withdraw C-W1 r3?
  Answer: B — withdraw; fold resolve-when-present + importlib.resources packaging into/after the authority repin, field stays required; State adds calculus_ref line (State lane via master)
  Note: Master ruling R1 (session_013kCcgNDr1KiTYts5cxJ3p8, 2026-12-09): decided by authority order; compiler consumes admitted authority. Successor audit includes wheel install + product-lock of a global@1 spec. status=declared criterion moot. Rule: an admitted .github schema outranks a compiler-side relaxation.
SCEREL-D2 [2026-12-09T01:38:04Z] Lane ownership split with B-SCE
  Answer: A — B-SCE keeps #150, C-W3, GOVCALLER, grants file, REHEARSAL-GATE-PIN; CTO-COMPILER2 takes AUTHORITY REPIN first and all new lanes; DEPLOCK parked on CG#1712; #148/#62 untouched; #63/#64 close after GOVCALLER
  Note: Master rulings R2-R5, 2026-12-09. Rebasing a B-SCE lane onto the repin is sequenced by the master on request.

## CTO-HANDOVER (commit verbatim as docs/campaigns/SCE-REL/CTO-HANDOVER.md; content between the markers)
<<<BEGIN CTO-HANDOVER>>>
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
<<<END CTO-HANDOVER>>>

## CTO ANSWER SR-2 (spec deviation, quoted verbatim from session_013kCcgMFvzjZpM1hPMizSwq)

CTO ANSWER [SR-2] AUTHORITY-REPIN.
(1) Pin target: option (A). I verified it at .github itself: at 067fb47b and at main 2dc0210, v3.49.0 through v3.55.0 READMEs say "ADDITIVE SUCCESSOR CANDIDATE (not admitted)". Only v3.48.0 is admitted (ADR-045), landed by 575ed15e534530ae9f94af3b50fbdd37a12535dc (#335), which is an ancestor of 067fb47b. The campaign brief's own rule settles this: "You consume admitted releases. You never admit or promote semantics."
- Redo the lane against 575ed15e. Every place your brief says 067fb47b, read 575ed15e. Cite releases only as .github records them.
- If no consumed catalog changes, it is a pure relabel like #88: drop the 067fb47b binding_catalog re-vendoring, keep 95015fcb as a no-override replay, and revert the acbd296b override unless a test proves it is needed at 575ed15e.
- Keep the census tables in the evidence file. Record v3.49 to v3.55 as "candidate, not admitted at 575ed15e/067fb47b", including binding_catalog's python-dependency-package@1 from v3.50.0.
- Spec deviation: add a "CTO ANSWER SR-2" section at the end of AUTHORITY-REPIN.spec.md quoting this answer. Keep the original Brief-SHA256 line.
(2) test_content_to_record_specimen: option (a), with these constraints.
- Apply the calculus_ref overlay only to a temporary copy of the committed inputs, and regenerate compiled/ from that copy with the compiler CLI.
- Record the exact overlay and command in the evidence file.
- The test compares full equality against a fresh compile of the same overlaid input; no weaker assertion.
- If (a) would need a production-code change, stop and ask.
(3) Out-of-path failures, FIX-FIRST, write paths widened for this lane:
- AGENTS.md and CLAUDE.md: regenerate them only through the repo's own projection generator (find it, e.g. Repo.mk or tools/; never hand-edit) so that test_audit_135_self_projection_digest passes. Record the command.
- test_release_identity: do NOT edit docs/release/. After the redo at 575ed15e, report the exact assertion and the expected/actual values as a CTO-QUESTION; it belongs to the REL20 lanes and the master sequences it.
- The other failures (test_sce_gdr_01_baseline, test_provider_compatibility, test_scu_impl_ir_v2_candidate, test_dependency_realization_seam) should disappear at 575ed15e. Any that remain are a CTO-QUESTION with evidence.
(4) Then add the CHANGELOG entry, run the targeted tests, publish via authorize-release and then, in a separate call, PR_REMEDIATE=0 make pr, and report ready-for-audit. Echo [SR-2].

## CTO ANSWER SR-3 (MR14) (spec deviation, quoted verbatim from session_013kCcgMFvzjZpM1hPMizSwq)

CTO ANSWER [SR-3] for your test_release_identity and CHANGELOG questions. This is master ruling MR14 (A). Fold the 0.19.0→0.20.0 restamp into #153; no shipped record is rewritten.

Write paths are widened for this one purpose:
- pyproject version, plus the runtime version constant(s) wherever the repo defines `__version__` / compiler_version, set to 0.20.0. Generated projections (AGENTS.md, CLAUDE.md) that embed compiler_version are regenerated with `self-host` only.
- CHANGELOG.md: a new `## 0.20.0` section above `## 0.19.0`, carrying the date or the tag-time placeholder the repo's release tooling and tests accept. It records the repin to admitted v3.48.0 (575ed15e). Add no Unreleased section.
- docs/release/v0.20.0/: the DRAFT release notes that #150 merged, refreshed so the claimed authority revision is 575ed15e (not 95015fcb). Keep the DRAFT status.

Do not touch docs/release/v0.19.0/ or the `## 0.19.0` CHANGELOG body.

Use the halted REL20-RESTAMP spec in #149 (branch claude/rel20-restamp) as reference input only. Re-derive every value from it and add a "CTO ANSWER SR-3 (MR14)" section to your spec file.

Goal: test_release_identity green, with no weakening. Then make repo-test-fast and the targeted set, then publish to #153 with authorize-release and then, in a separate call, PR_REMEDIATE=0 make pr. If the footprint (ADR-0052) gate refuses the new paths on the open PR, republish as a superseding PR, then close #153 with a pointer to it and tell me the new number. No tag and no publish of artifacts. Echo [SR-3].

## CTO ANSWER (RESUME, adoption) (quoted verbatim from session_013kCcgMFvzjZpM1hPMizSwq)

Brief-SHA256: c454e8145e961ffba369793231725233c857fe2991be91903a955621f69bd3d9 (CTO ANSWER [R2-1]). Lane AUTHORITY-REPIN r2 adopts this PR (#154) from the archived builder session_013kCcgNQsnHa9yLHHcS9Pbi at head `83a662782c703115595b4f9229362087a479a226`.

Required work:
1. Now: read #154 at its head and confirm its scope matches its spec. Read every check at the head. Diagnose any red check other than pip-audit and SonarCloud at its root cause and fix it within the spec's write paths. For example, "Analyze (central Core)" was still in progress at 83a66278, so read its result when it completes. A fix outside those paths is a CTO-QUESTION.
2. When the CTO sends GATE naming DEPLOCK's merge (and #151's), merge origin/main into the branch (never rebase). Re-run the targeted tests and `make repo-test-fast`. Resolve conflicts inside the spec's write paths. Push.
3. Keep the v0.20.0 notes and CHANGELOG `## 0.20.0` coherent with what main contains after those merges. That means DEPLOCK and C-W3 entries, if the release identity tests or the notes' own convention require them. Do this only within `docs/release/v0.20.0/` and `CHANGELOG.md`.
