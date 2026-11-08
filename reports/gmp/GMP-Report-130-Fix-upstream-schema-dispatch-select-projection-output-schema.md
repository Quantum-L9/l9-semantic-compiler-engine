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

## MEMORY_PREFETCH

namespace `l9-semantic-compiler-engine` · snapshot `4f53cda18c2b…` · checked_record_count 0 · conflicts 0 · policy `memory-phase-lock/v2`

## Design

- Successor profiles declare `payload_validation: {protocol: l9.payload-validation/source-class-dispatch@1}`.
  Output schema = registered schema whose own `schema_id` equals the verified profile's `output.schema`,
  governing exactly that profile; descriptor selected by the verified source class. Payload fields
  (a root `schema` included) never participate in dispatch.
- v1 envelope / digest / subject conventions unchanged. Baseline compilers refuse the unknown profile
  field, so they reject successor artifacts instead of reading them as v1.
- Legacy profiles keep `_payload_schema_criterion` unchanged.

## Validation

- `pytest` full suite before tests were added: 1241 passed, 1 skipped (no regressions).
- `tests/test_payload_validation_protocol.py`: 36 passed.
- Evidence (`docs/evidence/payload-validation-successor-2026-11-08/`): 7/7 restored `$` sources keep every
  field incl. `schema`; all criteria pass; exact-namespace composition; byte-identical replay;
  baseline 18215ae rejects @2 as producer and consumer (`UNKNOWN_SEMANTIC_OPERATOR`); admitted @1 pairs
  replay byte-identically across baseline and current (48 files).

## Residual

- `.github` must declare the `payload_validation` profile field, the `l9.source-class-payload-schema/v1`
  registration type and the strict descriptor dialect before any @2 pair is admitted.
