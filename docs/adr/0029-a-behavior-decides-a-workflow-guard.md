# ADR-0029: A named behavior decides a workflow guard, and a package carries the behaviors it attests

## Status

Proposed. Source: campaign SCE-FULL-PRODUCT-REALIZATION-01, 2026-12-29. Closes SCE-FPR-B10.

## Context

- Every guard of a WorkflowSpec stayed a residual obligation, because a guard is a name and not a predicate.
- Foundation v3.66.0 lets a transition name what decides it: `decided_by: {behavior, outcome}`
  (`workflow_calculus.yaml#decided_guard`). The behavior is the product's own, or one that exactly one consumed package
  attests.
- A compiled package stated the reference and digest of a behavior document and did not hold the document. The outcome a
  guard names could therefore not be checked. The topology schema already treats a package that "does not carry the
  attested behavior document" as an unresolved composition.

## Decision

1. **`passes/decided_guard.py` discharges such a guard** after the workflow is lowered. The lowered guard names the
   behavior, its digest, the outcome and the package that attests it. The calculus' five refusals make the WorkflowSpec
   invalid. A behavior nothing answers for leaves the guard the residual it was, and says why.
2. **Ambiguity is read over the lowered edges.** `any_nonterminal_state` counts for every state it stands for.
3. **The call stays undeclared, and the guard says so.** Neither the workflow nor the calculus states who calls the
   behavior or how its request names the state and the event. Whoever generates the call has to settle it.
4. **A signal alone no longer takes such a transition.** `advance` refuses it: the event is not the decision.
5. **A package carries each behavior document it attests**, in `evidence/behavior-contracts/`, listed in its manifest like
   every other file. The generated behavior names the path in `behavior_contract_path`. A reader checks the document
   against the attested digest. An older package has no such path and answers for nothing.
6. **Only the current pin is lowered this way.** A replay of an earlier revision keeps its residual guards.
7. **The packaged WorkflowSpec schema and workflow calculus are the bytes of the current pin.** The two copies in the
   assumed bundle are again byte-identical to the admitted files.

## Consequences

- Advertising-Bot's service, unchanged: 33 of 33 guards are decided by one behavior of its core, and no residual is left.
  Compiled without the core's package, all 33 stay.
- Every package with a generated behavior gains one file for each and a new manifest digest, so what consumes it is
  compiled again. No generated module changes.
