# SCE-REL AUTHORITY-REPIN — evidence

Lane spec: [`docs/campaigns/SCE-REL/AUTHORITY-REPIN.spec.md`](../../campaigns/SCE-REL/AUTHORITY-REPIN.spec.md)
(Brief-SHA256 `ca0f43899f52ba1860e062969c424ca25a616e74dd1d0b72382a6ddb6931b3e4`, verified: the
committed body hashes to it). Base: compiler `origin/main` `9294e4ef50621e922fb3d68335c1f9d36a004a0a`.
Authority checkout: `Quantum-L9/.github` non-shallow, HEAD = origin/main `2dc02100293666bac908462ae96eec81557e1587`;
`067fb47bf59d70fe17042a6a84574adc3eb94ce1` is an ancestor of it.

## Status: BLOCKED — 067fb47b's only consumed-catalog change is not admitted

`.github` records its own admission status at 067fb47b (and unchanged at main `2dc02100`):

| Release | `docs/semantic-foundation/<v>/README.md:2` at 067fb47b |
|---|---|
| v3.48.0 | **ADMITTED ADDITIVE SUCCESSOR** (ADR-045, 2026-12-06), effective at main `575ed15e` (#335) |
| v3.49.0 – v3.55.0 | **ADDITIVE SUCCESSOR CANDIDATE** (not admitted). "Admission needs the repository owner's explicit decision for the exact subject." |

`docs/semantic-foundation/v3.48.0/RELEASE_VALIDATION.md:13` at 067fb47b: "the meaning of v3.49.0 and
later is not admitted by ADR-045." The only ADRs at 067fb47b admitting releases are ADR-044 (v3.47.0)
and ADR-045 (v3.48.0).

The one catalog this compiler consumes that changes between 95015fcb and 067fb47b is
`binding_catalog.yaml`. Its change is `l9.binding/python-dependency-package@1`, which
`docs/semantic-foundation/v3.50.0/MANIFEST.md:143` and `README.md:4-6` attribute to v3.50.0, a
candidate. Making 067fb47b the current pin would make the compiler select a binding that `.github`
records as not admitted. That breaks L9-PROMOTION-001 and the brief's non-goal "No admission or
promotion of semantics". It also changes compiler behavior (see Behavior change below).

The work is committed locally on `claude/sce-rel-authority-repin`, `c524a83` and `0edebf9`, and is
**not published**.

### Alternative: the admitted tip

Main `575ed15e534530ae9f94af3b50fbdd37a12535dc` (#335, v3.48.0 admission) changes **no** consumed
catalog from 95015fcb: all eleven vendored blobs are identical. A pin move to it would be a pure
relabel, as #88 was.

## 1. Catalog census (95015fcb → 067fb47b)

`git hash-object authority/admitted/.github/<name>` (vendored at base) against
`git -C <authority> rev-parse <rev>:semantics/<name>`:

| Catalog | Vendored at base | 067fb47b blob | Changed |
|---|---|---|---|
| `architecture_patterns.yaml` | `34514b74f464b52133ce2d58c33416a9bf967c5d` | same | no |
| `authority_model.yaml` | `b0337e8912470d76ae64a7cbd0bd95752384f7b2` | same | no |
| `binding_catalog.yaml` | `55ba048ed5b6cb827e1c2f3ff2bc0acda84caea1` | `454e3187b6ce46bd5669452b3f3bf844e97bf8fc` | **yes** (adds `l9.binding/python-dependency-package@1`, v3.50.0 candidate) |
| `derivation_profiles.yaml` | `7f35ecfbdd921bbf817bfa325e6ad4f04c3bac15` | same | no |
| `dependency_archetypes.yaml` | `88fb55a52086a69d11ae0193a7ac17576baec6c1` | same | no |
| `implementation_ir.schema.yaml` | `79f41ae3b9acbc479cc8125a9ea830061091cf79` | same | no |
| `node_archetypes.yaml` | `c1d0b422c3b7cc7ee9ce1b9cfc34de19ed992571` | same | no |
| `product_kinds.yaml` | `7f68d961e5f4744cc1ceadd2390fd0fa417e8c48` | same | no |
| `product_topology.schema.yaml` | `2902124623f9c5eb60bfcd2390f052ac466dd848` | same | no |
| `repository_registry.yaml` | `5f00e5211dc8b10ef2e497733ad44fdc9d8003a9` | same | no |
| `technology_capabilities.yaml` | `153ae7e7af5a89965990e061e5d94180b6d3a9b6` | same | no |

Some lock entries carry a `blob_sha` but no `source_revision` and no vendored file. They are not
revision-bound (`_lock_source_revision`), and #88 left them as they were. They are unchanged here:

| Lock entry | Lock `blob_sha` | 95015fcb blob | 067fb47b blob |
|---|---|---|---|
| `canonical_sources.yaml` | `cfee96bf…` | `0567d284…` | `a7ca1a72…` |
| `generic_compiler_manifest.yaml` | `406e5e9d…` | `2ecbb3d2…` | `1e642fe3…` |
| `projection_profiles.yaml` | `82965d15…` | `d1886eee…` | `f8c158f3…` |
| `repository_classes.yaml` | `af844270…` | `e4f3d7e1…` | `e4f3d7e1…` |

### Admitted per the brief, but not admitted per `.github`, and not consumed

The brief calls these schemas "admitted, not yet consumed". At 067fb47b, `.github` records the
releases that carry them as candidates. They were not added to `authority/`.

| File | 95015fcb | 067fb47b blob |
|---|---|---|
| `implementation_ir_v2.schema.yaml` | absent | `9aeb651446c1b6d3e70cb0d6ae79afe73dcc1753` |
| `workflow_spec.schema.yaml` | absent | `de85ebad52788693fb432006d58b0e3c91a95dd6` |
| `repository_spec.schema.yaml` | absent | `b858010e9549fc73ee9d652a311bc29eeb4a11ec` |
| `workflow_calculus.yaml` | absent | `4c1f695aa4116671b4897bfc5a81a9101f6e344f` |
| `port_obligation_ir.schema.yaml` | absent | `e9813adfe011a7dcaa5d6d7263bd95009fb28322` |
| `harness_surface_v2.schema.yaml` | absent | `fc818239b55e4a354a271eddc30f7c1186ca98e1` |
| `selector_model_v2.yaml` | absent | `1d50537c989495d2a8da8e9088bb84a71797bb2c` |
| `ir_catalog.yaml` | `0dc90dd0…` | `001361fe1c9dc4ea73ef9e19e068876ae02e9a77` |

## 2. Re-vendoring (done locally, held by the blocker)

- `authority/admitted/.github/binding_catalog.yaml` = `git cat-file blob 067fb47b:semantics/binding_catalog.yaml`
  (blob `454e3187…`, file sha256 `3292fe53a98d06132959b0c8f6a76d31a2287e25b6f9b2ccf5319ab8587e3441`,
  semantic digest `sha256:b33c06d191ab41f752886dba5f48b8e8191be33fb4aaa90f252ff275c2ceb9da` from
  `engine.canonical.digest` over `engine.loader.load_document`).
- `semantics.lock.yaml`: all eleven `source_revision` values set to 067fb47b; binding coordinates
  and admission notes updated. The binding entry has no `sha256` field at base, so none was added.

## 3. Replays

- 95015fcb is a historical replay. Its override is exactly `binding_catalog.yaml` (`55ba048e…`,
  `sha256:443642128db7…`), and the bytes are kept at `authority/replay/95015fcb/binding_catalog.yaml`.
- acbd296b **must move**. It had `{}`, meaning "byte-identical to the current pin", which is no
  longer true. Proof: with `{}`, a self-host lock relabelled at acbd296b whose binding path points
  at `authority/admitted/` resolves `binding_catalog.yaml`. That reports the 067fb47b bytes as
  acbd296b authority. With the override, it resolves only against the replay bytes. acbd296b now
  carries the same override as 95015fcb; the two revisions are byte-identical on every consumed
  catalog.
- dcd9d009 is unchanged.

## 4. Tests

- `test_product`: embeds the real 067fb47b commit, root tree `6989d596…` and semantics tree
  `4ab86c40…` (`git cat-file`, each SHA-1 verified); 164 passed.
- Current-pin literals moved in `test_seeds`, `test_implementation`, `test_acceptance_l9_state`,
  `test_content_to_record_specimen` and `test_authority_pin_move` (`_ADMITTED_REV`, one line).
- `test_authority_pin_move_v3_47`: `_CANONICAL_GIT_OBJECTS` now names 067fb47b, so the real
  95015fcb objects that `test_product` carried until now were moved into the file byte-identical.
  Its A04c claims are now evaluated through the historical-replay table.
- New `tests/test_authority_pin_move_v3_55.py`: 18 tests, registered in `repo-test-fast` in its own
  commit, `0edebf9`.

### `test_rehearse_product` digest — field-diff proof

`rehearse_specimen` was run with the test's exact inputs, each run in its own process, at the base
(`git archive origin/main` export) and at this branch. Every leaf was diffed:

| Artifact | Leaves | Differing leaves |
|---|---|---|
| ProductManifest | 350 / 350 | `authority.authority_revision`, `authority.global_baseline_revision`, `provenance.authority_revision` (95015fcb → 067fb47b); `compiler.profile_digest`; `manifest_digest` |
| fixture IR | 7109 / 7109 | `subject.closure_digest`, `provenance.closure_digest` |
| conformance IR | 610 / 610 | `subject/provenance.closure_digest`, `subject/provenance.fixture_ir_digest` |

These checks were mechanical, and all passed:

- `compiler.profile_digest` = `digest({ref, authority_revision})` at both revisions (`250bea58…` →
  `0678629d…`).
- Restoring the revision fields and the profile digest in the head manifest reproduces the base
  closure `sha256:b35fa470…7fd6`.
- Restoring the closure digest in the head fixture IR reproduces the base fixture-IR digest
  `f1761397…`.
- Restoring the closure and fixture-IR digests in the head conformance IR reproduces the base
  digest `sha256:2c55cbb1…96e4`.

The base run reproduces the committed literal, and the new literal is
`sha256:3564c8506a5adb0faf82b07dc339e9847274875976d54bedf0382496967660bd`.

### Failures at this branch (targeted runs)

Lane validate set plus `test_a04b_revision_coherence`, `test_authority_identity` and
`test_schema_pins`: 430 passed, 1 failed. Other modules that reference the old pin: 245 passed,
18 failed.

| Test | Cause | Class |
|---|---|---|
| `test_content_to_record_specimen::test_the_committed_compiled_evidence_matches_a_fresh_compile` | Committed `compiled/` differs only in `authority_revision` and `compiler.profile_digest`. It cannot be regenerated by the CLI from committed inputs, because the raw WorkflowSpec refuses at Stage 1 (G10). | CTO-QUESTION |
| `test_dependency_realization_seam` (8 tests) | **Behavior change.** A `dependency` product now selects `l9.binding/python-dependency-package@1` instead of the typed `UNRESOLVED_REFERENCE` naming #305. The synthetic fixture becomes `AmbiguousSemantics`, and the CLI refusal shapes change. | blocker (not admitted) |
| `test_sce_gdr_01_baseline` (3) | The baseline pins the 95015fcb bytes and revision. | follows the pin decision |
| `test_provider_compatibility::test_the_read_catalogs_are_identical_at_the_pin_and_at_v3_47_0` | binding_catalog differs from v3.47.0. | follows the pin decision |
| `test_scu_impl_ir_v2_candidate` (3) | `_ADMITTED_PIN`, the v1 IR byte-identity (digest moves) and `verified_revision`. | follows the pin decision |
| `test_release_identity::test_claimed_authority_revision_is_the_compiler_canonical_revision` | `docs/release/v0.19.0/RELEASE-NOTES.md` claims 95015fcb (B-SCE / REL20 scope). | cross-lane |
| `scu_2026_12_audit/test_audit_135_self_projection_digest` (2) | Committed AGENTS.md / CLAUDE.md cite the self-manifest digest, which binds the revision. | outside write paths |

Full suite: NOT RUN (gate). CI: NOT RUN (not published).

## 5. Pending-admission gate census (not promoted)

| Gate | Candidate it binds | Admitted at 067fb47b? |
|---|---|---|
| #315 v3.49.0 F1 (`tests/fixtures/scu_2026_12/p3/F1-provisional.yaml`) | head `ad53cb103c906ef8ded011aeb19f0376c220698c`, merged as `86f4581a` (ancestor of 067fb47b) | **No.** v3.49.0 is a CANDIDATE (not admitted). |
| #316 implementation-ir v2 (`l9.semantic-compiler.gate/implementation-ir-v2-pending-foundation-admission@1`) | `_CANDIDATE_HEAD` `26b0ba5cae3176c6dfb90df15ad9bf1f9596ba33` (ancestor of 067fb47b); schema blob `9aeb6514…`, identical at 067fb47b | **No.** It ships in v3.50.0, a CANDIDATE. |
| W2-RG06 `projection_compilation` (`l9.repository-projection/v1`) | no `.github` revision (calculus absent) | **No.** `l9.repository-projection/v1` is absent from `semantics/` at 067fb47b. |

## 6. Wheel proof

```
pip wheel --no-deps -w <scratch>/wheel .        # l9_semantic_compiler-0.19.0-py3-none-any.whl
python3 -m venv <scratch>/wvenv && <scratch>/wvenv/bin/pip install <wheel>
cd <scratch>/wp   # outside the checkout; l9-state specimen copied here
<scratch>/wvenv/bin/l9-semantic-compiler product-lock \
  --topology l9-state/product-topology.yaml --repository-spec l9-state/repository-spec.yaml \
  --workflow-spec l9-state/workflow-spec.yaml \
  --authority-root $HOME/.l9/authority/.github/.git \
  --authority-revision 067fb47bf59d70fe17042a6a84574adc3eb94ce1 \
  --output l9-state/.l9/authority-lock/semantics.lock.yaml
```

Result: `status: generated`, exit 0. Seven catalogs were bound at 067fb47b, including
`binding_catalog.yaml` `454e3187…`. The run imported the installed package
(`<scratch>/wvenv/lib/python3.13/site-packages/l9_semantic_compiler`), and no `parents[3]` failure
occurred on this path.

**Finding:** the wheel contains no `authority/` file (`unzip -l | grep -c authority/` = 0).
`product-lock` reads catalog bytes from `--authority-root` and checks them against the pins compiled
into the code, so it does not need them. The re-vendored `authority/admitted/.github/*` files
therefore do **not** ship in the wheel. Any installed-package path that reads them is C-W1's
packaging scope.
