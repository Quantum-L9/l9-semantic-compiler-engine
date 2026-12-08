# A04c — move the Quantum-L9/.github pin from v3.46.0 (acbd296b) to admitted v3.47.0 (95015fcb)

Lane `sce-realization-gap-w3-a04c`, branch `campaign/sce-realization-gap-w3-a04c`, from GATE
`fd4c3981c1ded27c5760e25c6435c23a0ba58484` (main after #83). Goal: the compiler admits
`Quantum-L9/.github@95015fcb19fa5125073d38b1f706088676853598` (v3.47.0, ADR-044, which adds
`l9.projection/stage-provider-bindings@2`) in place of
`acbd296b0714d83000e4262c737e4aa34ace32d3` (v3.46.0), keeping the dcd9d009 and acbd296b replays.

`.github` was read only through a read-only clone of `https://github.com/Quantum-L9/.github`
(`git -C <clone> show|rev-parse <rev>:semantics/<name>`). `95015fcb` is on `.github` `origin/main`,
and `acbd296b` is its ancestor. No earlier PEC output was used or consulted.

## What v3.47.0 changes for this compiler: nothing in the consumed bytes

`git diff --stat acbd296b 95015fcb` on `.github` changes 10 files. Under `semantics/` it changes
`generic_compiler_manifest.yaml` (+1) and `projection_profiles.yaml` (+41), and it adds the
stage-provider-bindings v2 projection schema. None of these is a catalog this compiler pins. All
nine pinned catalogs have the same blob at both revisions:

| Catalog | dcd9d009 | acbd296b | 95015fcb |
|---|---|---|---|
| authority_model.yaml | b0337e89 | b0337e89 | b0337e89 |
| binding_catalog.yaml | b759261a | 55ba048e | 55ba048e |
| dependency_archetypes.yaml | 88fb55a5 | 88fb55a5 | 88fb55a5 |
| implementation_ir.schema.yaml | 79f41ae3 | 79f41ae3 | 79f41ae3 |
| node_archetypes.yaml | c1d0b422 | c1d0b422 | c1d0b422 |
| product_kinds.yaml | 7f68d961 | 7f68d961 | 7f68d961 |
| product_topology.schema.yaml | a0aecfdd | 29021246 | 29021246 |
| repository_registry.yaml | 25e281d3 | 5f00e521 | 5f00e521 |
| technology_capabilities.yaml | 6925c696 | 153ae7e7 | 153ae7e7 |

The move therefore relabels the authority. Every pinned coordinate (artifact id, blob, semantic
digest) is unchanged, and no file under `authority/` changes.

## Changes

- `src/l9_semantic_compiler/product/compiler.py`: `_CANONICAL_AUTHORITY_REVISION = 95015fcb…`.
  `_HISTORICAL_REPLAY_CATALOG_PINS` gains `acbd296b: {}` (no override, since every consumed
  catalog is byte-identical), so a lock coherent at acbd296b resolves as a historical replay under
  its own revision, never as current. The dcd9d009 entry is unchanged.
- `src/l9_semantic_compiler/engine/registry.py`: the comment on the authority modes names the
  acbd296b replay.
- `semantics.lock.yaml`: all nine consumed catalogs' `source_revision` move to `95015fcb`, one
  revision across the lock, and the admission note is rewritten. `baseline_revision` (`31b4f4f6`,
  the self-host bundle baseline) is unchanged, as in A04b. The four legacy entries without a
  `source_revision` (`canonical_sources.yaml`, `generic_compiler_manifest.yaml`,
  `projection_profiles.yaml`, `repository_classes.yaml`) are not revision-bound, resolve nothing,
  and are unchanged.
- `tests/test_product.py`: the embedded `.github` git objects (commit, root tree, `semantics/` tree)
  are replaced by those naming `95015fcb` (root tree `8ec635fa`, semantics tree `c2780e75`),
  produced with `git cat-file` from the clone; the generator recomputes each object id. The same
  generator reproduces the previously embedded acbd296b ids (`f50f22ba`, `aeb9ed2a`) exactly.
  The current-pin literals move to `95015fcb`.
- `tests/test_seeds.py`, `tests/test_implementation.py`, `tests/test_acceptance_l9_state.py`,
  `tests/test_content_to_record_specimen.py`: current-pin literals move to `95015fcb`.
- `tests/specimens/content-to-record/compiled/`: regenerated with the compiler's own CLI
  (`product-lock`, then `product-build`, the same calls as the specimen test's `_compile`). The
  three IR files are byte-identical. `semantics.lock.yaml` changes only in `baseline_revision`,
  `effective_revision` and the nine `source_revision`s. `product-manifest.yaml` changes only in
  `authority.authority_revision`, `authority.global_baseline_revision`,
  `provenance.authority_revision`, `compiler.profile_digest` and `manifest_digest`.
  `PROVENANCE.md` names the new revision.
- `tests/test_rehearse_product.py`: the conformance_ir digest literal moves
  `sha256:9db235d7…f0ea5` → `sha256:83d68717…12f8a4`, after the proof below.
- `tests/test_authority_pin_move_v3_47.py` (new, 13 tests) and its line in `Repo.mk`
  `repo-test-fast`.

## AC-01 — the new pin, by bytes

Read-only proof, `git hash-object <file>` against
`git -C <clone> rev-parse 95015fcb:semantics/<name>`: all nine files under
`authority/admitted/.github/` are **EQUAL**. The new tests prove the same offline, from the real
git objects (each verified against its own object id). Every pinned blob is the one the
`95015fcb` semantics tree names, and every semantic digest matches. The self-host lock binds all
nine catalogs at `95015fcb`, and a derived lock is generated at `95015fcb`. Known-bad tests: a lock
mixing `95015fcb` and `acbd296b` has no revision; a derived lock with one catalog at `acbd296b` is
refused (`source_revision:binding_catalog.yaml`); deriving a lock at `acbd296b` or `dcd9d009`
raises `RevisionMismatch`; an unknown revision has no pins.

## AC-02 — the replays

- **dcd9d009.** `authority/replay/dcd9d009/` is unchanged, and each of its four files is
  **EQUAL** to `dcd9d009:semantics/<name>`. Those four are exactly the catalogs whose dcd9d009 bytes
  differ from the new pin; the other five are byte-identical at `dcd9d009` and `95015fcb`. The test
  verifies blob, semantic digest and file set.
- **acbd296b.** `95015fcb` overwrites none of acbd296b's consumed catalogs. The test proves this
  from both revisions' `semantics/` trees: `tests/test_authority_pin_move_v3_47.py` embeds the
  acbd296b commit, root tree and semantics tree. So `authority/replay/acbd296b/` holds no file and
  does not exist, and the replay entry carries no override. A lock coherent at acbd296b resolves
  every catalog, as a historical replay labelled acbd296b. Goldens and `tests/specimens/l9-state-*`
  are untouched.
- No root `.github/` change.

## `test_rehearse_product.py` digest — proof by field diff

`tools/rehearse_product.rehearse_specimen` was run with the test's exact inputs at the GATE
(`git archive fd4c398` extract) and at this branch. Each run was a fresh process, and every leaf of
the product manifest (the closure body), the fixture IR and the conformance IR was diffed:

| Artifact | Leaves | Differing leaves |
|---|---|---|
| ProductManifest (closure body) | 350 / 350 | `authority.authority_revision`, `authority.global_baseline_revision`, `provenance.authority_revision` (acbd296b → 95015fcb); `compiler.profile_digest`; `manifest_digest` |
| fixture IR | 7109 / 7109 | `subject.closure_digest`, `provenance.closure_digest` |
| conformance IR | 610 / 610 | `subject.closure_digest`, `provenance.closure_digest`, `subject.fixture_ir_digest`, `provenance.fixture_ir_digest` |

Every differing field is one of the three authority-revision fields or a digest derived from them.
The script checked this mechanically, and every check passed:

- `compiler.profile_digest` equals `digest({ref, authority_revision})` at both revisions
  (`compiler.py`, `fa4de0ad…` → `250bea58…`).
- Restoring only the three revision fields and that profile digest to their GATE values in the
  head manifest reproduces the GATE closure digest `sha256:8d00381d…4398`. The head manifest
  digests to the head closure `sha256:ba27146a…633c`.
- Restoring the closure digest in the head fixture IR reproduces the GATE fixture-IR digest
  `sha256:5dd0589f…3d8c`.
- Restoring the closure and fixture-IR digests in the head conformance IR reproduces the GATE
  conformance-IR digest `sha256:9db235d7…0ea5`.

Unchanged between the two runs: `refusals: []`, status, and the driver-factory, harness-surface and
fixture-case-refs digests. The new literal is the head conformance-IR digest
`sha256:83d687170d2db25cfb7a569d551bada063e83d07482cf306d0f993a19412f8a4`.

## AC-03 — admission closure

`check_admission_closure --require downstream` for subject
`l9.projection/stage-provider-bindings@2` is run by the CTO on main **after this PR merges**:
**pending post-merge**. It is not run here.

## Validation at this branch

- **Lint and types:** `ruff check .` (0.16.1, `I` enforced) passes. `ruff format --check .` passes
  (255 files formatted). `mypy` (pinned 2.3.0) reports no issues in 83 source files, as at the
  GATE. `git diff --check` is clean.
- **Validate set** (`test_authority_pin_move_v3_47`, `test_authority_identity`, `test_schema_pins`,
  `test_product`, `test_seeds`, `test_implementation`, `test_acceptance_l9_state`,
  `test_content_to_record_specimen`, `test_realization_closure`, `test_birth_ready`,
  `test_node_distribution`, `test_node_deploy`, `test_ci_selection_guard`, `test_rehearse_product`,
  `test_behavior_pilot_c3`, `test_authority_pin_move`, plus `test_a04b_revision_coherence`): green
  except the two items below.
- **`make test-fast`:** GATE `fd4c398` gives `1327 passed, 2 skipped`. This branch, before the
  authorized line, gave `7 failed, 1333 passed, 2 skipped` (the 7 are the item below); the final
  result is recorded under "Final validation".

### `tests/test_authority_pin_move.py`: one CTO-authorized line

That file encodes the current pin as line 36, `_ADMITTED_REV = "acbd296b…"`. Seven of its tests use
it to mean "the current pin" (`test_v3_46_0_is_the_canonical_pin` and six `test_audit_*` tests in
the locked auditor block), so the pin move failed them. A copy run outside the repository with only
line 36 set to `95015fcb…` passed 24 of 24. By CTO ANSWER option (a), the file joined this lane's
write paths for that one line only. The line is changed in its own commit, which names the
authorization; no other line of the file changes (`git diff --numstat` against main: `1 1`), and
the auditor block is otherwise byte-identical to main.

### Final validation (after merging main `ac44230` and the authorized line)

- **`make test-fast`:** `1340 passed, 2 skipped` (1340 = 1327 + 13 new), 0 failed.
- **Validate set** (the brief's list): `1 failed, 440 passed, 1 skipped`. The one failure is the
  environment defect below.
- **Lint and types:** `ruff check .` passes; `ruff format --check .` passes (256 files);
  `mypy` 2.3.0 reports no issues in 83 source files; `git diff --check origin/main HEAD` is clean.
- **Diff against main:** 16 files changed.

### After merging main `95ff14e` (#87, B02a)

Main `95ff14e3` was merged (no rebase). The only conflict was the `repo-test-fast` line in
`Repo.mk`: each side added one module and removed none. The resolution is main's line plus
`tests/test_authority_pin_move_v3_47.py`, so B02a's `tests/test_provider_compatibility.py` and this
lane's module are both listed. B02a's
`test_the_read_catalogs_are_identical_at_the_pin_and_at_v3_47_0` passes at this head.
`make test-fast`: `1404 passed, 2 skipped`, 0 failed.

### Environment: `tests/test_node_distribution.py::test_built_wheel_contains_exactly_the_planned_packages_and_modules`

This test fails in this container at the GATE and at this branch alike. The container's system
setuptools (Debian 68.1.2) raises `AttributeError: install_layout` while building the node wheel
offline, and the project requires `setuptools>=75` (`pyproject.toml` build requirement and `dev`
extra). It is an environment defect, independent of this change; CI installs the dev dependencies.
