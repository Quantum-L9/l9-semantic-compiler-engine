# Schema synthesis correctness: L9-COMPILER-SCHEMA-SYNTHESIS-CORRECTNESS-01

**Disposition: ENGINEERING_COMPLETE.** The compiler fixes and their deterministic, fail-closed tests meet every applicable engineering gate. Activating the successor protocol still depends on owner-only governance inputs, listed under "Unresolved canonical inputs". The successor stays candidate-only and disabled for consumers. Nothing was registered, admitted, released or merged. No `.github` file was touched, including PRs #210, #211 and #214 and releases v3.27.0 and v3.28.0. Historical v1 validation semantics are unchanged.

Stacked on PR #26 (`84bd37e9489d4159e6b569910b335f683e2238a9`).

## Starting state and confirmed defects

Inspected at PR #26 head `84bd37e`.

| Defect | Status at `84bd37e` | Code coordinates |
|---|---|---|
| S1 observations become law | **Confirmed** | `passes/schema_derivation.py`: `_derive`, `_derive_object` (keys present in every observation become `required`), `_derive_array` (`min_items` from the observed length), the identity `enum` path, and `derive_schema_pair` writing normative v1 documents. |
| S2 declared but unenforced constraints | **Confirmed in v1**, not in the candidate dialect | `passes/validate.py`: `schema_violations` evaluates `min_items` and `items` only for type `array` (so `string_list` + `min_items` is ignored), ignores `additional_properties` and unknown keywords, and skips null non-required properties. `_symbolic_type_valid` has no `integer`/`number`. `passes/schema_derivation.py` emitted `string_list` + `min_items` into v1 documents. The candidate dialect `passes/schema_candidate_v2.py` (`_descriptor`, `_validate`) already enforces every keyword it accepts. |
| S3 `$` collides with schema identity | **Confirmed in v1**, by design | `engine/registry.py`: `CanonicalAuthority.schema_defining` resolves by `properties.schema.const`; `passes/projection.py`: `_payload_schema_criterion` then checks the same const against the payload. The candidate dialect treats payload `schema` as data, but no API bound an artifact envelope to a candidate pair. |
| S4 union dispatch | **Partly confirmed** | The candidate pair keeps per-class shapes (`schema_candidate_v2._candidate`), but `validate_candidate_projection` took a caller-supplied class/ref with no envelope binding. v1 projection schemas are unions by top-level field name. |
| S5 selection soundness | **Not reproduced** | `engine/schema_grammar_projection.py`: `project_selected_grammar` drops `min_items` across filters and partial arrays, filters `required` to selected fields, and fails closed on heterogeneous wildcard masks. Coverage gaps closed with tests. |
| S6 coordinate verification | **Not reproduced** | `passes/schema_synthesis_binding.py`: `_resolve_candidate_inputs` verifies every pin. Coverage gap: no test mutated each coordinate on its own. |

## Changes

| Commit | Defect | Change |
|---|---|---|
| `e44a735` | S2 | `passes/schema_capabilities.py`: v1 and candidate-v2 capability matrices, each row probed against the real validator; `v1_unenforced_constraints()`. v1 unchanged. |
| `0a9c8dd` | S1 | `passes/schema_derivation.py` rewritten: `observe_profile_pair` reports `normative: false` observed facts and typed `unresolved` source class / field path entries; never emits a schema. `schema-derive` CLI exits 3 (`unknown`), and writes the observation report only on request. |
| `0a0a703` | S3, S4, DOD-09 | `passes/schema_candidate_dispatch.py`: `validate_projection_artifact` and `validate_composed_artifact` dispatch by pinned envelope identity (envelope schema and digest, profile ref and digest, source ref and raw-blob digest), never by payload fields. |
| `5292b43` | S5, S6 | Selection-soundness tests; per-coordinate mutation tests over 49 request coordinates. |

## Supported schema-dialect capability matrix

Generated from `passes/schema_capabilities.py`; `tests/test_schema_capabilities.py` runs every row against the real validator.

| Dialect | Type | Keyword | Enforced | Note |
|---|---|---|---|---|
| `l9.schema-definition/v1` | `string` | `type` | yes | blank strings fail |
| `l9.schema-definition/v1` | `string` | `const` | yes |  |
| `l9.schema-definition/v1` | `string` | `enum` | yes |  |
| `l9.schema-definition/v1` | `boolean` | `type` | yes |  |
| `l9.schema-definition/v1` | `boolean` | `const` | yes |  |
| `l9.schema-definition/v1` | `string_list` | `type` | yes | items must be non-blank strings |
| `l9.schema-definition/v1` | `string_list` | `min_items` | **no** | min_items is evaluated only for type array |
| `l9.schema-definition/v1` | `string_list` | `items` | **no** | items is evaluated only for type array |
| `l9.schema-definition/v1` | `array` | `type` | yes |  |
| `l9.schema-definition/v1` | `array` | `min_items` | yes |  |
| `l9.schema-definition/v1` | `array` | `items` | yes |  |
| `l9.schema-definition/v1` | `array` | `max_items` | **no** | keyword not recognized |
| `l9.schema-definition/v1` | `object` | `type` | yes |  |
| `l9.schema-definition/v1` | `object` | `required` | yes |  |
| `l9.schema-definition/v1` | `object` | `properties` | yes |  |
| `l9.schema-definition/v1` | `object` | `fields` | yes | alias of properties |
| `l9.schema-definition/v1` | `object` | `additional_properties` | **no** | keyword not recognized; objects are always open |
| `l9.schema-definition/v1` | `object` | `properties.null` | **no** | a null value of a non-required property is never checked |
| `l9.schema-definition/v1` | `string` | `required` | **no** | required is evaluated only for type object |
| `l9.schema-definition/v1` | `string` | `pattern` | **no** | keyword not recognized |
| `l9.schema-definition/v1` | `integer` | `type` | **no** | type not recognized: every value, including integers, is rejected |
| `l9.schema-definition/v1` | `number` | `type` | **no** | type not recognized: every value, including numbers, is rejected |
| `l9.schema-dialect/candidate-v2@1` | `string` | `type` | yes |  |
| `l9.schema-dialect/candidate-v2@1` | `string` | `const` | yes |  |
| `l9.schema-dialect/candidate-v2@1` | `string` | `enum` | yes |  |
| `l9.schema-dialect/candidate-v2@1` | `boolean` | `type` | yes |  |
| `l9.schema-dialect/candidate-v2@1` | `boolean` | `const` | yes |  |
| `l9.schema-dialect/candidate-v2@1` | `integer` | `type` | yes |  |
| `l9.schema-dialect/candidate-v2@1` | `integer` | `enum` | yes |  |
| `l9.schema-dialect/candidate-v2@1` | `number` | `type` | yes |  |
| `l9.schema-dialect/candidate-v2@1` | `null` | `type` | yes |  |
| `l9.schema-dialect/candidate-v2@1` | `string_list` | `type` | yes |  |
| `l9.schema-dialect/candidate-v2@1` | `string_list` | `min_items` | yes |  |
| `l9.schema-dialect/candidate-v2@1` | `array` | `items` | yes |  |
| `l9.schema-dialect/candidate-v2@1` | `array` | `min_items` | yes |  |
| `l9.schema-dialect/candidate-v2@1` | `object` | `required` | yes |  |
| `l9.schema-dialect/candidate-v2@1` | `object` | `fields` | yes |  |
| `l9.schema-dialect/candidate-v2@1` | `object` | `additional_properties` | yes |  |

Candidate-v2 descriptors that fail closed (`UNKNOWN_SEMANTIC_OPERATOR`) before any payload is evaluated: `unknown_keyword`, `unknown_type`, `missing_type`, `min_items_on_scalar`, `items_on_string_list`, `array_without_items`, `object_without_openness`, `unrestricted_open_object`, `required_without_descriptor`, `const_type_mismatch`, `object_const`, `negative_min_items`.

## Regression fixtures by defect

| Defect | Tests |
|---|---|
| S1 | `tests/test_schema_derivation.py`: identical values → no `const`; observed ids → no `enum`; universal presence → no `required`; observed and filtered cardinality → no `min_items`; governing const/enum/required preserved with provenance; missing grammar → UNKNOWN; observation report non-normative, deterministic, never overwritten. |
| S2 | `tests/test_schema_capabilities.py`: every v1 row (historical behavior pinned); every v2 row with a positive and a negative probe; strict successor rejects empty `string_list` below `min_items`; 12 unsupported descriptors fail closed. |
| S3 | `tests/test_schema_candidate_dispatch.py`: whole-document `$` fixtures named for `strategic_plan_graph_schema`, `affected_strategic_closure_schema`, `strategic_planning_episode_schema`, `strategic_plan_revision_candidate_schema`, `strategic_plan_metacognitive_analysis_schema`, `actor_registry` and `surface_registry`. They prove every field including `schema` is preserved; embedded `type`/`required`/`properties` are data and never executed; a changed source `schema` field does not change dispatch; removing it does not resolve the collision; unknown or mismatched envelope identity fails closed. |
| S4 | Same file: `authority_model` / `artifact_model` `authority_classes` keep separate shapes; wrong-shape, swapped-identity, omitted, duplicated and unexpected components or namespaces fail. |
| S5 | `tests/test_schema_selection_soundness.py`, plus the existing `tests/test_experimental_grammar_projection.py`. |
| S6 | `tests/test_schema_coordinate_mutations.py`: each of 49 coordinates mutated alone. Verified coordinates fail typed; caller-asserted identities fail a consistency check or change the provenance-labelled result; none reproduces the original bytes. |
| DOD-09 | `tests/test_schema_candidate_dispatch.py` `_oracle`: an independent dialect reading with no compiler imports. It agrees with every verdict on valid, missing-field, extra-field, wrong-type and source-swapped cases. |

## Determinism (DOD-06)

Two fresh processes per command, with a minimal environment:

- `schema-synthesize` on a pinned synthetic request: stdout byte-identical (`sha256:bc2d1c1b651f99f49b3daecb60d8f482c8beea1b1e1e35d6f0b057c723f498c5`), stderr empty. Output digests: projection `sha256:4dc1c776…`, composition `sha256:902ba1fe…`, provenance `sha256:8004fe98…`.
- `schema-derive` (UNKNOWN diagnostics): observation reports byte-identical (`sha256:b11cd54f…`); stdout identical except the caller-chosen report path.
- S6 mutation tests prove a material coordinate change never reproduces the prior bytes.

## Legacy producer and consumer compatibility (DOD-07)

`run_compatibility.py` (this directory) ran the real, unmodified binaries:

- old producer: `l9-semantic-compiler` at `943db9a462d35ba66771a700ece77c746295f591`;
- new compiler: this branch;
- old consumer: Cursor-Governance `8e4b352a` bundle driver and `verify_architecture_intelligence.py`;
- authority: a local commit whose tree equals `.github@290bcd90` (tree `4de9e667e531f7551f99bacac2829d093d8db1b9`).

Results, all 20 assertions passing:

- **v1 unchanged.** Old and new compilers both project `architecture-intelligence`, `pr-audit` and `authority-resolution` to PASS and emit byte-identical v1 artifacts.
- **New compiler is a drop-in v1 producer.** The old driver builds bundles with both compilers. The old consumer verifies both (`BUNDLE_VERIFIED`, candidate mode, exit 5), and the two bundles are byte-identical.
- **Genuine candidates are never accepted as v1.** A candidate projection document placed where a v1 artifact schema is registered is refused by both the old and new producer (exit 2, "not declared canonical"). The old consumer rejects a candidate projection document and a candidate pair placed as a projection artifact (`REJECTED`, exit 1).
- **The successor refuses v1 and forged input.** `schema-candidate-check` refuses a v1 projection artifact and a candidate pair carrying the v1 lookup marker.

Raw logs, requests and the assertion summary are in `compatibility-run-1.zip` (SHA-256 in `compatibility-run-1.zip.sha256`).

The previously recorded legacy hazard still holds and is not changed here: a hand-forged, canonical-looking descriptor carrying the v1 `properties.schema.const` marker is resolved and under-validated by the old producer. No candidate this compiler emits carries that marker. The successor protocol stays disabled for consumers.

## Gates

| Gate | Result |
|---|---|
| DOD-01 no unsupported inference | PASS (S1 tests) |
| DOD-02 validator and generator agree | PASS (capability matrices; candidate synthesis emits only the strict dialect, which rejects unsupported descriptors) |
| DOD-03 source content preserved | PASS (seven whole-document fixtures) |
| DOD-04 source dispatch | PASS (swap tests) |
| DOD-05 selection soundness | PASS |
| DOD-06 determinism | PASS |
| DOD-07 compatibility | PASS (safe rejection and unchanged v1); the successor is not enabled |
| DOD-08 no regression | make check PASS, make validate PASS, full suite 1190 passed, 0 failed, 0 skipped (with the real-candidate root set); Architecture Intelligence and PR Audit projection, composition and receipt behavior unchanged at the pinned coordinates (compatibility run) |
| DOD-09 independent oracle | PASS |
| DOD-10 workflow | `schema-synthesize` and `schema-candidate-check` (generation and check), `schema-derive` (observation and unresolved inputs), `passes.schema_candidate_dispatch` (dispatch API); documented in README.md |

## Unresolved canonical inputs (owner-only)

1. Owner-reviewed source-field grammars for every source class a profile selects. For the nine profile pairs of `.github` #211, that is 21 classes; `invariants` and `contracts` are needed by all nine.
2. An owner-approved synthesis operation contract and source-grammar bindings at a governance revision.
3. Approval of the candidate dialect `l9.schema-dialect/candidate-v2@1`, which is a local proposal today, and of its registered capabilities.
4. A protocol/version boundary that lets consumers request candidate-v2 dispatch. Until then the successor is not enabled, and v1 consumers keep resolving schemas by `properties.schema.const`.
5. A consumer change (Cursor-Governance) to verify artifacts through envelope-identity dispatch. Real old/new consumer replay of an enabled successor has not been performed because nothing is enabled.

## Out of scope, not done

- The 20 schemas in `.github` PR #214 were not regenerated or compared.
- No independent consumer replay of the successor is claimed.
