# C2 SCE-FIXIR2: `l9.fixture-ir/v2` emission under `l9.binding/conformance-closure@2`

Campaign CONV-STATE-12-10, lane C2. **Admitted:** Foundation v3.57.0 was admitted at
`Quantum-L9/.github` `f2e8d0a54562749d16c6aec70a062b09616b8951` (#391, 2026-12-12, ADR-048), verified
ADMITTED by the packet runtime (`verify_released.py`, status `pass`). The hold is lifted.
No release: no tag, no version bump. v0.21.0 is dispatched by the master after admission (CNV-16).

## Publication history

- First published as #168 (bound to the #346 packet). Per the CTO's merge-early directive the
  candidate-independent part (schema dispatch with only v1 bound, v1-unchanged regression tests)
  was split into its own PR, now #170 (`agent/claude-code/SCE-FIXIR2-BASE`, superseding #169).
- This branch (`agent/claude-code/SCE-FIXIR2-V2`) is a fresh publication stacked on #170 (CTO
  ANSWER B9): #168's content, #170 merged in (no rebase), the `Repo.mk` fast-list registration of
  `tests/test_fixture_ir_v2.py` (the ADR-0052 footprint check refused adding it to #168), and the
  binding re-bound to the completed candidate #356. What stays HELD is only the candidate-bound
  part: the v2 schema bytes, `l9.binding/conformance-closure@2`, and `l9.fixture-ir/v2` joining
  `FIXTURE_IR_SCHEMAS`.
- Re-bound (CTO DIRECTIVE B9) from the #356 candidate to the Semantic Foundation v3.57.0 release
  candidate, Quantum-L9/.github#367. The schema bytes did not change; only the binding's source moved.
- #367 was closed; v3.57.0 is now the combined release candidate Quantum-L9/.github#369 (fixture-ir@2
  plus CNV-17). The schema bytes are identical there (sha256, blob and HASHES entry), so only the
  references moved (CTO DIRECTIVE B9).

## Operator decisions this lane executes (2026-12-10)

| Id | Decision |
|---|---|
| CNV-16 | One coherent, qualified compiler v0.21.0 release. No intermediate releases. |
| CNV-18 | Option A: build from `Quantum-L9/.github#346`. `l9.fixture-ir/v1` is preserved; the minimal `l9.fixture-ir/v2` successor expresses the existing transport-idempotency obligation. |
| CNV-17 | Lane C1 (product-build provenance reader) waits for the CTO's K1 determination. Not started here. |

## Source subject (admitted v3.57.0)

| Field | Value |
|---|---|
| Repository | `Quantum-L9/.github`, pull request #369: combined Semantic Foundation v3.57.0, ADDITIVE SUCCESSOR CANDIDATE (not admitted; the decision record is written at the v3.57.0 finalize). Subject 1 applies the #304 candidate (#346, completed by #356; first cut as #367, closed); subject 2 is CNV-17 |
| Admission commit | `f2e8d0a54562749d16c6aec70a062b09616b8951` (merge of #391, 2026-12-12; packet `docs/semantic-foundation/v3.57.0/admission-decision.json`, authority comment 7651909924, decision record ADR-048). Schema bytes and `semantics/` tree `436f9c6a` equal to the candidate |
| Candidate head read | `d8ad1454894df20046941ca3c7f4dc93a0ca067a` (`git fetch origin pull/369/head`, read-only clone); measured against main `e2e0bab` |
| Schema file | `semantics/fixture_ir_v2.schema.yaml` |
| Schema blob / sha256 | `dd42f11e07bb12a8c1d3f8a2e064b90fa61491c9` / `e513d69947877ac90c1d533f080ec80ecf87ec6ddf901ffd7e4d733ef5e3550f`: equal to the release's `HASHES.sha256` entry and byte-identical to the #346/#356/#367 bytes |
| Release record | `docs/semantic-foundation/v3.57.0/HASHES.sha256` at the admission commit: blob `290d5628bf7a2ee62a5ce4d47e38b9f4609aa8c7`, sha256 `5040f341eb066e3a5171efc39b506de99428ea77850760ef9fab263e24dc7dd6` (the finalize regenerated it; at the candidate head it was blob `a4ae18d6…`, sha256 `aaf70286…`) |
| Subject 1 (per `RELEASE_VALIDATION.md`) | schemas `[fixture_ir_v2.schema.yaml]`; canonical_sources `[l9.source/ir-catalog@1]`; subject digest `sha256:16ca9937353cc5518a2cf6098146ff3f3036137264777e92a9d346020c1941c5`. Release subject (both): `sha256:6ffc2344b5af2bf1bf4a49f346949b6b646f24e59a026ac15e9f38bbb95b9c90` |
| Delta vs `@1` (`8d9443ba…`) | byte diff equals the candidate's section 3.2 unified diff: `artifact_id` `@2`, `successor_of` `@1`, `canonical_source`, `purpose`, `witness`, `interim_law_input.follow_up`, `harness.context` prose, `properties.schema.const` `l9.fixture-ir/v2`, and `idempotency_key: {type: string}` on the four `context` descriptors (given step, `when`, `when.steps[]`, `expect.observations[]`). `required`, `semantic_rules` (38) and `enforcement` unchanged. |

The `@1` schema at that head is byte-identical to the compiler's bound `fixture_ir.schema.yaml`.

When Foundation admits the successor, `FIXTURE_IR_V2.yaml` is re-bound to the admitted subject
(release revision and `semantics/` source path) and `authority_status` follows; the CTO relays it.
Any wording the owner changes changes the bytes and the digest, and so needs a new pin.

## Change

| Path | Change |
|---|---|
| `src/l9_semantic_compiler/resources/conformance/fixture_ir_v2.schema.yaml` | new: the candidate bytes, verbatim |
| `src/l9_semantic_compiler/resources/conformance/FIXTURE_IR_V2.yaml` | new: `l9.binding/conformance-closure@2`, `successor_of` `@1`, `authority_status: admitted`, source v3.57.0 admission commit `f2e8d0a5`, sha256 + git blob pin. A closure keeps `authority_status` from `@1` (`BINDING.yaml`, still `candidate_not_admitted`); only the `fixture_ir_v2` pin carries `admitted` |
| `Repo.mk` | registers `tests/test_fixture_ir_v2.py` in `repo-test-fast` (`test_ci_selection_guard`) |
| `src/l9_semantic_compiler/passes/fixture_lowering.py` | `schema` is no longer the literal `l9.fixture-ir/v1` (formerly :367): it is the product fixture document's declared `schema`. Absent or `l9.fixture-ir/v1` lowers exactly as before; `l9.fixture-ir/v2` lowers to v2; anything else is the typed refusal `fixture_document_schema_unknown`. No other block of the derivation changes. |
| `src/l9_semantic_compiler/product/birth_closure.py` | `bound_fixture_ir_v2()` loads and digest-verifies the @2 record (a mismatch refuses, never falls back); `rehearsal_schemas` adds `fixture_ir_v2`; `_schema_bindings(..., fixture_ir_v2=True)` records `binding_ref` `@2`, `successor_of` `@1` and the `fixture_ir_v2` pin, with every `@1` entry unchanged. Only a v2 fixture IR sets it. |
| `src/l9_semantic_compiler/product/rehearsal.py` | a v2 fixture IR is validated against the bound v2 schema (refusal `fixture_ir_schema_unbound` if none was bound); a v1 IR against `@1`, as before |
| `tests/test_fixture_ir_v2.py` | new tests, below |

`l9.binding/conformance-closure@1` (`BINDING.yaml`) and `bound_schemas()` are unchanged.

### Lane-local decisions

1. **Dispatch on the product document's declared `schema`.** It is the only product input that can
   say which successor the product authored against; the IR's `schema` was never derived from
   anything else. A missing `schema` stays v1 so existing inputs lower byte-identically.
2. **An unknown declared schema is refused.** Today it is ignored; ignoring it now would silently
   lower a future successor as v1 (L9-UNKNOWN-001). This changes behavior only for documents that
   are neither v1 nor v2.
3. **A new binding version, not a second v1 pin.** The candidate (section 5.2) and the v1 record's
   own header require a new binding version to carry new bytes. `@2` is `@1` plus `fixture_ir_v2`,
   so a v2 closure's `schema_binding` is the v1 record with `binding_ref` `@2`, `successor_of` and
   one added entry.
4. **`rehearsal.py` is touched** because it is where the bound schemas are selected for
   validation; without it a v2 IR is checked against `@1` and refused by its `const`. Same shape as
   the harness-surface v2 precedent (#306).
5. **Not changed:** `passes/fixture_ir.py` (descriptor-driven: the key becomes declared when the v2
   descriptor is bound; the rule set is the same), `passes/pytest_suite.py` (passes `context`
   verbatim), `passes/conformance.py` (lowers nothing; its lock pins are for a different path).
   `l9-conformance` and `l9-state` changes (candidate 5.3, 5.4) are other lanes.

## Verification

Targeted, local (`python3 -m pytest`):

- `tests/test_fixture_ir_v2.py`: 24 passed.
  - pin: candidate bytes, sha256 equal to the candidate's statement, git blob, `@2`/`@1`, candidate status;
  - v2 = v1 plus the optional key and nothing else (structural comparison of the two bound schemas; rules and enforcement identical);
  - golden v2 lowering with a mismatched `idempotency_key` (pinned semantic digest), carried verbatim, valid under `@2`; v2 differs from v1 only in `schema` and the declared key; v2 without the key is valid;
  - the rendered `pytest/v2` suite hands the key to the driver unchanged;
  - v1 unchanged: schema-less and explicit v1 documents lower to the semantic digest `sha256:2d6bced7…` that unmodified main `c45df60` produces (measured on main's own source); a v1 document carrying the key is still refused by `fixture_ir_adds_no_law_and_is_never_semantic_authority` (F-304-1);
  - unknown declared schema refused; v1 closure binding record unchanged; v2 record is v1 plus the successor pin;
  - candidate section 4 through this engine's validator: P2 with and without the key passes every rule; N1 (`$from`), N3 (`7`, `""`) are shape refusals; N2 (key on a harness control step) is refused by the context rule; N4 (v1 document against `@2`) is a `const` refusal;
  - State `354a177` birth-closure: the unmodified copy still binds `@1`; a copy declaring v2 builds, binds `@2`, and its fixture IR differs from v1 only in `schema` and the closure digest its changed fixture bytes produce.
- Affected groups (birth closure, conformance stages, fixture lowering, suite traceability, harness-surface v2, rehearsal, witness local call, State rehearsal, node birth/deploy, birth-ready, per-class conformance, suite baseline): 332 passed, 2 skipped (pre-existing environment skips: `L9_GATE_RUNTIME_PYTHON` unset; no `l9-deploy` checkout beside the repo).
- Full suite: NOT RUN locally (the chat gate refuses it); CI runs it.

Not covered here: the State witness P1 and its runtime negative control need a State-authored
literal and a State driver change (candidate 5.4); they are not authored by the compiler.

## Authority

Candidate text only. This lane grants and claims no admission, release, merge or semantic
authority. Bound coding-agent projection `l9.projection/coding-agent-execution@1`, bundle `acbd296b0714`
(L9-DERIVED-001, L9-PROV-001, L9-UNKNOWN-001, L9-COMPAT-001).
