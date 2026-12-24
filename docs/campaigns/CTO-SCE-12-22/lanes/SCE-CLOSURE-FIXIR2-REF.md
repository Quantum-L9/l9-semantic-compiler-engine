# CTO-SCE-12-22 — SCE-CLOSURE-FIXIR2-REF

When the compiler emits `l9.fixture-ir/v2`, the conformance closure binds
`schema_binding.schemas.fixture_ir.ref` to `l9.fixture-ir/v2` at the v2 schema digest.

Defect source: l9-conformance#37, `docs/campaigns/CONV-STATE-12-10/STATE-G5-BIND-RUN.md` Run A
(l9-conformance `f7d144a9`). Compiler v0.23.0 (`d3b87e5`) and main `bcc4686` write a v2 fixture IR.
Their closure keeps `schemas.fixture_ir.ref` = `l9.fixture-ir/v1` and puts v2 under a separate
`schemas.fixture_ir_v2` key. l9-conformance (`closure.py` `_fixture_ir_schema`, K2 CONF-FIXIR2)
requires the fixture IR's schema to equal `schemas.fixture_ir.ref`, so it refuses every
compiler-built v2 closure.

Master ruling (a), 2026-12-22T09:18Z: this is a producer-side defect. The consumer contract (K2) is
established, so the producer adapts to it and l9-conformance does not change.

## Spec (acceptance)

1. A closure this compiler builds from an l9-state source that emits `l9.fixture-ir/v2` binds
   `schema_binding.schemas.fixture_ir.ref` = `l9.fixture-ir/v2` at the v2 schema digest.
   `l9-conformance-run --qualify` from the l9-conformance main release admits it end to end and
   writes a `conformance-receipt@2`. The record carries the runner commit, the command, and the
   closure and receipt digests.
2. A regression test fails on main `bcc4686` and passes on the PR head. It asserts that `fixture_ir`
   names the emitted fixture IR's schema id and digest, for v2 and for v1 (a v1 emission keeps v1).
3. Nothing changes in l9-conformance or Quantum-L9/.github, and every existing SCE test still passes.

## STEP 0: the closure schema in the authority checkout

Checkout `$HOME/.l9/authority/.github` @ `1eeddcc0544e926acde7c81e6c2cc8c0c8ee4a3e` (origin/main,
2026-12-21, not shallow).

- No admitted artifact defines the conformance closure or its `schema_binding`.
  `grep -rl "conformance-closure\|conformance_closure"` over the tree (excluding `.git`) finds only
  `semantics/semantic_dependency_model.yaml:116` (a `change_effect` token,
  `product_manifest_and_conformance_closure_stale`), two semantic-change-context schemas, candidate
  evidence under `docs/candidates/domain-projection-architecture-v1/`, and
  `docs/candidates/304-fixture-context-idempotency/README.md`. None of these defines
  `schema_binding.schemas`.
- `semantics/binding_catalog.yaml` declares no `l9.binding/conformance-closure@*`.
- `fixture_ir_v2` appears only as the schema file name `semantics/fixture_ir_v2.schema.yaml`
  (`semantics/generic_compiler_manifest.yaml:112`, `scripts/fixture_conformance_ir.py`,
  `scripts/validate-semantics.py`), never as a closure binding key.
- ADR-048 (v3.57.0 admission of fixture-ir@2) admits the schema only. It says nothing about a
  closure's binding keys.
- The #304 candidate README, §5 table (:973-990), expects a v2 closure to bind the fixture IR's own
  schema: l9-conformance `suite_binding` `fixture_ir_ref` should be "the fixture IR's own schema",
  and its golden closure should be "a v2 golden closure".

`l9.binding/conformance-closure@2` is this compiler's own binding record
(`src/l9_semantic_compiler/resources/conformance/FIXTURE_IR_V2.yaml`), not an admitted Foundation
schema. Nothing admitted makes `schemas.fixture_ir_v2` the normative place for the v2 binding, and
nothing forbids `schemas.fixture_ir.ref` from naming v2. The gate does not stop the lane, and no
Foundation question arises.

## Change

`src/l9_semantic_compiler/product/birth_closure.py` `_schema_bindings(..., fixture_ir_v2=True)`:

- `schemas.fixture_ir` becomes the v2 pin from `FIXTURE_IR_V2.yaml`: `ref` `l9.fixture-ir/v2`,
  `digest` `sha256:e513d699…3550f`, in the @1 entry shape `{ref, digest}`. That is the shape of
  every other entry, and of `fixture_ir` in l9-conformance's own v2 golden closure. The pin's
  provenance (v3.57.0 at `f2e8d0a`) resolves through `binding_ref` `l9.binding/conformance-closure@2`
  and `successor_of`, whose record carries the source (L9-PROV-001).
- No separate `schemas.fixture_ir_v2` entry is written. Keeping it would bind the same schema twice
  under two keys. No schema requires that key, and no SCE or l9-conformance reader uses it
  (l9-conformance `_schema_sources` is generic over the keys).
- `binding_ref` `l9.binding/conformance-closure@2` and `successor_of` `@1` are unchanged.
  `conformance_ir` and `harness_surface` are unchanged.
- A v1 build is untouched: the `fixture_ir_v2=False` path did not change, so v1 closures are
  byte-identical.
- `FIXTURE_IR_V2.yaml` and the schema bytes are unchanged, so no binding version changes.

Decisions recorded (lane-local):

| Decision | Reason |
|---|---|
| Rebind `fixture_ir` in place rather than keep `fixture_ir_v2` beside it | STEP 0 allows it; a second key would leave two bindings for one emitted schema |
| Rebound entry is `{ref, digest}` only (revised for audit finding F-CROSS-1, 2026-12-23) | the first head also copied the pin's `authority_status` and `source` into the entry. Merged with #233, whose test pins every entry to `{ref, digest}` for v2 too, that failed. `{ref, digest}` matches the @1 entries and the consumer's golden v2 closure, and the provenance stays resolvable through `binding_ref` |
| Leave `harness_surface_v2` as it is | out of the lane; no consumer refusal is recorded for it |

## Tests

| Test | Change | Reason |
|---|---|---|
| `tests/test_fixture_ir_v2.py::test_closure_fixture_ir_binding_names_the_emitted_fixture_ir_schema` | new | the regression: for the v1 and v2 State builds, `schemas.fixture_ir.ref` equals the emitted fixture IR's `schema`, at that version's bound digest, and no `fixture_ir_v2` key is present |
| `tests/test_fixture_ir_v2.py::test_the_v2_closure_binding_record_rebinds_fixture_ir_to_the_successor_pin` (was `…_is_v1_plus_the_successor_pin`) | expectation changed | it asserted the defective shape (`fixture_ir` v1 plus a `fixture_ir_v2` pin). It now asserts the same @2 header and the v2 pin, carried under `fixture_ir`, with every other @1 entry unchanged |

`tests/specimens/**` is untouched.

## Evidence

Lane head `f0bce8df0b1602874a0806f9be5011f94ce5822d` (the fix commit). Base `bcc4686d`.

Regression test, red at base and green at head:

- At main `bcc4686`, a fresh scratch clone with only `tests/test_fixture_ir_v2.py` replaced by the
  head's: `python -m pytest -q tests/test_fixture_ir_v2.py` gives `2 failed, 29 passed`, the
  two tests in the table above.
- At the head, the same command gives `31 passed`.

Affected groups at the head (`python -m pytest -q <files>`):

- `test_fixture_ir_v2`, `test_birth_closure`, `test_fixture_ir_v1_unchanged`,
  `test_sce02_negative_controls` and `test_harness_surface_v2_data_files`: 95 passed.
- Every other test file that reads `birth_closure`, `schema_binding`, `fixture_ir_v2` or
  `closure.json`: 216 passed, 1 skipped. The skip is
  `test_state_runtime_acceptance.py:43`, which needs `L9_STATE_SOURCE` to name a checkout. It is
  environment-gated, existing, and unrelated to this change.
- Full suite: NOT RUN in-session (the execution gate refuses it). CI is the full run.

End-to-end run (Run A's path, `tools/g1d_state_witness.sh`):

| Input | Coordinate |
|---|---|
| l9-state | `90dfe8d9c0103acb89e7ce66c373be65be7ce136` (v2 fixture document), `git archive` |
| Compiler | this lane's head `f0bce8df0b1602874a0806f9be5011f94ce5822d`; control `bcc4686d80a4f4a45f187592786cf9f82ee04aa5` |
| Runner | l9-conformance main `f7d144a9f7147a61c45e2c4b269fb2b5620bf7ef`, installed into a Python 3.13 venv with State's runtime dependencies (constellation-node-sdk 1.3.4, pymongo 4.18.3, pytest 9.1.1) |

Commands:

```
bash tools/g1d_state_witness.sh <l9-state> 90dfe8d9c0103acb89e7ce66c373be65be7ce136 <sce> <compiler-rev> <out> <runner-python>
cp -R <out>/work <out>/qwork && rm <out>/qwork/receipt.json
(cd <out>/qwork && l9-conformance-run --qualify --timeout 60)
```

| Compiler | birth-closure | `schemas.fixture_ir` | Plain run | `--qualify` run |
|---|---|---|---|---|
| main `bcc4686` (control) | exit 0 | `l9.fixture-ir/v1` (v2 under `fixture_ir_v2`) | exit 2, `REFUSED: conformance closure: fixture IR schema l9.fixture-ir/v2 is not the closure schema binding's l9.fixture-ir/v1`, no receipt | not reached (same refusal, Run A) |
| head `f0bce8df` | exit 0 | `l9.fixture-ir/v2` at `sha256:e513d69947877ac90c1d533f080ec80ecf87ec6ddf901ffd7e4d733ef5e3550f` | exit 1, receipt written, `overall_verdict=unresolved`, `grade=candidate_authority_rehearsal`, `birth_passable=True` | exit 1, receipt `l9-conformance/conformance-receipt@2` written, with `qualifications`, `overall_verdict=unresolved`, `birth_passable=True`; no refusal |

Exit 1 is the runner's code for a receipt whose verdict is `unresolved`, not a refusal (a refusal is
exit 2 with no receipt). `unresolved` belongs to the product: STATE-BUDGET-002 carries no runtime
evidence here, and the evidence-subject mismatch in l9-conformance#37 Run B is a separate gap.

Head build digests (raw-byte sha256):

| File | sha256 |
|---|---|
| `conformance/closure.json` | `1862ad89de2d0919031124f0ad8a4cd6f81bebdaba9ac0686ee4e0ed9b8493a9` |
| `conformance/fixture-ir.json` (`l9.fixture-ir/v2`) | `1569c55f3a6e44c75baaaf82255af617943d823523dca3156ac142b058e90a0a` |
| `conformance/conformance-ir.json` | `2fcad4ef5a3e4dc07c687616e9f16c2666e0c784272de081ff749d5491ffee49` |
| `--qualify` `receipt.json` (`conformance-receipt@2`) | `d14a3dae4731e5627f819cd19296f5a06c01b391b9c82ff05b2d9349b69b6b7f`; runner-reported identity `sha256:a23b21e577403e34acc298ae759c1c24fc448439943a138059076c478a42fc2a` |
| plain-run `receipt.json` | `241ffe18ecff7a9f349abb65dc7dfffe21eb6ff9e0f6c9b636648da09bd2bf49`; identity `sha256:652ecfda62fc9b7aa1d57797d5d1b8b35957bbf3f8a3810296ba08a8b1595472` |
| closure `artifact_manifest_digest` | `sha256:b874cbba4da1b246b4c936c6727cc7631e5a11d316a210b1c694336d80399266` (equals Run A's: the node artifact is unchanged) |

Re-run after the F-CROSS-1 revision (code commit `45ac08563be9f2a9ea90707c54150feb55310d7a`, with the
rebound entry as `{ref, digest}`), same inputs and runner:

- birth-closure exit 0.
- `closure.json` `e3d38087a59a2b186288d34a6fa873b84f3272a63946858b6a463b0d94baf64a`; its
  `schemas.fixture_ir` is `{digest: sha256:e513d699…3550f, ref: l9.fixture-ir/v2}`.
- `--qualify` exit 1 writes `l9-conformance/conformance-receipt@2`, with no refusal. Receipt sha256
  `7b8cbf49aa89a3ad2e4b818079459641a7f86026647987861801dffac3722efa`, identity
  `sha256:926353ae0f10424626cddd43bef00817da9eb7b24c79b7dd0cf272bf4e1f6614`,
  `overall_verdict=unresolved`, `birth_passable=True`.
- On a local merge of that commit with #233 (`57590a0c`), at merged tree `6a378337`,
  `python -m pytest -q tests/test_sce_br01_authority_activation.py tests/test_fixture_ir_v2.py`
  gives 49 passed.

A receipt carries `emitted_at`, so its raw digest is per run. The closure and IR digests are
deterministic for these inputs.

`l9_conformance.receipt.verify_qualifications`: NOT RUN. The package has no command-line entry
point for it, and this lane runs no inline interpreter program.

This is a compiler-built closure. No golden or hand-derived closure is used as evidence.

## Non-goals

No change to l9-conformance, l9-state or Quantum-L9/.github. No change to `tests/specimens/**`, to
the binding resource files or their schema bytes, or to any K2 check.
