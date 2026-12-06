# PHASE-F2: receipts claim only what the producer witnessed

Lane PHASE-F2 (scu-2026-12). It fixes PHASE-AUDIT findings F2-1 to F2-4, the "declaration as proof" class. The four findings are `### F2-1` to `### F2-4` of [`PHASE-AUDIT-lifecycle-boundary.md`](PHASE-AUDIT-lifecycle-boundary.md) (merged in #124); each "Minimal fix (compiler)" there is binding.

Master CTO approval of the PHASE-AUDIT fix lanes: 2026-12-06T22:13Z, with the pinned-string condition (below).

Operator principle: lawful compilation first, independent proof second, acceptance last.

**Rule for every item:**
- No verdict is relaxed.
- Claims are only renamed or made accurate.
- F2-4's reuse is narrowed.

## F2-1: projection receipts no longer call the producer's re-check independent

STATUS: PENDING the CTO-QUESTION on the `.github` hits (see "Consumer grep"). Not implemented yet.

Planned fix:
- `_deliver` (`engine/compiler.py`) records `verification_mode: producer_reresolution_from_governing_authority` instead of `independent_reresolution_from_governing_authority`.
- The receipt names `verify-projection` (`passes/projection.py` `verify_projection_artifact`, `cli.py`) as the independent check.

## F2-2: `semantic_equivalence` names its producer-derived reference

- **Change.** `engine/compiler.py` P16: the receipt's `verification_basis.semantic_equivalence` is the P15 equivalence report plus two fields:
  - `reference_source`: `producer_target_ir` when an output projection is declared (P13 takes the rendered target IR as the expectation), otherwise `producer_reference_interpreter`;
  - `independence: producer_self_check`.
- **Unchanged.** `result` keeps the self-consistency verdict, and every other field of the report is unchanged. The P15 pass record still digests the unannotated report.
- **Test name.** `tests/test_acceptance_l9_state.py`:
  - `test_l9_state_consumer_path_is_proven_end_to_end_through_the_cli` is renamed `test_l9_state_consumer_path_compiles_and_self_checks_end_to_end_through_the_cli`, with a docstring stating what it proves and what it does not;
  - every assertion is kept (`result == "PASS"`, runtime observation executed), and it now also asserts `independence` and `reference_source`.
- **Tests** (`tests/test_phase_f2_declaration_claims.py`):
  - a generic compile records `producer_reference_interpreter` and `producer_self_check`, and the rest of the record equals the equivalence report;
  - a self-host reconcile records `producer_target_ir` for `repository-projection` (README regions, an output projection) and `producer_reference_interpreter` for the three seed compiles, all with `result: PASS`.

## F2-3: A4 statuses read from declarations are `DECLARED`

- **Change.** `passes/obligation_binding_satisfaction.py`:
  - the status `SATISFIED` is replaced by `DECLARED` for both sources, an applicable binding declaring the token (`reason: applicable_binding_declares_the_obligation_token`) and a forbidden surface declared absent (`reason: surface_declared_absent_in_topology`);
  - `UNSATISFIED`, `UNRESOLVED`, the reasons, the evidence and the counts structure are unchanged;
  - the module docstring states that every status is read from declarations (phase 2), and that a phase-3 consumer binds an independent realization receipt before anything is called satisfied.
- **Schema.** The pending output schema moves from `l9.semantic-compiler.port-obligation-binding-satisfaction.pending/v1` to `…/pending/v2`, because the status vocabulary changed (L9-REVISION-001: a change creates a successor rather than rewriting `/v1`'s meaning).
- **Decision: rename, not added fields.** The finding allows either. The rename is chosen because:
  - every reader of the status is inside the compiler (grep below);
  - the auditor's #120 tests assert only `UNRESOLVED`;
  - adding `evidence_class: declaration` and `realization_witness: MISSING` would leave the overclaiming word `SATISFIED` in every record for any reader that checks the status alone.
- **Tests.**
  - The A4 suite uses `obs.DECLARED`, and the hand-derived fixture `tests/fixtures/scu_2026_12/a4/expected_satisfaction.yaml` names the key `declared`.
  - A new test, `test_no_record_claims_satisfaction_from_declarations`, checks that no record is `SATISFIED`, the statuses lie in {DECLARED, UNSATISFIED, UNRESOLVED}, the counts are keyed by them, the schema is `/v2`, and the module no longer exports `SATISFIED`.

## F2-4: the no-change compile reuses only a prior verdict of `pass`

- **Change.**
  - `engine/incremental.py` `plan_incremental` reuses only a prior receipt whose `result` is `pass`. Anything else (`fail`, `invalid`, `unknown`) falls through to the full pipeline with `incremental_reason: prior_receipt_not_pass`.
  - `engine/compiler.py`: the no-change receipt names what it inherits, `verification_basis.validation_inherited_from: <prior receipt digest>`.
- **Receipt bytes.** Unchanged for every full compile and for any prior that did not pass. Only no-change receipts gain the field.
- **Tests** (`tests/test_phase_f2_declaration_claims.py`):
  - the audit's reproduction: a prior receipt forged to `result: fail`, self-digest recomputed, no longer yields `no_change` / `validation` / `pass`; the second compile runs `rendering` with `incremental_reason: prior_receipt_not_pass`;
  - a genuine `pass` prior is still reused, and its no-change receipt names `validation_inherited_from: <first receipt digest>`;
  - `unknown` and `invalid` priors are not inherited.

## Regenerated receipts and goldens

None in this repository. No compiler receipt or golden is committed: no `*.receipt.yaml` or `*.receipt.json` exists, `.l9/` holds only `repo-workflow.json`, and `tests/golden/l9-state-ec92985` holds generated docs and `.l9` projections, not receipts. Receipts are produced at run time, and the tests above assert the new bytes from real compiler runs.

Command:

```bash
git grep -l -E 'semantic_equivalence:|"semantic_equivalence"|verification_mode|validation_inherited_from|outputs_current' -- ':!*.py' ':!docs/campaigns/**'
```

It matched only `workflow-spec.yaml` (a pass definition) and two `.github` specimen vocabularies, none of them receipts.

## Consumer grep (master pinned-string condition)

Run before changing any value. The values searched:
- **F2-1:** the old value `independent_reresolution_from_governing_authority`.
- **F2-3:** the old status `SATISFIED`, the reason `applicable_binding_declares_the_obligation_token`, and the schema id `port-obligation-binding-satisfaction`.
- **New names** (to detect collisions): `validation_inherited_from`, `producer_self_check`, `reference_source`.
- **Field names whose content changes:** `semantic_equivalence`, `verification_mode`, `no_change`.

### Local checkouts

`git grep -n -F <value>` in each, with the head at the time of the grep:

| Repository @ head | Value | Hits | Disposition |
|---|---|---|---|
| l9-semantic-compiler-engine @ `fea45a6` | `independent_reresolution_from_governing_authority` | `src/l9_semantic_compiler/engine/compiler.py:410` (the producer); `docs/campaigns/scu-2026-12/PHASE-AUDIT-lifecycle-boundary.md` (the finding) | producer changed under F2-1 (pending); the finding is the historical record |
| l9-semantic-compiler-engine | `SATISFIED` (A4) | `passes/obligation_binding_satisfaction.py` (producer); `tests/test_scu_a4_obligation_binding_satisfaction.py` and `tests/fixtures/scu_2026_12/a4/expected_satisfaction.yaml` (its tests); `tests/scu_2026_12_audit/test_audit_120_a4_*.py` (docstrings only; their assertions are on `UNRESOLVED`); A4 spec and PHASE-AUDIT docs | producer, tests and fixture changed in this lane; auditor tests untouched (no assertion affected); docs are historical records |
| l9-semantic-compiler-engine | `applicable_binding_declares_the_obligation_token`, `port-obligation-binding-satisfaction` | the producer only (and the finding) | reason unchanged; schema id moves to `/v2` |
| Cursor-Governance @ `59302a8` | `independent_reresolution_from_governing_authority` | 116 generated receipts under `generated/governance/**/receipts/*.receipt.json`; no code reads `verification_mode` (`git grep -n 'verification_mode\|independent_reresolution' -- ':!generated/**'`: only an unrelated CAMPAIGN_SOURCE term) | keep readable: they are outputs of earlier compiler runs and are refreshed by their own producers on their next projection; no consumer breaks |
| Cursor-Governance | `SATISFIED` | Mission and Program vocabulary (ADR-0025/0027, `environment/program-execution/**`) | unrelated to A4; no change |
| Cursor-Governance | the other values | none | — |
| Quantum-L9/.github (authority checkout) @ `aa10386` | `independent_reresolution_from_governing_authority` | 53 files, all recorded candidate evidence under `docs/candidates/{GT,SV,domain-projection-architecture-v1}/**` (JSON receipts and `.tar` archives); `semantics/compiler_receipt.schema.yaml` declares `verification_basis: type: object` and pins no value | STOP per the brief: CTO-QUESTION raised (F2-1 pending) |
| Quantum-L9/.github | `SATISFIED`, `applicable_binding_declares_the_obligation_token`, `port-obligation-binding-satisfaction`, `validation_inherited_from`, `producer_self_check` | none (`reference_source` matches only the unrelated `observations_reference_sources_but_do_not_take_truth_ownership`) | — |

### Remote repositories

`gh api -X GET search/code -f q='"<value>" repo:<owner>/<name>'`, default branch, plus a reachability probe and text matches for any hit:

| Repository | Reachable (probe `import`) | Hits | Disposition |
|---|---|---|---|
| Quantum-L9/l9-conformance | yes (62) | `independent_reresolution…`, `applicable_binding…`, `semantic_equivalence`, `verification_mode`, `no_change`, `validation_inherited_from`, `obligation_binding`, `port-obligation-binding-satisfaction`: 0. `SATISFIED`: 2, in `testdata/compiled-closures/l9-state-711da68/closure/{suite/l9_conformance_eval.py,conformance-ir.json}` (the words "satisfied" and "claimed satisfied" in its own evaluator) | unrelated to A4; no change |
| Quantum-L9/l9-state | yes (67) | `no_change`: 2, `scripts/validate_semantic_node_build.py` and `tests/test_semantic_node_build.py`, which read the replay `status == "no_change"` and reason `effective_inputs_unchanged_and_outputs_current`; `SATISFIED`: 3 unrelated (`RETENTION_LIFECYCLE.md`, `implementation_ir.schema.yaml` `satisfied_by`, `UNSATISFIED_PRECONDITION`); every other value 0 | unaffected: a prior receipt that passed is still reused with the same status and reason (F2-4 changes only non-`pass` priors) |
| Quantum-L9/l9-gate-sdk | **no**: every probe (`import`, `README`, `def`, `package`, `gate`) returns 0 | — | UNKNOWN: not reachable by code search from this session; reported to the CTO |

## Verification

Run locally, `PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider …`:

| Suite | Result |
|---|---|
| `tests/test_phase_f2_declaration_claims.py` | 5 passed |
| `tests/test_scu_a4_obligation_binding_satisfaction.py tests/scu_2026_12_audit/` | 75 passed |
| `tests/test_compile.py tests/test_incremental.py tests/test_hardening.py tests/test_selfhost.py` | 45 passed |
| `tests/test_acceptance_l9_state.py` | 20 passed |
| `tests/test_ci_selection_guard.py tests/test_repo_test_fast_insertion_only.py` | 21 passed |

The full suite was NOT RUN locally; CI owns it.
