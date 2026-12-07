# W2-1: behavior-contract closure for `l9.cognitive-runtime.contract/mission-demand@1`

Campaign scu-2026-12, lane W2-1 (CTO answer to W2-RESOLVE Q1, operator decision D18 = B, 2026-12-07): realize Cog from its semantic specifications.

- The donor `l9-cognitive-runtime@50621935` is a read-only comparative witness and is not ported.
- No whole implementation is hand-written. Empty roots, placeholders and trivial tests stay forbidden.

This lane is docs-only. It changes no semantic root, nothing under `pack-v0.4/` (byte-identical, `SHA256SUMS.txt`), no W2 input and no code.

## Starting point (meaning preserved, not rediscovered)

| Root | Path |
|---|---|
| WorkflowSpec (WS), candidate-0.2 | `docs/evidence/cog-rebirth-01/pack-v0.4/semantic-source/workflow-spec.yaml` (byte-identical to `W2/run1/product/workflow-spec.yaml`) |
| ProductTopology (PT), candidate-0.2 | `docs/evidence/cog-rebirth-01/pack-v0.4/semantic-source/product-topology.yaml` (byte-identical to the W2 copy) |
| Prior authoring spec | `docs/evidence/cog-rebirth-01/pack-v0.4/evidence/prior-authoring-spec.yaml` (`behavior`, `conformance_obligations`, `realization_constraints`) |
| Admitted law reused | `Quantum-L9/.github@95015fcb`: `requirement_model.yaml`, `resolution_model.yaml`, `contracts.yaml` (`provenance-and-coordinate@1`), `projection_engine_contract.yaml` (canonical_json, semantic_digest) |

The Cog-local strengthening is written in one new file: `docs/evidence/cog-rebirth-01/behavior-contract/mission-demand-behavior.candidate.yaml`, clauses **B01–B10**. Each clause carries what it strengthens, what it reuses, why it is needed and a counterexample.

## W01–W14 to exact behavior clauses

"Determined by roots" means the root text plus admitted law already fixes one behavior. "Needs B" means a deterministic realization also needs the named Cog-local clause.

| Witness | Exact root clauses | Determined by roots? | Clauses added | Sufficient after W2-1? |
|---|---|---|---|---|
| COG-W01, all mandatory satisfied | WS L68 (baseline persists), L114-117 (satisfied_coverage), L118-124 (residual), L324-337 (report, `authorization_granted: false`) | No. "Trusted witness" and the record and report shapes are undetermined | B01, B02, B10 | Yes |
| COG-W02, one mandatory witness absent | WS L118-121, L306-307 (successful report can be unresolved), requirement_model L19-20 (non-compensable; preferences do not satisfy hard) | Partly; aggregation is undetermined | B02, B07, B10 | Yes, with B07 interim (UG-1) |
| COG-W03, stale, mismatched or invalid witness | WS L85-87, L114-117, L164; `provenance-and-coordinate@1` (non_current) | No. Which coordinates must match is undetermined | B02 (c) | Yes |
| COG-W04, self-declared satisfied flag | WS L85-87, L164 | No. "Trusted" is undetermined | B02 (d), INTERIM consumer reading pending Foundation R5-4 (UG-3) | Yes |
| COG-W05, equivalent requirements from two sources | WS L105-107; requirement_model L73-74 | No. There is no semantic-equivalence merge criterion | B03, not authored | **No: PENDING (U-06 admission)** |
| COG-W06, unknown activation condition | WS L76-78, L110-113, L121 | No. Establishing a condition is predicate satisfaction | B04, not authored | **No: PENDING (U-05 admission)**. Generic activation field is also routed as UG-2 |
| COG-W07, optional missing, hard satisfied | WS L118-121 ("Optional opportunities do not block"), L160-161; requirement_model L20, L75 | Partly; the report location is undetermined | B07 (soft excluded from overall result), B10 `optional_unmet` | Yes |
| COG-W08, irrelevant evidence or reordering | WS L125-139 (identity binds and excludes); prior-authoring-spec deterministic_boundary.invariance ("exact digest law must resolve before implementation") | No. canonical_json keeps sequence order and no digest law is named for this record | B05, INTERIM consumer reading pending U-07 (UG-4) | Yes |
| COG-W09, material change during fulfillment | WS L251-255, L304-305, L316-322; `provenance-and-coordinate@1` | Partly; the replan record form is undetermined | B05, B06 | Yes |
| COG-W10, new witness, unchanged demand | WS L136-139, L276-277 | Partly; the result-coordinate form is undetermined | B05 (evidence excluded), B10 `result_coordinates` | Yes |
| COG-W11, memory vs rule; unauthorized capability | WS L39-47, L162-165, L300, L337 | Yes. B09 only restates these as checkable behavior | B09 (restatement) | Yes |
| COG-W12, incompatible / unsat / ambiguous | WS L150-161; resolution_model result_domain L23-30; requirement_model L74 | No. Deciding unsat needs predicate representation and an equivalence criterion | B07 without `unsat` | **No: PENDING (U-05, U-06 admission)** |
| COG-W13, budget too small | WS L89-91, L306-307, L312-313 | No. No budget unit, and W13 permits blocked or partial | B08 (entry-count unit; explicit refusal per L91 and L313; a Cog-local narrowing of W13 to blocked, because a bounded partial report would need an entry-selection rule the roots do not give) | Yes |
| COG-W14, comparative read-only mission | WS L48-52 (independent validation), L359-365 | Not core behavior: a comparative experiment owned by independent validation | none | Out of contract. Realized by W5, not by the core |

**Result:** W01–W04 and W07–W11, W13 are deterministically realizable from WS + PT + admitted law + B01, B02, B05–B10; W02 rests on the interim aggregation rule B07 (UG-1). **W05, W06 and W12 are PENDING** until the Foundation successor for U-05 and U-06 is admitted (below). W14 is a validation obligation, not contract behavior.

## Genuinely missing Cog-local meaning (written)

| Clause | Gap in the roots | Justification |
|---|---|---|
| B01 | No field-level input shape | The admitted requirement_entry and resolution_record are reused. Nothing new is defined globally. |
| B02 | "Trusted" is undefined | Satisfaction becomes a checkable relation over supplied records. Cog evaluates no predicate itself (WS L39-47). **B02 (d) is INTERIM:** a consumer reading pending Foundation R5-4, evidence obligations (UG-3). It settles no meaning. |
| B03 | "Proven equivalent" has no criterion | **Not authored**: PENDING admission of U-06. Cog merges nothing. |
| B04 | No activation relation | **Not authored** (master ruling): condition truth is predicate satisfaction, U-05. A requirement with a declared condition goes to unresolved_applicability (restates WS L78). |
| B05 | No digest law named; canonical_json keeps order | The admitted canonical_json and semantic_digest are adopted by reference (as fixture_ir and product_manifest do), plus a Cog-local sort rule. **INTERIM:** a consumer reading pending U-07 (UG-4). U-07 is a typed UNKNOWN owned by the semantic authority, no digest basis is chosen, and B05 settles no meaning. |
| B06 | Replan reason has no form | Records the differing B05 fields. |
| B07 | No aggregation across per-requirement results | Interim only, pending UG-1. Cog assigns no `unsat` (U-05, U-06). |
| B08 | Budget has no unit; W13 leaves blocked and partial both open | Entry count is the only unit the record model defines. It narrows W13 to the explicit refusal L91 permits, because a partial report would need an entry-selection rule the roots lack. The roots themselves permit safe partial reporting (L91, L306-307, L312). |
| B09 | none (restatement) | Makes W11 checkable. |
| B10 | Report field names undefined | Needed for an independent oracle (W5). |

Nothing here moves into `.github`. Every clause is Cog-specific and carries the Cog contract ref.

## U-05 and U-06: operator decision (relayed by the master, 2026-12-07)

Both are now **architecturally resolved; Foundation candidate in preparation, not admitted**. Neither is authored here, in the Cog pack, or anywhere else. Only what the qualified successor determines will be realized, and no requirement meaning is invented.

| Id | Gap | Status | Owner | Pending until admission |
|---|---|---|---|---|
| U-05 | `requirement_model.yaml` `requirement_entry_contract.satisfaction_semantics` is untyped (L54-70), so there is no executable representation of a satisfaction predicate | architecturally resolved; Foundation candidate in preparation, not admitted | semantic authority (`Quantum-L9/.github`) | B04 (COG-W06); B07 `unsat` (COG-W12) |
| U-06 | `requirement_model.yaml` `closure_rules[1]` (L73) defines no semantic-equivalence merge criterion | architecturally resolved; Foundation candidate in preparation, not admitted | semantic authority (`Quantum-L9/.github`) | B03 (COG-W05); B07 `unsat` (COG-W12) |

Pending clauses: C7, C9, COG-W05, COG-W06 and COG-W12 stay PENDING until that admission. C7 and C9 are as named in the decision. In this contract's own numbering they correspond to B03, B04 and B07 `unsat`.

B02 represents no satisfaction predicate. It only restricts which supplied verification results Cog may accept.

### Ownership split (operator decision)

| Owner | Owns | Does not own |
|---|---|---|
| Compiler (`Quantum-L9/l9-semantic-compiler-engine`) | Generic typed-representation realization; deterministic normalization and lowering; dependency and provenance preservation | — |
| Cog (`l9-cognitive-runtime-next`) | Mission-relative satisfaction evaluation; the verified coverage relation; residual demand; demand currentness and reevaluation | Global requirement authority or resolution; the capability registry; evidence acquisition; independent conformance; external fulfillment |

### Guardrails (operator decision)

- `l9.contract/requirement-resolution@1` must not require future product-conformance evidence to close a build-time requirement.
- There is no compile↔verify cycle.

## Foundation rulings recorded (2026-12-07)

| Id | Item | Ruling | State in this lane |
|---|---|---|---|
| U-01 | RepositorySpec `product_binding.product_ref`. The W2 RS has `l9.product/l9-cognitive-runtime` (`W2/run1/product/repository-spec.yaml:13`), while the declared PT `product.id` is `l9.cognitive-runtime` (`product-topology.yaml:3`). | `product_ref` = `product.id`, per `.github@95015fcb semantics/product_kinds.yaml:163` (`subject_product_ref_equals_declared_product_id`) | **Resolved by that ruling.** The W2 RepositorySpec value is corrected by lane W2-U01, not here, so no W2 input is edited in this PR. |
| U-07 | The digest basis for generated outputs and Stage 15 `target_artifacts` is missing meaning. | Master ruling pending | **Typed UNKNOWN**, unresolved realization requirement, owned by the semantic authority (`Quantum-L9/.github`). Nothing is authored here. |

## Generic deficiencies routed upstream

These are routed to the CTO for the compiler or `.github` owner. They are not defined here as global meaning.

| Id | Deficiency | Owner | Interim in Cog |
|---|---|---|---|
| UG-1 | `resolution_model.yaml` defines five results but no aggregation or precedence across a set of per-requirement results. Every resolver that reports one overall result needs this, so it is generic. | `.github` semantic owner. Foundation routing: a new generic aggregation residual | B07 precedence, INTERIM; settles no meaning and is replaced by the owner's rule |
| UG-2 | `requirement_entry_contract` has no conditional-applicability (activation) field, although conditional requirements are generic | `.github` semantic owner. Foundation routing: folded into R5-7 (applicability) | B04, not authored (PENDING U-05) |
| UG-3 | `requirement_entry.evidence_requirement` is untyped, so "which verifier is trusted for this requirement" has no admitted shape | `.github` semantic owner. Foundation routing: folded into R5-4 (evidence obligations) | B02 (d) reads it as a declared verifier set, INTERIM consumer reading; settles no meaning |
| UG-4 | canonical_json and semantic_digest are defined inside `projection_engine_contract.yaml` and adopted per artifact by reference. There is no global digest law for derived records ("applicable existing canonicalization and digest law", WS L136). | `.github` semantic owner. Foundation routing: stays U-07, a typed UNKNOWN | B05 adopts by reference, INTERIM consumer reading; no digest basis is chosen |
| (existing) | WorkflowSpec schema and calculus not admitted (W2-RESOLVE, WS U03) | `.github` semantic owner | none |

## What this lane does not do

- No implementation, fixture, oracle or test.
- No conformance run.
- No ImplementationIR.
- No change to W2 gates. `repository_structure_realized` and the 7 unknowns are as recorded in `W2-RESOLVE.spec.md`.
- B01–B10 are candidate meaning. They become behavior only after owner acceptance and independent oracle authoring (W5).
