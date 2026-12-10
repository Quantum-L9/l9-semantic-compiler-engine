# C2 base: fixture-IR schema dispatch with only v1 bound (merge-early)

Campaign CONV-STATE-12-10, lane C2, split under the CTO's merge-early directive (B9): this part does
not depend on the `Quantum-L9/.github#346` candidate and is mergeable on its own. The
candidate-bound part (the `l9.fixture-ir/v2` schema bytes, `l9.binding/conformance-closure@2`, and
admitting v2 to the dispatch) stays HELD in Quantum-L9/l9-semantic-compiler-engine#168.

## Change

| Path | Change |
|---|---|
| `src/l9_semantic_compiler/passes/fixture_lowering.py` | The fixture IR's `schema` was the literal `l9.fixture-ir/v1`. It is now the product fixture document's declared `schema`, which must be one this compiler binds (`FIXTURE_IR_SCHEMAS`, today only v1). Absent means v1. Anything else is the typed refusal `fixture_document_schema_unknown` (L9-UNKNOWN-001): before, an unknown declared schema was ignored and lowered as v1. |
| `tests/test_fixture_ir_v1_unchanged.py` | v1-unchanged regression tests |

No binding, schema byte, closure record, or version changes. With only v1 bound the emitter is inert
for any successor: a v2 document is refused, not lowered.

## Lane-local decisions

1. A successor joins `FIXTURE_IR_SCHEMAS` only together with the binding that pins its bytes, so
   the dispatch can never emit a const no bound schema validates.
2. Refusing an unknown declared schema changes behavior only for documents that declare something
   other than v1; every specimen in this repository declares `l9.fixture-ir/v1` or nothing.

## Verification

- `tests/test_fixture_ir_v1_unchanged.py`: schema-less and explicit v1 documents lower to the
  semantic digest `sha256:2d6bced7…` that unmodified main `c45df60` produces (measured on main's own
  source); unbound schemas (`l9.fixture-ir/v2`, `v3`, `""`, `None`, `2`) are refused; a v1 document
  carrying an undeclared context member is still refused by
  `fixture_ir_adds_no_law_and_is_never_semantic_authority`; the v1 closure binding record is unchanged.
- Affected groups (fixture lowering, fixture IR, birth closure, rehearsal, State rehearsal,
  harness-surface v2, witness local call, suite traceability): 239 passed.
- Full suite: NOT RUN locally (chat gate); CI runs it.
