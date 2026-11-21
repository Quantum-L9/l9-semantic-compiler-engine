# 14. Definition of done and truthful terminal verdicts

## 14.1 Every gate must carry direct evidence

| Gate | Proof | Failure interpretation |
|---|---|---|
| G0 baseline | Source pin, raw specimen SHA before/after, 31 laws/74 cases/73 executable cases, 22/27 assertions, independent runner per-case outcomes | Not executable / BLOCKED with exact environment or source defect |
| G1 traceability | Every emitted pytest function has one declared case ref and source-law binding; valid/negative trace tests | Missing/ambiguous binding fails |
| G2 derivation/coverage/discrimination | D1_accounted=27/27; D1_asserted>=24/27; D2=1.0; D3>=0.5, 10 eligible mutants, no mutant error counted as kill; independently rerunnable | Numerical failure is NOT_CONVERGED, never author-renamed success |
| G3 build and post-run receipt | Phase A compiled node + suite + static coverage before execution; readback of sealed bytes; Phase B producer-verified Conformance birth_gate and observed verdicts bound to exact Phase A digest | Test failure or absent/false receipt blocks verified claim, does not erase structural build |
| G4 source and invariant | Exact coordinate resolver remains unchanged; negative missing/ambiguous/escape tests; two compiler-local hard constraints in product-topology, neither carrying an `SC-` token; original 28 invariant_refs unchanged | Source/ownership violation blocks acceptance |
| G5 publication | A verified LOCAL publication handoff with committed branch SHA and full evidence. Followed by independent CTO `make pr` outside PE to meet overall PR objective | PE never grants PR authority; external publication failure does not become a fake native pass |

## 14.2 Three distinct truth claims

1. **Generated test functions**: the compiler rendered Python test functions for 73 product-authored executable cases. This is measured by D2; it does not prove the compiler originated fixture scenarios.
2. **Semantic law derivation**: previously unasserted verified laws acquire genuinely source-derived expectations wherever the law and declared interface determine them (gate: D1_asserted >= 24/27, measured, never pre-committed); all 27 executable laws are accounted with assertions or evidence-bearing dispositions. This is D1; a disposition is not an assertion.
3. **Executable discrimination**: independent test execution demonstrates that the generated tests fail against intentionally broken source mutants while valid source passes, measured by D3.

A successful compiled closure is Phase A; its measured conformance is Phase B. No runtime receipt may be required to produce Phase A. No passed test or package installs grants admission, release or deployment.

## 14.3 Stop conditions are selective

- A source input lacks a verified contract needed for a particular law: report that law unresolved with exact owner; do not fabricate expected values or stop all unrelated derivation.
- A runner fails: record exact environment, traceback, and reproduction, repair compiler-local integration only, continue unaffected work; no arbitrary retry-budget or human approval ceremony.
- Fewer than ten eligible mutants, 0 executed cases or wrong source SHA: the affected acceptance gate fails; report a fully measured NOT_CONVERGED or INCONCLUSIVE, not a substituted denominator.
- v3.40.0 remains candidate: cap authority at `candidate_authority_rehearsal`, do not request admission merely to run this campaign.
- PR blocked by credentials, L4 or Core: preserve exact tested branch SHA and blocker. The build and test evidence remain useful; G5 stays unpassed.

## 14.4 Closeout packet

The closeout contains source/authority pins, compiled closure manifest and SHA-256, generated case/function matrix, static per-law coverage, independent receipt SHA and validated birth_gate, 10 predeclared mutant identities and outcomes, D1/D2/D3 calculations and raw data, exact W0-W5 gate outcomes, PR URL **only when actually opened**, and every Unknown's final outcome.

**LOCAL CONVERGED** requires all native PE gates and a committed PR handoff; the overall **PUBLISHED** mission still requires a real governed PR opened by the CTO outside PE. A real failing gate is `NOT_CONVERGED`. If material evidence cannot be obtained, use `INCONCLUSIVE` with specific owner. `candidate_authority_rehearsal` is the highest result, never admitted conformance.
