# v1.1.0 -> v1.2.0: resolve uncertainty without inventing evidence

## Root causes removed

1. **Wrong source-ref premise**: `UNK-007` stated there were no coordinate entries. Current State 711da68 specimen and compiler resolver prove otherwise. Preserve exact coordinate semantics and change TASK-012 to a no-regression test. No undocumented path fallback.
2. **Impossible build/execution cycle**: a birth-ready test bundle cannot require a runner receipt before producing its own suite. Split immutable compiled Phase A and independent execution/evidence Phase B. Consume the actual `birth_gate` only in Phase B, preserving `l9-conformance` ownership.
3. **Validation before tool creation**: v1.1 presented W0 commands as bootstrapping commands. W0 now creates the named tools before each task validation, and source extraction precedes mutant declaration.
4. **Absent tests write scope**: v1.1 tasks expected new regression tests without writable `tests/test_*.py`; the allowed explicit scope now includes those files but excludes all `tests/specimens/**`.
5. **Wrong publication owner**: the compiler Makefile has no `pr` target; Cursor-Governance owns it, with `WS` and L4. No raw push, force push, self-issued L4 authorization, or redundant AP-2.
6. **Misleading displacement claim**: D2 is generated TEST-FUNCTION coverage over declared fixture cases, not proof that the product's semantic test scenarios were invented autonomously. D1 tracks meaningful assertion derivation, D3 tests whether cases catch faults.
7. **Old PR unknown**: #61 merged at the reviewed compiler baseline.
8. **No documented unknown finality**: 12 entries now explicitly split into source/design resolved, runtime measured and out-of-scope deferred. No operator question is required before local work.

## Deliberate preservation

- One writable repository, one PR, no merge/deploy.
- Candidate authority ceiling; external `.github` and conformance ownership unchanged.
- Original source-input specimen byte-for-byte unchanged.
- Existing D1 floor, D2 target and mutation D3=0.5 floor preserved.
- No manual test code emitted by the pack itself, no fake runtime results and no new global schema.
- 83 original falsification cases, 22 original mutation probes and 12 derivation operator entries preserved, with affected cases corrected/additions below.

## New negative regression cases

- BUILD-RUN-CYCLE: a missing conformance receipt cannot prevent the generator emitting the suite it would measure.
- COORD-EXACT: fixture reference with missing matching source coordinate cannot resolve from coincidentally named path.
- PUB-OWNER: make pr from consumer Makefile must not be assumed to exist.
- D2-LIMIT: one generated test function per authored case does not prove automatic fixture-case authoring.

## Result classification

**Pack integrity** can pass without runtime execution. **Campaign activation** depends on native `campaign-check-input` and executor's permissions. **Campaign completion** depends on execution receipts, mutation score, exact closure hashes and PR publication. None is claimed by creating this ZIP.

## Critical source-bound PEC correction

Current Program Execution compiler forcibly disables task `push` and `pull_request`. TASK-014 is now a local handoff, GATE-006 validates local evidence, and a separately authorized CTO-governed `make pr` follows native PE. Four deferred pack Unknowns map to Blueprint `accepted_risk` status; no unrecognized status is sent to native PE.
