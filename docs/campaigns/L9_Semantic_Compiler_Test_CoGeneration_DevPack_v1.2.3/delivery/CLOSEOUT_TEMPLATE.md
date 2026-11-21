# Closeout

**Campaign:** L9 Semantic Compiler Test Co-Generation
**Pack version:** 1.1.0
**Pin executed:** `<sha>` (pack pin `bfdb6bb66300a75942c949f18096d7b426cc063a`)
**Authority ceiling:** `candidate_authority_rehearsal` (v3.40.0 binding `41df652b…`, `candidate_not_admitted`)
**PR:** `<url>` · **Merge:** not performed and not requested

## 1. Verdict

`CONVERGED` | `CONVERGED_WITH_NON_BLOCKING_RISKS` | `NOT_CONVERGED` | `INCONCLUSIVE`

One paragraph. If `INCONCLUSIVE` or `NOT_CONVERGED`, name the blocking condition and the evidence that establishes it. Do not soften a stop into a partial success.

## 2. Metric table

| Metric | Baseline | Final | Floor | Command | Artifact digest |
|---|---|---|---|---|---|
| `d1_asserted` | 22/27 = 0.815 | | 0.889 | | |
| `d1_accounted` | 22/27 = 0.815 | | 1.0 | | |
| `d2` | not measurable | | 1.0 (hard) | | |
| `d3` | not measurable | | 0.50 | | |
| `suite_test_functions` | 0 executed | | — | | |
| `suite_test_functions_traced` | 0 | | equals total | | |
| dispositions by reason | 0 | | — | | |

Every row whose final value equals its baseline carries a sentence explaining why.

## 3. Intent acceptance review

Answer three questions with paths, not adjectives.

**Did the compiler emit the tests?**
`<path to case_table and suite>`, `suite_test_functions_traced = <n>` of `<n>`.

**Did the tests run against real code?**
`<path to execution receipt>`, `executed = <n>`, verdicts `pass/fail/error/unresolved = …`.

**Would an agent still need to write tests here?**
`<path to displacement.json>`, `handwritten_tests_required = <n>`, and the named laws that still need human judgement with their owners.

## 4. Gate results

| Gate | Verdict | Evidence | Note |
|---|---|---|---|
| G0 baseline | | | |
| G1 traceability | | | |
| G2 measurement | | | |
| G3 birth | | | |
| G4 resolution and requirements | | | |
| G5 publication | | | |

## 5. Findings produced

List every finding the campaign produced about the subject or the authority, not about the compiler: law classification defects, missing observables, candidate-authority limits. Each with an owner and a suggested resolution. These are deliverables, not leftovers.

## 6. Unknowns still open

For each entry in `UNKNOWNS.yaml` whose status is not `resolved`: id, statement in one line, why it remains open after this campaign, and who resolves it. A closeout that reports zero open unknowns is presumed incomplete unless the campaign was scoped to resolve all of them, which this one was not.

## 7. Acceptance cases

`<passed> passed, <failed> failed, <not_run> not run` of 83. List every `not_run` with the reason it could not run. Do not convert `not_run` to `pass` by inspection.

## 8. What this closeout does not claim

No admission of v3.40.0. No conformance pass for the subject. No release or deploy readiness. No generalisation beyond the single measurement subject. No claim that the compiler's own build is fixture-backed.

## 9. Handback

Receipts with SHA-256, the PR diff summary, the commands run in order, and the smallest next decision the operator must make.

## v1.2.0 required disclosure

State which unknowns are source/design resolved, runtime measured, or deferred; include phase A compiled closure digest and independent phase B receipt digest separately. D2=1.0 does not certify automatic invention of semantic fixture cases. Publisher failure leaves a tested branch with an exact blocker, never a pretend PR URL.
