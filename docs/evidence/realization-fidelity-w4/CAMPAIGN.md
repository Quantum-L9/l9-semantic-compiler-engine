# Campaign sce-realization-fidelity-w4 — direction and supersession of #84

PR #84 was the strategic direction document for this compiler. It was closed unmerged by operator
decision D2 (2026-12-04): "Close #84 unmerged; the campaign ledger supersedes it". This file is that
supersession record. It carries #84's direction forward, corrects the one stale fact #84 states, and
lists the measures this campaign is judged by.

## Direction source

| Item | Value |
|---|---|
| PR | Quantum-L9/l9-semantic-compiler-engine#84, closed unmerged |
| Head | `9be394f3ebd5af1dd730871c400ba660f64a8313` |
| Document | `docs/roadmap/l9-blue-sky-strategic-analysis-semantic-foundation-semantic-compiler-engine.md` at that head |
| Read with | `git show 9be394f:docs/roadmap/l9-blue-sky-strategic-analysis-semantic-foundation-semantic-compiler-engine.md` |

The document says its rankings and sequence are "advisory judgments, not previously approved
operator decisions" (line 999). This campaign adopts the direction below under D2. Operator decisions
D1 (merge authority), D2 (this supersession) and D3 (no memory writes this campaign) bind the
campaign.

## Priority sequence carried from #84

1. **Now: realization fidelity and independent conformance.** #84 names these, with recursive
   improvement, as its top priorities: "Realization completeness and fidelity" and "Independent
   conformance amplification" (lines 944–947). It also ranks existing semantic consumption,
   realization fidelity and independent conformance "Very high" (lines 959–961).
2. **Next: governed evolution of existing products.** "Governed evolution: High, following
   realization closure" (line 963). Its sequence step 4 is "Extend from birth to governed evolution"
   (line 934).
3. **Products: State, then a materially different second product.** "Use State as the learning
   specimen, then establish the same realization and verification principles against a materially
   different product. The second product is essential" (line 1027).
4. **Selective semantic expansion.** "New semantic expressiveness: Selective" (line 964). Among its
   avoidances is "Expanding canonical semantics without demonstrated need or a credible consumption
   path" (line 952).
5. **Commercialization deferred.** "External commercialization: Deferred" (line 966).

`LADDER.md` gives the levels this sequence is measured against.

## Correction: #84's pin fact is stale

#84 states: "The compiler's pinned product-build authority remains v3.36.0, at dcd9d009" (line 29;
also line 305). That is no longer true. Two pin moves have landed since:

- **A04b** (#79) moved the pin from `dcd9d0092740756c19ac681d399bd438409bdc52` (v3.36.0) to
  `acbd296b0714d83000e4262c737e4aa34ace32d3` (v3.46.0).
  See `docs/evidence/realization-gap-2026-12/A04b-pin-move.md` lines 1 and 11–12.
- **A04c** (#88) moved it from `acbd296b` to `95015fcb19fa5125073d38b1f706088676853598` (v3.47.0,
  ADR-044). See `docs/evidence/realization-gap-2026-12/A04c-pin-move.md` lines 1 and 5.

On main (`11bc428`), the pin is
`_CANONICAL_AUTHORITY_REVISION = "95015fcb19fa5125073d38b1f706088676853598"`
(`src/l9_semantic_compiler/product/compiler.py:134`).

**Main pins `.github` `95015fcb` (v3.47.0), not `dcd9d009` (v3.36.0).** The conclusion #84 drew
from the stale fact needs restating. The catalogs are no longer behind, so the gap that remains is
**consumption**, not adoption: level 2 and above in `LADDER.md`. B02a consumes one admitted rule
family. B02b, B03b and D02 are blocked on owners other than this compiler.

## Acceptance measures

This campaign is judged by these measures, each taken with its counting rule and the revision it was
counted at:

1. **Obligations correctly resolved.** The admitted obligations that a product build resolves
   correctly, with every unresolved one routed to a named owner under the `LADDER.md` gap taxonomy.
2. **Installable and executable realizations.** Products that install from the compiled output and
   run (`LADDER.md` level 4).
3. **Independently verified behavior.** Behavior that an owner other than the compiler, such as an
   independent conformance runner, finds correct.
4. **Manual engineering still required.** What a person still had to write or decide after
   compilation, named for each product.
5. **Unchanged artifacts safely reused.** Artifacts carried unchanged across a revision or a
   successor, with proof that they are still correct for it.
6. **Time and effort to realize a comparable successor.** Measured against the same steps for the
   predecessor.
7. **Regression and escaped-defect rates.** Regressions caught before merge, and defects found after
   merge.

**Not success measures.** These are never reported as progress: generated file count, corpus size,
and percentage generated. #84 says the same thing: "Optimize obligations satisfied, not files or
lines generated" (line 905).

## Campaign lanes and records

- W4-REC (this PR) reconciles the adopted PRs #89, #90 and #91 (`REC/RECONCILIATION.md`) and defines
  the ladder (`LADDER.md`). #89 merged as `d75106f`, #90 as `11fb69d` and #91 as `e3a7e4a`. Under operator
  decision D5, this PR is reconciliation and campaign documentation only, and no other PR depends on
  it.
- `FRONTIER.md` is assigned later by CTO ASSIGN and is not part of this PR.
- W4-STATE and W4-WIT2 are this campaign's level-4 lanes (`LADDER.md`).
