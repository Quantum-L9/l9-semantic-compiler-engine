# SCU P0: auditor admission witness

Campaign `scu-2026-12` (Semantic Capital Utilization), lane P0. This lane is evidence only. It changes no compiler behavior, and it does not author or admit any semantics in `Quantum-L9/.github`.

## Outcome

The auditor admission (ADR-043, `Quantum-L9/.github#299`, Semantic Foundation v3.46.0) is reproduced as a permanent witness. The witness covers these files:

- Fixture: `tests/fixtures/scu_2026_12/auditor_admission/`. `semantics.tar.gz` holds the exact `.github` `semantics/` tree (118 files) at the pre-edit revision. It is a deterministic gzip of a ustar tar: sorted members, mtime 0, mode 0644. `FIXTURE.yaml` carries the provenance, the archive sha256, per-member pins and the subject digests. The tree is archived because the Cursor-Governance publication gate runs pre-commit `trailing-whitespace` on text files. That hook rewrote three source files (`capability_resolution.yaml`, `port_catalog.yaml`, `resolution_model.yaml`), and an archive keeps the source bytes exact.
- Test: `tests/test_scu_p0_auditor_admission_witness.py`.

| Test | Today (compiler `main` `08e7f34`, v0.19.0) | After P2 |
|---|---|---|
| `test_fixture_bytes_are_the_recorded_source_bytes` | pass | pass |
| `test_fixture_tree_is_the_source_revision_tree` | pass | pass |
| `test_fixture_reproduces_the_pre_edit_subject` | pass | pass |
| `test_fixture_pre_edit_profile_enumerates_without_the_cited_invariant` | pass | pass |
| `test_projection_carries_the_citing_contract` | pass: 33 projected invariants, the enumerated 33 | pass (precondition): asserts that the 33 enumerated ids are a subset of the projected invariants, so P2's closed output (34, adding `L9-AUDIT-001`) still passes |
| `tests/audit/test_audit_115_precondition_after_p2.py` (auditor, F115-1) | pass | pass |
| `test_witness_projected_invariants_close_over_projected_contracts` | **xfail (strict)**, raising `MembershipClosureGap(['L9-AUDIT-001'])` | passes, so the strict marker fails the run until the marker is removed |

## The regression

`l9.projection/contracts-conformance@1` (digest `sha256:b94e40e8…d312`) selects the whole contract catalog with `$.contracts`. It also selects an enumerated invariant list of 33 exact-id selectors. When ADR-043 authored `l9.contract/independent-audit@1`, whose `source_invariants` cite `L9-AUDIT-001`, two things happened:

1. The compiler projects the enumerated list verbatim. Its projection of `contracts-conformance@1` over the pre-edit tree passes every criterion: `result: pass`, coverage complete, no unresolved criteria. That projection carries 32 contracts and 33 invariants. `L9-AUDIT-001`, cited by `independent-audit@1`, is absent, so the compiler's own output is not closed.
2. `.github` `scripts/validate-semantics.py` RC-034 DOMAIN-006 computes the closure: primary anchors, common closure, mandatory closure, and every selected contract's `source_invariants`, in ledger order. It refuses the profile.

Membership is therefore enforced twice and computed only once. The author has to keep a hand-enumerated selector list (the profile) in step with a computed closure (the validator). The compiler, which could compute that closure, does not. Lane P2 (computed closure) removes the first of those two.

### Correction to the lane brief's hypothesis

The brief names the double enforcement as "selector vs schema enum/minItems". The evidence does not support the schema half:

- No payload schema in the subject carries an id `enum`, `const` or `min_items` membership. That covers `domain_contracts_conformance_projection{,_v2}.schema.yaml`, `domain_contracts_conformance_composition{,_v2}.schema.yaml` and `auditor_execution_projection.schema.yaml`.
- The /v2 projection schema did gain an `accepted` field under `contracts[].outcomes.fields`. That object is `additional_properties: true`, so the v1 schema already accepted the new contract. The compiler's `payload_schema` criterion passes on the pre-edit tree.

The second enforcement point is the `.github` validator (RC-034 DOMAIN-006 for domain profiles, and RC-037 for `auditor-execution@1`), not a schema.

## Fixture source and checks

| Item | Value |
|---|---|
| Source | `Quantum-L9/.github` `049b3fee9bd61530ca521ca20f61f5c9a2c0517e` ("docs(candidates): auditor-execution-v1 lane spec; ADR-043 links it"), on the #299 branch |
| Why this revision | It is the last commit before `7ef057e` ("register contracts-conformance@2 and its composition @2 (D6)"). It already carries the authored subject, and none of the membership edits. |
| `semantics/` tree | `6d697cb67f8cda549b499464decbe111c8200661`. The test recommits the fixture and asserts this exact tree id. |
| Archive | `semantics.tar.gz`, sha256 `8082eeab909ac48b459aca497138c43a81bdb61a37bbfa9ca9a0a190ad2a7fba` |
| Per member | git blob sha1 and sha256 for each of the 118 files, in `FIXTURE.yaml#files` |
| Admitted revision | `acbd296b0714d83000e4262c737e4aa34ace32d3` (merge of #299). Admitted subject digest `sha256:5a1d6909…2e44` per ADR-043. |
| Retrieval | `git archive 049b3fe semantics`, from the read-only authority checkout. Nothing was written to `.github`. |

The subject's record digests (`l9_semantic_compiler.engine.canonical.digest`; whole-file sha256 for the schemas) reproduce, independently, the digests ADR-043 and its lane spec publish:

| Subject member | Pre-edit | Admitted | Matches published |
|---|---|---|---|
| `L9-AUDIT-001` | present `82119b27…` | `82119b27…` | n/a |
| `l9.contract/independent-audit@1` | present `7fa7f771…` | `8d921506…` | n/a. Review edits to `requires`, `forbidden`, `guarantees`; `source_invariants` unchanged; not a membership edit. |
| `l9.projection/auditor-execution@1` | present `67dc9b09…` | `67dc9b09…` | yes (ADR-043) |
| `l9.projection/contracts-conformance@2` | absent; predecessor @1 `b94e40e8…` | `9d403d41…` | yes (ADR-043, both) |
| `l9.compose/contracts-conformance@2` | absent; predecessor @1 `2335519e…` | `a7f95980…` | yes (ADR-043, both) |
| `auditor_execution_projection.schema.yaml` | present `3288aff7…` | `3288aff7…` | n/a |
| `domain_contracts_conformance_projection_v2.schema.yaml` | absent; v1 `698ecdc5…` | `d3d44171…` | yes (lane spec) |
| `domain_contracts_conformance_composition_v2.schema.yaml` | absent; v1 `d2df47dc…` | `92095f3f…` | yes (lane spec) |

## Manual membership edits the admission required

These records are diffed from the pre-edit revision `049b3fe` to the admitted revision `acbd296`. Only E1 is a membership edit in itself. E2 to E6 follow from it, because the admitted @1 records are immutable (decisions D6 and D12).

| # | Record | Field | Before | After |
|---|---|---|---|---|
| E1 | `l9.projection/contracts-conformance@2` (new; `successor_of: l9.projection/contracts-conformance@1`) | `sources.invariants.selectors` | the 33 enumerated selectors of @1, ending `$.invariants[?(@.id=="L9-GT-001")]` | the same 33, plus `$.invariants[?(@.id=="L9-AUDIT-001")]` at index 33 (ledger order) |
| E2 | `l9.projection/contracts-conformance@2` | `output.schema` | `l9.projection.domain.contracts-conformance/v1` | `l9.projection.domain.contracts-conformance/v2` |
| E3 | `l9.compose/contracts-conformance@2` (new) | `composes.projection_profile`; `output.schema` | `l9.projection/contracts-conformance@1`; `l9.composed-projection.domain.contracts-conformance/v1` | `l9.projection/contracts-conformance@2`; `…/v2` |
| E4 | `l9.schema/domain-contracts-conformance-projection@2` (new file) | `artifact_id`; `schema_id`; `governed_by.projection_profile_ref`; `properties…contracts.items.fields.outcomes.fields`; `candidate_digest` | @1; `/v1`; @1; no `accepted`; `sha256:f2347b51…` | @2; `/v2`; @2; adds `accepted: {type: string}`; `sha256:d5e8cbe5…` |
| E5 | `l9.schema/domain-contracts-conformance-composition@2` (new file) | `artifact_id`; `schema_id`; `governed_by.composition_profile_ref`; `…outcomes.fields`; `candidate_digest` | @1; `/v1`; `l9.compose/contracts-conformance@1`; no `accepted`; `sha256:bbf38e2c…` | @2; `/v2`; `l9.compose/contracts-conformance@2`; adds `accepted: {type: string}`; `sha256:d51c5253…` |
| E6 | `l9.generic-compiler/global@1` (`generic_compiler_manifest.yaml`) | `requires.artifact_schemas` | without the two /v2 files | adds `domain_contracts_conformance_projection_v2.schema.yaml` and `domain_contracts_conformance_composition_v2.schema.yaml` |
| E7 | `.github` `scripts/validate-semantics.py` (validator, not semantics) | `DOMAIN_SUCCESSORS`; `DOMAIN_V1_CONTRACT_CATALOG` | absent; absent | `{"contracts-conformance": (2,)}`; a frozen set of the 31 contract ids @1 was admitted with |

Derived coordinates were also rebound (`capabilities.yaml`, `lifecycle.yaml`, `receipt_catalog.yaml` source sha256 and `item_count` 44→45 and 31→32). Those are derivation pins, not membership.

Related authored enumeration (not an edit): `l9.projection/auditor-execution@1` enumerates 23 invariants and 14 contracts by exact id, and RC-037 checks its `source_invariants` closure. Its 14 contracts close over 21 invariants. The other two, `L9-INTEGRATION-001` and `L9-SCOPE-001`, are deliberate additions. The record is byte-identical from pre-edit to admitted, so it carries no regression. It is the same hand-membership pattern.

## Expected-failure exception (test-integrity policy)

| Item | Statement |
|---|---|
| Condition | `test_witness_projected_invariants_close_over_projected_contracts` raises `MembershipClosureGap(['L9-AUDIT-001'])` because the compiler does not compute invariant closure for a profile that selects `$.contracts` whole. |
| Why no fixture or mock | The failure is the defect being witnessed. Mocking it away would remove the witness. |
| Narrowness | `xfail(strict=True, raises=MembershipClosureGap)`. Setup errors, compiler errors, a projection that does not pass, or a different gap (the test asserts the missing set equals the recorded `['L9-AUDIT-001']`) all fail for real. Five companion tests pass without any marker, and the precondition among them tolerates closure (audit finding F115-1). |
| Owner / removal trigger | Lane P2 (computed closure), on merge. With P2 the test passes; `strict=True` turns that into a failure until the marker is removed. |
| Evidence | Checked in a scratch copy. With the enumerated list closed by adding the `L9-AUDIT-001` selector, the witness reports `XPASS(strict)` and the run fails. The digest tests also refuse the altered bytes. |

## Test selection

Both modules run in `Repo.mk` `repo-test-fast` (CTO REMEDIATE 115 grants): `tests/test_scu_p0_auditor_admission_witness.py` and the auditor's `tests/audit/test_audit_115_precondition_after_p2.py`. Running on every pull request is what lets the strict witness flip when P2 lands.

## Assumption

The witness assumes that P2 computes closure for the existing whole-catalog profile `contracts-conformance@1`. If P2 instead needs a closure selector in a `.github` profile successor (ADR-043 "option C"), the witness must target that profile.

## Verification

`python -m pytest -q -p no:cacheprovider tests/test_scu_p0_auditor_admission_witness.py tests/audit/test_audit_115_precondition_after_p2.py` gives 6 passed and 1 xfailed. Adding `tests/test_ci_selection_guard.py` gives 24 passed and 1 xfailed. The full suite was NOT RUN; CI owns it.
