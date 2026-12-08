# D22W-MAP: typed `additional_properties` in the candidate-v2 dialect

Lane D22W-MAP (scu-2026-12). It closes the generic realization gap the Foundation CTO routed under operator decision D22W (2026-12-07): "the compiler cannot realize an adequately specified type".

The type is a contract-local typed mapping: an object whose keys are free contract-local strings and whose values all share one declared type. Its first consumer is `contracts[].outcomes` in `l9.projection/strategic-planner-value@2` (`.github` #326 @ 0053f3d, candidate). Nothing in this lane is specific to that consumer.

Binding decisions: D1–D7 and D18. D22W: an untyped position gets an explicit, source-owned type, and a gap in the realizable type goes to the compiler as a bounded generic lane with negative witnesses.

## Gap at base

At base, `passes/schema_candidate_v2.py` `_descriptor` (L254-284 @ 40a60d0, unchanged at 289ef23) gives an `object` only `type`, `fields`, `required` and a **boolean** `additional_properties`. A string-to-string map could only be written in one of two ways:
- `additional_properties: true` with empty `fields`, which is refused as `unrestricted_open_object`;
- `true` beside a placeholder field, which leaves the values unchecked.

Neither is lawful under D22W.

## Change

The change is limited to `src/l9_semantic_compiler/passes/schema_candidate_v2.py`.

- **Dialect.** `additional_properties` is now one of two forms:
  - a boolean, with its exact prior meaning;
  - a **value descriptor**: a mapping that carries `type`. Example: `additional_properties: {type: string}`.
- **Preflight (`_descriptor`).** A value descriptor is validated recursively by the same `_descriptor` rules, at path `<object>/additional_properties`. This happens before any payload value is read. Every existing failure therefore applies inside it, including unknown keywords, an unsupported type, a const/enum type mismatch and a nested unrestricted open object.
- **Openness.**
  - `true` with empty `fields` is still `unrestricted_open_object`.
  - A typed value descriptor with empty `fields` is accepted. Its values are typed, so it is not an unrestricted open object.
- **Required keys.** A key listed in `required` must still have its own descriptor in `fields` (`required_field_missing_descriptor`).
- **Keys.** Keys remain JSON strings. A non-string key is refused by `_check_json` (`non_string_mapping_key`).
- **Payload (`_validate`).** This covers `validate_descriptor_payload` and both candidate entry points.
  - A key named in `fields` is validated against its field descriptor, as before.
  - Every other key is checked against the openness:
    - `false`: refused with `additional_property_not_allowed`;
    - `true`: accepted unchecked, as before;
    - value descriptor: the value is validated recursively against it, and a violation carries its own named diagnostic (`type_mismatch`, `enum_mismatch`, …) at `payload/…/<key>`.
- **Budget and DoS.** Nothing new is needed:
  - Preflight charges one work unit per descriptor and creates one path level per value descriptor.
  - Evaluation charges one unit per key and one per typed value, from the shared budget.
  - The JSON node, depth, path-byte and path-depth limits apply to the value descriptor and to the payload exactly as before.
  - Recursion stays bounded by `_MAX_DEPTH` / `_MAX_PATH_DEPTH`.

## Decision recorded (lane-local)

**Diagnostic for a non-descriptor value.** A value that is neither a boolean nor a mapping carrying `type` keeps the historical reason `object_additional_properties_not_boolean`. Examples: `None`, numbers, strings, lists, `{}`, `{fields: {}}`.

That reason name is retained on purpose. The existing parametrised witness `test_non_boolean_openness_is_unknown` asserts it for `{}`. Keeping it gives every existing descriptor a byte-identical result, and no existing test changes.

A mapping with `type` is a value descriptor. Its defects are reported at `descriptor/…/additional_properties` with the recursive reason.

## Witnesses

New tests are in `tests/test_schema_candidate_v2_typed_map.py`, registered in `Repo.mk` `repo-test-fast` at its sorted position.

| Kind | Witness |
|---|---|
| negative | non-descriptor values (`None`, `0`, `1`, a string, `[]`, a list of descriptors, `{}`, `{fields: {}}`) → `object_additional_properties_not_boolean` |
| negative | unsupported value type (`any`, `map`, `String`, `""`, `None`, `1`, `["string"]`) → `missing_or_unsupported_type` at `descriptor/additional_properties` |
| negative | unknown keyword, const type mismatch, and nested `true`-with-empty-fields inside the value descriptor |
| negative | an invalid value descriptor fails as Unknown before the payload is read |
| negative | a payload value of the wrong type (`1`, `1.5`, `true`, `null`, `[]`, `{}`, `["a"]`) → `type_mismatch` at `payload/<key>`, also through `validate_candidate_projection` |
| negative | an enum-typed value outside the enum → `enum_mismatch` |
| negative | a required key without a field descriptor; a non-string payload key |
| negative | nested value descriptors over the path-depth limit and over the JSON depth limit; a payload over the path-depth limit; a wide map over the node limit; a work limit reached only through typed-value charges → `evaluation_work_limit_exceeded`, with the per-key charge measured exactly |
| unchanged | `true` with empty fields is still `unrestricted_open_object`; `false` is still `additional_property_not_allowed` |
| positive | string-to-string map; empty map; map coexisting with `fields` and `required`; nested maps; typed map in a composition |
| byte-identity | every pre-existing test in the candidate-v2 suites passes unchanged: `test_schema_candidate_v2.py`, `test_candidate_grammar_openness.py`, `test_schema_candidate_synthesis.py`, `test_schema_synthesis_end_to_end.py`, `test_candidate_legacy_collision.py`, `test_payload_validation_protocol.py`, `test_schema_capabilities.py`, `test_schema_candidate_dispatch.py`, `test_candidate_projection_work_budget.py`, `scu_2026_12_audit/test_audit_117_*` |

## Foundation follow-up (not done here)

The dialect is mirrored in `Quantum-L9/.github` `semantics/vocabulary.yaml`, term `strict_descriptor_dialect` (L1354-1364 @ aa10386). Its definition currently reads "additional_properties (explicit boolean)".

**The Foundation must update that record** to state that `additional_properties` is an explicit boolean or a value descriptor validated recursively, and that a typed value descriptor with empty `fields` is not an unrestricted open object. Until the Foundation does so, the vocabulary record lags the implementation for this keyword.

This lane does not edit `.github`.

## Non-goals

This lane adds no opaque or `any` type and weakens no check. It makes no `.github` edit and adds no Cog-specific logic. It changes nothing outside candidate-v2. Other descriptor consumers are untouched: `schema_capabilities`, `fixture_ir`, `conformance_ir` and the legacy `validate` interpreter.
