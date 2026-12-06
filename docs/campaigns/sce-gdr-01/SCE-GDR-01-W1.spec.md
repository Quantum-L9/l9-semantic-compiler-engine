# SCE-GDR-01 W1: baseline, authority closure and localized-failure map

Lane SCE-GDR-01 (Generic Domain Realization). First deliverable: docs and tests only. This PR changes no compiler source and nothing in Website-Bot. Its test is `tests/test_sce_gdr_01_baseline.py`, inserted at its sorted position in `Repo.mk` `repo-test-fast`.

## Outcome

- **W1 holds.** The compiler at `main` `bdebb04` (v0.19.0) reads an exact, pinned, 12-file closure on its realization path, and its product build is byte-stable.
- **W2 holds once the domain spec is enveloped.** The compiler's existing generic `compile` path consumes the QAP domain spec, byte-stable, as soon as the spec is wrapped in an admitted `l9.semantic-spec/v1` envelope. It refuses the raw spec, with a typed failure (`INVALID_SPEC`). That gap belongs to Website-Bot: it publishes its domain semantics only as a TypeScript interface.
- **W3 fails at three localized points:**
  1. The compiler has no target binding or renderer for site artifacts (`TARGET_BINDING_MISSING` for any HTML or Astro output).
  2. The node/implementation path admits only the Python Gate Node binding for ProductKind `node`.
  3. The QAP spec does not carry the page copy. The copy is SEO-Bot's sealed StructuredContentPackage, produced through SEO-Bot's DeepSeek calls.

  The smallest generic extension that W3 proves is a compiler-owned templated-text target in the existing generic `compile` path. It needs no new ProductKind, Node, compiler or pipeline. Whether the compiler should emit the site files or the Website-Bot deterministic assembler should, and whether sealed SEO-Bot content may stand as a pinned semantic input, are CTO questions (below).

## W1: compiler baseline

| Item | Value | Evidence |
|---|---|---|
| Compiler repository and revision | `Quantum-L9/l9-semantic-compiler-engine` `main` `bdebb041aa1abfbe3db8a58e65e169d7dd502c95` ("build(Repo.mk): repo-test-fast admits modules by pure line insertion", #119) | `git rev-parse origin/main` at lane start |
| Still current at | `main` `094faae` (after A4 #120 and P2 #117), merged into this branch before publishing. No closure file, the lock, `contracts/`, `resources/`, `authority/` or `pyproject.toml` changed between `bdebb04` and `094faae` |
| Version | `0.19.0` | `pyproject.toml:7`; `SemanticCompiler.version` (`src/l9_semantic_compiler/engine/compiler.py:526`). Test `test_compiler_version_is_the_baseline` |
| Admitted authority revision | `Quantum-L9/.github` `95015fcb19fa5125073d38b1f706088676853598` (v3.47.0, ADR-044) | `_CANONICAL_AUTHORITY_REVISION` (`src/l9_semantic_compiler/product/compiler.py:134`). Every vendored lock pin names it as `source_revision`. Test `test_every_pinned_catalog_comes_from_the_admitted_revision` |
| Lock | `semantics.lock.yaml`, `l9.semantic-compiler-authority-lock/v3`, `baseline_revision 31b4f4f6…`, `mode assumed_admitted_bundle`, 15 `current_global_sources` (11 vendored with a path, 4 blob-pinned only: `canonical_sources`, `generic_compiler_manifest`, `projection_profiles`, `repository_classes`) | the lock file |
| Conformance profile | `l9.semantic-compiler-core` 1.0.0, from `Quantum-L9/l9-assurance` `56b72844…`, digest `sha256:5452f875…` | lock `resolved_product_closure.conformance_profile` |
| Product build | byte-stable across two runs. The manifest names `Quantum-L9/.github@95015fcb…` | test `test_product_build_is_byte_stable_and_names_the_admitted_revision` |

### Exact authority closure of the realization path

The closure was traced from real file opens of `product-build` (stage 13) and `node-build --target-binding l9.binding/python-gate-node@1` (stages 13-15) on this repository's own seeds. Test `test_product_build_reads_exactly_the_recorded_closure` asserts that the traced set equals this table, no more and no less. On this repository's product, stage 14 refuses with the typed failure `TARGET_CAPABILITY_INSUFFICIENT`: the only implementation binding applies to `node`, and this product is a `dependency`. It refuses after reading the three target catalogs, so the closure is the union.

Admitted authority (bytes pinned; test `test_admitted_closure_bytes_are_the_baseline_and_the_lock_pins`). Each file's git blob id is also checked against the lock's `blob_sha`, and its sha256 against the lock's `sha256` where the lock records one:

| File | Stage | sha256 | git blob |
|---|---|---|---|
| `authority/admitted/.github/authority_model.yaml` | 13 | `9303ee5910f3db2b10abe71bdcb5e360128ee77e7e4bd3ebe9e05dba77018620` | `b0337e89` |
| `authority/admitted/.github/dependency_archetypes.yaml` | 13 | `31d846c51c4f83c87c3ce697e720e73921d108a1946ed81e121f7bfa61e0a8d7` | `88fb55a5` |
| `authority/admitted/.github/product_kinds.yaml` | 13 | `294ae7a47b93619bd655619874d962b244e5c027eb6dd31ea508c53d129ace13` | `7f68d961` |
| `authority/admitted/.github/product_topology.schema.yaml` | 13 | `2f3d9f8b92c33170b67b25d696ffae9a64a7fa7bff6cae8b97f4cc5da310f2ed` | `29021246` |
| `authority/admitted/.github/binding_catalog.yaml` | 14 | `6f634102a2acd33fff6f968f505f3f6c7323d7560af4be50c888462ce23ab240` | `55ba048e` |
| `authority/admitted/.github/implementation_ir.schema.yaml` | 14 | `ecd8423b052edbf5496249464d3d1f567b328b1a37c0fceb40af93dfdccb08d6` | `79f41ae3` |
| `authority/admitted/.github/technology_capabilities.yaml` | 14 | `2c7f8c3f7f98bc48fe782cc72a62d676541f2abfe9c38ba55a8eb948edff3ed6` | `153ae7e7` |
| `authority/admitted/l9-assurance/semantic-compiler-core.profile.yaml` | 13 | `5452f875dceeb412da82fed501735dceb17ce36b72b3e3e88c27d28703537a73` | `7d34f857` |

Repository-owned inputs on the same path. Only their membership is asserted, because ordinary lanes change their bytes. Their sha256 at `bdebb04`:

| File | sha256 |
|---|---|
| `semantics.lock.yaml` | `91dada2ecd30cb9911689e948f8f5302efb16df9308179ac33542f2c888eaec3` |
| `contracts/compiler-core.yaml` | `bf22bf976737bd132e94ac7344a60fa3c5156b6fe7914cc5d4805693062c60da` |
| `src/l9_semantic_compiler/resources/bindings.yaml` | `3dd7bb122365488368eb666f521cbf55145b10f8a2c38ee0503bb0f596d6039c` |
| `src/l9_semantic_compiler/resources/workflow_spec.schema.yaml` | `547e6e3bc1438c46da6dc57848c8c6d111989148b83721f16fb9aa22f941b644` |

The generic `compile` path, which W2 uses, reads the same `resources/bindings.yaml` (`BindingRegistry`, `src/l9_semantic_compiler/passes/bind.py:23`) and no `.github` catalog. That is traced: the only repository file it opens is `resources/bindings.yaml`; everything else is the request, the spec and the output.

## The QAP specification used

| Item | Value |
|---|---|
| Chosen | `Quantum-L9/Website-Bot` `25ab07a` `inputs/quantum_ai_partners/domain_spec.normalized.yaml`, sha256 `9a6f6b4d3f6980dc6bd45a78039ebfb3d052ac22152667155fa37cc4e9fd7bc5`, plus `inputs/quantum_ai_partners/assets/quantum-ai-partners-logo-LOCKED.jpg` (sha256 `0da4b5b16334950e2fc9bd955ca695b43644c15068761f76bb4e9baa51f89b02`) |
| Shape | flat `DomainSpec`, client `quantumaipartners_com`, `REDESIGN_IMPROVE`, five routes (`/`, `/crm-transformation`, `/revops`, `/how-it-works`, `/contact`), violet palette, image generation disabled |
| Content input it needs | SEO-Bot's sealed StructuredContentPackage. Its recording is `fixtures/replay-qap/seo-bot/04-structured-content.json` (SEO-Bot `35cdf1f`, bot-interop contract digest `e286d408…`, preflight re-recorded at `c091d9f9…`) |

Evidence for this choice:

1. `inputs/quantum_ai_partners/README.md` calls it "the current run input". The operator supplied it byte-for-byte (sha256 `b5422267…`), and it was then amended under operator decision D15 (Website-Bot #378).
2. `tests/unit/qap-input-spec.test.ts` pins it: the loader accepts it, it has five routes, generation is disabled, and the logo is byte-identical.
3. The only offline end-to-end witness, `npm run e2e:replay:qap` (`fixtures/replay-qap/README.md`), runs exactly this file.
4. The README itself names the alternative as superseded: "The previous QAP spec (cyan, six routes) stays in `examples/quantum-ai-partners/` as the normalizer's regression fixture."

The alternative disagrees materially:
- `examples/quantum-ai-partners/domain_spec.{source,normalized}.yaml` (normalized sha256 `45348bdb…`, source `1156ed80…`) has six different routes (`/services`, `/approach`, `/about`, `/faq`), a cyan palette and a different CTA, and it adds `design_references`.
- `QUANTUM_AI_PARTNERS_FULL_BUILD_BRIEF.md` reports the converged 2026-09-01 build of that six-route spec, at Website-Bot `9a4a156b`, with 20 Gemini images.

13 of the 17 top-level keys that appear in either spec differ. This is raised as a CTO-QUESTION, with the chosen file used meanwhile.

## W2/W3 localized-failure map

Reproduction root: a scratch directory holding a copy of the chosen QAP spec. Requests are built exactly as described; nothing is written to either repository.

| # | Witness | Observed | Command | Located at | Owner |
|---|---|---|---|---|---|
| F1 | W2 | `FileNotFoundError: 'product-topology.yaml'` (uncaught traceback, exit 1) | from the Website-Bot root: `python -m l9_semantic_compiler product-build --output-dir <tmp> --authority-lock <compiler>/semantics.lock.yaml` | Website-Bot declares none of the five product declaration inputs (`product-topology.yaml`, `repository-spec.yaml`, `workflow-spec.yaml`, `semantics.lock.yaml`, `contracts/compiler-core.yaml`; `cli.py:65-73`). Its only mention is `.github/pull_request_template.md:96-99` | Website-Bot domain semantics |
| F2 | W2 | a missing declaration input is an untyped traceback, not an `l9.semantic-compiler.error/*` typed failure | same as F1 | `product/compiler.py:1213` `_normalized` → `engine/loader.py:23` `load_document` (`Path.read_bytes`, no typed wrap) | compiler generic machinery |
| F3 | W2 | `typed_failure: l9.semantic-compiler.error/INVALID_SPEC`, `failing_pass_ref: P0.parsing`, exit 2 | `compile` request whose `semantic_spec.path` is the raw QAP file, with its file sha256 as digest and a `yaml/v1` output | the QAP spec has no `l9.semantic-spec/v1` envelope (`schema`, `id`, `revision`, `body`). Website-Bot's DomainSpec schema exists only as TypeScript: `interface DomainSpec` (`src/pipeline/BuildContext.ts:170`) and `validateDomainSpec` (`src/pipeline/validateDomainSpec.ts:1250`). No machine-readable schema file exists (`schemas/` holds evidence schemas only) | Website-Bot domain semantics |
| F3b | W2 | after enveloping (`schema: l9.semantic-spec/v1`, `id: website-bot.domain-spec/quantumaipartners_com`, `revision: website-bot@25ab07a`, `body: <spec>`, digest = file sha256): exit 0; `out/site.yaml` emitted; a second run is byte-identical | same request against the enveloped file | none: the compiler's generic path consumes the domain semantics. (Pitfall: the digest is the file's sha256, not `canonical.digest` of the document. The latter gives `REVISION_MISMATCH` at P0.) | (no failure) |
| F4 | W3 | `typed_failure: l9.semantic-compiler.error/TARGET_BINDING_MISSING`, `failing_pass_ref: P7.dependency_graph_construction`, message `astro/v1`, exit 2 | enveloped request with output `{path: src/pages/index.astro, binding_chain: [astro/v1], target_ir_contract: l9.target-ir/astro@1}` | `resources/bindings.yaml` holds only yaml/markdown/json/json-schema/markdown-regions bindings. `SUPPORTED_TARGETS` (`passes/lower.py:8-10`) and `render_target_ir` (`passes/render.py:37-74`) render no HTML, Astro, TypeScript or opaque-asset target | compiler generic machinery |
| F5 | W3 | stage 14 refuses: `TARGET_CAPABILITY_INSUFFICIENT` ("target binding applies to ProductKind node") | `node-build --target-binding l9.binding/python-gate-node@1` (W1 test) | the only implementation binding is `l9.binding/python-gate-node@1` (`authority/admitted/.github/binding_catalog.yaml:154`). `compile_node` always lowers through `lower_python_node` (`product/compiler.py:3117`), which refuses any technology other than python/gate-sdk (`passes/python_node.py:409-416`). Admitted ProductKinds are `node` and `dependency` only (`product_kinds.yaml`); no technology entry exists for typescript, astro, html or node.js (`technology_capabilities.yaml:38-150`) | .github org semantics (ProductKind, technology, binding admission), only if the node path is chosen. Not proposed (scope discipline) |
| F6 | W3 | the spec carries no page copy: each route has `purpose`, `components` and `template` only. Copy is SEO-Bot's sealed StructuredContentPackage ("final page prose authority", `src/stages/RedesignContentAuthorityStage.ts:334`). Website-Bot forbids its own LLM for the PageContentContract (`:458-530`), and SEO-Bot generates the copy through DeepSeek | read `routes[0]` of the spec; `fixtures/replay-qap/seo-bot/04-structured-content.json` | the complete QAP website is spec + logo + SEO-Bot content. The content's owner is `Quantum-L9/SEO-Bot`, which is outside this campaign's repository set | Website-Bot domain semantics (which input it declares as authoritative), plus SEO-Bot. CTO-QUESTION |
| F7 | W3 | the logo is binary. The generic compile path carries YAML or JSON semantic specs and renders text targets only | n/a (by construction: `render_target_ir` has no opaque-bytes branch) | `passes/render.py:37-74` | compiler generic machinery (a pinned, digest-checked opaque-asset passthrough), part of the F4 extension |

What already works:
- Website-Bot's own realization of the chosen spec is deterministic under replay (`npm run e2e:replay:qap`: no provider reached, seals verified).
- Website-Bot's deterministic stages need no LLM by inspection: StructuredContentProjection, RedesignSchemaSerializer, SiteAssembler, PlaceholderScan and others.
- That machinery is Website-Bot's own pipeline, not this compiler. It is NOT RUN in this lane; W4 belongs to the auditor.

## Finding F2, specified (compiler-owned; not implemented in this PR)

The CTO directed (CTO ANSWER, SCE-GDR-01) that F2 be specified here as its own small finding and repaired in a separate lane. This docs-only PR does not change it.

| Item | Statement |
|---|---|
| Defect | A missing product declaration input reaches the user as an uncaught Python traceback (`FileNotFoundError`, exit 1) instead of an `l9.semantic-compiler.error/*` typed refusal |
| Path | `product-build` dispatch (`src/l9_semantic_compiler/cli.py:602-611`) calls `compile_product`, which calls `_normalized` (`product/compiler.py:1212-1215`). That calls `load_document` (`engine/loader.py:21-23`), whose `Path.read_bytes()` raises `FileNotFoundError` unwrapped. The `product-build` branch has no `except SemanticCompilerError` (the `compile` branch at `cli.py:547`, for example, has one), so even a typed error would escape it |
| Reproduction | from any directory without `product-topology.yaml`: `python -m l9_semantic_compiler product-build --output-dir <tmp> --authority-lock <compiler>/semantics.lock.yaml` |
| Required behavior | a typed refusal naming the missing input, on stdout through the existing `_refusal` (`cli.py:146`) shape, with a nonzero exit: `typed_failure: l9.semantic-compiler.error/UNRESOLVED_REFERENCE` (existing code, `engine/errors.py:58`; its resolution "supply an exact resolvable semantic reference with current coordinates", `engine/failures.py:14`) and `diagnostics.path` set to the missing file. No new error code |
| Scope | every command that reads the five declaration inputs through `load_document`: `product-build`, `implementation-build`, `node-build`, `repo-contracts`, `birth-closure`, `product-lock` (`cli.py:65-73`, `NODE_INPUT_FILES`). An unreadable file (a permission error or a directory in place of a file) is treated the same way |
| Test | for each of those commands, a missing input gives the typed refusal and exit 2, and writes no artifact; an existing input is unaffected (W8) |
| Owner | compiler generic machinery |

## Smallest generic extension per witness

| Witness | Smallest generic extension it proves necessary | Owner |
|---|---|---|
| W1 | none | — |
| W2 | (a) Website-Bot publishes its DomainSpec as an `l9.semantic-spec/v1` document: an envelope generated from the normalized IR, plus a machine-readable schema for the body. No compiler change: F3b shows the generic path consumes it. (b) Generic: missing declaration inputs become a typed failure (F2) | (a) Website-Bot; (b) compiler |
| W3 | one generic target class in the existing `compile` path: a templated-text binding that renders a declared text template (shape `$select`s over the semantic spec, the mechanism `l9.binding/repository-readme-regions@1` already uses) into a file, plus a digest-pinned opaque-asset passthrough (F7). The templates and site structure stay domain-owned: Website-Bot supplies them as pinned semantic inputs, so no website logic enters the compiler. Alternative needing no compiler extension: the compiler projects the enveloped spec into the JSON/YAML stage inputs Website-Bot's deterministic assembler consumes, and Website-Bot remains the realizer (CTO-QUESTION) | compiler (target class); Website-Bot (templates, envelope) |
| W4 | none by the compiler. The auditor runs the build and browser verification on the W3 output | auditor |
| W5 | none expected. The generic compile path is byte-stable (F3b) and emits receipt and provenance (`engine/receipts.py:10`). The W3 extension must keep byte-stable rendering and include the template and asset digests in provenance | compiler (inside the W3 extension) |
| W6 | none beyond W2/W3. A materially different client (`examples/supplemental-insurance-pros`, `insurance_supplementing`, with source and normalized versions; or `fixtures/wb-factory-07-{editorial,industrial}.yaml`) goes through the same envelope and target, changing only the spec and template inputs | Website-Bot inputs |
| W7 | an unrelated domain exercising the W3 target class: for example a non-website L9 product rendering a text artifact from its own semantic spec through the same templated-text binding | compiler test fixture |
| W8 | none. Guarded by `make test-fast`, `tests/test_sce_gdr_01_baseline.py` and the existing specimen and acceptance tests | — |

Not proposed, by scope discipline:
- a website or static-site ProductKind, a TypeScript or Astro technology or `node` binding in `.github` (F5), a new Node, a new compiler, or a parallel realization pipeline;
- any Website-Bot-specific logic in the compiler core.

## Open questions (CTO)

1. **QAP specification.** Confirm `inputs/quantum_ai_partners/domain_spec.normalized.yaml` (`9a6f6b4d…`) as "the complete supplied QAP website specification", rather than the `examples/quantum-ai-partners/` six-route pair and its full build brief.
2. **Who emits the site files for W3.** Option A: the compiler emits them through a generic templated-text target, with domain-owned templates. Option B: the compiler projects the spec into Website-Bot's deterministic assembler inputs, and Website-Bot emits the files, needing no compiler extension.
3. **Content authority for W3.** The page copy is SEO-Bot's sealed StructuredContentPackage, produced through DeepSeek. May the recorded, sealed package (`fixtures/replay-qap/seo-bot/04-structured-content.json`) stand as a pinned semantic input of the realization? Or must the copy be operator-supplied in the spec? `Quantum-L9/SEO-Bot` is outside this campaign's repository set.

## Verification

- `python -m pytest -q -p no:cacheprovider tests/test_sce_gdr_01_baseline.py tests/test_ci_selection_guard.py tests/test_repo_test_fast_insertion_only.py`: 26 passed.
- Full suite: NOT RUN (CI owns it).
- Website-Bot build, browser and replay: NOT RUN here (W4 belongs to the auditor; W3 is not yet extended).
