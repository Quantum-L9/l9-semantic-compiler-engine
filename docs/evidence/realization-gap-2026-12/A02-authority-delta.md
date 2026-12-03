# A02 — Authority pin vs. pass-consumption delta (sce-realization-gap-w1 / TASK-002)

This record compares the authority the compiler pins against what its passes consume, and against
the historical specimens under `tests/specimens/github-semantics-*`. It lists each delta, states
whether the delta is consumed, and names the stage that would need a projection this compiler does
not have (notably `stage-provider-bindings`). Every claim is cited as a repo-relative `path:line`
at the campaign base revision `fb5fadc1b53995c0d62b10dedfabfffa7826152d` (`git rev-parse HEAD`
returns `fb5fadc1b53995c0d62b10dedfabfffa7826152d`). This file changes no code; it is the only
writable artifact of this task.

## 1. The authority this compiler pins

The compiler holds three distinct pin surfaces, not one:

1. **Product-compiler pins** — `_CANONICAL_AUTHORITY_REVISION` (`src/l9_semantic_compiler/product/compiler.py:129`)
   and `_CANONICAL_CATALOG_PINS` (`src/l9_semantic_compiler/product/compiler.py:143-191`): 9 catalogs,
   each bound to a git blob SHA and a semantic digest at exactly
   `dcd9d0092740756c19ac681d399bd438409bdc52`.
2. **Generic-compiler authority** — `CanonicalAuthority` (`src/l9_semantic_compiler/engine/registry.py:493`)
   and its hardening `CandidateCanonicalAuthority`
   (`src/l9_semantic_compiler/engine/candidate_authority.py:455`), which read a
   `semantics/generic_compiler_manifest.yaml` closure at a caller-supplied revision. The real
   candidate revision used in tests is `290bcd90378577392640cea9c6053c178423f0da`, and it is
   **not vendored**: `tests/test_candidate_authority.py:371-383` (gated on
   `L9_CANDIDATE_AUTHORITY_ROOT`). Source code pins no revision for this surface.
3. **Semantic-registry core pins** — `_CORE_SEMANTIC_REFS` and `_CORE_CONTRACT_CATALOG_DIGEST`
   (`src/l9_semantic_compiler/engine/registry.py:22-28`), which bind the two core semantic refs to
   the admitted compiler-core contract catalog digest.

The product-compiler pins (surface 1) are what `compile_product` / Stage 14 consume; the
generic-compiler authority (surface 2) is what the projection/composition engine consumes. They are
disjoint. `compile_product` imports only `_GitObjectStore` from `registry`
(`src/l9_semantic_compiler/product/compiler.py:114`), not `CanonicalAuthority`.

## 2. What each named consumer consumes

| Consumer | Authority it consumes | Evidence |
|---|---|---|
| `passes/validate.py` | No authority directly. It is a validator library: `schema_violations`/`validate_schema_node`/`validate_seed` validate a caller-supplied descriptor. The ProductTopology schema it validates against is the pinned `product_topology.schema.yaml` (`src/l9_semantic_compiler/product/compiler.py:1066-1069`), and the ImplementationIR schema is the pinned `implementation_ir.schema.yaml` via `ImplementationAuthority.schema` (`src/l9_semantic_compiler/passes/implementation.py:62`). Its ProductManifest subject rules are hard-coded, not pinned (see Delta C). | `src/l9_semantic_compiler/passes/validate.py:21-43`, `src/l9_semantic_compiler/passes/validate.py:190-247` |
| `passes/implementation.py` | Stage 14 authority `ImplementationAuthority`: `schema` (implementation-ir), `binding_catalog`, `technology_catalog`, `behavior_contracts`. `binding()` matches by `id` only (`src/l9_semantic_compiler/passes/implementation.py:72-78`); admission then requires `class == "target"` (`src/l9_semantic_compiler/passes/implementation.py:469-476`). `behavior_contracts` defaults empty and is never populated (`src/l9_semantic_compiler/passes/implementation.py:56-65`; `implementation_authority` constructs without it, `src/l9_semantic_compiler/product/compiler.py:2611-2616`). | see §3 |
| `engine/registry.py` | `CanonicalAuthority` reads `semantics/generic_compiler_manifest.yaml` and its named closure — contracts, artifact_schemas, compiler_catalogs, the `l9.compiler/generic@1` compiler contract, its `canonical_sources` registry, and its profile catalogs. `DEFAULT_COMPILER_MANIFEST_PATH = "semantics/generic_compiler_manifest.yaml"` (`src/l9_semantic_compiler/engine/registry.py:202`); consumption in `__init__` (`src/l9_semantic_compiler/engine/registry.py:515-551`). None of these documents is in `_CANONICAL_CATALOG_PINS`. | see Delta B |
| `engine/selectors.py` | No authority. Pure selector/interpreter functions over an in-memory document (`select`, `select_records`, `selects_content`, `selections_overlap`). | `src/l9_semantic_compiler/engine/selectors.py:14-264` |
| `engine/candidate_authority.py` | Hardens `CanonicalAuthority`; consumes the same generic-compiler-manifest closure as `registry.py` (manifest, compiler contract, canonical sources, profile catalogs). | `src/l9_semantic_compiler/engine/candidate_authority.py:455-532` |
| `resources/bindings.yaml` | This is the compiler's **local** output-binding registry (`schema: l9.semantic-compiler-local-bindings/v1`, `src/l9_semantic_compiler/resources/bindings.yaml:1`), not authority. Its 11 bindings are repository/readme/agent/architecture/ownership/node-wiring projections plus generic target renderers; none is a provider or stage binding. | `src/l9_semantic_compiler/resources/bindings.yaml:1-159` |

## 3. Deltas

### Delta A — Provider binding family is pinned but never consumed; `stage-provider-bindings` has no projection

- **The pinned authority declares a provider binding family.** `authority/admitted/.github/binding_catalog.yaml:11-13`
  declares `binding_families.provider` ("Map an abstract semantic port or capability requirement onto
  a concrete implementation provider"), and `authority/admitted/.github/binding_catalog.yaml:161-166`
  declares `compatibility.provider: RequiredCapabilities ⊆ ProviderCapabilities` and
  `provider_does_not_become_semantic_owner: true`.
- **Consumed? No.** Stage 14 admits a binding only when `class == "target"` and
  `source_ir == "implementation_ir"` (`src/l9_semantic_compiler/passes/implementation.py:469-476`).
  No pass resolves a provider-class binding or evaluates the provider compatibility rule. The
  ProductManifest gate `provider_bindings_admissible` only checks a boolean
  `providers.provider_independence_required` on the subject manifest, never a binding against the
  pinned catalog (`src/l9_semantic_compiler/product/compiler.py:2294-2297`).
- **Stage that would need a projection the compiler does not have:** `semantic_build_stage.provider_bindings`.
  The historical specimen declares this stage (ordinal 11) consuming `binding_catalog` and producing
  `provider_binding_ir` (`tests/specimens/github-semantics-f9993ed1/semantics/vocabulary.yaml:1534-1553`),
  and declares its stage projection `l9.projection/stage-provider-bindings@1`
  (`tests/specimens/github-semantics-f9993ed1/semantics/projection_profiles.yaml:848-881`), selecting
  `$.bindings[?(@.class=="provider")]` and emitting `l9.projection.stage.provider-bindings/v1`.
  This compiler has no provider stage, no `l9.provider-binding-ir/v1` producer, and no such projection
  in `src/l9_semantic_compiler/resources/bindings.yaml` (none of its 11 bindings is provider/stage).
- Note: the pinned and every specimen `binding_catalog.yaml` carry `binding_families.provider` but
  **no** `class: provider` binding entries (all entries are `class: target`:
  `authority/admitted/.github/binding_catalog.yaml:20-153`). So even the authority's provider family
  is currently an empty family; the stage would project an empty binding set until the authority
  admits provider-class entries.

### Delta B — The generic-compiler authority documents are consumed but not in the 9 product pins

- **Consumed? Yes, by `registry.py`/`candidate_authority.py`** (and the projection/composition engine):
  `CanonicalAuthority.__init__` loads `generic_compiler_manifest.yaml`, its `contracts`,
  `artifact_schemas`, `compiler_catalogs`, the `l9.compiler/generic@1` compiler contract, the
  `canonical_sources` registry, and the `projection_profiles` catalogs
  (`src/l9_semantic_compiler/engine/registry.py:515-551`). The consumed blob set is pinned by the
  test `test_every_consumed_authority_blob_is_preflighted` over `generic_compiler_manifest.yaml`,
  `compiler_contract.yaml`, `projection_artifact.schema.yaml`, `selector_model.yaml`,
  `canonical_sources.yaml`, `projection_profiles.yaml`, `authority_model.yaml`
  (`tests/test_candidate_authority.py:238-262`).
- **Pinned? Not by `_CANONICAL_CATALOG_PINS`.** None of those document names appears in
  `src/l9_semantic_compiler/product/compiler.py:143-191`. The generic-compiler authority surface is a
  disjoint pin surface from the product-compiler surface (§1). This is a structural delta: two
  operations of one compiler are governed by two different, non-overlapping authority closures.

### Delta C — ProductManifest subject schema is hard-coded, not pinned

- `passes/validate.py` hard-codes the ProductManifest subject contract:
  `PRODUCT_MANIFEST_SCHEMA = "l9.product-manifest/v1"` and `_PRODUCT_MANIFEST_REQUIRED` (the 23 keys)
  (`src/l9_semantic_compiler/passes/validate.py:21-43`), and `_validate_product_manifest_subject`
  (`src/l9_semantic_compiler/passes/validate.py:46-120`).
- **Pinned? No.** `_CANONICAL_CATALOG_PINS` contains `product_topology.schema.yaml` and
  `implementation_ir.schema.yaml` but no `product_manifest.schema.yaml`
  (`src/l9_semantic_compiler/product/compiler.py:143-191`). The only reference to
  `product_manifest.schema.yaml` is a comment about `_MANIFEST_DECLARED_SECTIONS`
  (`src/l9_semantic_compiler/product/compiler.py:192-194`).
- **Consumed?** Partially — the hard-coded keys are exercised (`validate_seed` →
  `_validate_product_manifest_subject`, `src/l9_semantic_compiler/passes/validate.py:314-315`), but
  the canonical `product_manifest.schema.yaml` is not the enforcing descriptor. The historical
  candidate specimen carries that schema (`tests/specimens/github-semantics-f1-v3.40.0/semantics/product_manifest.schema.yaml`,
  blob `707b5233b7dcd09c4d93510915f0b679bc762234` per `tests/specimens/github-semantics-f1-v3.40.0/SPECIMEN.yaml`).
- **Stage that would need a projection the compiler does not have:** `semantic_build_stage.product_manifest`
  (`tests/specimens/github-semantics-f9993ed1/semantics/vocabulary.yaml:1585`), whose stage projection
  is `l9.projection/stage-product-manifest@1` (`tests/specimens/github-semantics-f9993ed1/semantics/projection_profiles.yaml:1096-1098`).
  The compiler instead validates the manifest subject from hand-maintained Python, not from a
  pinned descriptor or a stage projection.

### Delta D — `binding_catalog.yaml` diverges between the pin and the specimens

- The pinned catalog carries the Stage 14 implementation binding `l9.binding/python-gate-node@1`
  (`class: target`, `source_ir: implementation_ir`, `applies_to.product_kind: node`) at
  `authority/admitted/.github/binding_catalog.yaml:120-153`, plus `pytest/v1` at
  `authority/admitted/.github/binding_catalog.yaml:55-67`.
- **Consumed? Yes** — `python-gate-node@1` is the only implementation_ir target binding Stage 14 can
  admit (`src/l9_semantic_compiler/passes/implementation.py:469-476`).
- **Delta vs. specimens:** the generic-compiler specimen `github-semantics-f9993ed1` does **not**
  carry `python-gate-node@1` — its `binding_catalog.yaml` lists only `l9.binding/json-schema-2020-12@1`,
  `pytest/v1`, `l9.binding/repository-operations-pyproject@1`, `l9.binding/repository-operations-makefile@1`
  (`tests/specimens/github-semantics-f9993ed1/semantics/binding_catalog.yaml:21-120`; blob
  `f1b36ea71165719b2d19c21a7aeab6045a7fdee6` per `tests/specimens/github-semantics-f9993ed1/SPECIMEN.yaml`,
  vs. pin blob `b759261ad9484ec94a86e206cc3875008a29e546` at
  `src/l9_semantic_compiler/product/compiler.py:178`). Conversely, the candidate specimen
  `github-semantics-f1-v3.40.0` carries `pytest/v2` (`tests/specimens/github-semantics-f1-v3.40.0/semantics/binding_catalog.yaml:69-102`)
  which the pinned catalog does not carry. So the Stage 14 target binding exists only in the product
  pin, not in the generic-compiler specimen.

### Delta E — Stage vocabulary diverges from the specimens

- The compiler's executable stage vocabulary is 4 identifiers — `BUILD_STAGES =
  {implementation_build, node_build}`, `POST_BUILD_STAGES = {final_conformance, product_admission}`,
  `RECOGNIZED_STAGES = BUILD_STAGES | POST_BUILD_STAGES`
  (`src/l9_semantic_compiler/passes/implementation.py:277-279`), explicitly scoped as "the compiler's
  own executable vocabulary … not canonical semantics" (`src/l9_semantic_compiler/passes/implementation.py:272-277`).
- The specimen declares 15 `semantic_build_stages` (`tests/specimens/github-semantics-f9993ed1/semantics/vocabulary.yaml:1340-1640`):
  `product_topology`, `identity_topology_resolution`, `global_baseline`, `requirement_resolution`,
  `semantic_resolution`, `product_contracts`, `laws`, `fixtures`, `architecture`, `ports`,
  `provider_bindings`, `conformance`, `product_manifest`, `implementation`, `target_artifacts`.
  The specimen also declares 14 matching stage projections
  (`tests/specimens/github-semantics-f9993ed1/semantics/projection_profiles.yaml:567-1098`).
- **Consumed?** The 4 build-gate identifiers are consumed (for judging a material unknown's `blocks`);
  the specimen's stage identifiers are not recognized (an unrecognized `blocks` stage is refused,
  `src/l9_semantic_compiler/passes/implementation.py:304-308`). The stage projections
  (`l9.projection/stage-*`) are not produced by this compiler's Stage 14 path and do not appear in
  `src/l9_semantic_compiler/resources/bindings.yaml`.

### Delta F — No delta (convergence) for `authority_model.yaml` and `technology_capabilities.yaml`

- `authority_model.yaml` pin blob `b0337e8912470d76ae64a7cbd0bd95752384f7b2`
  (`src/l9_semantic_compiler/product/compiler.py:161`) equals the blob recorded by both specimens
  `github-semantics-1a62544e` (`tests/specimens/github-semantics-1a62544e/SPECIMEN.yaml`) and
  `github-semantics-f9993ed1` (`tests/specimens/github-semantics-f9993ed1/SPECIMEN.yaml`).
- `technology_capabilities.yaml` pin blob `6925c6963b60b1fd1d631da37229e82a7d28bb28`
  (`src/l9_semantic_compiler/product/compiler.py:188`) equals the blob recorded by
  `github-semantics-f9993ed1` (`tests/specimens/github-semantics-f9993ed1/SPECIMEN.yaml`).
- `product_topology.schema.yaml` does **not** converge with the candidate specimen: pin blob
  `a0aecfddae89425f54ed55340f3a71dd18e73c17` (`src/l9_semantic_compiler/product/compiler.py:167`) vs.
  `2902124623f9c5eb60bfcd2390f052ac466dd848`
  (`tests/specimens/github-semantics-f1-v3.40.0/SPECIMEN.yaml`).

## 4. Unknowns and external owners

- **Unknown — the real generic-compiler candidate object store.** The candidate revision
  `290bcd90378577392640cea9c6053c178423f0da` is not vendored; its bytes are only inspectable when
  `L9_CANDIDATE_AUTHORITY_ROOT` points at a real Quantum-L9/.github checkout
  (`tests/test_candidate_authority.py:371-383`). External owner: **Quantum-L9/.github** (object store).
  Everything the compiler's candidate path consumes is therefore provable only against the vendored
  specimen `github-semantics-f9993ed1` here, not against the real `290bcd90` object store.
- Every other claim above is provable from this repository at `fb5fadc` via the cited `path:line`
  references.
