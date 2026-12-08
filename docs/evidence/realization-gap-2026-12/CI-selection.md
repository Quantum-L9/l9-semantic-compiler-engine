# CI test-selection guard (sce-realization-gap-w3)

Closes finding `sce-ci-fast-selection-omits-new-tests`. Stacked on PR #79
(`campaign/sce-realization-gap-w3-a04b-r4`); #79 merges first.

## Problem

Core's required check runs `make test-fast`, i.e. the `repo-test-fast` recipe
in `Repo.mk`: a literal file list. A new `tests/test_*.py` that is not added to
that list is never collected on a pull request. At #79's head `388a8a5`, 34 of
75 test modules were outside the list, including
`tests/test_authority_pin_move.py` (2 failing auditor tests) and
`tests/test_suite_baseline.py`, while CI reported green.

## Decision: option (a), guard plus explicit exclusion list

Option (b), collecting `tests` outright, is not used, for two measured reasons:

- The whole suite costs about 11 minutes run serially (fast selection 91 s,
  plus 566 s for the excluded modules, measured below), against about 1.5 min
  for the bounded selection.
- The `Repo.mk` header states that Core's expense judge accepts only literal
  test paths in `repo-test-fast`, and treats `pytest tests` as REPO_TEST_FULL.

So the recipe stays a literal list, and `tests/test_ci_selection_guard.py`,
which is itself in that list, enforces the classification. The exclusion list
is the `REPO_TEST_SLOW` make variable. It sits outside the recipe, which keeps
the recipe literal.

## Acceptance

| # | Criterion | Evidence |
|---|---|---|
| 1 | Guard parses the `repo-test-fast` recipe and fails on any `tests/test_*.py` that is in neither it nor `REPO_TEST_SLOW` | `test_every_test_module_is_selected_or_excluded_with_reason` |
| 2 | Each exclusion carries a reason (the comment line directly above it) | `exclusions()` refuses an entry without one; `test_exclusion_without_reason_is_refused` |
| 3 | Guard is itself fast-selected | `test_guard_is_itself_fast_selected` |
| 4 | `test_authority_pin_move.py` and `test_suite_baseline.py` are collected | `test_parent_lane_modules_are_collected` |
| 5 | Negative test: fixture Repo.mk text that omits a module makes the guard fail | `test_module_omitted_from_both_lists_fails`; also overlap, stale entry, non-literal path and missing rule |
| 6 | Every module missing from the fast list is either added or excluded with a reason | 8 added, 25 excluded (below); 76 modules on disk = 51 fast + 25 excluded |
| 7 | `make test-fast` green at this head, after merging #79's fixed head `d18cfb6` | 1227 passed, 2 skipped in 90.9 s |
| 8 | ruff check and ruff format --check clean on changed files | clean |

The guard also refuses a module that is listed in both places, a listed module
that no longer exists, a duplicate fast entry, and a non-literal fast path. It
reads `Repo.mk` and the files on disk and changes neither (L9-VALIDATION-001).
The governing criterion is the `Repo.mk` text, not the guard's own view of
which tests are slow (L9-CORRECTNESS-001).

## Classification

Rule: a module that runs in under about 6 s and needs no external runtime is
fast-selected. Everything else is listed in `REPO_TEST_SLOW`, with its measured
cost and category, and runs in `repo-test`.

Added to `repo-test-fast`, with wall time measured at `388a8a5`:

| Module | Wall time |
|---|---|
| `test_ci_selection_guard.py` | new in this lane |
| `test_build_rehearsal_venv.py` | 0.4 s |
| `test_suite_baseline.py` | 0.7 s |
| `test_node_deploy.py` | 3.2 s |
| `test_content_to_record_specimen.py` | 3.6 s |
| `test_node_packaging.py` | 4.8 s |
| `test_node_output_attestation.py` | 5.2 s |
| `test_rehearse_product.py` | 5.6 s |
| `test_node_docs.py` | 5.8 s |

#79 itself added `test_authority_pin_move.py` and
`test_a04b_revision_coherence.py`.

Excluded (`REPO_TEST_SLOW`). Each module was run as its own targeted
invocation at this lane's head `9878953`, which is the merge of #79's
`d18cfb6`:

| Module | Wall s | Result |
|---|---|---|
| `tests/test_acceptance_l9_state.py` | 12.1 | 20 passed in 11.63s |
| `tests/test_authority_identity.py` | 13.5 | 26 passed in 13.09s |
| `tests/test_birth_closure.py` | 27.0 | 17 passed in 26.64s |
| `tests/test_birth_ready.py` | 41.2 | 22 passed in 40.78s |
| `tests/test_candidate_synthesis_cli.py` | 7.4 | 97 passed in 7.05s |
| `tests/test_candidate_typed_boundaries.py` | 12.6 | 35 passed in 12.23s |
| `tests/test_composition_provenance.py` | 25.4 | 20 passed in 24.97s |
| `tests/test_harness_roots.py` | 14.9 | 35 passed in 14.53s |
| `tests/test_implementation.py` | 17.3 | 42 passed in 16.94s |
| `tests/test_node_birth.py` | 14.5 | 18 passed, 1 skipped in 14.15s |
| `tests/test_node_distribution.py` | 6.4 | 32 passed in 6.05s |
| `tests/test_node_lifecycle.py` | 15.3 | 7 passed in 14.88s |
| `tests/test_node_repo_contracts.py` | 10.7 | 25 passed in 10.31s |
| `tests/test_payload_validation_protocol.py` | 29.3 | 36 passed in 28.92s |
| `tests/test_per_class_conformance.py` | 17.3 | 28 passed in 16.81s |
| `tests/test_product.py` | 67.1 | 164 passed in 66.66s |
| `tests/test_projection.py` | 62.9 | 82 passed in 62.53s |
| `tests/test_projection_source_classes.py` | 7.1 | 5 passed in 6.65s |
| `tests/test_python_node.py` | 21.9 | 38 passed, 2 skipped in 21.54s |
| `tests/test_realization_closure.py` | 12.1 | 8 passed in 11.65s |
| `tests/test_rehearsal_state.py` | 13.1 | 12 passed in 12.74s |
| `tests/test_schema_synthesis_binding.py` | 76.1 | 85 passed in 75.67s |
| `tests/test_schema_synthesis_diagnostic.py` | 19.8 | 33 passed in 19.34s |
| `tests/test_schema_synthesis_end_to_end.py` | 19.5 | 45 passed in 19.11s |
| `tests/test_state_runtime_acceptance.py` | 1.9 | 1 skipped in 1.54s |

## Full-selection totals at this head

| Part | Passed | Skipped | Failed | Wall |
|---|---|---|---|---|
| `make test-fast` (51 modules) | 1227 | 2 | 0 | 90.9 s |
| `REPO_TEST_SLOW` (25 modules, run one at a time) | 932 | 4 | 0 | 566.4 s |
| **All 76 modules** | **2159** | **6** | **0** | about 11 min |

A single `python -m pytest -q -p no:cacheprovider tests` invocation was
**NOT RUN**. The governance execution gate refuses a full-catalog pytest in a
chat turn. With the CTO's approval, the same 76 modules were covered by the two
runs above instead.

The 6 skips are external-runtime conditions that the tests themselves declare;
none hides a failure:

| Module | Skipped cases | Needs |
|---|---|---|
| `test_state_runtime_acceptance.py` | 1 | `L9_STATE_SOURCE`, its interpreter and `mongod` |
| `test_node_birth.py` | 1 | `L9_GATE_RUNTIME_PYTHON` |
| `test_python_node.py` | 2 | `L9_GATE_RUNTIME_PYTHON` |
| `test_node_deploy.py` | 1 | a sibling `l9-deploy` checkout |
| `test_candidate_authority.py` (already fast-selected) | 1 | `L9_CANDIDATE_AUTHORITY_ROOT` (real candidate not vendored) |

## Audit round 1 (auditor commit `4e8e64b`)

The auditor committed two failing tests to the guard module. Both were real
defects, and both are fixed in the guard's implementation; the auditor's tests
are unchanged, byte for byte.

| Finding | Fix |
|---|---|
| `--ignore=tests/...` in the fast recipe still counted the module as fast-selected, though pytest would not collect it | `fast_selection` now reads the arguments after `pytest` and refuses any deselecting option (`--ignore`, `--ignore-glob`, `--deselect`, `-k`, `-m`) and any option that names a test path |
| The guard only globbed `tests/test_*.py`, but pytest's default `python_files` is `test_*.py *_test.py`, applied recursively | `_modules` now finds both patterns recursively under `tests/`, and the literal-path rule accepts both names |

Grounding: pytest documentation (`/pytest-dev/pytest`, test discovery and
collection options). No `*_test.py` and no nested test module is tracked today,
so the module classification is unchanged.

After merging #79's head `1e3aec2`, `make test-fast` gives 1248 passed,
2 skipped and 3 failed. The 3 failures are
`tests/test_authority_pin_move.py::test_audit_historical_lock_under_a_respelled_current_label_is_not_current[abbreviated|upper_case|padded]`.
They are #79's own auditor tests, committed in `1e3aec2`: a product defect
(rule-95 class 1) that #79's lane is fixing, not a failure in this lane. They
also show the guard working as intended: those tests are now collected by the
required check.

After merging #79's fix `9389155`, `make test-fast` gives 1271 passed,
2 skipped and 0 failed.

## Audit round 2 (auditor commit `c93135f`)

| Finding | Fix |
|---|---|
| `--collect-only`, `--setup-only` and `--setup-plan` run no listed test and exit 0, yet were not on the round-1 denylist | The denylist is replaced by an allowlist. The fast recipe may pass only `-q`, `-v`, and `-p` with the argument `no:cacheprovider`. Every other argument after `pytest` must be a literal test path. |

A denylist cannot keep up with pytest's options or those of its plugins; the
allowlist refuses anything not reviewed. The guard now passes 16 tests,
including the auditor's, whose blocks are unchanged.

After merging #79's head `ffdea06`, `make test-fast` gives 1275 passed,
2 skipped and 3 failed. All 3 are #79's new auditor tests:

- `tests/test_authority_pin_move.py::test_audit_short_abbreviation_of_current_is_still_judged[four]`
- `tests/test_authority_pin_move.py::test_audit_short_abbreviation_of_current_is_still_judged[six]`
- `tests/test_authority_pin_move.py::test_audit_mixed_lock_under_an_unpinned_label_is_refused`

They are #79's open product defects (rule-95 class 1), awaiting #79's builder
fix, and are not failures in this lane.

## Audit round 3 (auditor commit `be518d9`)

| Finding | Fix |
|---|---|
| The round-2 allowlist judged only the tokens after `pytest`. In front of it, make's `-` prefix ignores pytest's exit status, so a failing selection still passes CI. A `PYTEST_ADDOPTS=...` assignment injects options the allowlist never sees. | The `repo-test-fast` recipe must be a single command that starts with exactly `@$(PYTHON) -m pytest`. `PYTEST_ADDOPTS` appearing anywhere in `Repo.mk` is refused. |

The guard now passes 18 tests, and all three auditor blocks are unchanged.

Residual, outside this lane's paths: pytest options can still arrive from
outside `Repo.mk`, via an `addopts` key in `pyproject.toml` or an environment
set by Core's workflow or the generated root `Makefile`. Today `pyproject.toml`
sets only `pythonpath` and `testpaths`.

## Main merged after #80 (`3439cc8`)

#80 added `tests/test_build_rehearsal_venv_harness.py`. On the merge, the guard
failed with `unselected: ['tests/test_build_rehearsal_venv_harness.py']`, which
is the gap this lane closes, now caught by the required check.

| Module | Measured | Classification |
|---|---|---|
| `tests/test_build_rehearsal_venv_harness.py` | 10 passed, 0.4 s, no external runtime | added to `repo-test-fast` |
| `tests/test_suite_baseline.py` (with #80's new tests) | 46 passed, 2.0 s | already in `repo-test-fast` |

At this merge, `make test-fast` gives 1293 passed, 2 skipped and 3 failed.
The 3 failures are the same #79 auditor tests listed above.

## Retargeted to main after #79 merged (`8974f78`)

#79's 3 auditor failures are gone. One new failure appears:

`tests/test_rehearse_product.py::test_the_state_711da68_document_stops_at_execution_pending_without_a_venv`
asserts the pinned `conformance_ir` digest
`sha256:3efc6e59dd51ad86af18b5ce4a96ced2d284938e21116851564e062449d162db`,
but gets `sha256:9db235d787e05b0cacdce7efc0b57997078a9d32a1ad9f16d70e0f08f71f0ea5`.

- It reproduces on a pristine export of main `8974f78`, without this lane's
  changes.
- It passed at every earlier merge in this lane, up to #79's `ffdea06`.
- The digest changed with #79's later `compiler.py` commits (`b12ca19`..`84b9417`,
  "every manifest authority field carries the bytes' revision").
- Main's required check never collected `test_rehearse_product.py`, so #79
  merged green over it. This lane adds the module to `repo-test-fast`, so the
  failure now surfaces: it is the finding this lane closes, observed live.

Rule-95 class: unresolved, either way. It is a test defect (a stale pin after
an intended IR change) if #79 meant the IR to change, and a product defect
otherwise. That intent belongs to #79's lane, and neither
`tests/test_rehearse_product.py` nor `src/` is within this lane's write paths.
The test is neither skipped nor weakened, and it stays in the fast list.

### Resolution: repin, with proof (CTO-approved scope)

The CTO widened this lane's write paths to cover the `conformance_ir` digest
literal in `tests/test_rehearse_product.py`, and nothing else, on condition
that every changed field is first attributed to #79's stated intent.

To compute the attribution, the test's exact inputs (`rehearse_specimen` on
`tests/specimens/l9-state-711da68`, the same schemas directory, authority
revision and driver) were run from three `git archive` exports, each using its
own `src/`:

| Revision | What it is | `conformance_ir` digest |
|---|---|---|
| `42b06ca` | pre-#79, as the CTO named it | `sha256:3efc6e59…162db` (the old pin) |
| `96b5d23` | main just before the #79 merge, after #80 and #82 | `sha256:3efc6e59…162db` |
| `8974f78` | the #79 merge on main | `sha256:9db235d7…0ea5` |

So the change comes entirely from #79's commits (`96b5d23..8974f78`).

**Root: the product manifest (6 fields).**

| Field | Before (`96b5d23`) | After (`8974f78`) | Attribution |
|---|---|---|---|
| `authority/authority_revision` | `Quantum-L9/.github@31b4f4f6…` (the lock's label) | `Quantum-L9/.github@acbd296b…` (the bytes' revision) | A′: bytes decide the revision (`b12ca19`, `84b9417`) |
| `provenance/authority_revision` | `…@31b4f4f6…` | `…@acbd296b…` | A′, same |
| `authority/global_baseline_revision` | `31b4f4f6…` | `acbd296b…` | A′: every manifest authority field carries the bytes' revision (`84b9417`) |
| `authority/declared_labels` | absent | `{baseline_revision: 31b4f4f6…, effective_revision: …@31b4f4f6…}` | A′: labels are kept as declared labels and never grant authority (`b12ca19`) |
| `compiler/profile_digest` | `sha256:85f2af3c…cf51` | `sha256:fa4de0ad…d8e4` | `digest({ref: "l9.compilation/product-build@1", authority_revision})` in `product/compiler.py`. Recomputing it from the two revisions reproduces both values exactly, so it follows from `authority_revision`. |
| `manifest_digest` | `sha256:8419a841…b272` | `sha256:87feb57d…a8ac` | digest of the fields above |

The bytes' revision `acbd296b` is the authority pin #79 itself moved to, in
`91b0435`: `semantics.lock.yaml` goes from `dcd9d009` to `acbd296b`, and four
admitted catalogs change bytes. `31b4f4f6` is the label that
`tools/rehearse_product.py` writes into the specimen's lock.

**Downstream of the manifest (11 rehearsal fields).** Every other changed field
is a digest that follows from the manifest. Nothing else in any IR document
changed.

| Fields | Before | After |
|---|---|---|
| `digests/product_manifest_closure`; `closure_digest` in the fixture IR (subject, provenance), the conformance IR (subject, provenance) and the suite's `l9_conformance_cases.json` | `7ba97451…` | `8d00381d…` |
| `digests/fixture_ir`; `fixture_ir_digest` in the conformance IR (subject, provenance) | `110ab24c…` | `5dd0589f…` |
| `digests/conformance_ir` | `3efc6e59…` | `9db235d7…` |

Every differing field is explained by #79's A′ change, so the pin moves to
`sha256:9db235d787e05b0cacdce7efc0b57997078a9d32a1ad9f16d70e0f08f71f0ea5`.
That digest literal is the only edit to `tests/test_rehearse_product.py`.

With the repin, the 25 excluded modules re-run on main `8974f78` give
932 passed, 4 skipped and 0 failed.

## Known parent-lane state

At #79's earlier head `388a8a5`, `tests/test_authority_pin_move.py` ran
2 failed, 10 passed. Those 2 failures are the auditor's A04b tests and belong to
#79's lane, not this one. After merging #79's fixed head `d18cfb6`,
`test_authority_pin_move.py` and `test_a04b_revision_coherence.py` together give
34 passed. No failing test was found in this lane.
