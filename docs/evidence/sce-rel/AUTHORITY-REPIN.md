# SCE-REL AUTHORITY-REPIN — evidence

Lane spec: [`docs/campaigns/SCE-REL/AUTHORITY-REPIN.spec.md`](../../campaigns/SCE-REL/AUTHORITY-REPIN.spec.md).
Its Brief-SHA256 is `ca0f43899f52ba1860e062969c424ca25a616e74dd1d0b72382a6ddb6931b3e4`, and the committed
brief body hashes to it. The spec ends with the CTO ANSWER SR-2, which redirects this lane.

Base: compiler `origin/main` `9294e4ef`. Main `cedf9d64` (#150) was merged in, not rebased.
Authority checkout: `Quantum-L9/.github`, non-shallow, HEAD = origin/main `2dc02100`.

## Pin: 95015fcb → 575ed15e (CTO ANSWER SR-2 (1))

`_CANONICAL_AUTHORITY_REVISION` is now `575ed15e534530ae9f94af3b50fbdd37a12535dc`. That is
`.github` main at #335, the commit that admits v3.48.0 (ADR-045). It is the admitted tip:

| Release | Status as `.github` records it (`docs/semantic-foundation/<v>/README.md:2`), at 575ed15e, 067fb47b and main 2dc02100 |
|---|---|
| v3.48.0 | **ADMITTED ADDITIVE SUCCESSOR** (ADR-045, 2026-12-06); effective at main `575ed15e` |
| v3.49.0 – v3.55.0 | **ADDITIVE SUCCESSOR CANDIDATE** (not admitted) |

`docs/semantic-foundation/v3.48.0/RELEASE_VALIDATION.md:13` at 067fb47b says: "the meaning of
v3.49.0 and later is not admitted by ADR-045." The brief named 067fb47b and called v3.48.0 through
v3.55.0 admitted. `.github`'s own record contradicts that, so the first attempt at 067fb47b was
stopped (CTO-BLOCKER) and redone at 575ed15e on CTO ANSWER SR-2.

The 575ed15e `semantics/` tree is `cde741d6feeb2e9b2b75e3de7df87297e4238d96`. It is the same tree
as the #315 v3.49.0 candidate head `ad53cb10`, which is merged into main but not admitted. None of
its v3.49.0 candidate files is consumed (census below).

## 1. Catalog census

`git hash-object authority/admitted/.github/<name>` at base, compared with
`git -C <authority> rev-parse <rev>:semantics/<name>`:

| Catalog | Vendored (= 95015fcb) | 575ed15e | Changed at 575ed15e | 067fb47b (candidate-bearing, not pinned) |
|---|---|---|---|---|
| `architecture_patterns.yaml` | `34514b74f464b52133ce2d58c33416a9bf967c5d` | same | no | same |
| `authority_model.yaml` | `b0337e8912470d76ae64a7cbd0bd95752384f7b2` | same | no | same |
| `binding_catalog.yaml` | `55ba048ed5b6cb827e1c2f3ff2bc0acda84caea1` | same | no | `454e3187…`: adds `l9.binding/python-dependency-package@1`, v3.50.0, **candidate, not admitted at 575ed15e/067fb47b** |
| `derivation_profiles.yaml` | `7f35ecfbdd921bbf817bfa325e6ad4f04c3bac15` | same | no | same |
| `dependency_archetypes.yaml` | `88fb55a52086a69d11ae0193a7ac17576baec6c1` | same | no | same |
| `implementation_ir.schema.yaml` | `79f41ae3b9acbc479cc8125a9ea830061091cf79` | same | no | same |
| `node_archetypes.yaml` | `c1d0b422c3b7cc7ee9ce1b9cfc34de19ed992571` | same | no | same |
| `product_kinds.yaml` | `7f68d961e5f4744cc1ceadd2390fd0fa417e8c48` | same | no | same |
| `product_topology.schema.yaml` | `2902124623f9c5eb60bfcd2390f052ac466dd848` | same | no | same |
| `repository_registry.yaml` | `5f00e5211dc8b10ef2e497733ad44fdc9d8003a9` | same | no | same |
| `technology_capabilities.yaml` | `153ae7e7af5a89965990e061e5d94180b6d3a9b6` | same | no | same |

No consumed catalog changes, so this is a pure relabel, like #88. No file under `authority/`
changes. In `semantics.lock.yaml`, every revision-bound entry (eleven) names 575ed15e, and its
admission notes are updated. The four lock entries with only a `blob_sha` and no
`source_revision` (`canonical_sources.yaml`, `generic_compiler_manifest.yaml`,
`projection_profiles.yaml`, `repository_classes.yaml`) are not revision-bound. They are unchanged,
as #88 left them.

### Candidate, not admitted at 575ed15e/067fb47b, and not consumed

| File | Release | Blob at 067fb47b |
|---|---|---|
| `binding_catalog.yaml` delta (`l9.binding/python-dependency-package@1`) | v3.50.0 | `454e3187b6ce46bd5669452b3f3bf844e97bf8fc` |
| `implementation_ir_v2.schema.yaml` | v3.50.0 | `9aeb651446c1b6d3e70cb0d6ae79afe73dcc1753` |
| `workflow_spec.schema.yaml` | v3.55.0 | `de85ebad52788693fb432006d58b0e3c91a95dd6` |
| `repository_spec.schema.yaml` | v3.4x–v3.55 series | `b858010e9549fc73ee9d652a311bc29eeb4a11ec` |
| `workflow_calculus.yaml` | v3.55.0 | `4c1f695aa4116671b4897bfc5a81a9101f6e344f` |
| `port_obligation_ir.schema.yaml` | candidate series | `e9813adfe011a7dcaa5d6d7263bd95009fb28322` |
| `harness_surface_v2.schema.yaml` | candidate series | `fc818239b55e4a354a271eddc30f7c1186ca98e1` |
| `selector_model_v2.yaml` | v3.49.0 | `1d50537c989495d2a8da8e9088bb84a71797bb2c` |
| `ir_catalog.yaml` | candidate series | `001361fe1c9dc4ea73ef9e19e068876ae02e9a77` |

Release attribution comes from each release's `MANIFEST.md`/`README.md` at 067fb47b. Where a row
says "series", the file moves across several candidate releases. The decisive fact is the same for
every row: no release after v3.48.0 is admitted.

## 2. Re-vendoring

None. The first attempt re-vendored `binding_catalog.yaml` at 067fb47b, in `c524a83`. That is
reverted here: the bytes are restored to the base, and `authority/replay/95015fcb/` is removed.

## 3. Replays

- 95015fcb is added as a historical replay with **no override** (`{}`), exactly as acbd296b was in
  #88.
- The acbd296b override from the first attempt is reverted. acbd296b stays `{}`: no consumed
  catalog differs between acbd296b, 95015fcb and 575ed15e, and
  `test_a_lock_coherent_at_a_prior_pin_resolves_as_a_historical_replay_not_current` passes for both
  revisions.
- dcd9d009 is unchanged.

## 4. Tests

- `test_product` embeds the real 575ed15e commit, root tree
  `8b01e189f9cbd33d80e5960975534b04103ea69b` and semantics tree `cde741d6…`. They were produced with
  `git cat-file`, and each SHA-1 is verified.
- Current-pin literals moved in `test_seeds`, `test_implementation`, `test_acceptance_l9_state`,
  `test_content_to_record_specimen` and `test_authority_pin_move` (`_ADMITTED_REV`, one line).
- Admitted-pin literals moved in `test_dependency_realization_seam` (`ADMITTED_REVISION`),
  `test_sce_gdr_01_baseline` (`ADMITTED_REVISION`) and `test_scu_impl_ir_v2_candidate`
  (`_ADMITTED_PIN`).
- `test_authority_pin_move_v3_47`: test_product's `_CANONICAL_GIT_OBJECTS` now names 575ed15e, so
  the real 95015fcb objects were moved into this file byte-identical, as `_PIN_GIT_OBJECTS`. Three
  tests that asserted 95015fcb as the current pin now assert it as a no-override historical replay.
  The other ten are unchanged.
- New: `tests/test_authority_pin_move_v3_48.py`, 17 tests, registered in `repo-test-fast` in a
  separate commit. **Deviation from the brief's file name** (`_v3_55`): the pin is v3.48.0, and
  SR-2 says to cite releases only as `.github` records them.

### Digest moves — field-diff proofs

Each artifact was produced twice, each time in a fresh process: once at the base (a
`git archive 9294e4e` export) and once at this branch. Every leaf was diffed, and the head values
were then reverse-substituted (575ed15e → 95015fcb, plus each derived digest's base value).

**`test_rehearse_product`, conformance_ir:**

| Artifact | Leaves | Differing |
|---|---|---|
| ProductManifest | 350/350 | `authority.authority_revision`, `authority.global_baseline_revision`, `provenance.authority_revision`, `compiler.profile_digest` (`250bea58…` → `f8b835b1…`, = `digest({ref, authority_revision})`), `manifest_digest` |
| fixture IR | 7109/7109 | `subject/provenance.closure_digest` |
| conformance IR | 610/610 | `subject/provenance.closure_digest`, `subject/provenance.fixture_ir_digest` |

Restoring the revision fields and the profile digest reproduces the base closure
`sha256:b35fa470…`. Restoring the derived digests reproduces the base fixture-IR digest
`f1761397…` and the base conformance-IR digest `sha256:2c55cbb1…`.
New literal: `sha256:6f486c7442ef3a0226f8c185cd9035bdce5aaddeb82bceac8cbf4f19660d3ab8`.

**`test_dependency_realization_seam::test_1_node_closure_is_byte_identical_to_before`**
(`compile_birth_closure` on `test_birth_closure._state`):

- `closure.json`: 44/44 leaves; 5 differ (`artifact_manifest_digest`, `fixture_ir_digest`,
  `ir_digest`, `product_manifest_closure_digest`, `suite_files[1].sha256`).
- `conformance-ir.json`: 4 differ (the closure and fixture-IR digests).
- `fixture-ir.json`: 2 differ (the closure digest).
- `suite/l9_conformance_cases.json`: 1 differs (`closure_digest`).
- `requirements`: equal (`4aca0951…`).

Reverse substitution reproduces the base bytes of all seven files. The node receipt digest moves
`56fcfbb1…` → `8e763de0…`.

**`test_scu_impl_ir_v2_candidate::test_default_v1_emission_is_byte_identical_to_main`:**

- v1 IR: 186/186 leaves; 3 differ (`authority.authority_revision`,
  `subject/provenance.manifest_digest`).
- Receipt: 29/29 leaves; 6 differ (`governing_coordinates.authority_revision`, `inputs[0].digest`,
  `output.digest`, `profile.digest`, `receipt_digest`, `receipt_identity`).
- Reverse substitution reproduces both base YAML dumps: IR `455c0b5a…` → `51ddccf3…`, receipt
  `bfc7bb0e…` → `5dc757b3…`.

Every differing leaf is an authority-revision field or a digest derived from one. There are no
behavior changes at 575ed15e: `test_dependency_realization_seam` still gets the typed refusal for a
`dependency` product.

**`test_w2_rg03_distribution_plan::test_a_node_product_manifest_is_byte_identical_to_main`**
(found by `make repo-test-fast`): the node ProductManifest has 346/346 leaves, and 5 differ:
`authority.authority_revision`, `authority.global_baseline_revision`,
`provenance.authority_revision`, `compiler.profile_digest` and `manifest_digest`. Restoring the
first four in the head manifest gives `digest(manifest − manifest_digest)` = the base
`sha256:f486a5ad…`. The new literal is
`sha256:9cbe8aa50e424971511cbcb3b6ad04654360f9bf19544417936ae66f05c876d1`.

**`test_scu_a3_pattern_port_obligations`:** `tests/fixtures/scu_2026_12/a3/witness_cases.yaml`
`authority.revision` is the current-pin literal. It moves to 575ed15e; the
`architecture_patterns.yaml` blob `34514b74…` is identical at 95015fcb and 575ed15e.

### `test_content_to_record_specimen` evidence regeneration (CTO ANSWER SR-2 (2))

Overlay: `tests/workflow_calculus_overlay.overlay_calculus_ref` on a temporary copy only. It adds
one line, `  calculus_ref: l9.workflow-calculus/global@1`, after `workflow-spec.yaml:7`. The
committed inputs are unchanged. Commands, run from `<scratch>/ctr-run`, with
`P=<scratch>/ctr-run/content-to-record`:

```
cp -r tests/specimens/content-to-record $P
python -c "from workflow_calculus_overlay import overlay_calculus_ref; overlay_calculus_ref(Path('$P/workflow-spec.yaml'))"
l9-semantic-compiler product-lock --topology $P/product-topology.yaml --repository-spec $P/repository-spec.yaml \
  --workflow-spec $P/workflow-spec.yaml --authority-root $HOME/.l9/authority/.github/.git \
  --authority-revision 575ed15e534530ae9f94af3b50fbdd37a12535dc --output $P/.l9/authority-lock/semantics.lock.yaml   # exit 0
l9-semantic-compiler product-build --topology $P/product-topology.yaml --repository-spec $P/repository-spec.yaml \
  --workflow-spec $P/workflow-spec.yaml --authority-lock $P/.l9/authority-lock/semantics.lock.yaml \
  --contract-catalog $P/contracts/compiler-core.yaml --authority-root $HOME/.l9/authority/.github/.git \
  --output-dir <scratch>/ctr-run/build   # exit 2 (compiled, not resolved)
```

The four build files and the lock were copied into `compiled/`. `product-topology.ir.yaml` and
`repository-spec.ir.yaml` are byte-identical to the committed copies; the manifest, the WorkflowSpec
IR and the lock change. No production code changed. The test now asserts full equality against a
fresh compile of the same overlaid input:

- the manifest dict is equal;
- `workflow_spec_digest` equals the overlaid digest;
- all four build files are byte-equal;
- the lock is YAML-equal.

The test passes, with 8 passed in the module.

### AGENTS.md / CLAUDE.md (CTO ANSWER SR-2 (3))

They were regenerated with `l9-semantic-compiler self-host --root .`, the generator that W2-3 #144
used. It reports `fixed_point: PASS`, proof digest
`sha256:9c0c8a269ffe1ac126acd0e5368d7a6affa243847b0bf815e53be21f3c9d0937`. In each file only the
`l9.product-manifest/l9.semantic-compiler` digest line moves. No other tracked file changed.
`scu_2026_12_audit/test_audit_135_self_projection_digest` passes.

### Results

Targeted set:

- the lane's validate modules;
- `test_a04b_revision_coherence`, `test_authority_identity`, `test_schema_pins`,
  `test_dependency_realization_seam`, `test_sce_gdr_01_baseline`, `test_nonnode_architecture_spec`,
  `test_behavior_pilot_c3`, `test_provider_compatibility`, `test_repository_spec_product_ref`,
  `test_scu_impl_ir_v2_candidate`, `test_release_identity` and `test_selfhost`;
- `tests/audit` and `tests/scu_2026_12_audit`.

Result: **701 passed, 1 skipped, 1 failed**. `make repo-test-fast` found two more pin literals (above), which are now fixed.

- Failing: `test_release_identity::test_claimed_authority_revision_is_the_compiler_canonical_revision`.
  It asserts that `docs/release/v0.19.0/RELEASE-NOTES.md` and `CHANGELOG.md ## 0.19.0` claim
  exactly the compiler's revision. Expected `{575ed15e…}`; actual `{95015fcb…}`. Per SR-2 (3)
  `docs/release/` is not edited; this is routed to the master as a CTO-QUESTION, REL20 scope.
- CHANGELOG: the brief asks for one Unreleased entry, but
  `test_newest_changelog_release_heading_is_the_package_version` (`tests/test_release_identity.py:88`)
  refuses any `## Unreleased` section above the release heading. **No CHANGELOG entry was added**;
  this is routed as a CTO-QUESTION.

Full suite: NOT RUN (gate). ruff check and ruff format --check pass. mypy: NOT RUN (not installed in
the lane venv; CI runs it).

## 5. Pending-admission gate census (not promoted)

| Gate | Candidate it binds | Admitted at 575ed15e / 067fb47b? |
|---|---|---|
| #315 v3.49.0 F1 (`tests/fixtures/scu_2026_12/p3/F1-provisional.yaml`) | head `ad53cb103c906ef8ded011aeb19f0376c220698c`, merged as `86f4581a`; semantics tree `cde741d6` (= the 575ed15e tree) | **No / No.** v3.49.0 is a CANDIDATE. |
| #316 implementation-ir v2 (`l9.semantic-compiler.gate/implementation-ir-v2-pending-foundation-admission@1`) | `_CANDIDATE_HEAD` `26b0ba5cae3176c6dfb90df15ad9bf1f9596ba33` (an ancestor of 067fb47b); schema blob `9aeb6514…` | **No / No.** It arrives in v3.50.0, a CANDIDATE, and is absent at 575ed15e. |
| W2-RG06 `projection_compilation` (`l9.repository-projection/v1`) | no `.github` revision | **No / No.** The calculus is absent from `semantics/`. |

## 6. Wheel proof

This was re-run at 575ed15e from a freshly built wheel, installed in a new clean venv. The result
is `status: generated`, exit 0, and `effective_revision: Quantum-L9/.github@575ed15e…`. The first
attempt at 067fb47b also exited 0.

```
pip wheel --no-deps -w <scratch>/wheel .     # l9_semantic_compiler-0.19.0-py3-none-any.whl
python3 -m venv <scratch>/wvenv && <scratch>/wvenv/bin/pip install <wheel>
cd <scratch>/wp      # outside the checkout; tests/specimens/l9-state copied here
<scratch>/wvenv/bin/l9-semantic-compiler product-lock --topology l9-state/product-topology.yaml \
  --repository-spec l9-state/repository-spec.yaml --workflow-spec l9-state/workflow-spec.yaml \
  --authority-root $HOME/.l9/authority/.github/.git --authority-revision <pin> \
  --output l9-state/.l9/authority-lock/semantics.lock.yaml
```

Finding (C-W1 scope): the wheel contains **no** `authority/` file (`unzip -l | grep -c authority/` =
0). `product-lock` does not need those files, because it verifies the bytes it reads from the
authority root against the pins compiled into the code. Any installed-package path that reads the
vendored `authority/admitted/.github/*` would not find them. No `parents[3]` failure occurred on
this path.

## 7. Version restamp 0.19.0 → 0.20.0 (CTO ANSWER SR-3, master ruling MR14 (A))

The REL20-RESTAMP spec (#149, branch `claude/rel20-restamp` @ `0cbcb49`) was used as reference input
only. Every value below was re-derived at this branch.

| Carrier | Change |
|---|---|
| `pyproject.toml` `[project].version` | `0.19.0` → `0.20.0` |
| `src/l9_semantic_compiler/engine/compiler.py:580` `SemanticCompiler.version` | `0.19.0` → `0.20.0`. `__version__` reads it (`src/l9_semantic_compiler/__init__.py:17`). |
| `CHANGELOG.md` | new `## 0.20.0 (DATE-AT-TAG)` above `## 0.19.0`. It carries the authority line (575ed15e), the repin, and the v0.19.0 tag/pack discrepancy. There is no Unreleased section, and the `## 0.19.0` body is untouched. |
| `docs/release/v0.20.0/RELEASE-NOTES.md` | the authority claim moves to 575ed15e, and the version line is updated. The status stays `DRAFT, not released`. |
| `AGENTS.md`, `CLAUDE.md` | regenerated by `l9-semantic-compiler self-host --root .`. `compiler_version` and the self-manifest digest line move. |

The discrepancy facts were re-derived:

- `git rev-list --count 08e7f34..9294e4e` = 36;
- `gh api …/git/ref/tags/v0.19.0` = `9294e4ef…`, a lightweight tag on that commit;
- `gh api …/releases/tags/v0.19.0` `.assets|length` = 0.

### Version-only golden proofs

Each artifact was produced at head `61dc1ac` (version 0.19.0, pin 575ed15e; a `git archive` export)
and at this branch (0.20.0), in fresh processes. Every leaf was diffed. Then `0.20.0` was
reverse-substituted to `0.19.0`, and each derived digest to its 0.19.0 value.

| Golden | Differing leaves | Reverse substitution reproduces the 0.19.0 value | New value |
|---|---|---|---|
| `test_rehearse_product` `conformance_ir` | manifest: `compiler.compiler_version`, `manifest_digest`. Fixture/conformance IR: `provenance.compiler.compiler_version` plus the closure and fixture-IR digests. | yes (`6f486c74…`) | `sha256:5003ac5e…` |
| `test_dependency_realization_seam` closure files | `closure.json`: `compiler.version` plus 5 derived digests. Conformance/fixture IR: `compiler_version` plus derived digests. Cases: `closure_digest`. | yes, all 7 files | `a4fe4ae4…`, `37036fd5…`, `693d8ba0…`, `5ebe785e…` |
| `BASE_NODE_REQUIREMENTS` | `compiler.version` only | yes | `02fd356a…` |
| `BASE_NODE_MANIFEST` (node receipt) | `producer_identity.version`, input/output digests, `receipt_digest`, `receipt_identity` | follows | `sha256:1defd694…` |
| `test_scu_impl_ir_v2_candidate` v1 IR / receipt | IR: `provenance.compiler.compiler_version`, `manifest_digest`. Receipt: `producer_identity.version` plus derived digests. | yes, both | `481dcc1b…` / `60b0f50a…` |
| `test_w2_rg03_distribution_plan` `NODE_MANIFEST_DIGEST` | `compiler.compiler_version`, `manifest_digest` | yes | `sha256:9a54ebe9…` |
| `content-to-record/compiled/product-manifest.yaml` | `compiler.compiler_version`, `manifest_digest` | yes: resetting the version digests to the prior `sha256:2286f497…` | `sha256:f9eae3dd…` |
| `test_sce_gdr_01_baseline` `BASELINE_VERSION` | version pin | — | `0.20.0`. A note records that the baseline itself was measured at v0.19.0. |

`make repo-test-fast` found three more version-dependent goldens:

- **`test_sce_gdr_e3_templated_text`** (two receipt digests). Compile results have 173/173 and
  267/267 leaves. Only `receipt.producer_identity.version`, `receipt_identity` and
  `receipt_digest` differ, and reverse substitution reproduces both 0.19.0 results. The digests
  move `bfb95001…` → `24a9bec3…` and `962f72ef…` → `63e38cff…`.
- **`tests/fixtures/scu_2026_12/p2/baseline.json`** (used by `test_scu_p2_computed_closure` and
  `test_scu_p3_successor_consumption`). It was regenerated with its recorded command, `compile_all.py`,
  at 0.20.0. The same command at 0.19.0 (head `61dc1ac`) reproduces the committed baseline byte for
  byte. 1011 of 1102 baseline leaves differ: `artifact_sha256`, `digest` and `receipt_sha256`, 337
  each. In the 674 output files, the differing leaves are `generated_by.version` /
  `producer_identity.version` and digests derived from them. Reverse substitution of the version
  and 1348 derived digests makes all 674 files byte-equal to the 0.19.0 run. `FIXTURE.yaml`
  records the regeneration under `baseline.regenerated`, following the PHASE-F2 precedent.

The content-to-record `compiled/` was regenerated with the same CLI procedure and overlay as in
section 4, now at 0.20.0. Only `compiler_version` and `manifest_digest` changed. The other
compiled files and the lock are unchanged.

### `grep -rn "0\.19\.0"`: what remains is historical

What still mentions 0.19.0:

- `docs/release/v0.19.0/**`, `docs/evidence/**` and `docs/campaigns/**`;
- the `## 0.19.0` CHANGELOG body, and the v0.20.0 notes' discrepancy section and DELTA;
- the docstrings of `tests/test_release_build.py`, `tests/test_release_identity.py` and
  `tools/release_build.py` (W4-REL history);
- `tests/fixtures/scu_2026_12/p2/FIXTURE.yaml` `captured_with`;
- comments that record previous pins.

Untracked self-host by-products (`SELF_HOST_PROOF.yaml`, `.l9/*`) are not committed.

No tag was created and no artifact was built or published.
