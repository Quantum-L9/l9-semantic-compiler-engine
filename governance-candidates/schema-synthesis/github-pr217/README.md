# Candidate source-field grammars for `.github#217`

**Status: candidate, owner review pending. Not canonical, not admitted, not registered.**
Nothing here is semantic authority. It is the governance input that `schema-synthesize`
requires, drafted so the compiler can be run against the `.github#217` head.

## What this targets

| Item | Value |
|---|---|
| Authority | `Quantum-L9/.github` @ `9488d8f31a5ddbde8f1d3c3aaf57d17f21f62b88` (`main` after #217 squash-merged; source bytes identical to the PR head `c21a6cda`; v3.29.0 release record still reads additive successor candidate) |
| Projection profile | `l9.projection/architecture-intelligence@1` |
| Composition profile | `l9.compose/architecture-intelligence@1` (namespaced, `composes` exactly that projection) |
| Output schemas | `l9.projection.architecture-intelligence/v1`, `l9.composed-projection.architecture-intelligence/v1` |
| Sources | 24 source classes, one grammar each |

### Why this pair

#217 changes three canonical sources: `binding_catalog.yaml`, `product_manifest.schema.yaml`,
`product_topology.schema.yaml`. `schema-synthesize` needs a composition profile with
source-class namespace placement that composes exactly the projection. Of every projection
profile that selects any of those three sources, only `architecture-intelligence@1` has one.

The profiles that consume #217's main contribution, the `l9.binding/python-gate-node@1`
target binding (`stage-implementation@1` selects `$.bindings[?(@.class=="target")]`,
`stage-target-artifacts@1` likewise), have **no composition profile at all**. Their
`l9.projection.stage.*` schemas cannot be synthesized until `.github` admits a
`l9.compose/stage-implementation@1` / `stage-target-artifacts@1` pair. That is an authority
change, out of scope here.

What `architecture-intelligence@1` sees of #217: `product_manifest.$.properties.interfaces`,
`.effects`, and the new `semantic_rules` entries on both schemas. `entry_shapes` and
`implementation_source_coordinate` are top-level keys it does not select.

## Two layers per grammar

| Layer | Content | Basis |
|---|---|---|
| Structural | `type`, `fields`, `items` only | Scaffolded by `build_candidate.py` from the pinned source bytes. Carries no normative constraint, is not independent evidence, and trivially admits the bytes it came from. |
| Normative | `required`, `const` | Only the entries in `OVERLAY` in `build_candidate.py`, each citing canonical text. Recorded per grammar in `grammar-draft-report.yaml`. |

No `required`, `const`, `enum` or `min_items` is inferred from observed values.
`additional_properties` is left unset (open). An empty list is drafted as `string_list`
unless a sibling occurrence shows a typed list; owner review must confirm each.

The only normative layer is #217's, on `product_manifest`:

- `$.properties` requires `interfaces` and `effects`;
- `$.properties.interfaces.type` and `$.properties.effects.type` are `const: object`.

Source: ADR-026 and `semantics/product_manifest.schema.yaml` at the authority revision.
Everything else an owner wants enforced (identity consts, required keys, enums) is review work.

## Result: 22 of 24 sources resolve; the pair does not synthesize yet

Each grammar was checked with the compiler's own kernel
(`engine.schema_grammar_projection.project_selected_grammar` over the alias-unshared source,
the same call the resolver makes). 22 pass. Two blockers remain, and neither is a grammar
defect:

| # | Source | Blocker | Owner of the fix |
|---|---|---|---|
| B1 | `architecture_patterns` | `$.patterns[4].structure.edges[*].to` (`l9.pattern/reference-model-conformance@1`) is a string in two edges and a list in one. The closed candidate algebra has no union, so no grammar can describe it. **No grammar is drafted for this source.** Present on `.github` `main`; #217 did not introduce it. | `.github` (normalize the data: one `to` kind) or the candidate dialect (admit a union operator) |
| B2 | `vocabulary` | The candidate projection kernel reserves `4·(nodes·(1+steps+len(selector))+bytes)` work per selector before evaluating. 45 selectors over 2,419 nodes / 54,867 bytes reserve 21,342,120 against `PROJECTION_MAX_WORK = 12,000,000` (1.78×). Fails `work_limit_exceeded` at `$` whatever the grammar says. | Compiler (`engine/schema_grammar_projection.py` reservation or limit) — a deliberate DoS bound, so a reviewed change, not a silent raise |

The end-to-end `schema-synthesize` run is recorded in `RUN.md`.

## Files

| Path | Role |
|---|---|
| `build_candidate.py` | Drafts grammars (phase `grammars`), the operation/dialect/binding catalog (phase `catalog`), and the pinned request (phase `request`) |
| `grammars/<source_class>.yaml` | 23 source-field grammar candidates (`architecture_patterns` absent, B1) |
| `grammar-draft-report.yaml` | Written grammars with digests and their normative overlay; the inexpressible path |
| `operation.yaml`, `dialect.yaml`, `bindings.yaml` | Governance candidates pinned to the grammar commit |
| `RUN.md` | The compiler run, its exit code and result |

## Reproduce

Two commits are required, because the binding catalog pins the grammars' own commit and the
request pins the catalog's commit.

```bash
AUTH=/path/to/.github clone containing 9488d8f   # main after #217 merged
python governance-candidates/schema-synthesis/github-pr217/build_candidate.py grammars --authority-root "$AUTH"
# commit -> G1
python governance-candidates/schema-synthesis/github-pr217/build_candidate.py catalog --authority-root "$AUTH" --grammar-revision "$G1"
# commit -> G2
python governance-candidates/schema-synthesis/github-pr217/build_candidate.py request \
  --authority-root "$AUTH" --governance-root "$PWD" --governance-revision "$G2" \
  --compiler-revision "$(git rev-parse HEAD)" --compiler-executable-digest "sha256:<digest>" \
  --output /outside/the/worktree/request.yaml
l9-semantic-compiler schema-synthesize /outside/the/worktree/request.yaml > /outside/the/worktree/candidate.json
```

The request carries local filesystem roots, so it is generated, not committed.

## Not established

Owner approval of any grammar; independence of the structural layer from the bytes it
describes; schemas for the Stage 14/15 profiles; compatibility with legacy producers and
consumers; admission. Candidate success, when it comes, is none of these.
