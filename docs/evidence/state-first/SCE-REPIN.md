# SCE-REPIN evidence: the compiler pin moves 575ed15e (v3.48.0) to 88f6f96c (v3.55.0)

Lane B12, spec `docs/campaigns/state-first/SCE-REPIN.spec.md`. Base: compiler `origin/main`
`c45df60`. Authority: Quantum-L9/.github main `f45e1d3407ef0a21f407f4eb82ccff349b70a17a` (read-only,
non-shallow, HEAD = origin/main). v3.55.0 is admitted at
`88f6f96c2c1d7b61d7be3ede05df603f2174110b` (#349, ADR-046). Its `semantics/` tree is
`4ab86c409d815ff912b5c2d5ceb8bea290281dd2`, the approved tree (ADR-046:3, 18).

The ADR is
`Quantum-L9/.github@f45e1d3:docs/adr/ADR-046-admission-of-v3.55.0-cumulative-successor-and-f-hist-01-identities.md`.
It is cited below as ADR-046:N.

## 1. Catalog census (575ed15e to 88f6f96c)

Each row compares `git hash-object` of the vendored file with
`git -C <authority> rev-parse 88f6f96c:semantics/<name>`.

| Catalog | Vendored blob (575ed15e) | Blob at 88f6f96c | Changed |
|---|---|---|---|
| architecture_patterns.yaml | 34514b74f464b52133ce2d58c33416a9bf967c5d | 34514b74f464b52133ce2d58c33416a9bf967c5d | no |
| authority_model.yaml | b0337e8912470d76ae64a7cbd0bd95752384f7b2 | b0337e8912470d76ae64a7cbd0bd95752384f7b2 | no |
| binding_catalog.yaml | 55ba048ed5b6cb827e1c2f3ff2bc0acda84caea1 | 454e3187b6ce46bd5669452b3f3bf844e97bf8fc | **yes** |
| dependency_archetypes.yaml | 88fb55a52086a69d11ae0193a7ac17576baec6c1 | 88fb55a52086a69d11ae0193a7ac17576baec6c1 | no |
| derivation_profiles.yaml | 7f35ecfbdd921bbf817bfa325e6ad4f04c3bac15 | 7f35ecfbdd921bbf817bfa325e6ad4f04c3bac15 | no |
| implementation_ir.schema.yaml | 79f41ae3b9acbc479cc8125a9ea830061091cf79 | 79f41ae3b9acbc479cc8125a9ea830061091cf79 | no |
| node_archetypes.yaml | c1d0b422c3b7cc7ee9ce1b9cfc34de19ed992571 | c1d0b422c3b7cc7ee9ce1b9cfc34de19ed992571 | no |
| product_kinds.yaml | 7f68d961e5f4744cc1ceadd2390fd0fa417e8c48 | 7f68d961e5f4744cc1ceadd2390fd0fa417e8c48 | no |
| product_topology.schema.yaml | 2902124623f9c5eb60bfcd2390f052ac466dd848 | 2902124623f9c5eb60bfcd2390f052ac466dd848 | no |
| repository_registry.yaml | 5f00e5211dc8b10ef2e497733ad44fdc9d8003a9 | 5f00e5211dc8b10ef2e497733ad44fdc9d8003a9 | no |
| technology_capabilities.yaml | 153ae7e7af5a89965990e061e5d94180b6d3a9b6 | 153ae7e7af5a89965990e061e5d94180b6d3a9b6 | no |

`binding_catalog.yaml` is the only consumed catalog whose bytes change. The change is additive:
`git diff --stat 575ed15e 88f6f96c -- semantics/binding_catalog.yaml` shows 86 insertions and 0
deletions. Every 575ed15e binding is carried unchanged, and v3.50.0 adds
`l9.binding/python-dependency-package@1`; `test_the_binding_catalog_change_is_additive` asserts
this.

**Re-vendoring.** Both files were written with `git cat-file blob`, never edited by hand. The
88f6f96c blob went to `authority/admitted/.github/binding_catalog.yaml`, and the 575ed15e blob was
preserved under `authority/replay/575ed15e/binding_catalog.yaml`. The coordinates below were
computed by the compiler's own code (`engine.canonical.digest`, `engine.loader.load_document_bytes`
and `product.compiler._git_blob_sha`):

| File | blob | sha256 | semantic_digest |
|---|---|---|---|
| admitted binding_catalog.yaml (88f6f96c) | 454e3187… | 3292fe53a98d06132959b0c8f6a76d31a2287e25b6f9b2ccf5319ab8587e3441 | sha256:b33c06d191ab41f752886dba5f48b8e8191be33fb4aaa90f252ff275c2ceb9da |
| replay binding_catalog.yaml (575ed15e) | 55ba048e… | 6f634102a2acd33fff6f968f505f3f6c7323d7560af4be50c888462ce23ab240 | sha256:443642128db793f544d1340ac9adff64a8f51e31af1e97a506640b9ffa9eb75c (unchanged) |

**Lock.** All 11 revision-bound `current_global_sources` now name 88f6f96c (`source_revision`). The
`binding_catalog.yaml` entry also carries the new blob and semantic digest. Admission notes were
updated, and none of the other 10 catalogs changes bytes.

There are 4 unbound fingerprint entries, which carry a blob only, with no path and no
`source_revision`. They are the bundle baseline `31b4f4f6` fingerprints, and their blobs are those
at 31b4f4f6:

- `canonical_sources.yaml`
- `generic_compiler_manifest.yaml`
- `projection_profiles.yaml`
- `repository_classes.yaml`

The compiler resolves none of them. Moving them is part of the bundle-mode question (section 4).
They are left as they are, and at 88f6f96c their blobs are `a7ca1a72`, `1e642fe3`, `f8c158f3` and
`e4f3d7e1`.

## 2. Replays

- `_CANONICAL_AUTHORITY_REVISION` = 88f6f96c.
- `575ed15e` becomes a historical replay. `95015fcb` and `acbd296b` were byte-identical to 575ed15e
  for every consumed catalog (proved by `test_authority_pin_move_v3_48` and `_v3_47` from real git
  objects). All three override exactly `binding_catalog.yaml` with the 575ed15e coordinates
  (`_BINDING_CATALOG_AT_575ED15E`). The bytes are shared under `authority/replay/575ed15e/`.
  Following #88, 95015fcb and acbd296b carry no replay directory of their own.
- `dcd9d009` is unchanged. Its four overrides still differ from the current pin.
- A lock that is coherent at a historical revision resolves only when its overridden catalog points
  at the preserved replay bytes (`_replay_lock` in `tests/test_authority_pin_move_v3_47.py`). The
  relabelled lock carrying the current binding_catalog under a historical revision is refused, and
  so is the 575ed15e binding_catalog under the new pin.
- `tests/test_product.py` `_CANONICAL_GIT_OBJECTS` is regenerated from the real 88f6f96c commit,
  root tree `e89bfd00` and semantics tree `4ab86c40`, read from the authority checkout as
  zlib+base64 loose objects. Each id was re-verified. The 575ed15e objects moved verbatim into
  `tests/test_authority_pin_move_v3_48.py`.

## 3. WorkflowSpec reconcile (ADR-046:81)

Both compiler copies are now the admitted blob `de85ebad52788693fb432006d58b0e3c91a95dd6`, sha256
`547e6e3bc1438c46da6dc57848c8c6d111989148b83721f16fb9aa22f941b644`, written with `git cat-file blob`:

- `authority/admitted/semantic-compiler-foundation/semantics/workflow_spec.schema.yaml`
- `src/l9_semantic_compiler/resources/workflow_spec.schema.yaml`

The only byte difference from the #157 copy is `calculus_ref` restored to
`properties.workflow.required`. The packaged copy's sha256 binding
(`passes/validate.py` `_WORKFLOW_SPEC_SCHEMA_SHA256`) moves from `16c7e59d…` to `547e6e3b…`.
`workflow_calculus.yaml` was already byte-identical to the admitted blob `4c1f695a`.

Consequences, each asserted by tests:

- An omitted `calculus_ref` is refused at Stage 1 with typed `INVALID_SPEC`, naming the field with
  `rule: required`.
- The seven committed specimens that omit it are refused raw and untouched. This restores the G10
  assertions that #157 had relaxed.
- The resolve-when-declared rules from #157 (`calculus_ref_must_resolve`, blank refused) are kept.
- `tests/test_witness_state_unmodified.py` now proves two things. The untouched l9-state@354a177
  is refused with `INVALID_SPEC` (`workflow.calculus_ref`, `required`) and nothing is written. With
  the one shared overlay applied to a temporary copy, it builds birth-ready twice,
  byte-identically. Per SCEREL-D1, State adds the line in its own lane via the master.
- The `not_declared` branch in `product/compiler.py` (`workflow_ir["calculus_ref"]`) can no longer
  be reached from a validated WorkflowSpec. Removing it would change behaviour beyond the
  reconcile, so it stays. Noted for a later lane.

## 4. Workflow bindings (ADR-046:73, 82; Quantum-L9/.github#323): typed Unknown

**Evidence.** `git grep -F` at 88f6f96c over `semantics/` finds no
`l9.binding/workflow-spec-to-semantic-compiler-plan@1` and no
`l9.binding/workflow-stage-context@1`. The admitted `binding_catalog.yaml` does not carry them,
which `test_the_admitted_binding_catalog_does_not_carry_the_workflow_bindings` asserts. #323 is
not resolved in admitted v3.55.0. The REST read of the issue is refused on this surface (HTTP 403,
dot-repository scope), so the evidence is the admitted tree itself.

**Disposition.** The bindings stay assumed through
`authority/admitted/semantic-compiler-foundation/patches/binding_catalog.patch`, which is not
patched. They are a typed Unknown owned by Quantum-L9/.github, named in the lock's
`binding_catalog.yaml` admission note and asserted by
`test_the_workflow_bindings_remain_assumed_through_the_bundle_patch_not_admitted`.

**Lock mode stays `assumed_admitted_bundle` (CTO ANSWER B12 Q4; ADR-046:79-83, section 17).** Admitted 88f6f96c carries
none of the following, so flipping the mode would claim admission for them (L9-PROMOTION-001):

- `l9.semantic-compiler-domain/global@1` (`semantic_compiler.yaml`)
- `l9.schema/compiler-stage-receipt@1`
- `l9.schema/target-observation@1`
- `l9.schema/compiler-projection-metadata@1`
- the six bundle patches

The .github catalogs the compiler consumes are all bound at the admitted revision. The bundle
README records the supersession.

## 5. Pending-admission gate census

| Gate | Bound candidate | Subject admitted by v3.55.0? | Activated here? |
|---|---|---|---|
| `membership-closure-pending-foundation-admission@1` (`reference_closure`, selector-model@2) | Quantum-L9/.github#312 @ `31e848d8b07770261a456f12e7cb9c15b5ed3343` | yes: `l9.selector-model/global@2` (ADR-046:32, 51; `semantics/selector_model_v2.yaml` at 88f6f96c) | **yes**, by CTO ANSWER (section 11). The gate itself still exists for candidate profiles. |
| `implementation-ir-v2-pending-foundation-admission@1` | Quantum-L9/.github#316 candidate schema (implementation-ir@2) | yes: `implementation_ir_v2.schema.yaml`, `l9.schema/implementation-ir@2` (ADR-046:50) | no |
| `port-obligation-ir-pending-foundation-admission@1` | `l9.semantic-compiler.port-obligation-ir.pending/v1` (A3 candidate) | yes: `port_obligation_ir.schema.yaml` (ADR-046:50) | no |
| `repository-projection-pending-foundation-admission@1` (RG06, `l9.repository-projection/v1`) | the compiler-local calculus | no: `l9.repository-projection/v1` is absent at 88f6f96c (only `projection_compilation` in `repository_spec.schema.yaml`) | no |
| `binding_selection.PENDING_ADMISSION` (`dependency` → #305) | — | the binding `l9.binding/python-dependency-package@1` is admitted, but #305 stays open on the composition-root gap (ADR-046:87, 93) | no |
| fixture-ir@2 / #346 | Quantum-L9/.github#346 | no: not in the subject (ADR-046:95) | no (B9 owns #168/#169) |

Only the membership-closure gate is activated, by CTO ANSWER (section 11), and only by setting
its admission data. The implementation-ir v2 and port-obligation gates stay pending although their
schemas are admitted. Activating them changes behaviour in `passes/implementation.py` and
`passes/pattern_port_obligations.py`, outside this lane's paths, and #305 carries the ADR-046:87
composition-root gap. They are not activated here: the CTO ANSWER covers the membership closure
only. ADR-046:83 (the .github admission-gate verifier learning `reference_closure`) is closed on
the .github side by Quantum-L9/.github#360, merged as `6c3b93cea6996504a34ff9d8dfc375c521a5a193`.

## 6. ADR-046 lines closed and left open

| ADR-046 line | Statement | This PR |
|---|---|---|
| 65 (pin column) | pin `575ed15e`, lock `assumed_admitted_bundle` | **closed for the pin**: `_CANONICAL_AUTHORITY_REVISION` = 88f6f96c, and all 11 consumed catalogs are bound there. The lock mode stays (section 4). |
| 73 | workflow bindings assumed through a local patch, blocked on #323 | **open**: typed Unknown, owner Quantum-L9/.github |
| 79 | activation prerequisites | partially closed: the 81 prerequisite is met; 82 and 83 stay open |
| 81 | reconcile the workflow_spec copy to the admitted bytes | **closed** (section 3) |
| 82 | the two workflow bindings (#323) | **open** (section 4) |
| 83 | the admission gate's downstream verifier must learn `reference_closure` | **closed on the .github side**: Quantum-L9/.github#360 merged as `6c3b93cea6996504a34ff9d8dfc375c521a5a193` (the closure checker #366 merged as `d7a7f02ca4a7347125e721fa7feee61992cc8e08`). A .github change; no compiler change was needed |
| 85 | v3.50.0 `artifact_form_vocabulary_unadmitted` | open, carried unchanged |
| 87 | composition-root gap for consumer-owned lifecycles | open: Foundation successor decision |
| 93 | #305 Dependency realization, downstream activation and proof | open: the admitted pin makes the binding consumable; realization is not proven here |
| 94 | #306 / G1-D harness data files | open: lane B13 stacks on this PR |
| 95 | #304 / G3 fixture-context idempotency (#346) | open: not in the subject |
| 96 | G8 authoritative-state fixture profiles (#347) | open: not in the subject |
| 107 | the lock can move from `assumed_admitted_bundle` to v3.55.0 | open: the pin and catalogs moved; the mode stays while :82 (#323) is a typed Unknown (section 17) |

## 7. Digest moves: field-diff proofs

Method: each artifact was produced twice in fresh processes, once from a `git archive c45df60`
export (base) and once from this branch, with the same CLI and the same shared overlay on a
temporary copy. Every leaf was diffed. The base values of the differing leaves were then
substituted back into the head documents.

**`test_rehearse_product`, conformance_ir (711da68):**

| Artifact | Differing leaves |
|---|---|
| ProductManifest | `authority.authority_revision`, `authority.global_baseline_revision`, `provenance.authority_revision`, `compiler.profile_digest` (`f8b835b1…` → `db188892…`, = `digest({ref, authority_revision})`), `manifest_digest` |
| fixture IR | `subject/provenance.closure_digest` |
| conformance IR | `subject/provenance.closure_digest`, `subject/provenance.fixture_ir_digest` |

Substituting the 5 manifest leaves back gives a document equal to the base. Its closure digest
equals the base `sha256:03407db8…`. The binding_catalog bytes are not embedded in the manifest,
and no obligation or case differs. The base run reproduces the committed literal
`sha256:5003ac5e…`. The new literal is
`sha256:440fcd68a9374294a16117e5a6b1015981be3713a3d77d66d41906b826103447`.

**`tests/specimens/content-to-record/compiled/`:** regenerated with the procedure from
`docs/evidence/sce-rel/AUTHORITY-REPIN.md` §4. Commands, run with `P=<scratch>/ctr-run/content-to-record`:

```
cp -r tests/specimens/content-to-record $P
overlay_calculus_ref($P/workflow-spec.yaml)        # tests/workflow_calculus_overlay.py, adds one line after workflow-spec.yaml:7
l9-semantic-compiler product-lock --topology $P/product-topology.yaml --repository-spec $P/repository-spec.yaml \
  --workflow-spec $P/workflow-spec.yaml --authority-root $HOME/.l9/authority/.github/.git \
  --authority-revision 88f6f96c2c1d7b61d7be3ede05df603f2174110b --output $P/.l9/authority-lock/semantics.lock.yaml   # exit 0
l9-semantic-compiler product-build --topology $P/product-topology.yaml --repository-spec $P/repository-spec.yaml \
  --workflow-spec $P/workflow-spec.yaml --authority-lock $P/.l9/authority-lock/semantics.lock.yaml \
  --contract-catalog $P/contracts/compiler-core.yaml --authority-root $HOME/.l9/authority/.github/.git \
  --output-dir <scratch>/ctr-run/build   # exit 2 (compiled, not resolved)
```

Three files are byte-identical to the committed copies: `product-topology.ir.yaml`,
`repository-spec.ir.yaml` and `workflow-spec.ir.yaml`.

- Manifest: the same 5 leaves as above differ.
- Lock: the differing leaves are the revision labels (`baseline_revision`, `effective_revision`),
  the 7 `source_revision` fields, and the `binding_catalog.yaml` `blob_sha` and `semantic_digest`.

No production code changed for this.

## 8. Wheel proof

Steps:

1. `uv build --wheel -o <scratch>/wheel/dist .` produced
   `l9_semantic_compiler-0.20.0-py3-none-any.whl`, sha256
   `756d6358bec0728ef3dffef68b21da4c292ae1b2b3a5938b8f7886ed64324a22`. It packages the reconciled
   `resources/workflow_spec.schema.yaml` (1667 bytes) and `resources/workflow_calculus.yaml`.
2. The wheel was installed into a clean `uv venv` at `<scratch>/wheel/venv`, outside the checkout.
3. The installed CLI was run from `<scratch>/wheel`, on a copy of the global@1 specimen
   `tests/specimens/l9-state`:
   `l9-semantic-compiler product-lock … --authority-root $HOME/.l9/authority/.github/.git --authority-revision 88f6f96c…`.
   It exited **0**. The lock binds `baseline_revision: 88f6f96c…`, and its `binding_catalog.yaml`
   entry is `blob_sha: 454e3187…` with `semantic_digest: sha256:b33c06d1…`.
4. The same command with `--authority-revision 575ed15e…` exited **2** with
   `typed_failure: l9.semantic-compiler.error/REVISION_MISMATCH`. The old pin is refused as current
   authority.

## 9. Tests

Targeted runs, all from a local `.venv` (`uv pip install -e . -r requirements-ci.txt`, plus pip,
which `test_rehearse_product` needs):

- `tests/test_authority_pin_move_v3_55.py` (new, 22 tests)
- `_v3_48`, `_v3_47`, `tests/test_authority_pin_move.py`
- `test_product`, `test_seeds`, `test_implementation`, `test_acceptance_l9_state`,
  `test_rehearse_product`
- `test_workflow_spec_seed_schema`, `test_witness_state_unmodified`
- `make repo-test-fast`

The results are recorded in the PR body at the published head. The full suite was NOT RUN (gate);
CI is authoritative.

## 10. Decisions recorded

- The 575ed15e binding_catalog bytes are stored once, under `authority/replay/575ed15e/`, and
  shared by the three byte-identical prior pins. This follows #88, where acbd296b had no directory
  of its own.
- The bundle README gets an appended section recording the supersession of its C-W1 note. It is
  the document that declares the copy's bytes.
- The `calculus_ref` not-declared IR branch is left in place (section 3).
- No CHANGELOG change (CTO ANSWER B12 Q3, section 16): an
  `## Unreleased` section above the shipped `## 0.20.0` fails `tests/test_release_identity.py:86-92`.

## 11. CTO ANSWER: reference_closure activated (ADR-046:32, 51, 52)

`passes/projection.py` `MEMBERSHIP_CLOSURE_ADMISSION` (admission is data; no code path changes)
now names `Quantum-L9/.github@88f6f96c` and the selector-model coordinate that authority declares
there: `l9.selector-model/global@2`, `semantics/selector_model_v2.yaml`,
`sha256:02df02209b11716bc9f9750fc0233921f107ef88bb51cb50b343c7231419633f`. The coordinate was read
by `CanonicalAuthority.compiler_catalog`, and its `reference_closure` syntax was checked equal to
`MEMBERSHIP_CLOSURE_OPERATION_SYNTAX`.

The following was run against the real authority (`$HOME/.l9/authority/.github/.git`, revision
88f6f96c) with **no** `--pending-admission-gate`:

```
l9-semantic-compiler projection-coordinates --authority-root <root> --revision 88f6f96c… --repository Quantum-L9/.github --profile <profile>   # exit 0
l9-semantic-compiler project <request built from those coordinates>                                                                      # exit 0, result: pass
l9-semantic-compiler verify-projection --authority-root <root> --revision 88f6f96c… --repository Quantum-L9/.github --artifact <each>      # exit 0
```

| Profile | Artifacts (pass / verified) | Invariants closure members |
|---|---|---|
| `l9.projection/auditor-execution@2` | 3 / 3 | 23 (ADR-046:52: 23) |
| `l9.projection/strategic-planner-value@2` | 5 / 5 | 13 (ADR-046:52: 13) |

Each verified closure records `admission: {status: admitted, revision: 88f6f96c, selector_model: …}`
and carries no pending-admission label.

`tests/test_sce_repin_reference_closure_admitted.py` reproduces this offline against
`tests/fixtures/sce_repin/github-88f6f96c`. That store holds the 92 git objects the compiler reads
for both profiles. They were traced from the run above by wrapping `_GitObjectStore.read`, written
as zlib loose objects, and each was re-verified against its own id. The same commands against that
store alone give the same results. `test_scu_p3_successor_consumption` now asserts the admitted
shipped state. Pending behaviour is still proven with an explicit `None` admission, and an authority
that does not declare the admitted model is refused.

**Coordination with Quantum-L9/.github#360** (the ADR-046:83 verifier correction, read at its
head `afd4116825f3d868c8d5ba24084639cb36a49a71`). It changes only:

- `.claude/skills/l9-projection-admission/SKILL.md`;
- `.claude/skills/l9-projection-admission/scripts/verify_admission_evidence.py`;
- the verifier's tests;
- `docs/campaigns/foundation-12-10/lanes/FND-L4.md`.

`git diff 88f6f96c afd4116 -- semantics` is empty, so the selector-model coordinate this
activation reads is unchanged.

**Update.** #360 merged into .github main as `6c3b93cea6996504a34ff9d8dfc375c521a5a193`, and the
closure checker #366 merged as `d7a7f02ca4a7347125e721fa7feee61992cc8e08`.
`git diff 88f6f96c origin/main -- semantics` at d7a7f02 is still empty, so the coordinate is
unchanged. ADR-046:83 is closed on the .github side.

## 12. CTO ANSWER: harness-surface@2 pin record

`src/l9_semantic_compiler/resources/conformance/HARNESS_SURFACE_V2.yaml` changes:

- `source` becomes `Quantum-L9/.github@88f6f96c`, release v3.55.0, `ADMITTED ADDITIVE SUCCESSOR`.
- `authority_status` becomes `admitted` (ADR-046:50).

The schema bytes are unchanged: the vendored blob `fc818239b55e4a354a271eddc30f7c1186ca98e1` equals
`git rev-parse 88f6f96c:semantics/harness_surface_v2.schema.yaml`, with sha256
`7d9cf953db203507eac51fd4af47baae570ba89727f56a9de37e7e2e3b3b5750`. A closure's own
`authority_status` stays `candidate_not_admitted`, because its other schemas are still candidates.

| Pin record | Blob (vendored) | Blob at 88f6f96c | Changed |
|---|---|---|---|
| harness_surface_v2.schema.yaml | fc818239… | fc818239… | no (status and source only) |

## 13. Further pin-derived moves and fixes

- **Pin-only digest moves**, with the same method as section 7 and the v1 ImplementationIR leaf
  diff shown. The IR differs only in `authority.authority_revision` and
  `subject/provenance.manifest_digest`. The receipt also differs in `inputs[1].digest` (the
  re-vendored binding_catalog semantic digest, `443642…` → `b33c06…`), `profile.digest`,
  `output.digest`, `receipt_digest` and `receipt_identity`. Literals moved:
  - `test_scu_impl_ir_v2_candidate` `_V1_IR_SHA256` and `_V1_RECEIPT_SHA256` (also used by rg02)
  - `test_w2_rg03` `NODE_MANIFEST_DIGEST`
  - `test_dependency_realization_seam` `BASE_NODE_*`
- `test_cli_stage_source_root` exercises the stages after Stage 1. Its temporary specimen copy now
  takes the shared overlay, because of the section 3 reconcile.
- `test_provider_compatibility` was adapted. The provider bindings the evaluator reads at 88f6f96c
  equal v3.47.0's exactly, because binding_catalog changed additively.
- `test_sce_gdr_01_baseline`: the binding_catalog bytes were re-baselined. A pre-existing failure
  at `origin/main` c45df60 was fixed: the `workflow_calculus` cache was not cleared, so the test
  failed when run alone.

## 14. Dependency selection re-baselined to the admitted binding (CTO ANSWER B12 Q1)

With `l9.binding/python-dependency-package@1` admitted at the pin, `binding_selection` finds an
applicable binding for ProductKind `dependency`. At 575ed15e it refused with
`UNRESOLVED_REFERENCE` pending `Quantum-L9/.github#305`.

The CTO classified the tests asserting the pre-admission state as test defects. They were
re-baselined test-only, with no selection-code change (`passes/binding_selection.py` is
untouched, and `PENDING_ADMISSION` is asserted unchanged). Each re-baselined test asserts the exact
outcome of the unchanged code, captured by running the tests' own helpers. No assertion was
dropped or loosened to "any refusal".

| Test | Class | 575ed15e assertion | 88f6f96c assertion (exact) |
|---|---|---|---|
| `test_dependency_realization_seam::test_2_dependency_selects_the_admitted_dependency_binding` (was `…is_a_typed_refusal_naming_kind_revision_and_305`) | test defect: superseded admission fact | `UNRESOLVED_REFERENCE`, pending #305 | full selection dict: `binding` and `candidates` = `[python-dependency-package@1]`, `unique_applicable_catalog_entry`, `catalog_revision` 88f6f96c; `PENDING_ADMISSION == {dependency: #305}` |
| `…::test_2_dependency_never_falls_back_to_a_node_binding` | same | `applicable_bindings == []` | applicable ids exactly `[python-dependency-package@1]`; `applies_to {product_kind: dependency}`; `target {python, dependency_package}`; node binding absent |
| `…::test_2_dependency_closure_refuses_at_the_binding_stage` | same | `UNRESOLVED_REFERENCE` at the binding stage | `TARGET_CAPABILITY_INSUFFICIENT`; diagnostics equal `{field, product_kind: dependency, binding_ref: python-gate-node@1, revision, binding_product_kind: node}`; message equal, naming the applicable admitted binding; `compile_node` never runs |
| `…::test_4_synthetic_dependency_selection_takes_technology_from_the_binding` | same (two dependency bindings with the synthetic one) | unique synthetic selection | applicable `[python-dependency-package@1, synthetic]`; omitted binding `AMBIGUOUS_SEMANTICS` with exact diagnostics; the explicit synthetic binding is still honoured (`check_target_binding`); node selection unchanged |
| `…::test_cli_dependency_refusal_shape_is_frozen` | same | exit 2, `UNRESOLVED_REFERENCE`, binding-resolution diagnostics | exit 2, full report equality: `UNSATISFIED_PRECONDITION`, conformance closure refusals (driver, product_files, and three `implementation_not_realizable`, the last on `python-dependency-package@1#composition_root`, the ADR-046:87 gap) |
| `…::test_cli_explicit_node_binding_for_a_dependency_is_a_typed_refusal` | same | `UNRESOLVED_REFERENCE` | full report equality: `TARGET_CAPABILITY_INSUFFICIENT` naming the admitted binding |
| `test_scu_a4…::test_witness_statuses_match_the_hand_derived_expectations[W-COG/C1]` | test defect (hand-derived fixture) | `applicable_bindings: []`; non-forbidden obligations UNSATISFIED | fixture re-derived by hand (rationale in the fixture header): the binding applies (`applies_to.product_kind` = `product.kind` = dependency); none of its maps, target or rules names a dependency-package@1 token, so all 10 non-forbidden obligations are UNRESOLVED; forbidden records unchanged |
| `test_scu_a4…::test_no_binding_or_binding_kind_is_added_to_the_catalog` | test defect: count of the admitted catalog | `len == 7` | 8 unique ids including `python-dependency-package@1` (admitted .github content, not an A4 addition); families unchanged; the blob is the pin |
| `test_scu_w2_rg02…::test_the_carried_candidate_catalog_is_the_audited_blob` | test defect | admitted catalog does not carry the binding | the admitted catalog blob equals the carried #316 candidate blob `454e3187` and the pin; it names the binding exactly once |

**The .github lines that changed each expectation (CTO DIRECTIVE).** Every line cited is in
`Quantum-L9/.github@88f6f96c:semantics/binding_catalog.yaml` (blob `454e3187`), the
`l9.binding/python-dependency-package@1` entry at lines 188-273. That entry is absent at 575ed15e
(blob `55ba048e`), where the catalog ends its target bindings with `python-gate-node@1` at line 154.

| Test | Changed by (88f6f96c `binding_catalog.yaml`) |
|---|---|
| `test_2_dependency_selects_the_admitted_dependency_binding` | :188 `id: l9.binding/python-dependency-package@1`; :195-196 `applies_to.product_kind: dependency` (the unique applicable entry) |
| `test_2_dependency_never_falls_back_to_a_node_binding` | :188, :195-196; :192-194 `target {technology: python, semantic_profile: dependency_package}`; node binding :154, `applies_to` node at :162-163, is unchanged |
| `test_2_dependency_closure_refuses_at_the_binding_stage` | :195-196: the applicable dependency binding the refusal names; :162-163 python-gate-node@1 applies to node |
| `test_4_synthetic_dependency_selection_takes_technology_from_the_binding` | :188, :195-196: a second applicable dependency binding beside the synthetic one, hence ambiguity |
| `test_cli_dependency_refusal_shape_is_frozen` | :195-196 (selected); :262 `emits_no_composition_root_…_consumer_owns_the_process_lifecycle` with no `maps.composition_root` in :197-202, hence the `#composition_root` refusal (ADR-046:87) |
| `test_cli_explicit_node_binding_for_a_dependency_is_a_typed_refusal` | :195-196, :162-163 |
| `test_witness_statuses_match_the_hand_derived_expectations[W-COG/C1]` | :195-196 (applies to the Cog `product.kind: dependency`); :192-202 `target`/`maps` and :255-273 `rules` name no dependency-package@1 obligation token |
| `test_no_binding_or_binding_kind_is_added_to_the_catalog` | :188: the eighth `bindings` entry |
| `test_the_carried_candidate_catalog_is_the_audited_blob` | the whole file: blob `454e3187` = the #316 candidate blob |

Every legitimate refusal and negative test is kept:

- the node binding for a dependency is still refused (now `TARGET_CAPABILITY_INSUFFICIENT`);
- an omitted binding over two applicable bindings is still refused (`AMBIGUOUS_SEMANTICS`);
- the CLI still refuses (exit 2), with every refusal named;
- the Gate-action dependency refusals (test 5) and the dependency-binding-for-a-node refusal are
  unchanged.

**Peer impact.** `test_cli_dependency_refusal_shape_is_frozen` is the l9-repo-template peer's
interface freeze (CTO DIRECTIVE DEP-C). A dependency `birth-closure` with `--target-binding`
omitted now refuses at the conformance-closure stage (`UNSATISFIED_PRECONDITION`, with
`refusals`), not at binding resolution (`UNRESOLVED_REFERENCE` with `pending_admission`). The
re-baseline records that change, and a consumer keyed on the old shape needs to know.

**PR #167** (`claude/sce-dependency-root-unknown`) touches `passes/implementation.py`,
`tests/test_composition_root_consumer_lifecycle.py` and `Repo.mk`. None of its files is edited
here. #167 changes only the reason text of the composition-root Unknown: the disposition stays
`unresolved`. The birth-closure refusal asserted above carries a fixed `detail`, so the two do not
conflict. Both PRs add lines to `Repo.mk`, at different list positions.

Still open: #305 activation (ADR-046:93) and the composition-root gap (ADR-046:87).

## 15. Self-host projection (CTO ANSWER B12 Q2)

`AGENTS.md` and `CLAUDE.md` were regenerated with `l9-semantic-compiler self-host --root .` only
(`fixed_point: PASS`, proof `sha256:003564072fcb4f19271bc46ee9958e4d609dc5d62795b5fb58fc3a679a3418fe`).
In each file only the `l9.product-manifest/l9.semantic-compiler` digest line moves, from
`sha256:bea4f4a1…` to the current self-manifest digest. `test_audit_135_self_projection_digest`
and `test_agent_instructions_claude` pass.

## 16. CHANGELOG (CTO ANSWER B12 Q3)

No CHANGELOG entry in this PR, by CTO ANSWER: release prep R1 (v0.21.0) writes the release section.
An `## Unreleased` section above the shipped `## 0.20.0` would fail
`tests/test_release_identity.py:86-92`.

## 17. Lock mode (CTO ANSWER B12 Q4)

Agreed: the lock stays `assumed_admitted_bundle`, because one ADR-046:79-82 prerequisite is
unmet:

- :81, the workflow_spec reconcile, is done (section 3);
- :82, the two #323 workflow bindings, is not in the admitted tree and stays a typed Unknown owned
  by Quantum-L9/.github (section 4);
- :83, the admission-gate verifier learning `reference_closure`, is closed on the .github side by
  #360 (merged `6c3b93cea6996504a34ff9d8dfc375c521a5a193`).

ADR-046:107 (the lock moves) stays open until :82 closes.
