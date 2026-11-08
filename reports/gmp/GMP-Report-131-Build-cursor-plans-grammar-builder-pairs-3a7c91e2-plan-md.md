# GMP-131

**Task:** Build .cursor/plans/grammar_builder_pairs_3a7c91e2.plan.md
**Tier:** RUNTIME

## TODOs

- T1:  REPLACE Parameterize the pair. The grammars phase takes --projection and --composition (defaults l9.projection/architecture-intelligence@1 and l9.compose/architecture-intelligence@1) and --pack-dir (default docs/candidates/schema-grammar-<name>, where <name> is the projection id between '/' and '@'). The catalog and request phases take --pack-dir only (same default) and read projection and composition from that pack's draft report, so the three phases stay bound to one pair and cannot mix pins. REF_PREFIX becomes l9.candidate.schema-synthesis/<name>. OVERLAY is keyed by projection ref so the ADR-026 product_manifest overlay applies only to architecture-intelligence@1. The report records projection, composition and pack_dir.
- T2:  REPLACE Support the whole-document selector $ in _grammar_for: when a selector's head is empty, the grammar root becomes _scaffold(document) (an explicitly open object with structural fields only), merged with any field-level selectors of the same source. A whole-source selection of a document that carries its own top-level schema field drafts that field as type: string, never const, so source data cannot become an output identity marker.
- T3:  REPLACE Add tests: default arguments reproduce the architecture-intelligence pack dir, report path and refs; a named pair derives its own pack dir and refs; the ADR-026 overlay is not applied for another pair; $ yields a whole-document open grammar whose schema field is {type: string} with no const and no inferred constraint; the drafted $ grammar is accepted by project_selected_grammar; the catalog phase reads the pair from the report and refuses a report whose pack_dir differs from --pack-dir.
