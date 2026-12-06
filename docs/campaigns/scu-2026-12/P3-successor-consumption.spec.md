# P3: the F1 successors consume `reference_closure` (spec)

> **Status: CANDIDATE.** The F1 coordinates P3 pins (`Quantum-L9/.github#315` @`ad53cb1`, the v3.49.0
> candidate record) are **candidate, not admitted**. Directive SF-PR-AUDIT-2026-12-06 blocks promotion of the
> v3.49 F1 and F5 records. #315 is merged into main (`86f4581a`), but the release record calls
> v3.49.0 an ADDITIVE SUCCESSOR CANDIDATE (not admitted) (`docs/semantic-foundation/v3.49.0/README.md:2`). Nothing in this PR claims admission, qualification or closure.
> `MEMBERSHIP_CLOSURE_ADMISSION` ships as `None`. Every "admitted mode" result below is a **test-only
> simulation** (the value is set with `monkeypatch`), not an admission.

## Scope

- **Campaign:** `scu-2026-12`, lane P3. Brief kind: builder.
- **Builds on:** P2, PR #117, `094faae`. P2 provides the operation, the selector token, the successor
  profiles and `/v2`.
- **Operator decisions on F1 ("accept all"):**
  - F1-D1: new file `semantics/selector_model_v2.yaml` (`l9.selector-model/global@2`).
  - F1-D2: successors keep only the non-derived roots.
  - F1-D3: the six contract-only stage profiles are unchanged.
  - F1-D4: a new RC covers closure, and RC-028/037 stay unchanged for `@1`.
- **Governing projection:** `l9.projection/coding-agent-execution@1`, bundle `@acbd296b0714`. It
  applies these invariants:
  - L9-PROMOTION-001: pending admission grants nothing, and admission is the owner's.
  - L9-MONOTONIC-001: nothing is relaxed.
  - L9-UNKNOWN-001: an unresolvable admitted pin fails closed.
- **Status:**
  - The work runs locally against the F1 candidate (`Quantum-L9/.github#312` @`31e848d`).
  - The flip and the lock entries wait for a recorded Foundation admission of these exact subjects, never a merge. #315 is merged, but v3.49.0 is an additive successor candidate, not admitted (`docs/semantic-foundation/v3.49.0/README.md:2`), and SF-PR-AUDIT-2026-12-06 blocks promotion.
    Until then `MEMBERSHIP_CLOSURE_ADMISSION is None`, and P2's behaviour is unchanged.

## Change

### Admission is data, not a code branch

The change is in `src/l9_semantic_compiler/passes/projection.py`.

| Name | Meaning |
|---|---|
| `MEMBERSHIP_CLOSURE_ADMISSION` | `None` while the operation is pending. At admission it holds `{status: admitted, repository, revision, selector_model: {ref, path, digest}}`. |
| `MEMBERSHIP_CLOSURE_SUCCESSORS` | The exact profiles admission covers: `auditor-execution@2` and `strategic-planner-value@2`. |
| `SELECTOR_MODEL_V2_REF`, `MEMBERSHIP_CLOSURE_OPERATION_SYNTAX` | The admitted selector model's id, and the operation syntax it must declare. |

`_check_closure_opt_in(record, profile_ref, authority)` is still the one gate.

- **Pending.** The admission value is `None`, or the caller is inside
  `pending_admission_membership_closure()`. Behaviour is P2's exactly.
- **Admitted.** The profile is in `MEMBERSHIP_CLOSURE_SUCCESSORS`. Wherever the caller holds the
  governing authority, `_verify_admitted_selector_model` also requires three things of the
  authority's compiler catalog `l9.selector-model/global@2`:
  - it is at the pinned path and digest;
  - it declares `reference_closure`;
  - the declared syntax is the F1 syntax.

  So the compiler consumes the admitted selector-model record, not a copy of its own. Every other
  profile using the operation stays refused (`admitted_successors` in the diagnostics).
- **Call sites.** Each one now passes the exact profile ref, and the authority where it holds one:
  - `resolve_projection_profile`;
  - `membership_closure`;
  - binding synthesis (`schema_synthesis_binding.py`, `projection.ref` and `authority`);
  - candidate synthesis (`schema_candidate_synthesis.py`, `projection_info["ref"]`).
- **Receipt.** The `membership_closure` criterion's admission fields come from
  `membership_closure_admission_state()`:
  - pending gives `pending_admission` and `candidate`, the same keys and order as P2's bytes;
  - admitted gives `admission`.

### Flip at admission (not done; only after a recorded Foundation admission is relayed)

1. Merge `main`.
2. Copy the admitted F1 files byte-exact into `authority/admitted/.github/`.
3. Pin each one in `semantics.lock.yaml`: path, `blob_sha`, sha256 and `source_revision`.
4. Set `MEMBERSHIP_CLOSURE_ADMISSION` to the admitted revision and to the admitted
   `selector_model_v2.yaml` coordinate (ref, path, digest) as the compiler reads it.
5. Change `test_pending_admission_is_the_shipped_state` to assert the admitted coordinates.

Steps 2 to 5 use the admitted names. If an admitted name differs from the candidate, the CTO
relays it.

## Membership delta (stated explicitly)

| Successor | Membership vs predecessor | Delta |
|---|---|---|
| `auditor-execution@2` | **unchanged**: the same 23 invariants as `@1` | none |
| `strategic-planner-value@2` | **changed**: 13 invariants versus `@1`'s 12 | **+`L9-DERIVED-001`** |

`strategic-planner-value@2`'s membership is **not** unchanged. It adds `L9-DERIVED-001`
(provenance `required_by:l9.contract/projection@1`) as an explicit membership delta over `@1`.
`@1` itself stays byte-identical.

The delta is recorded in three places:

- the fixture field `added_over_predecessor`;
- the test `test_strategic_planner_value_v2_membership_delta_is_exactly_l9_derived_001`, which
  compares the compiled `@2` membership with `@1`'s;
- the PR body.

## Pinned coordinates (re-pinned 2026-12-06)

P3 binds to the F1 records of the v3.49.0 candidate release record, `Quantum-L9/.github#315`
@`ad53cb103c906ef8ded011aeb19f0376c220698c`. The record is in
`tests/fixtures/scu_2026_12/p3/F1-provisional.yaml`. Its semantics tree is `cde741d6…`, identical to
the earlier `0cf1fea`.

| File | sha256 |
|---|---|
| `semantics/selector_model_v2.yaml` | `02df0220…633f` (this is also the compiler's document digest) |
| `semantics/generic_compiler_manifest.yaml` | `d07ba550…180a` |
| `semantics/projection_profiles.yaml` | `93364901…7df2` |
| `semantics/composition_profiles.yaml` | `88a4eb7e…9424` |
| `semantics/compiler_contract.yaml` | `97df74c5…0933` |

Profile canonical-JSON digests:

| Profile | Digest |
|---|---|
| `auditor-execution@2` | `aae9b046…0ded` |
| `strategic-planner-value@2` | `6e8d62f1…301b` |
| `l9.compose/strategic-planner-value@2` | `03720697…0d23` |

All three equal the candidate records P3 was built on.

**Admission status.** #315 **is merged** into `Quantum-L9/.github` main (merge `86f4581a`, main `aa103864`),
but a merge is not admission. The v3.49.0 release record states the status itself:
"ADDITIVE SUCCESSOR CANDIDATE (not admitted)" (`docs/semantic-foundation/v3.49.0/README.md:2`,
`RELEASE_VALIDATION.md:2`). Directive SF-PR-AUDIT-2026-12-06 also blocks promotion of v3.49 F1/F5.
These coordinates are therefore candidate, not admitted authority.

`MEMBERSHIP_CLOSURE_ADMISSION` stays `None`, and nothing is copied into
`authority/admitted/.github/` or `semantics.lock.yaml`. Setting the switch on a candidate would be
self-admission (L9-PROMOTION-001). The flip is one value plus the lock entries. It is made only when
a **recorded Foundation admission** of these exact subjects is relayed, never because of a merge.

**Bound against `#315`** (local run, admitted mode simulated over the `#315` tree):

- `auditor-execution@2` gives 23 members, equal to the independent check and the intended set.
- `strategic-planner-value@2` gives 13: the 12 of `@1` plus `L9-DERIVED-001`, equal to the
  independent check and the intended set.
- `strategic-planner-value@2` projects end to end against the compiler-rendered candidate `/v2`
  schema.

## Acceptance criteria

All tests are in `tests/test_scu_p3_successor_consumption.py` (fast-selected), with the fixture
`tests/fixtures/scu_2026_12/p3/FIXTURE.yaml`.

| # | Criterion | Test |
|---|---|---|
| A1 | `auditor-execution@2` derives exactly `@1`'s 23 invariants. `strategic-planner-value@2` derives its 12 plus `L9-DERIVED-001`. | `test_intended_membership_restates_each_predecessor_plus_its_declared_addition`, `test_compiler_membership_equals_the_independent_and_the_intended_membership[*]` |
| A2 | An **independent** equivalence check proves each one. `_independent_membership` reads raw ledger bytes. It imports nothing from the compiler and calls nothing from the closure, which is checked by inspecting its source. It refuses any selector form it does not evaluate. Its result, the compiler's computed membership and the literal intended membership are all equal. | `test_the_independent_evaluator_shares_no_code_with_the_closure`, `test_independent_evaluation_of_each_successor_equals_its_intended_membership[*]`, `test_compiler_membership_equals_the_independent_and_the_intended_membership[*]` |
| A3 | The check discriminates. Removing the citation that supplies `L9-DERIVED-001` makes the compiler and the evaluator still agree with each other, and both then differ from the intended membership by exactly that id. | `test_the_independent_check_detects_a_membership_divergence` |
| A4 | No successor `/v2` schema restates closure-derived membership as an enum. The only remaining membership enum is the explicit contract root set (F1-D2), which P2's preservation test keeps. That preservation test passes unchanged. | `test_successor_schema_restates_no_closure_derived_membership_as_an_enum[*]`; `tests/test_scu_p2_computed_closure.py` passes unedited |
| A5 | Simulated admitted mode (test-only `monkeypatch`, no admission), without the switch: `strategic-planner-value@2` projects end to end against its `/v2` schema with exactly the intended 13 invariants. The receipt carries `admission` and no candidate fields. `auditor-execution@2` resolves with exactly the intended 23. | `test_admitted_successors_project_without_the_switch` |
| A6 | Admission covers only the exact successors. A non-successor using the operation stays refused. | `test_admission_covers_only_the_exact_successors` |
| A7 | Simulated admitted mode (test-only) fails closed when the authority does not declare the admitted selector model, or declares it at another digest or with another syntax. | `test_admitted_mode_requires_the_authority_to_declare_the_admitted_selector_model[undeclared/digest/syntax]` |
| A8 | Every `@1` predecessor and the six contract-only stage profiles compile byte-identically. In pending mode the evidence is P2's whole-catalog baseline, unedited (`test_every_admitted_profile_compiles_byte_identically`). In simulated admitted mode (test-only) they reproduce the same baseline entries: auditor-execution@1, strategic-planner-value@1 and its composition@1, stage-ports@1, stage-product-topology@1/@2, stage-semantic-resolution@1/@2 and stage-product-manifest@1. | `test_unchanged_profiles_compile_byte_identically_in_admitted_mode` |
| A9 | Pending admission is the shipped state until the re-pin. | `test_pending_admission_is_the_shipped_state`, `test_successors_are_refused_while_pending_and_outside_the_switch` |

## Evidence (pre-admission, local)

- `tests/test_scu_p3_successor_consumption.py`: 19 passed.
- `tests/test_scu_p2_computed_closure.py`, the guard and insertion tests: 56 passed. P2 is unedited,
  including its whole-catalog byte-identity baseline.
- The P2/P0 audit suites: 81 passed and 1 xfailed. The xfail is P0's, as before.
- Projection, composition, schema-synthesis and candidate suites (17 modules): 785 passed.

## Open (CTO-QUESTIONs raised)

- **Q1.** `l9.projection/auditor-execution@2` has no `/v2` payload schema, so it cannot project end to
  end (`UnresolvedReference`, `payload_schema`). P2 rendered only the pair-routed
  strategic-planner-value schemas. Either the Foundation supplies an admitted
  `l9.projection.auditor-execution/v2` that this path consumes, or rendering it needs a
  projection-only route in `tools/`, which is outside this lane's paths. Until then A1 and A2 prove
  auditor membership at profile resolution, and the end-to-end payload proof (A5) covers
  strategic-planner-value@2.
- **Q2.** "No duplicated membership enum" is read as "no enum restates the closure-derived invariant
  membership". `contracts[*].id` stays, because it is the explicit root set and P2's preservation
  test requires it.

## Non-goals

- No `.github` record is written.
- No `@1` profile, stage profile or admitted schema changes.
- No transitive closure.
- No admission is claimed. The switch flip waits for a recorded Foundation admission, not a merge.
