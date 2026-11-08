# GMP-131

**Task:** Build .cursor/plans/grammar_builder_pairs_3a7c91e2.plan.md
**Tier:** RUNTIME

## TODOs

- T1:  REPLACE Parameterize the pair. The grammars phase takes --projection and --composition (defaults l9.projection/architecture-intelligence@1 and l9.compose/architecture-intelligence@1) and --pack-dir (default docs/candidates/schema-grammar-<name>, where <name> is the projection id between '/' and '@'). The catalog and request phases take --pack-dir only (same default) and read projection and composition from that pack's draft report, so the three phases stay bound to one pair and cannot mix pins. REF_PREFIX becomes l9.candidate.schema-synthesis/<name>. OVERLAY is keyed by projection ref so the ADR-026 product_manifest overlay applies only to architecture-intelligence@1. The report records projection, composition and pack_dir.
- T2:  REPLACE Support the whole-document selector $ in _grammar_for: when a selector's head is empty, the grammar root becomes _scaffold(document) (an explicitly open object with structural fields only), merged with any field-level selectors of the same source. A whole-source selection of a document that carries its own top-level schema field drafts that field as type: string, never const, so source data cannot become an output identity marker.
- T3:  REPLACE Add tests: default arguments reproduce the architecture-intelligence pack dir, report path and refs; a named pair derives its own pack dir and refs; the ADR-026 overlay is not applied for another pair; $ yields a whole-document open grammar whose schema field is {type: string} with no const and no inferred constraint; the drafted $ grammar is accepted by project_selected_grammar; the catalog phase reads the pair from the report and refuses a report whose pack_dir differs from --pack-dir.

## Plan and kernel gates

PLAN_DOCUMENT, section receipt and kernel receipt (Improve → Recursive Alignment → Validate & Repair) all PASS for `.cursor/plans/grammar_builder_pairs_3a7c91e2.plan.md`.

## Validation

| Check | Result |
|---|---|
| V1 `pytest tests/test_build_schema_grammar_candidate.py` | 19 passed (13 new) |
| V2 default output byte-identity | the new builder, run with no pair arguments against `.github#219`'s pack authority revision `f9db38b`, reproduces all 24 committed grammars and the draft report byte for byte |
| V3 `ruff check` / `ruff format --check` | clean |
| V4 full `pytest` | 1391 passed, 3 skipped (pre-existing skips; none added) |

## Probe against the real use (scratch `.github` clone at `c9bbfaf`, rehearsal commits only)

- The three @2 pairs (each restored class keeps every @1 selector and adds `$`, so PROJECTION-014 sees no removed selection) compile 6 + 9 + 6 = **21 grammars, 0 inexpressible**.
- `schema-synthesize`: identity-assurance@2 exit 0, strategic-metacognition@2 exit 0, strategic-planning-context@2 exit 3 `candidate_pair_exceeds_size_limit` (2,000,000-byte output cap; not changed here).
- Registrations rendered by `registered_schema_documents()`; the real producer's `project` + `compose` PASS for both synthesized pairs with complete coverage and `dispatch_basis: verified_profile_output_schema_and_verified_source_class`. Restored payloads keep their own `schema` field (`l9.actor-registry/v1`, `l9.surface-registry/v1`, `l9.schema-definition/v1`).

Candidate only: nothing admitted; the dialect stays a candidate document in each pack.
