# GMP-131

**Task:** Apply compiler_b2_b3_fix.patch (B2 selector work reservation, B3 shared trace provenance) so .github PR #219 architecture-intelligence@1 synthesizes all 24 sources under unchanged ceilings
**Tier:** RUNTIME

## TODOs

- T1: src/l9_semantic_compiler/engine/schema_grammar_projection.py REPLACE B2: charge per-selector projection work by parsed steps; keep document bytes reserved once; wildcard/filter selectors keep per-selector expansion allowance
- T1.2: tests/test_candidate_projection_work_budget.py REPLACE B2: charge per-selector projection work by parsed steps; keep document bytes reserved once; wildcard/filter selectors keep per-selector expansion allowance
- T2: src/l9_semantic_compiler/passes/schema_candidate_synthesis.py REPLACE B3: one constraint trace per keyword naming both candidates; grammar coordinate referenced once via provenance.sources (no per-trace copy)
- T2.2: tests/test_schema_candidate_synthesis.py REPLACE B3: one constraint trace per keyword naming both candidates; grammar coordinate referenced once via provenance.sources (no per-trace copy)
- T2.3: tests/test_schema_synthesis_end_to_end.py REPLACE B3: one constraint trace per keyword naming both candidates; grammar coordinate referenced once via provenance.sources (no per-trace copy)
- T2.4: tests/test_candidate_grammar_openness.py REPLACE B3: one constraint trace per keyword naming both candidates; grammar coordinate referenced once via provenance.sources (no per-trace copy)
