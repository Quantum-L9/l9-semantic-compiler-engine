# ADR-0016: Law IR query verdicts, and a solver binding that stays unknown until qualified

## Status

Proposed. Source: campaign SCE-BEHAVIORAL-REALIZATION-01, lane C2, 2026-12-23. Builds on
[ADR-0012](0012-authority-pin-v3.62.0-and-admitted-implementation-ir-v2.md), which moved the pin to
Semantic Foundation v3.62.0 (`218057b0`).

## Context

- v3.62.0 admitted `l9.schema/law-ir@1` and `l9.binding/validation/local-sat-law-ir@1`. The
  compiler's Stage 7 (laws) code predates both.
- `engine/local_sat.py` mapped SAT to pass and UNSAT to fail for every query. The admitted
  `law_ir.schema.yaml#result_mapping` says that only for `consistency` and `initial_consistency`.
  For `initial_invariant`, `inductive_preservation` and `refinement` it says the reverse: SAT is a
  counterexample. A `bounded_reachability` UNSAT is never a pass.
- There was no encoder. A caller supplied one, and asserted the binding's own admission.
- The admitted binding entry marks its four required capabilities `unknown` and its provider version
  `UNRESOLVED`. By the entry's own rule, `an_unpinned_or_unqualified_provider_leaves_stage_7_validation_unknown`.

## Decision

1. **The document check is a port of the Foundation reference validator**, not a smaller
   equivalent (`engine/law_ir.py`). Each of its rules is one the encoder relies on, or one the owner
   requires a refusal for. A document the schema rejects is `invalid` and never reaches the solver.
   It is stricter in one point. The reference's patterns end in `$`, which in Python also matches
   before a final line feed, so it accepts an id, a revision or a digest with one. The schema asks
   for a full revision and a semantic digest, so the compiler matches the whole string. The schema
   states no grammar for ids; the compiler reads the reference's pattern as the whole id.
   Every document it accepts has a digest. An integer of more than 4300 decimal digits has none,
   because Python does not write it, so the document is `invalid` (`structural`), and the detail names
   the place. The reference raises there. A model value that long, which only an observation can
   have, is recorded as its decimal text; the verdict stands.
2. **The encoder lowers the six query kinds as `query_kinds` states them** (`engine/law_encoding.py`):
   ordered first-match branches, frames, simultaneous updates, observations and bounds. It encodes
   the document's normal form, in a fresh solver context per query, so one `law_ir_digest` gives one
   solver input.
3. **Results follow `result_mapping`**, in one place (`local_sat.query_result`, `judge_law`): one
   record per query and one for the law, each with the `l9.receipt/validation@1` fields. The law
   passes only when no ceiling applies, every query passes and decision 8 leaves nothing open.
4. **The binding is read from the admitted catalog entry.** Identity, admission and qualification
   are not arguments and not constants. A capability counts as resolved only with status `provided`,
   a vendor basis and citations, recorded the way `l9.binding/provider/mongodb@1` records a fact, and
   a runtime qualification that was executed and passed. The basis is `vendor_statement`, or
   `inference_from_vendor_statements` with its `inference`; every citation has an `https` URL and a
   quote. The entry must also name the version and an artifact digest the compiler pins,
   and that artifact must be the solver installed here (decision 9). Anything else is a named gap.
5. **An unqualified binding narrows every query and law result to `unknown`**, with the typed reason
   `binding_capability_unknown` or `binding_provider_unresolved`. The solver still runs. Its raw
   answers and models are recorded as evidence and decide nothing.
6. **The stage takes its most severe law** (`invalid`, `fail`, `unknown`, `pass`). The Foundation
   defines the result of one law, not of several. This order never reports a law better than it is.
7. **The only qualified binding is in the tests** (`tests/law_ir_authority.py`,
   `unadmitted_qualified_catalog`). Production reads the binding from the lock's pinned bytes, and no
   lock can carry that document under the compiler's pin.
8. **Every entry of `solver_obligations` is accounted for.** A law with one that is undecided or
   violated is never `pass`; the law record names it under `evidence.solver_obligations`, with the
   typed reason `solver_obligation_unsatisfied` where no other reason explains it.

   | Obligation | How |
   |---|---|
   | The source digest equals the semantic digest of the owner record at its revision | Decided from owner bytes the caller supplies (`law_owner_artifacts`, keyed by owner, artifact and revision). Without them it is undecided |
   | A guard unsatisfiable within bounds is vacuous and is reported | The solver is asked for each branch guard. A `consistency` query cannot show a dead guard while another branch applies |
   | Every query result is a validation receipt, and unknown is never pass | Holds by construction |
   | No result is pass with an `unbounded_domain` entry; a `bounded_reachability` UNSAT is never pass | Holds by construction for the law. For a `consistency` query see "Not decided here" |
   | An entry a later schema adds | Undecided until this compiler realizes it |

   A source digest that differs, and a record or artifact that is missing at the revision, make the
   law `unknown`, not `invalid`: `law_result` gives them no result of their own, so its "Otherwise
   UNKNOWN" applies. A `fail` stays `fail`.
9. **The named artifact is compared with the installed solver, by its files.** Neither the version
   string nor the installed metadata can do it: all nine locked artifacts have one version, the
   installer writes `RECORD`, and nothing installed names the wheel's digest. The compiler records,
   for each locked wheel, a digest of its package files, computed from the wheel. At run time it
   digests the installed package files and asks the dynamic loader which file the solver's functions
   came from, because z3 looks for its library in the working directory first. The gap
   `provider_artifact_is_not_shown_to_be_the_installed_solver` remains for another platform's wheel,
   a build of the source archive, changed, missing or extra files, a library from elsewhere, and a
   platform without `dladdr` (Windows). What this does not show: that no code changed the solver in
   memory after it was loaded. The files are read only for an entry that names a locked artifact.

## Consequences

- With the stage catalogs and `law_ir.schema.yaml` in the lock (lane C1), Stage 7 is
  `unknown`/`inputs_unresolved`: no product field carries law documents. A supplied law stays
  `unknown`/`binding_capability_unknown`. A malformed one is `invalid` and blocks.
- A lock without the binding entry (every revision before v3.62.0) keeps `solver_unregistered`.
- When the owner qualifies the binding, query verdicts become live from the catalog alone, if the
  entry records the qualification in the shape decision 4 reads, and only where the artifact it names
  is installed: one digest covers one platform. A law `pass` also needs the owner's bytes. The admitted catalog has no example of an
  executed runtime qualification or of an artifact digest, so
  `runtime_qualification_obligation: {status: executed, verdict: pass}` and
  `provider.artifact_digest` are the compiler's reading. `mongodb@1` keeps the qualification out of
  the fact, and the Foundation records an executed one as a receipt with a `verdict`
  (`technology_capabilities.yaml` `runtime_receipt`), but no text says where a validation binding
  names that receipt. Another shape or outcome stays a gap, never a pass.
- `result_narrowing`, which Foundation check RC-049 permits a binding to declare, is refused here
  until an admitted entry uses it.

## Not decided here

- Whether the binding is qualified: `Quantum-L9/.github`.
- How a product supplies law documents and the owner bytes they are compared with, and who derives
  the documents. No admitted field exists. Whoever supplies the bytes answers for them being the
  owner's at that revision; the bytes cannot show it.
- The grammar of `law.source.locator`. The schema states none. The compiler reads the two forms the
  Foundation's specimens use, `field` and `field[id=value]`; any other leaves the source undecided.
- Whether a law whose source digest is wrong is `invalid`. `error_taxonomy.yaml` has
  `INVALID_SOURCE` and `STALE_SOURCE` with that result, and the law-ir schema does not use them.
- The digests of `law.supporting`. No obligation names them, so they are not compared.
- Whether a `consistency` SAT may be `pass` in a law with an `unbounded_domain` entry:
  `result_mapping.verdicts` says yes and `solver_obligations` says no result is. The compiler follows
  `result_mapping`; the law is `unknown` either way.
- Whether the declared bounds are as wide as the owner law's domain. `bounds_escape` says the
  document alone cannot decide it, and no obligation asks the solver to.

## Evidence

- `tests/test_law_ir_document.py`, `tests/test_law_ir_solver_oracle.py`,
  `tests/test_mi_activation_i1_local_sat.py`
- `docs/campaigns/SCE-BEHAVIORAL-REALIZATION-01/C2.md` and `evidence/local_sat_runtime_qualification.json`
