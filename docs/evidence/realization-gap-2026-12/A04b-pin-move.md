# A04b — Canonical `.github` pin move: dcd9d009 (v3.36.0) → acbd296b (v3.46.0)

This record describes the pin move this task performs and the byte-exact evidence that proves it.
Every digest, blob SHA and revision below is read from the committed bytes or from the read-only
`Quantum-L9/.github` object store at `/run/home/.l9/authority/.github`; nothing is invented. Every
count states its counting rule and the revision it was counted at. Line citations are repo-relative
at the campaign base `10421e66b1f0b80b1a6a9250e6ae1b43d5c0f924` plus this task's edits.

## 1. What moved

- `_CANONICAL_AUTHORITY_REVISION` moves from `dcd9d0092740756c19ac681d399bd438409bdc52`
  (v3.36.0) to `acbd296b0714d83000e4262c737e4aa34ace32d3` (v3.46.0) —
  `src/l9_semantic_compiler/product/compiler.py:131`.
- Both revisions are `Quantum-L9/.github` commits in the read-only checkout; the move is a pin
  advance, not a new authority source.

## 2. Which catalog bytes change

Four of the nine pinned catalogs change bytes at acbd296b; the other five are byte-identical (same
`semantics/` path, git blob SHA and semantic digest) at both revisions. Counting rule: one entry per
catalog key in `_CANONICAL_CATALOG_PINS` (`src/l9_semantic_compiler/product/compiler.py:145-198`),
compared across the two revisions; 9 total, 4 changed, 5 unchanged.

| catalog | dcd9d009 blob / digest | acbd296b blob / digest |
|---|---|---|
| `binding_catalog.yaml` | `b759261ad9484ec94a86e206cc3875008a29e546` / `sha256:c0d8c06da3409bf056e3219e78c073ab0d933407eec1c28901d31b6c2835b839` | `55ba048ed5b6cb827e1c2f3ff2bc0acda84caea1` / `sha256:443642128db793f544d1340ac9adff64a8f51e31af1e97a506640b9ffa9eb75c` |
| `product_topology.schema.yaml` | `a0aecfddae89425f54ed55340f3a71dd18e73c17` / `sha256:3bf12a6549b45c804d24c87c5f4599becbbe1115c254de31adebb89032e70598` | `2902124623f9c5eb60bfcd2390f052ac466dd848` / `sha256:0dd59467ce6a22d6eb18b9be5386bc34b2ade305a24a94d5da088016b0175a82` |
| `repository_registry.yaml` | `25e281d388d9acb92f563426756e1b0e15571ba6` / `sha256:cb8a9b0f27d3b7dce453cb92bb2dfd833d63de91252c64c9a42142ae0aab04df` | `5f00e5211dc8b10ef2e497733ad44fdc9d8003a9` / `sha256:5b6d6ba951420d887e5f5eb422f84c0719808480e74e5ca044e6b1536428e4aa` |
| `technology_capabilities.yaml` | `6925c6963b60b1fd1d631da37229e82a7d28bb28` / `sha256:93dbcfcb6416416e93cfedb6d14a1c0fb70e57a1403e2ae2e4af4db73e8521f7` | `153ae7e7af5a89965990e061e5d94180b6d3a9b6` / `sha256:849867e49f8b219aa47d9421bec18fc92e25162f2099d06756ec8e30352dbb20` |

Unchanged: `authority_model.yaml`, `dependency_archetypes.yaml`, `implementation_ir.schema.yaml`,
`node_archetypes.yaml`, `product_kinds.yaml`.

The `technology_capabilities.yaml` change admits the D2 capability definitions and
provider-compatibility tiers; `binding_catalog.yaml` gains `pytest/v2` and the `mongodb` provider
binding; `product_topology.schema.yaml` gains conformance product-file refs; `repository_registry.yaml`
gains the ADR-039/040 organization-completeness and factory-born-entry sections plus the added
registry entries.

## 3. Replay of the overwritten bytes

`authority/replay/dcd9d009/` preserves, byte for byte, the dcd9d009 copies of exactly the four
changed catalogs (file name = the `semantics/` basename). Counting rule: one replay file per changed
catalog; 4 files, no others. The compiler resolves a lock pinned to `dcd9d009` only through this
historical replay:

- `_HISTORICAL_REPLAY_CATALOG_PINS` records the dcd9d009 coordinates for the four changed catalogs —
  `src/l9_semantic_compiler/product/compiler.py:201-223`.
- `_catalog_pins_for_revision` returns the current pins for `_CANONICAL_AUTHORITY_REVISION` and the
  current pins overlaid with the historical overrides for a known historical revision —
  `src/l9_semantic_compiler/product/compiler.py:227-236`.
- `_pinned_catalog` resolves a catalog against the pins of its own `source_revision`, subject to the
  revision-coherence rule below, so a dcd9d009 lock keeps resolving while a mixed or unknown
  revision fails closed — `src/l9_semantic_compiler/product/compiler.py:284-333`.
- The authority mode that names this replay is `HISTORICAL_REPLAY_MODE` (`"historical_replay"`) —
  `src/l9_semantic_compiler/engine/registry.py:227`.

### Revision coherence (never current, never mixed)

`_pinned_catalog` serves every lock-resolution path, including the ones that never run
`verify_product_lock`: `compile_product` without an authority root, Stage 14
`implementation_authority`, and the kind and registry lookups. The audit at 91b0435 (Codex thread
4792552506) found that after the per-catalog `source_revision` guard was removed, a lock whose
catalogs were all at dcd9d009, or mixed (`binding_catalog.yaml` at dcd9d009, the rest at acbd296b),
resolved through `implementation_authority` and was labelled revision acbd296b. The rule that now
holds on every path:

- **The lock's revision.** `_lock_source_revision` returns the one `source_revision` that every
  revision-bound source of the lock names (a source with no `source_revision`, such as
  `canonical_sources.yaml`, is not revision-bound and does not count). A malformed revision, or
  sources at two or more revisions, leaves the lock with no revision —
  `src/l9_semantic_compiler/product/compiler.py:256-281`.
- **Current catalogs.** A catalog bound at `_CANONICAL_AUTHORITY_REVISION` is current authority on
  its own bytes. A sibling at a stale or foreign revision is refused individually and does not
  refuse the current catalogs. This is the pre-move per-catalog behaviour that
  `tests/test_product.py::test_stale_registry_binding_refuses_the_claim[mixed_revision]` relies on.
- **Historical catalogs.** A catalog bound at any other revision is a historical replay. It
  resolves only when the whole lock is coherent at that one revision. In a mixed lock it resolves
  nothing, so historical bytes are never mixed with the current revision.
- **Labelling.** `implementation_authority` requires its three catalogs at one revision and labels
  the authority with that revision. A coherent dcd9d009 lock is reported as dcd9d009, never as
  acbd296b. A mixed Stage 14 lock is refused —
  `src/l9_semantic_compiler/product/compiler.py:2734-2760`.
- **Bytes decide; a label never grants authority** (CTO rule A′, after the audits at d18cfb6,
  780a24d and 9389155). The audits found three ways a historical or mixed lock could resolve under
  a current label: dcd9d009 replay bytes left labelled acbd296b; respellings of acbd296b
  (abbreviated to 4–8 characters, upper case, padded); and a mixed lock under a label naming an
  unpinned revision. The rule, on every path of `compile_product`:
  1. **Coherent bytes.** A lock whose revision-bound catalogs do not share one pinned
     `source_revision` is refused whatever its labels say (`_lock_coherence_problem`; `unresolved`
     records `authority-lock: catalogs are not bound at one pinned source revision`). The lock stays
     consumed, so a stray catalog's own refusal diagnostic is kept.
  2. **Historical bytes need their own label.** A lock coherent at a historical pinned revision
     (dcd9d009) resolves only when `effective_revision` names that revision exactly: canonical
     40-hex, or a lowercase prefix of at least 7 characters. `baseline_revision` must do the same
     where the lock declares one. The manifest then carries `Quantum-L9/.github@<that revision>`.
  3. **A claim must name the bytes' revision.** A label that names a pinned revision must name the
     lock's source revision. A label names one when, stripped and lower-cased, it is that revision
     or a 7+ character prefix of it. Otherwise the lock is refused, not consumed, and the manifest
     carries no revision (`authority-lock: revision label disagrees with the source revision of its
     catalogs`).
  4. **Other labels only over current bytes.** A label that names no pinned revision is accepted
     only when the bytes are coherent at the current pin acbd296b. Such labels include an unpinned
     revision like the root lock's 31b4f4f, a non-revision label like
     `l9-semantic-compiler-product-closure@1`, and an abbreviation shorter than 7 characters. Over
     historical or mixed bytes the same label is refused by (1) or (2). A current-pin label that
     names a pinned revision is reported in canonical form, derived from the bytes
     (`_byte_authority_revision`).

  The root `semantics.lock.yaml` and the `_specimen_args` l9-state fixture (acbd296b catalogs under
  unpinned labels) keep compiling unchanged under (4).
  — `src/l9_semantic_compiler/product/compiler.py` (`_revision_label_problem`,
  `_byte_authority_revision`, `_names_pinned_revision`, `_names_revision_exactly`,
  `_lock_coherence_problem`, and their use in `compile_product`).
- **Residual for the CTO (open).** Under (4), an unpinned or non-revision label over current bytes
  is kept as written in the manifest rather than replaced by acbd296b. It claims no revision, so it
  can never report a historical or mixed lock as current. It is kept because
  `tests/test_selfhost.py::test_manifest_change_invalidates_implementation_artifacts_but_not_generic_seeds`,
  which is outside this lane, edits only the root lock's `effective_revision` and asserts
  `second.compiler_statuses["repository_projection"] == "succeeded"`. If the manifest always
  reported acbd296b, that label change could not change the manifest.

**One helper on every path.** `_lock_source_revision` is the single source of a lock's revision.
`_pinned_catalog` uses it, and so do `implementation_authority` (its label), `compile_product`
without an authority root (via `_revision_label_problem`), and `compile_product` with an authority
root: `verify_product_lock` adds `source_revision_incoherent_or_not_current` unless that helper
returns the current revision. `tests/test_a04b_revision_coherence.py` names one test per
acceptance:
`test_proof1_historical_replay_never_reports_as_current_on_any_path`,
`test_proof2_mixed_revision_lock_is_refused_on_every_path`,
`test_proof3_dcd9d009_historical_specimen_reproduces_byte_for_byte` (the dcd9d009-pinned ec92985
specimen against its committed golden, with no specimen or golden change),
`test_proof3_l9_state_acceptance_compile_stays_resolved`, and
`test_proof4_current_compilation_consumes_the_acbd296b_admitted_authority`.

The rule is generic: no State- or specimen-specific branch. The dcd9d009-pinned l9-state specimens
keep passing `tests/test_acceptance_l9_state.py`. `tests/test_a04b_revision_coherence.py` proves
each case. The auditor's tests in `tests/test_authority_pin_move.py` (from line 175) prove the
historical-as-current, mixed-revision and mislabelled-historical cases. Both files are in
`repo-test-fast` (`Repo.mk`), so CI's required `make test-fast` enforces this acceptance.

The replay is not current authority: `verify_product_lock` still requires every current lock source
to be at `_CANONICAL_AUTHORITY_REVISION`, and `generate_product_lock` refuses a stale revision
(`src/l9_semantic_compiler/product/compiler.py:1967`, `:1993` in `verify_product_lock` and
`:1853-1860` in `generate_product_lock`).

## 4. Consumed artifacts updated

- `semantics.lock.yaml`: `current_global_sources` moves to `source_revision` acbd296b and the four
  changed catalogs carry their new blob/digest; the admission note names the move and the replay.
- Content-to-record goldens (`tests/specimens/content-to-record/compiled/**`) are re-derived from a
  read-only compile at acbd296b, never hand-edited: `product-manifest.yaml`,
  `semantics.lock.yaml`, and the three IR documents.
- `tests/test_authority_pin_move.py` adds known-good (v3.46.0 binds; dcd9d009 replay verifies) and
  known-bad (wrong blob, wrong semantic digest, mixed revisions, stale dcd9d009 pin) cases.

## 5. Verification

`python3 /run/checks/blob_match.py --authority /run/home/.l9/authority/.github --admitted-rev
acbd296b0714d83000e4262c737e4aa34ace32d3 --replay
dcd9d009=dcd9d0092740756c19ac681d399bd438409bdc52` (VAL-001-10) proves, by `git hash-object`
against `git -C <authority> rev-parse <rev>:semantics/<basename>`, that every admitted catalog equals
its acbd296b blob and every replay file equals its dcd9d009 blob, and that the compiler pin equals
acbd296b. It reports 13 files checked, 0 failures.
