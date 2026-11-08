# GMP-130

**Task:** Fix upstream schema dispatch: select projection output schema from verified profile metadata and source class, never from payload schema field; successor protocol with v1 preserved
**Tier:** RUNTIME

## TODOs

- T1: src/l9_semantic_compiler/passes/schema_candidate_v2.py REPLACE Strict single-descriptor validator exported from the candidate-v2 interpreter
- T2: src/l9_semantic_compiler/engine/registry.py REPLACE Explicit registered-schema resolution by declared schema identity (never by payload marker)
- T3: src/l9_semantic_compiler/passes/payload_validation.py REPLACE Successor payload-validation protocol: profile protocol, registered schema, source-class dispatch, composition namespaces, receipt binding, registered-schema rendering from candidate pairs
- T4: src/l9_semantic_compiler/passes/projection.py REPLACE Wire successor protocol into project/verify/compose/verify-composed; legacy v1 path unchanged
- T5: tests/test_payload_validation_protocol.py REPLACE Successor protocol tests: field preservation, dispatch, isolation, tamper, composition, determinism, v1 replay
- T6: docs/evidence/payload-validation-successor-2026-11-08/run_evidence.py REPLACE Evidence: real seven sources at .github HEAD and baseline-binary rejection probe
- T6.2: docs/evidence/payload-validation-successor-2026-11-08/README.md REPLACE Evidence: real seven sources at .github HEAD and baseline-binary rejection probe
- T6.3: docs/evidence/payload-validation-successor-2026-11-08/evidence.json REPLACE Evidence: real seven sources at .github HEAD and baseline-binary rejection probe
