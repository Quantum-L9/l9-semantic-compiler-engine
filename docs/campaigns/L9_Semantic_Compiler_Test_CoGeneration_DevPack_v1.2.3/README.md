# L9 Semantic Compiler Test Co-Generation DevPack v1.2.3

**Status:** activation candidate with source/design unknowns disposed; not an execution receipt, release claim or authority admission.
**Target repository (the only writable repository):** `Quantum-L9/l9-semantic-compiler-engine` at `bfdb6bb66300a75942c949f18096d7b426cc063a`.
**Supersedes:** v1.2.1 (see `REVISION_NOTES_v1.2.3.md`); campaign source `metadata.version` 1.2.2.
**Review that produced this revision:** `L9_Architect_Review_v2_Compiler_Scoped` (C-01 … C-09).

## The intent this pack exists to satisfy

The compiler must compile tests from the specification alongside the code, so that a compiled node arrives with tests that actually test it, and no agent has to write those tests by hand.

Everything here is subordinate to one sentence: **after the campaign, a birth-ready node generates executable test functions from verified semantic fixtures and derives additional law assertions where authorized, with no manually written pytest functions required to exercise the accepted fixture-backed subject.**

That sentence is measured, not asserted: D1, D2 and D3 in `00_INTENT_AND_ACCEPTANCE.md` (with D2 explicitly bounded to pytest function generation) and `contracts/DISPLACEMENT_METRIC.yaml`. The campaign cannot reach `CONVERGED` without a receipt reporting the measurement on real code.

## What changed from v1.0.0

| Area | v1.0.0 | v1.2.0 |
|---|---|---|
| Scope | Work implied in five repositories | One writable repository; every other repository read-only |
| Executability | Prose workstreams, no campaign source | `campaign/CAMPAIGN_SOURCE.yaml` (`l9.program-execution.campaign-source.v2`), waves W0–W5, 14 tasks, each with a runnable validation command |
| Terminal value | "suite renders" | D1 assertion coverage, D2 displacement, D3 mutation kill, with measured baseline |
| Subject | Unstated; compiler implicitly its own subject | Explicit measurement subject: the vendored `tests/specimens/l9-state-711da68` node, with `202a630` retained as a historical baseline |
| Birth gate | Prebuild ambiguity | Compile Phase A first; consume the Conformance receipt birth_gate only in Phase B (C-04) |
| Closure | Written, never re-read | Post-write verification seam over the bytes actually on disk (C-06) |
| Fixture identity | No derivation-profile identity | `derivation_profile_ref` plus digest on every derived fixture (C-05) |
| Fixture refs | Prematurely doubted `coordinate` | Verified explicit State coordinates, no path fallback, preserve source binding (C-07) |
| Authority | Three coordinates, one assumed | One declared ceiling: `candidate_authority_rehearsal` on v3.40.0 candidate (C-08) |
| Invariant | One clause, 16/28 conflation, `SC-*` token | Two clauses (completeness and evidence state), no external `SC-*` token in the topology (C-09) |
| Unknowns | Implicit in prose | `UNKNOWNS.yaml`, register-complete, each with owner, status, resolution method and evidence ids |

## The measured starting point

Computed from the pinned tree, not asserted:

- 31 laws in the subject's `law_index`: 27 `fixture_replay`, 3 `static_inspection`, 1 `external_runtime_evidence`.
- 74 fixture cases: 73 `executable`, 1 `unresolved` (`state.create.transport_idempotency_key_must_match_operation`).
- All 27 executable laws are cited by at least one case, but only **22 of 27** have at least one assertion bound to them.
- Five executable laws carry no assertion at all: `STATE-ATOMIC-001`, `STATE-GATE-001`, `STATE-EVENT-OPT-001`, `STATE-OUTCOME-003`, `STATE-AMBIGUITY-001`.
- The `birth_gate` is produced by the independent Conformance runner, not the compiler; no prebuild receipt is required. The compiler does not yet emit law coverage automatically in ordinary product builds.
- `rehearse()` renders a suite for the subject and stops; execution stays pending by design.

D1 therefore starts at **22/27 = 0.815**. The campaign's job is to move accounting to 27/27 and assertion coverage to at least 24/27 without inventing a single expectation.

## How to execute

```bash
python scripts/validate_pack.py
make -C <Cursor-Governance> campaign-check-input INTENT=<abs path>/campaign/CAMPAIGN_SOURCE.yaml
```

Then follow `16_EXECUTION_ENVELOPE.md`: activate current Cursor-Governance campaign entry in the actual executor, bootstrap against current repository base, and proceed in native task DAG order. No wave starts before its predecessor's exit gate passes. PE never pushes; W5 prepares a committed publication handoff. After PE returns, the same CTO session may invoke current Cursor-Governance `make pr` with valid L4 and host grants. One campaign activation is the intended authorization; no repeated discretionary approval steps.

## Claim boundary

This pack claims a coherent, executable, revision-bound plan whose acceptance is measured on a real vendored subject. It does not claim that the compiler today generates tests that execute, that any law is admitted, that v3.40.0 is admitted authority, that conformance passed, or that the campaign's own numbers are results. Every acceptance case is `not_run` until a run produces evidence.

## File map

`00`–`17` are the argument, unknown disposition and execution plan. `campaign/` is the executable artifact. `contracts/` holds the metric, ownership and invariant candidates. `acceptance/` holds the falsifiable matrix. `program/` holds lanes. `delegation/` holds the operator/agent contract. `delivery/` holds the closeout. `donors/` and `source-inputs/` hold read-only provenance. `scripts/validate_pack.py` enforces all of it.

## v1.2.0 execution corrections (normative for this pack)

Read `03A_UNKNOWN_DISPOSITION_LEDGER.md`, `08_BIRTH_ARTIFACT_CONTRACT.md`, `16_EXECUTION_ENVELOPE.md`, and `17_ACTIVATION_READINESS.md` before adopting this pack. The 12 unknowns are disposed into four resolved source/design questions, four runtime measurements, and four deferred external items. The revised machine `campaign/CAMPAIGN_SOURCE.yaml` controls task order. #61 is merged; the State fixture coordinates exist; no path-based source fallback is authorized; and conformance receipt qualification is POST-build, never prebuild. Prior v1.1 discussion of path fallback or prebuild `birth_gate` is superseded.

## Native executor capability boundary

The current Program Execution implementation permits local commits but forcibly denies `push` and `pull_request` to every Task Card. This dev pack ends PE at a tested **local publication handoff**. The already-authorized CTO/coordinator then performs the governed `make pr` as a **separate** action outside PE, or reports the exact missing permission. The two phases are not conflated.

## v1.2.3 alignment (normative)

`campaign/CAMPAIGN_SOURCE.yaml` (v1.2.2) controls; every document now agrees with it:

- The independent runner is `Quantum-L9/l9-conformance@b9d8153` `run_closure`, installed by commit into the rehearsal venv (DEC-10). `tools/run_conformance_suite.py` is a compiler-side rehearsal tool, not the qualifying runner. If the pin cannot be installed, TASK-010 is superseded and no `birth_gate` claim is made.
- The subject's movable `Gate_SDK@v1` dependency is pinned to `bc1c74c06d70126e82eba73c47df8f2f2af4bc2b` (EVID-011).
- W2 runs TASK-006 -> TASK-009 -> TASK-007 -> TASK-008; TASK-008 re-executes the final suite so the receipt binds to the final closure.
- All receipts and metric records are committed under `docs/evidence/`.
- D2 is a hard 1.0 gate. No handwritten test may exercise a compiled product, node, component or compiler output; handwritten tests verify compiler mechanics only.
- Known risk (EVID-012, RISK-005): a run over the 711da68 closure currently errors every case (node artifact omits `l9_state/retention.py`; driver reads undeclared product data files).
