# A02 — Authority delta (pins vs. consumed vs. historical specimens)

This record compares the authority the compiler pins against (a) what the passes named in the
objective actually consume, and (b) the historical `tests/specimens/github-semantics-*` specimens.
Every claim is cited as a repo-relative `path:line` at the campaign base revision
`3b54930321ce55d2823b26a963b2c63ce26e12cf` (this worktree's `HEAD`, equal to the contract
`base_sha`). This file changes no code; it is the only writable artifact of this task.

## 1. The authority the compiler pins

### 1.1 One canonical revision

- `_CANONICAL_AUTHORITY_REVISION = "dcd9d0092740756c19ac681d399bd438409bdc52"` —
  `src/l9_semantic_compiler/product/compiler.py:129`.
- Provenance comment: Quantum-L9/.github `main` at `dcd9d009` (2026-11-11, #239, Semantic
  Foundation v3.36.0, ADR-033), owner-directed; replaces prior pin `b085dba0` —
  `src/l9_semantic_compiler/product/compiler.py:122-128`.

### 1.2 Nine canonical catalogs

`_CANONICAL_CATALOG_PINS` — `src/l9_semantic_compiler/product/compiler.py:143-191` — binds 9
catalogs as `(artifact_id, git blob sha, semantic digest)`, each verified against
`source_revision == dcd9d009…`, its own git blob SHA, its semantic digest, `artifact_id`, and
`canonical: true` — `src/l9_semantic_compiler/product/compiler.py:220-244` (via `_pinned_catalog`)
and `src/l9_semantic_compiler/product/compiler.py:1595-1628` (via `_verify_canonical_catalog`):

| # | catalog key | artifact_id | evidence |
|---|---|---|---|
| 1 | `product_kinds.yaml` | `l9.product-kinds/global@1` | `product/compiler.py:144-148` |
| 2 | `node_archetypes.yaml` | `l9.node-archetypes/global@1` | `product/compiler.py:149-153` |
| 3 | `dependency_archetypes.yaml` | `l9.dependency-archetypes/global@1` | `product/compiler.py:154-158` |
| 4 | `authority_model.yaml` | `l9.authority-model/global@1` | `product/compiler.py:159-163` |
| 5 | `product_topology.schema.yaml` | `l9.schema/product-topology@1` | `product/compiler.py:164-168` |
| 6 | `repository_registry.yaml` | `l9.repository-registry/global@1` | `product/compiler.py:169-173` |
| 7 | `binding_catalog.yaml` | `l9.binding-catalog/global@1` | `product/compiler.py:176-180` |
| 8 | `implementation_ir.schema.yaml` | `l9.schema/implementation-ir@1` | `product/compiler.py:181-185` |
| 9 | `technology_capabilities.yaml` | `l9.technology-capabilities/global@1` | `product/compiler.py:186-190` |

Stage 14 (implementation) consumes only catalogs 7–9, grouped in
`_IMPLEMENTATION_AUTHORITY_CATALOGS` — `src/l9_semantic_compiler/product/compiler.py:195-199`.
Catalog 6 applies only to a declared product-kind exception claim —
`src/l9_semantic_compiler/product/compiler.py:135`, `product/compiler.py:1660-1661`.

### 1.3 One digest-pinned local contract catalog (not a canonical catalog pin)

The semantic registry also pins a digest for the two compiler-core refs:

- `_CORE_SEMANTIC_REFS = {"l9.semantic-algebra/compiler-core@1", "l9.domain-calculus/compiler-core-projection@1"}` —
  `src/l9_semantic_compiler/engine/registry.py:22-25`.
- `_CORE_CONTRACT_CATALOG_DIGEST` — `src/l9_semantic_compiler/engine/registry.py:26-28` — which
  those refs must resolve to (`registry.py:78-89`, `registry.py:138-146`).
- The two refs are declared by the repository-local `contracts/compiler-core.yaml`
  (`semantic_algebra.id` at `contracts/compiler-core.yaml:12`, `domain_calculi[0].id` at
  `contracts/compiler-core.yaml:31`), whose header declares
  `l9.semantic-compiler-core-contracts/local@2`, owner `Quantum-L9/l9-semantic-compiler`,
  `authority_class: product_local` — `contracts/compiler-core.yaml:1-10`.

## 2. What the named passes/engines consume

| Consumer | Consumed authority identity / mechanism | Evidence |
|---|---|---|
| `passes/validate.py` | ProductManifest shape hardcoded (`l9.product-manifest/v1`, 21 required keys); seed schema keys for `l9.product-topology/v1`, `l9.repository-semantics/v1`, `l9.workflow-spec/v1`, `l9.semantic-spec/v1`; `l9.schema-definition/v1` descriptor dialect | `passes/validate.py:14-16`, `:21-43`, `:250-317` |
| `passes/implementation.py` | `l9.implementation-ir/v1` schema + semantic rules; `l9.compilation/product-build@1`; target-class bindings from `binding_catalog.yaml`; technology ids from `technology_capabilities.yaml`; empty `behavior_contracts` | `passes/implementation.py:41-46`, `:53-65`, `:72-85`, `:469-483` |
| `engine/registry.py` | `CanonicalAuthority` generic-compiler-manifest closure (`semantics/generic_compiler_manifest.yaml`) → contracts, artifact schemas, compiler catalogs, `l9.compiler/generic@1` compiler contract, `l9.canonical-sources/v1` source registry, profile catalogs | `engine/registry.py:202`, `:493-551` |
| `engine/selectors.py` | `l9.selector/v1` grammar hardcoded as a regex; filter + wildcard + dotted-path selection | `engine/selectors.py:9-11`, `:14-59` |
| `engine/candidate_authority.py` | Hardened re-read of the same `l9.generic-compiler-manifest/v1` / `l9.compiler/generic@1` closure; input preflight only, no revision pin | `engine/candidate_authority.py:409-452`, `:455-556` |
| `resources/bindings.yaml` | Local bindings (`l9.semantic-compiler-local-bindings/v1`) projecting from local sources `l9.semantic-compiler`, `$root`, `l9.workflow/semantic-compilation` | `resources/bindings.yaml:1`, `:44-52`, `:74-91` |
| `passes/projection.py` | Engine contracts `l9.compiler/projection-engine@1`, `l9.compiler/composition-engine@1`; selector language `{l9.selector, 1}`; artifact schemas `l9.schema/projection-artifact@1`, `l9.schema/composed-projection@1`, `l9.schema/compiler-receipt@1` | `passes/projection.py:248-256`, `:394-405` |

## 3. Delta inventory

For each delta: what is pinned vs. what is consumed, whether the bytes are consumed, and which
build stage would need a projection the compiler does not hold.

| # | Delta | Consumed? | Stage needing a projection the compiler lacks |
|---|---|---|---|
| D1 | `l9.schema/product-manifest@1` (ProductManifest schema) is enforced in code but is **not** among the 9 pinned catalogs | Yes, as hardcoded keys — not as pinned bytes | `product_manifest` (stage 13) → `l9.projection/stage-product-manifest@1` |
| D2 | Provider-binding authority is pinned (binding family + provider rules) but no pass consumes it | No | `provider_bindings` (stage 11) → `l9.projection/stage-provider-bindings@1` |
| D3 | Projection/composition authority (`CanonicalAuthority` closure) is revision-unpinned; its binding catalog diverges from the Stage 14 pin | Yes (projection/composition + candidate tests), at caller-supplied revisions | none held; consumed directly from an arbitrary authority object store |
| D4 | Compiler-core contract catalog is digest-pinned, not a canonical catalog; it is repository-local (`product_local`) authority | Yes | none (local dependency contract, not a build-stage projection) |
| D5 | `l9.selector/v1` grammar is hardcoded; only its name/version is read from authority | Partially (identity only) | none (selector language, shared across stage projections) |
| D6 | Local `resources/bindings.yaml` projections read local IR sources, not canonical authority | Yes (output bindings) | none (output/agent-contract bindings, not a build stage) |
| D7 | Specimen `github-semantics-1a62544e` carries strategic-semantic ledgers that are neither pinned nor consumed | No | none (closed reference set for reference-integrity tests) |
| D8 | Specimen `github-semantics-f1-v3.40.0` candidate schemas diverge from pins and are consumed only by tests as candidate schema pins | Yes, test-only (`candidate_not_admitted`) | `fixtures` (stage 8) and `conformance` (stage 12) → `stage-fixtures@1`, `stage-conformance@1` |

### D1 — ProductManifest schema consumed but not pinned

- Consumed: `PRODUCT_MANIFEST_SCHEMA = "l9.product-manifest/v1"` and the 21-key
  `_PRODUCT_MANIFEST_REQUIRED` list — `src/l9_semantic_compiler/passes/validate.py:21`, `:22-43`;
  also `passes/projection.py:67`, and the section-carrying comment naming
  `product_manifest.schema.yaml, v3.29.0` — `src/l9_semantic_compiler/product/compiler.py:193-194`.
- Not pinned: `product_manifest.schema.yaml` is absent from `_CANONICAL_CATALOG_PINS` —
  `src/l9_semantic_compiler/product/compiler.py:143-191`.
- The only in-repo bytes of that schema are the candidate specimen
  `tests/specimens/github-semantics-f1-v3.40.0/semantics/product_manifest.schema.yaml`
  (git blob `707b5233…` — `tests/specimens/github-semantics-f1-v3.40.0/SPECIMEN.yaml:145`), marked
  `candidate_not_admitted` (`SPECIMEN.yaml:8`).
- Stage gap: the historical pipeline declares a `product_manifest` stage producing
  `product_manifest` — `tests/specimens/github-semantics-f9993ed1/semantics/compilation_profiles.yaml:287-311`,
  and a projection `l9.projection/stage-product-manifest@1` —
  `tests/specimens/github-semantics-f9993ed1/semantics/projection_profiles.yaml:1096`. The compiler
  realizes the manifest from hardcoded code, not from that projection.

### D2 — Provider-binding authority pinned but unconsumed (notably `stage-provider-bindings`)

- Pinned: the admitted `binding_catalog.yaml` declares a provider binding family
  (`binding_families.provider` — `authority/admitted/.github/binding_catalog.yaml:12-13`) and
  provider compatibility (`compatibility.provider: RequiredCapabilities ⊆ ProviderCapabilities`,
  `provider_does_not_become_semantic_owner` — `binding_catalog.yaml:162`, `:166`); the admitted
  `technology_capabilities.yaml` declares `provider_binding_requires_capability_coverage: true`
  (`technology_capabilities.yaml:17`) and `technology_registration_precedes_provider_binding`
  (`technology_capabilities.yaml:192`). Both catalogs are pinned —
  `src/l9_semantic_compiler/product/compiler.py:176-180`, `:186-190`.
- Consumed: no. `ImplementationAuthority.binding()` reads bindings by id —
  `src/l9_semantic_compiler/passes/implementation.py:72-78` — and `_admit_inputs` admits only
  `class == "target"` — `implementation.py:469-472`; `technologies()` reads only
  `technologies[*].id` — `implementation.py:80-85`. The admitted binding catalog contains only
  five `class: target` bindings and zero `class: provider` bindings
  (`authority/admitted/.github/binding_catalog.yaml:22`, `:56`, `:70`, `:99`, `:121`), so the
  provider family, the provider compatibility contract and the provider-binding rules are pinned
  bytes no pass interprets.
- Stage gap: the historical pipeline declares a `provider_bindings` stage (ordinal 11) that
  consumes `binding_catalog`, `technology_capabilities` and produces `provider_binding_ir` —
  `tests/specimens/github-semantics-f9993ed1/semantics/compilation_profiles.yaml:239-253` (also
  `github-semantics-f1-v3.40.0/semantics/compilation_profiles.yaml:241-255`). Its projection is
  `l9.projection/stage-provider-bindings@1`, `consumer: semantic_build_stage.provider_bindings`,
  "Supply Bag 8 …" — `tests/specimens/github-semantics-f9993ed1/semantics/projection_profiles.yaml:848-881`.
  The compiler has no `provider_bindings` stage and no `stage-provider-bindings` projection. The
  provider-binding IR itself (`l9.provider-binding-ir/v1`) is declared only in the specimen —
  `tests/specimens/github-semantics-f9993ed1/semantics/ir_catalog.yaml:48` — and this repository
  records it as having no producing binding
  (`reports/r5/r5a/sufficiency_and_irreducibility.md:28`).

### D3 — Projection/composition authority is revision-unpinned and diverges from the Stage 14 pin

- `CanonicalAuthority` loads the generic-compiler-manifest closure from any caller-supplied
  revision with no `dcd9d009…` gate — `src/l9_semantic_compiler/engine/registry.py:493-551`;
  `CandidateCanonicalAuthority` hardens the input path but pins no revision —
  `src/l9_semantic_compiler/engine/candidate_authority.py:455-556`.
- The candidate path is exercised at revision `290bcd90378577392640cea9c6053c178423f0da` when
  `L9_CANDIDATE_AUTHORITY_ROOT` is set — `tests/test_candidate_authority.py:378-390` — and the
  `github-semantics-f9993ed1` specimen records `source_revision: f9993ed1…` —
  `tests/specimens/github-semantics-f9993ed1/SPECIMEN.yaml:16`.
- Divergence against the pins, at `f9993ed1` (all blobs cited from
  `tests/specimens/github-semantics-f9993ed1/SPECIMEN.yaml`):

  | catalog | specimen blob | pin | same? |
  |---|---|---|---|
  | `authority_model.yaml` | `b0337e89…` (`:22`) | `b0337e89…` (`product/compiler.py:161`) | yes |
  | `technology_capabilities.yaml` | `6925c696…` (`:44`) | `6925c696…` (`product/compiler.py:188`) | yes |
  | `binding_catalog.yaml` | `f1b36ea7…` (`:23`) | `b759261a…` (`product/compiler.py:177`) | **no** |

  The Stage 14 binding catalog and the projection specimen's binding catalog are different bytes;
  nothing in this repository pins them to one revision.

### D4 — Compiler-core contract catalog is digest-pinned, repository-local authority

- The two core refs and their catalog digest are pinned at `src/l9_semantic_compiler/engine/registry.py:22-28`.
- The declaring catalog is repository-local, not canonical: `contracts/compiler-core.yaml:1-10`
  (`l9.semantic-compiler-core-contracts/local@2`, owner `Quantum-L9/l9-semantic-compiler`,
  `authority_class: product_local`) with the two refs at `contracts/compiler-core.yaml:12`, `:31`.
- Consumed by `SemanticRegistry.add` when the refs are registered —
  `src/l9_semantic_compiler/engine/registry.py:78-101` (registration at
  `src/l9_semantic_compiler/selfhost/reconcile.py:202-226`). This is product-local authority, not
  one of the nine canonical Quantum-L9/.github catalogs.

### D5 — Selector language grammar is hardcoded, only its identity is read from authority

- The grammar is a hardcoded regex — `src/l9_semantic_compiler/engine/selectors.py:9-11`.
- The authority-side check only verifies the declared selector model equals
  `SUPPORTED_SELECTOR_LANGUAGE = {"name": "l9.selector", "version": 1}` —
  `src/l9_semantic_compiler/passes/projection.py:256`, `:394-405` — then executes the in-code grammar.
- The selector model bytes exist only in the specimen (`selector_model.yaml` blob `2cbd9079…` —
  `tests/specimens/github-semantics-f9993ed1/SPECIMEN.yaml:43`); they are not among the nine pins.
  The delta is consumed partially: identity is read from authority, grammar is not.

### D6 — Local bindings project from local IR, not canonical authority

- `resources/bindings.yaml` is `l9.semantic-compiler-local-bindings/v1` — `resources/bindings.yaml:1`
  (repo path `src/l9_semantic_compiler/resources/bindings.yaml`).
- Its projections select from `source: l9.semantic-compiler`, `source: $root`, and
  `source: l9.workflow/semantic-compilation` — `resources/bindings.yaml:44-52`, `:74-91`, `:100-104`
  (see also `:48`, `:50`, `:52`, `:82`, `:84`). Those are the repository's own semantic IR
  (`product-topology.yaml`, `repository-spec.yaml`, `workflow-spec.yaml`), not the canonical
  Quantum-L9/.github catalogs. Consumed by `project_for_binding` — `passes/projection.py:190-235`.
  No build-stage projection is missing: these are output bindings, not a compilation stage.

### D7 — Specimen 1a62544e carries unpinned, unconsumed strategic-semantic ledgers

- `authority_model.yaml` in this specimen matches the pin (`b0337e89…` —
  `tests/specimens/github-semantics-1a62544e/SPECIMEN.yaml:28` == `product/compiler.py:161`).
- The same specimen also carries `vocabulary.yaml`, `strategic_plan_model.yaml`,
  `strategic_cognition_model.yaml`, `lifecycle.yaml` (`SPECIMEN.yaml:29-31`) — none of which is in
  `_CANONICAL_CATALOG_PINS` and none of which is consumed by the passes named in the objective;
  the specimen's own purpose scopes them to reference-integrity validation
  (`SPECIMEN.yaml:2-5`, `:20-24`). No stage projection gap arises.

### D8 — Specimen f1-v3.40.0 candidate schemas diverge from pins and are test-only schema pins

- `binding_catalog.yaml` blob `ca1ba30e…` (`SPECIMEN.yaml:139`) ≠ pin `b759261a…`
  (`product/compiler.py:177`); `product_topology.schema.yaml` blob `29021246…`
  (`SPECIMEN.yaml:146`) ≠ pin `a0aecfdd…` (`product/compiler.py:166`). The specimen is
  `candidate_not_admitted` (`SPECIMEN.yaml:8`), Semantic Foundation v3.40.0, PR #247, rev
  `44e02a0…` (`SPECIMEN.yaml:17-18`).
- `fixture_ir.schema.yaml`, `conformance_ir.schema.yaml`, `harness_surface.schema.yaml`
  (`SPECIMEN.yaml:143`, `:141`, `:144`) are loaded directly by tests as the schema pins passed to
  the fixture/conformance/harness-surface validators — `tests/test_fixture_ir.py:22-28`,
  `tests/test_schema_pins.py:8-14` — never through a canonical catalog or a production lock.
- Stage gap: these bytes correspond to the `fixtures` (stage 8) and `conformance` (stage 12)
  stages of the historical pipeline, whose projections are
  `l9.projection/stage-fixtures@1` and `l9.projection/stage-conformance@1` —
  `tests/specimens/github-semantics-f9993ed1/semantics/projection_profiles.yaml:681`, `:716`. The
  compiler consumes the candidate schema bytes directly from the specimen, not via those projections.

## 4. Stage projections the compiler does not hold (summary)

The historical projection catalog (`tests/specimens/github-semantics-f9993ed1/semantics/projection_profiles.yaml`)
declares fourteen `class: stage` projections (`:567`, `:610`, `:651`, `:681`, `:716`, `:753`,
`:809`, `:848`, `:882`, `:913`, `:979`, `:1020`, `:1051`, `:1096`). The compiler holds none of
them as pinned authority; it realizes the corresponding stages through hardcoded code in
`product/compiler.py` and the passes. The one that is both pinned and unconsumed — i.e. the
largest realization gap — is `provider_bindings` / `l9.projection/stage-provider-bindings@1`
(`projection_profiles.yaml:848-881`): the compiler pins the provider-binding rules
(D2) but has no stage or projection that consumes them.

## 5. Unknowns and external owners

- Whether `_CANONICAL_AUTHORITY_REVISION` (`dcd9d009…`) actually resolves in the external
  Quantum-L9/.github object store, and whether the nine pinned catalog bytes are byte-identical
  there, is **Unknown — not provable from this repository.** This repository carries only the
  materialized `authority/admitted/.github/*` bytes and the pins; it does not vendor the external
  git object store. External owner: Quantum-L9/.github (canonical authority repository).
- The real candidate revision `290bcd90…` used by `tests/test_candidate_authority.py:378-390` is
  gated on the env var `L9_CANDIDATE_AUTHORITY_ROOT` and is **Unknown — not vendored here**
  (`tests/test_candidate_authority.py:371-374`). External owner: Quantum-L9/.github.
- The full-suite baseline result is out of scope for this task; A01 already records it as
  **Unknown**, external owner Quantum-L9 CI (`l9-ci-core`) —
  `docs/evidence/realization-gap-2026-12/A01-baseline.md:98-111`.

Every other claim above is provable from this repository at `3b54930` via the cited
`path:line` references.
