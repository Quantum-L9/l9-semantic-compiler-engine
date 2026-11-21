# 16. Execution envelope: zero avoidable human interruptions

## 16.1 Activation and scope

- One writable repository: `https://github.com/Quantum-L9/l9-semantic-compiler-engine`.
- Read-only references: `Quantum-L9/.github`, `l9-conformance`, `l9-harness`, `l9-repo-template`, `l9-ci-core`, `Cursor-Governance`.
- Compiler baseline for the original evidence: `bfdb6bb66300a75942c949f18096d7b426cc063a` (GitHub #61 merged). At execution, inspect actual main. If advanced, assess current delta/rebase on new feature branch without force push, updating only affected provenance.
- Subject: read-only `tests/specimens/l9-state-711da68`, with original 202a630 baseline cases matching by raw digest. Never modify `tests/specimens/**`.
- Independent runner: `Quantum-L9/l9-conformance@b9d8153797f053712443e96b328cd49babe4f856` `run_closure`, installed by commit into the rehearsal venv only (DEC-10). Subject dependency pin: Gate_SDK `bc1c74c06d70126e82eba73c47df8f2f2af4bc2b` (EVID-011). If the l9-conformance pin cannot be installed, record the error and apply DEC-10 OPT-10B (TASK-010 superseded, no birth_gate claim).
- Evidence: every receipt and metric record is committed under `docs/evidence/`; `.l9/` is never evidence.
- No handwritten test may exercise a compiled product, node, component or compiler output; D2 is a hard 1.0 gate.
- All candidate conformance claims carry ceiling `candidate_authority_rehearsal`.
- `source-inputs/l9-content-to-record.semantic-spec.yaml` is immutable context only; this campaign's executable State subject is the chosen end-to-end conformance witness.

**AP-1**: The operator activates this pack for one scoped compiler PR; this authorizes bounded local implementation and a governed PR attempt if the host's L4 and publication systems grant it. No separate discretionary AP-2 or AP-3 pause is built into the campaign. It never authorizes merge, deployment, external provider writes, secrets, raw push or force push.

## 16.2 Correct first actions

1. Verify the target checkout, exact baseline, branch cleanliness, permissions, and current authority/projection in the environment that will execute.
2. Classify the canonical `campaign/CAMPAIGN_SOURCE.yaml` using the current Cursor-Governance `campaign-check-input` owner. Do not assume this ZIP's local validator replaces it. A failed classifier is a real activation blocker to diagnose at its owner.
3. Validate the extracted dev pack's content manifest and immutable original semantic source using `scripts/validate_pack.py`.
4. Run the repository-owned `make setup`, `make validate`, `make test` from the compiler checkout as specified in `Repo.mk`. Capture exit codes and distinguish baseline/toolchain failures from campaign regressions. Do not invent a required pass when baseline is genuinely red; continue independent unaffected work and preserve attribution.
5. Create a new feature branch from the verified base; do not reuse or overwrite the #61 branch.
6. Materialize TASK-001, TASK-003 and TASK-002 **in that order**. Their `validation.command_or_inspection` are acceptance commands AFTER each task has created its named script. These commands are not an initial preflight.
7. Work W1-W4 following the campaign dependency graph, isolating concurrent tasks that have no shared write paths; when write paths overlap, serialize ownership and integrate through the same target branch.
8. Produce exact test evidence and readback. Then seal TASK-014 handoff in a local commit. The same CTO coordinator separately runs the authorized governed PR publication after native Program Execution completes, subject to real L4/permission validation. Never run `make pr` inside PE.

## 16.3 Validation at owners

Compiler `Makefile` delegates to its own `Repo.mk`, which supplies `setup`, `validate`, `check`, `test` and their leaves. The compiler repository **does not** own `make pr`.

Current Cursor-Governance `Repo.mk` composes `ops/make/publish.mk` and owns the `pr` target. Execute that publication ceremony **from the current Cursor-Governance checkout**, with `WS` pointing to the exact compiler feature branch checkout, `OPEN_PR=1`, `PR_BASE=origin/main`, and current L4 release permission. Confirm this exact invocation from the live SSOT in the executor environment. No raw pushes or forced authorization environment variables.

No automated compiler package script may depend on the author's filesystem path. Only source-root-relative inputs bound by digest and explicit CLI inputs are allowed.

## 16.4 Wave-by-wave contract

| Wave | Task order | Predecessor | Exit gate |
|---|---|---|---|
| W0 baseline/runner | TASK-001, TASK-003, TASK-002 | none | GATE-001 |
| W1 traced suite | TASK-004, TASK-005 | W0 | GATE-002 |
| W2 derivation/coverage/mutation | TASK-006, TASK-009, TASK-007, TASK-008 | W1 | GATE-003 |
| W3 post-run qualification/readback | TASK-011, TASK-010 | W2 | GATE-004 |
| W4 source resolver/invariants | TASK-012, TASK-013 | W1 | GATE-005 |
| W5 publication handoff | TASK-014 (local only) | W3 and W4 | GATE-006 |

Use `campaign/CAMPAIGN_SOURCE.yaml` as the machine-authoritative task contract. A validation command for a new tool is **run after writing the tool**. A test for a new source capability is added in the explicitly writable `tests/test_*.py` scope; specimen tests and authored source files remain immutable.

## 16.5 Measured results, not launch blockers

- UNK-001 actual 73-case execution: TASK-003 records real case-level results.
- UNK-003 ten eligible deterministic mutants: TASK-002 declares after verified source extraction, before mutation. If not enough exist, report the actual count and stop only the affected claim; no fabricated sites, no lowering of success thresholds.
- UNK-010 publisher entitlement: TASK-014 verifies at the end, using the SSOT; if denied, leave exact tested branch and blocker. No unapproved override.
- UNK-012 duration: measured during TASK-003 and TASK-008. No performance redesign required.

Products' law classifications (UNK-002), a second subject (UNK-005), global admission timing (UNK-008) and compiler self-as-subject (UNK-011) do not block the local compiler campaign. Report their limits honestly.

## 16.6 Failures and continuation

A failed local test is a finding for its owning task, not an automatic appeal to the operator. Diagnose, repair within frozen compiler scope and retry with source-backed evidence. A structural or semantic contradiction at read-only authority remains an exact blocked dependency. Continue independent work if safe. Never weaken the metric, change the read-only subject, invent oracle semantics or claim a failed gate passed.

Only pause for a genuinely missing material authority decision, unapproved cross-repository mutation, a security boundary, or a publisher access failure at the separate CTO publication step. The operator need not relabel laws, provide a second repo or approve multiple iterations of the same bounded compiler repair.

## 16.7 Output and final authority

Emit one candidate-compilation result with source pins, compile/runner source identities, generated suite inventory, static/observed law coverage, D1/D2/D3 calculations, predeclared mutant set, immutable compiled closure hash, independent verified receipt and exact per-gate verdicts. Executable-code completeness and externally admitted conformance remain distinct.

Every TASK-001 through TASK-014 has a single source-owned validation command; independently confirm any tool/command owning implementation at the target before execution. The native Program Execution worker stops after local commit and handoff; its capability explicitly excludes push/pull_request. This document is a route, not proof those commands were run.

## 16.8 Explicit authorization ceiling

| Operation | Status |
|---|---|
| inspect | **allowed** in declared scope |
| local changes and commits | **allowed** within compiler only after activation |
| governed pull request | **bounded**, requires actual owner preflight/L4 |
| merge | **denied** |
| raw push | **denied** |
| force-push | **denied** |
| deploy/release | **denied** |

## 16.9 Current Program Execution ownership split

The source compiler at Cursor-Governance `environment/program-execution/scripts/compile_campaign_source.py` forcibly narrows every task ceiling to `push: false` and `pull_request: false`, regardless of the authoring source. Therefore **TASK-014 is a local handoff**, never a hidden PR command. Once the local runner completes and commits, the authorized same CTO/coordinator may perform one distinct `make pr` call at the current Cursor-Governance owner, with WS pointing at the resulting compiler checkout and with active L4/permissions. Any denial yields a **publication blocker**, not a machine-plan defect and not a successful PR. This is an explicit runtime capability boundary, not an extra operator approval.
