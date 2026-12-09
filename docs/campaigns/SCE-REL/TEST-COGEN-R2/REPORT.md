# TEST-COGEN-R2 — report

Lane spec: [`../TEST-COGEN-R2.spec.md`](../TEST-COGEN-R2.spec.md) (Brief-SHA256
`a06fc0be73e9da5c3c344a3a4371fd48a0656c397abfd903563e862a7bd38d53`). Base:
`origin/claude/sce-rel-authority-repin-r2@2597d7e` (#154, admitted `.github` pin `575ed15e`).
Subject: `tests/specimens/l9-state-354a177` (State `354a177e0fa7e3e50d7954df00ea9b5f796fccf7`).

## 1. Baselines, measured before any code change

Measured on a temporary overlaid copy of the specimen, prepared exactly as
`tests/test_harness_data_files.py` prepares it, through `l9_semantic_compiler birth-closure`, at base
`2597d7e`:

| Denominator | Count | Source |
|---|---|---|
| Rendered `test_*` functions | **74** | `conformance/suite/test_l9_conformance.py` |
| Fixture-IR case ids | **74** (73 `executable`, 1 `unresolved`) | `conformance/fixture-ir.json` `fixture_cases` |
| `law_index` entries | 31 | `conformance/fixture-ir.json` `law_index` |
| `fixture_replay` laws (the D1 denominator) | **27** (24 obligations `executable`, 3 `unresolved`) | `law_index[].verification_class`; `conformance-ir.json` obligations |
| other laws | 3 `static_inspection` + 1 `external_runtime_evidence` | `law_index` |

These equal the DevPack's 711da68 denominators restated in
`docs/evidence/realization-gap-2026-12/E01-pr62-disposition.md` §2.3 (31 = 27 + 3 + 1; 74 = 73 + 1).

## 2. Result on 354a177

| Acceptance | Result |
|---|---|
| traced == total | **74 / 74**; `cases_without_test` empty |
| D1_accounted | **27 / 27 = 1.0** |
| D1_asserted (reported, not gated) | **22 / 27** (0.815) — equal to the DevPack's independent 711da68 baseline |
| Two runs byte-identical | suite files and table bytes identical across two independent builds |
| Existing birth-closure and harness tests | pass unchanged; no skip or xfail added |
| Rehearsal class | closure `authority_status: candidate_not_admitted` unchanged; table `authority_class: candidate_authority_rehearsal`, `claims: {conformance_verdict: not_claimed, mutation_kill: not_claimed}` |

The five `fixture_replay` laws without a law-grounded assertion, each with its typed disposition:

| Law | Obligation | Disposition |
|---|---|---|
| `STATE-ATOMIC-001` | executable | `no_law_grounded_assertion` |
| `STATE-GATE-001` | unresolved | `no_law_grounded_assertion` |
| `STATE-EVENT-OPT-001` | executable | `no_law_grounded_assertion` |
| `STATE-OUTCOME-003` | executable | `no_law_grounded_assertion` |
| `STATE-AMBIGUITY-001` | executable | `no_law_grounded_assertion` |

Each has executable witness cases whose assertions all carry a different `law_ref`. No assertion in
354a177 is ungrounded (law_ref not cited by its own case), and no executable case has zero assertions.

## 3. What changed

| Path | DevPack task | Change |
|---|---|---|
| [`src/l9_semantic_compiler/passes/pytest_suite.py`](../../../../src/l9_semantic_compiler/passes/pytest_suite.py) | TASK-004 | `SuiteUntraceable` refuses a case without a string id or a repeated id before rendering; `suite_trace` parses (never imports) the rendered module and maps each `test_*` to exactly one `@_case(<literal>)` resolving in the fixture IR, flagging `no_case_binding`, `multiple_case_bindings`, `case_binding_not_a_literal`, `case_not_in_fixture_ir`, `case_bound_to_several_tests`. Rendered bytes are unchanged for every valid fixture IR. |
| [`src/l9_semantic_compiler/passes/fixture_lowering.py`](../../../../src/l9_semantic_compiler/passes/fixture_lowering.py) | TASK-006, TASK-009 | `derivation_identity` / `derivation_staleness`: profile `l9.compiler/law-grounded-assertions@1` plus recomputed input digests (closure, fixture cases, law_index) and the identity digest. `law_grounded_assertions`: per law, the assertions in executable cases whose `law_ref` the case itself cites; refuses `assertion_cites_unknown_law` and `duplicate_assertion_id`; surfaces ungrounded assertions and zero-assertion executable cases. |
| [`src/l9_semantic_compiler/passes/conformance_ir.py`](../../../../src/l9_semantic_compiler/passes/conformance_ir.py) | TASK-005 | `law_assertion_table` (`l9.law-assertion-table/v1`), `law_assertion_table_bytes` (canonical JSON), `verify_law_assertion_table` (refuses `stale_derivation`, `table_differs_from_derivation`); `fixture_ir_mismatch` when the conformance IR does not consume the fixture IR. |
| [`tests/test_generated_suite_traceability.py`](../../../../tests/test_generated_suite_traceability.py) | all four | 16 tests: the five acceptance criteria on two real builds, identity/staleness/tamper refusals, and the DevPack negative cases on minimal IRs. |
| [`Repo.mk`](../../../../Repo.mk) | — | the new module in `repo-test-fast` (measured 6.4 s, no external runtime), separate commit. |

## 4. Decisions (lane-local)

- **No new closure file.** The table and the trace are pure, deterministic functions over the closure's
  own `fixture-ir.json`, `conformance-ir.json` and suite bytes. Writing them into the closure would
  change `product/birth_closure.py` and the closure digest, both outside this lane; it is DevPack
  TASK-007, a later lane.
- **No fixture-IR schema change.** The derivation identity rides on the derived table, never inside
  `l9.fixture-ir/v1` (a `.github`-owned schema); this follows TASK-006's "use existing FixtureIR rather
  than adding a new schema".
- **"Law-grounded" = bound by the IR, never invented.** An assertion counts toward a law only when its
  `law_ref` is that law *and* its own case's `source_law_refs` cite it, in an executable witness. No
  assertion or expected value is synthesized: deriving new assertions for the five laws above needs
  law-statement-to-surface operators whose expectations the declared sources do not yet determine, so
  D1_asserted stays at its measured 22/27 (reported, not gated, per the brief).
- **Disposition of an unresolved obligation.** `STATE-IDEMP-001` and `STATE-PROBLEM-001` are
  `asserted` (law-grounded assertions in executable witnesses) while their obligations stay
  `unresolved` because another witness is unresolved; the row records both, and nothing claims a
  verdict for either.

## 5. Not run

- Runtime replay (TASK-003/008/010), D3 mutation, and any conformance verdict: non-goals; NOT RUN.
- Full `repo-test`: NOT RUN (gate); `repo-test-fast` and the affected modules were run (PR body).
