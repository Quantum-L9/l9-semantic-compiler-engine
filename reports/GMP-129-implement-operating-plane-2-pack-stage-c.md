# GMP-129

**Task:** Implement operating-plane@2 pack stage compiler: PROJECTION-014 exact declared major-version selection removal
**Tier:** RUNTIME

## TODOs

- T1: src/l9_semantic_compiler/passes/projection.py REPLACE Replace _succession_criterion with the PROJECTION-014 major-version break criterion and register breaking_changes as a mechanical profile field
- T2: tests/test_projection.py REPLACE Add positive and negative PROJECTION-014 major-version tests
