# 05. Target architecture and exact implementation seam

The current compiler already has Stage 8/12 `FixtureIR`, `ConformanceIR`, `pytest/v2` rendering, `rehearsal.rehearse()`, `birth_closure.compile_birth_closure()`, `passes/birth_ready.py` and the compiler-side rehearsal tool `tools/run_conformance_suite.py`. The qualifying independent runner is `l9-conformance@b9d8153` `run_closure` (DEC-10). These are the owners. This campaign does not create another runner, LawIR authority, global schema or testing platform.

```
 Verified authored law / explicit contracts / fixture cases
                 |
                 v
 Stage 8 fixture lowering: indexed, deterministic, sourced
                 |
                 v
 FixtureIR + vectors + derivation provenance
                 |
                 v
 Stage 12 ConformanceIR + case/law/assertion table
                 |
                 v
 pytest/v2 render + driver factory binding
                 |
                 +----> immutable Phase A node + suite + static coverage
                                          |
                                          v
                                    independent runner
                                          |
                                          v
                                  verified runner receipt
                                          |
                                          v
                              observed coverage + D1/D2/D3
                                          |
                                          v
                         Phase B evidence / post-run birth gate
```

## Execution task progression

- W0 TASK-001: implement reporter first, then reproduce 31 law/74 case fixture source, including 22/27 asserted baseline.
- W0 TASK-003: implement execution wrapper, read the sealed `source.tar.gz` within 711da68, verify digest, extract isolated source, compile the Phase A closure and invoke `l9-conformance` `run_closure` in a rehearsal venv pinned to Gate_SDK `bc1c74c` and l9-conformance `b9d8153`; count 73 executable cases and one unresolved case; keep original specimen untouched.
- W0 TASK-002: after archive verification, implement mutant declaration, predeclare the 10 eligible distinct sites and digest before measuring any mutant.
- W1 TASK-004/005: trace every generated test function and assertion to a verified case and law.
- W2 TASK-006/009: derive new assertions only where source law and interface genuinely determine them; record disposition and searched interface for others, never reclassify source law outside owner.
- W2 order TASK-006 -> TASK-009 -> TASK-007 -> TASK-008: derive first, then write static coverage, then re-execute the FINAL suite and measure mutation/displacement; no runtime result appears in a pre-run manifest.
- W3 TASK-011: write/readback immutable build closure; TASK-010: after the independent run consume producer-owned birth gate and exact closure identity.
- W4 TASK-012: strengthen negative regression coverage on existing coordinate source binding, not path fallback; TASK-013: place the two compiler-local build vs evidence clauses.
- W5 TASK-014: locally commit and validate a PR handoff; immediately after native PE completes, the same authorized CTO session invokes the current Cursor-Governance governed PR publisher subject to L4, outside PE worker authority.

## Required acceptance observations

1. A rendered suite without independent execution is not recorded as executed.
2. A generated test with no source law or assertion provenance cannot improve D1.
3. A suite that copies SUT outputs as expected values must fail oracle-integrity tests.
4. Product-authored fixture cases are never represented as autonomously authored law-derived scenarios.
5. A valid build closure exists before any runner receipt. An attempt to require `birth_gate` before the suite exists fails the architecture regression.
6. Readback detects tampered, missing, extra or stale files.
7. Exact coordinate matching remains the only supported fixture source resolution.
8. Mutation victims are declared before test execution; errors are not counted as kills.
9. Publication occurs only from the source-authoritative governance control plane.

The contract `candidate_authority_rehearsal` limits all positive results. A successful `node.whl` is build proof, not conformance, admission or deployment.
