# Pin move evidence: 88f6f96c (v3.55.0) to 218057b0 (v3.62.0)

Decision record: [ADR-0012](../../adr/0012-authority-pin-v3.62.0-and-admitted-implementation-ir-v2.md).
Base: compiler `origin/main` `d2488487`. Authority: a non-shallow `Quantum-L9/.github` checkout at
`1eeddcc0`, read-only.

## 1. The target revision

| Release | Packet (`docs/semantic-foundation/<v>/admission-decision.json`) | Used |
| --- | --- | --- |
| v3.58.0 | `decision: admit`, candidate `f6de3edd` | no (not the latest) |
| v3.59.0 | `decision: admit`, candidate `e36936ed` | no |
| v3.60.0 | `decision: admit`, candidate `e52ede43` | no |
| v3.61.0 | `decision: admit`, candidate `f1fec711` | no |
| v3.62.0 | `decision: admit`, candidate `d16b0a6f`, owner record issue comment 7878942677 | **yes** |
| v3.62.1 | no packet | no: not admitted |
| v3.63.0 | no release directory | no: not admitted |

- The v3.62.0 packet was added by `.github` `289c079` and merged to main by
  `218057b03a76f7af51cf51f5cc647831b1de772e` (#434).
- `git ls-tree 218057b semantics` and `git ls-tree d16b0a6 semantics` both give
  `1643885ea5e6631ed9df2609b305f8ea23a5de87`. The admission merge carries exactly the admitted
  candidate's `semantics/` tree.
- `.github`'s own `docs/semantic-foundation/admission-evidence/v3.62.0.json` names
  `merge_commit_sha: 218057b0…` and `authority_comment_id: 7878942677`.
- The pin follows the precedent of `88f6f96c`: main at the merge that admits the release.

## 2. Catalog census

`tools/authority_convergence.py --authority-root <.github> --revision 218057b0…`, run at the base,
exits 0 with `convergent: true`, `changed: [binding_catalog.yaml, technology_capabilities.yaml]`
and `refused: []`.

| Catalog | Blob at `88f6f96c` | Blob at `218057b0` | Changed |
| --- | --- | --- | --- |
| architecture_patterns.yaml | 34514b74 | 34514b74 | no |
| authority_model.yaml | b0337e89 | b0337e89 | no |
| binding_catalog.yaml | 454e3187 | 3db89eda | **yes** |
| dependency_archetypes.yaml | 88fb55a5 | 88fb55a5 | no |
| derivation_profiles.yaml | 7f35ecfb | 7f35ecfb | no |
| implementation_ir.schema.yaml | 79f41ae3 | 79f41ae3 | no |
| implementation_ir_v2.schema.yaml | 9aeb6514 (not pinned) | 61588fa8 | first pinned |
| node_archetypes.yaml | c1d0b422 | c1d0b422 | no |
| product_kinds.yaml | 7f68d961 | 7f68d961 | no |
| product_topology.schema.yaml | 29021246 | 29021246 | no |
| repository_registry.yaml | 5f00e521 | 5f00e521 | no |
| technology_capabilities.yaml | 153ae7e7 | 00b60a1c | **yes** |

Coordinates of the three new vendored files, computed by the compiler's own code:

| File | blob | sha256 | semantic_digest |
| --- | --- | --- | --- |
| binding_catalog.yaml | 3db89eda94e5a693c1fb44e3de7fa3744cafdcb7 | e5e19b38cf3e11c6cec350b340c5bbbf30dcebad07a6b6d13e6c320b01f55bbc | sha256:fd6c9ce76c15d60a050d00fa9338f921d1ae810472cb3419befe43d7f4a863ef |
| technology_capabilities.yaml | 00b60a1c9978f4d907f5b20d225f2a767d8cded0 | 7d45c29ac8d4812fc6afae8751d275d85852e5975f7238a0cecfa8077e7cc61c | sha256:aed7e8a3fd8ebef33edf488571b6b132454c3636248c6f1cb3bb8cc5e8b428c0 |
| implementation_ir_v2.schema.yaml | 61588fa8d7122ffcd7a188a8bbdbdc07e4dc9862 | 0c0120c7c3c8a0297ac9824072da1354b611cc69aaebb7a0d132f52c79c26584 | sha256:58091d5f8674168c7a6659f01af9d9d398d124ee02360d9aadff8beaab83737b |

- Every file was written with `git cat-file blob`, never edited.
- The `88f6f96c` bytes of the two changed catalogs went to `authority/replay/88f6f96c/` in the
  same change, as `tools/authority_convergence.py` `replay_bytes` names.
- The four unbound fingerprint entries of the self-host lock are left as they are, as in SCE-REPIN.
  None of them equals the blob at the new pin, and none equalled the blob at `88f6f96c`. The
  compiler resolves none of them.

  | Entry | Recorded blob | Blob at `88f6f96c` | Blob at `218057b0` |
  | --- | --- | --- | --- |
  | canonical_sources.yaml | cfee96bf | a7ca1a72 | a7ca1a72 |
  | generic_compiler_manifest.yaml | 406e5e9d | 1e642fe3 | 93e2b175 |
  | projection_profiles.yaml | 82965d15 | f8c158f3 | b78b4878 |
  | repository_classes.yaml | af844270 | e4f3d7e1 | e4f3d7e1 |

- Unchanged between the two revisions, so nothing was reconciled: `workflow_spec.schema.yaml`,
  `workflow_calculus.yaml`, `harness_surface_v2.schema.yaml`, `selector_model_v2.yaml`,
  `compilation_profiles.yaml`, `solver_catalog.yaml`, `product_manifest.schema.yaml`.

**What changed inside the two catalogs** (asserted by `tests/test_authority_pin_move_v3_62.py`):

- `technology_capabilities.yaml`: the technology id `gate-sdk` is `gate-sdk-transport`
  (`.github` `5a86419`, F-M161). Nothing else.
- `binding_catalog.yaml`: `l9.binding/python-gate-node@1` names the renamed id, and
  `l9.binding/validation/local-sat-law-ir@1` is added. Every other binding is unchanged.

## 3. Replays

| Revision | Overrides | Bytes |
| --- | --- | --- |
| `88f6f96c` | binding_catalog, technology_capabilities | `authority/replay/88f6f96c/` |
| `575ed15e`, `95015fcb`, `acbd296b` | binding_catalog (575ed15e bytes), technology_capabilities (88f6f96c bytes) | `authority/replay/575ed15e/`, `authority/replay/88f6f96c/` |
| `dcd9d009` | unchanged: its four catalogs | `authority/replay/dcd9d009/` |

- No replay revision resolves `implementation_ir_v2.schema.yaml`. The current bytes relabelled with
  a replay revision resolve nothing.
- A replay lock at `88f6f96c` for the dependency binding still gives the v1 IR with the typed
  unresolved composition root.
- Measured: with a lock coherent at `88f6f96c`, `node-build` and `birth-closure` on the State
  specimen, and `product-build`, `implementation-build` and `repo-contracts` on the compiler's own
  product, write the same bytes from `d2488487` and from this branch.
- `tests/test_product.py` `_CANONICAL_GIT_OBJECTS` is regenerated from the real `218057b0` commit,
  root tree `15fd82b2` and semantics tree `1643885e`. Each id was re-verified. The `88f6f96c`
  objects moved verbatim into `tests/test_authority_pin_move_v3_55.py`.

## 4. Pending-admission gate census at the new pin

| Gate | Subject | Here |
| --- | --- | --- |
| `implementation-ir-v2-pending-foundation-admission@1` | `l9.schema/implementation-ir@2` | **discharged for the pinned schema**; kept for candidate revisions (ADR-0012 §4) |
| `membership-closure-pending-foundation-admission@1` | selector-model@2 | unchanged (admission data still names `88f6f96c`, where it was admitted) |
| `port-obligation-ir-pending-foundation-admission@1` | port-obligation IR | unchanged |
| `repository-projection-pending-foundation-admission@1` | repository projection | unchanged |
| `product-authored-source-pending-foundation-admission@1` | already admitted (v3.57.0) | unchanged |
| `binding_selection.PENDING_ADMISSION` (`dependency`, #305) | stale text, unreachable | unchanged |

`HARNESS_SURFACE_V2.yaml` still records `88f6f96c` / v3.55.0, the release that admitted that schema.
Its blob is unchanged, so the record is not moved.

## 5. Re-baselined values and their field-diff proofs

Method: each artifact was produced in a fresh process at the base (a clone of `d2488487`) and at
this branch, by the same call the test makes. Every leaf was diffed. "Pin-derived" below means an
authority-revision field, a digest of a re-vendored catalog, or a digest derived from one of them.

**Node birth closure** (`test_dependency_realization_seam::test_1_node_closure_is_byte_identical_to_before`):

| Artifact | Leaves | Differing |
| --- | --- | --- |
| closure.json | 44 | 5: `artifact_manifest_digest`, `fixture_ir_digest`, `ir_digest`, `product_manifest_closure_digest`, `suite_files[1].sha256` |
| conformance-ir.json | 610 | 4: `subject/provenance.closure_digest`, `subject/provenance.fixture_ir_digest` |
| fixture-ir.json | 7109 | 2: `subject/provenance.closure_digest` |
| suite/l9_conformance_cases.json | 6813 | 1: `closure_digest` |
| requirements | 47 | 0 |
| suite `conftest.py`, eval module, suite test | bytes | 0 |
| node artifact manifest | 228 | 6: `authority_revision`, `implementation_ir_digest`, `manifest_digest`, `generated[0].target_ir_digest`, `generated[1].digest`, `generated[1].target_ir_digest` |
| node receipt | 29 | 8: `authority_revision`, three input digests, `output.digest`, `profile.digest`, `receipt_digest`, `receipt_identity` |
| generated node files | 34 | 3: the manifest, the receipt and `src/l9_state_node/composition.py` |

`composition.py` differs in three lines: the two header lines naming the ImplementationIR digest
and the authority revision, and `IMPLEMENTATION_IR_DIGEST`. No other generated source file changes.

**v1 ImplementationIR** (`test_scu_impl_ir_v2_candidate::test_default_v1_emission_is_byte_identical_to_main`,
shared by `test_scu_w2_rg02::test_v1_emission_is_byte_identical_and_carries_no_selection`):

- IR, 186 leaves, 4 differ: `authority.authority_revision`, `subject/provenance.manifest_digest`
  and `target.transport_technology` (`gate-sdk` to `gate-sdk-transport`).
- Receipt, 29 leaves, 8 differ: `governing_coordinates.authority_revision`, `inputs[0]` (manifest),
  `inputs[1]` (binding catalog), `inputs[3]` (technology catalog), `output.digest`,
  `profile.digest`, `receipt_digest`, `receipt_identity`.

**Node ProductManifest** (`test_w2_rg03::test_a_node_product_manifest_is_byte_identical_to_main`):
346 leaves, 5 differ: `authority.authority_revision`, `authority.global_baseline_revision`,
`provenance.authority_revision`, `compiler.profile_digest`, `manifest_digest`.

**Rehearsal** (`test_rehearse_product::test_the_state_711da68_document_stops_at_execution_pending_without_a_venv`):
conformance IR, 610 leaves, 4 differ (closure and fixture-IR digests); case file, 1 differs
(`closure_digest`).

**`tests/specimens/content-to-record/compiled/`**: regenerated by the CLI with the SCE-REPIN
procedure (`product-lock` exit 0, `product-build` exit 2). The three IR files are byte-identical.
The manifest differs in the same 5 leaves as above. The lock differs in its two revision labels,
its seven `source_revision` fields, and the blob and semantic digest of the two re-vendored
catalogs.

**`AGENTS.md`, `CLAUDE.md`**: regenerated by `self-host --root .` in a pristine clone. One line
each, the cited self ProductManifest digest.

| Literal | Was | Is |
| --- | --- | --- |
| closure.json | 3a6019db… | bbc97d93… |
| conformance-ir.json | 5db6b12a… | 7f50f159… |
| fixture-ir.json | bd51f4e4… | 6c3a536b… |
| suite/l9_conformance_cases.json | 2b991905… | 8725d807… |
| `BASE_NODE_MANIFEST` | sha256:da33c9f7… | sha256:b66c926c… |
| `_V1_IR_SHA256` | 4c7fa760… | f712c64e… |
| `_V1_RECEIPT_SHA256` | e1ae2bd2… | 6b842e41… |
| `NODE_MANIFEST_DIGEST` (rg03) | sha256:5c6ec692… | sha256:729af10e… |
| rehearsal `conformance_ir` | sha256:b77c51b6… | sha256:37aeb7d9… |

## 6. Re-baselined expectations that are not digests

Each is the outcome of unchanged code under the new catalog bytes.

- `tests/fixtures/scu_2026_12/a4/expected_satisfaction.yaml`, witness W-STATE: the two
  `role:gate_sdk` obligations read `UNRESOLVED` instead of `DECLARED`. The pass matches obligation
  tokens verbatim. `python-gate-node@1` used to declare `transport_technology: gate-sdk` (token
  `gate_sdk`) and now declares `gate-sdk-transport`. No field of an applicable binding carries the
  token `gate_sdk` at `218057b0`. `architecture_patterns.yaml` is byte-identical at both revisions,
  so the pattern role did not follow the rename. That is the Foundation's to resolve. The pass is
  behind a pending-admission gate and no admitted output depends on it.
- `test_scu_a4…::test_no_binding_or_binding_kind_is_added_to_the_catalog`: nine bindings, the ninth
  being the admitted `local-sat-law-ir@1`, under the existing `validation` family.
- `test_provider_compatibility::test_the_read_catalogs_are_identical_at_the_pin_and_at_v3_47_0`:
  neither read catalog is byte-identical to v3.47.0 now. The test compares what the evaluator
  reads (`provider_bindings`, `admitted_semantics`) against the preserved v3.47.0 bytes.
- `test_scu_w2_rg02…::test_the_carried_candidate_catalog_is_the_audited_blob`: the carried
  candidate blob is the `88f6f96c` replay copy. The dependency binding entry in the admitted
  catalog equals the carried entry.
- `test_sce_gdr_01_baseline`: the two changed closure catalogs, and one more lock source.

## 7. Kept unchanged on purpose

- `test_dependency_realization_seam::test_cli_dependency_refusal_shape_is_frozen` passes
  unmodified. `birth-closure` still lowers a non-node product from v1.
- Measured, not applied: with `birth-closure` switched to the binding-declared contract, that
  shape loses exactly one refusal,
  `(implementation, implementation_not_realizable, l9.binding/python-dependency-package@1#composition_root)`,
  and gains none.
- Negative tests are unchanged: stale, mixed and unknown revisions are still refused.

## 8. What was run, and what was not

- No wheel was built and no version was changed. The release is a separate change (ADR-0012).
- The whole suite was not run for the audit fixes (F-229-1 to F-229-6). What was run on their tree,
  with Python 3.12: `make validate check` passes, and `python -m pytest -p no:cacheprovider` over
  the 29 modules below gives 950 passed, 3 skipped, 1 failed. The failure is
  `test_rehearse_product::test_the_interpreter_is_bound_to_its_venv_receipt`, which needs `pip` in
  the interpreter's venv and there was none.
- Hosted CI results are the pull request's own checks. None is recorded here.

<details><summary>Modules run</summary>

- `test_composition_root_consumer_lifecycle.py`
- `test_sce_gdr_e1_missing_input.py`
- `test_python_node.py`
- `test_scu_impl_ir_v2_candidate.py`
- `test_scu_w2_rg02_dependency_selection.py`
- `test_implementation.py`
- `test_product.py`
- `test_birth_closure.py`
- `test_dependency_realization_seam.py`
- `test_authority_pin_move_v3_55.py`
- `test_authority_pin_move_v3_62.py`
- `test_node_birth.py`
- `test_node_repo_contracts.py`
- `test_scu_a3_pattern_port_obligations.py`
- `test_scu_a4_obligation_binding_satisfaction.py`
- `test_missing_node_inputs.py`
- `test_selfhost.py`
- `test_acceptance_l9_state.py`
- `test_w2_rg03_distribution_plan.py`
- `test_sce_gdr_01_baseline.py`
- `test_rehearse_product.py`
- `test_sce09_single_product_build.py`
- `test_birth_ready.py`
- `test_a04b_revision_coherence.py`
- `test_cli_stage_source_root.py`
- `test_content_to_record_specimen.py`
- `test_narrow_except.py`
- `test_ci_selection_guard.py`
- `test_mi_activation_lane_a.py`

</details>
