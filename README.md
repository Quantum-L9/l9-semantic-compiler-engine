# l9-semantic-compiler

Executable deterministic Semantic Compiler core governed by the repository's three root contracts plus its local core-contract catalog:

- `product-topology.yaml`
- `repository-spec.yaml`
- `workflow-spec.yaml`
- `contracts/compiler-core.yaml`

The canonical path implements the workflow declared by `workflow-spec.yaml`: parsing, contract validation, exact dependency resolution, type/dimension checking, canonical normalization, admitted calculus expansion, Semantic IR construction, dependency-graph construction, explicit Target Binding composition, TargetIR lowering, ArtifactPlan construction, deterministic rendering, structural validation, independent reference interpretation, semantic-equivalence evaluation, and receipt/provenance emission.

No LLM is used by the compiler. Unknowns remain explicit. Compilation does not grant admission, deployment, merge, promotion, or conformance authority.

## Incremental compilation

The compiler implements dependency-aware incremental invalidation. P2 resolves the exact recursive semantic dependency set once; P7 builds the dependency graph from that frozen set; P10.5 compares exact semantic-input coordinates and per-output binding fingerprints against the prior canonical compilation receipt. A changed semantic dependency invalidates the subject output set, while a changed binding invalidates only outputs that consume that binding chain. Missing or stale outputs are repaired individually, and byte-identical outputs are not rewritten.

## Resumable compilation and admitted stage reuse

Version 0.6.0 carries forward the 0.5.1 recovery substrate and binds it to the assumed-admitted Semantic Compiler foundation carried under `authority/admitted/semantic-compiler-foundation/`. The governing coordinates are `l9.contract/semantic-compiler-resumable-stage@1`, `l9.receipt/compiler-stage@1`, and `l9.schema/compiler-stage-receipt@1`.

With `resume_profile.mode: record_only`, completed stages are persisted as immutable content-addressed checkpoints. From P2 onward they carry compiler-stage receipts binding the exact subject, workflow stage, stage input digest, compilation profile, dependency-closure digest, compiler identity/version, authority revision, output digest, and predecessor receipt. The checkpoint store remains derived evidence and never grants authority.

With `resume_profile.mode: reuse`, P0-P2 always execute to re-establish invocation validity and the exact dependency closure. P3-P10 may then be reused only when the admitted currentness predicate matches exactly and the checkpoint payload reproduces the receipted output digest. P10.5 and P11-P16 always execute because they depend on current output state, effects, validation, target observation, equivalence, or final receipt emission. Material coordinate changes fail reuse closed and create successor stage evidence without mutating history.

The authority bundle in this repository is an explicit build assumption requested by the operator. `semantics.lock.yaml` records its `.github` baseline and bundle digest; it is not represented as a Git commit that does not exist.


## Product closure

Version 0.6.0 closes the ProductManifest semantic gate. The executable compiler conformance profile is bound to `l9.semantic-compiler.conformance/compiler-core@1` through a pinned `Quantum-L9/l9-assurance` profile at revision `56b72844151a1c75cb01fc5cfd85c85690e57ae6`. The profile binding is carried under `authority/admitted/l9-assurance/` as an explicit assumed-admitted dependency and does not claim a remote repository mutation.

The compiler core's execution-state boundary is `l9.semantic-compiler.state-boundary/consumer-local@1`: stage checkpoints, attempt journals, and recovery evidence remain consumer-local derived execution state and carry no semantic authority. A downstream node body may bind shared State explicitly, but that integration is outside this dependency core.

Repository-owned compiler ledgers are canonicalized under `.l9/compiler/`. Resumable stage objects and attempt journals default to `.l9/compiler/stages/` when resumability is enabled without an explicit `store_root`. `.l9/` remains generated and gitignored.

## Typed failure outcomes

Version 0.3.0 added the WorkflowSpec failure surface without weakening the strict compiler API. `SemanticCompiler.compile()` remains fail-fast and raises typed `SemanticCompilerError` subclasses. `SemanticCompiler.compile_outcome()` returns either a successful `CompilationResult` or a machine-readable `CompilationFailure` with the declared error ref, failing pass, exact subject coordinates, diagnostic coordinates, required resolution for blocked results, completed pass evidence, and a first-divergence report where semantic comparison can localize one.

CLI compilation uses the outcome API and returns exit code `2` for blocked or failed compilation while emitting the typed failure object as YAML. No success receipt is emitted on a failed or blocked compilation.

## Target observation and runtime equivalence

Version 0.4.0 introduced the P14 observation mechanism. In 0.6.0 it remains rebound to the assumed-admitted `l9.contract/semantic-compiler-target-observation@1` and `l9.schema/target-observation@1` semantic surface. Callers may supply an exact digest-bound executable observation profile. The admitted implementation mechanism currently supports `filesystem/v1`: after rendering, the compiler rereads the actual emitted artifact bytes, verifies them against the compiled artifact bytes, records exact content digests and observation provenance, mechanically projects JSON, YAML, and JSON-Schema targets back to semantics, and feeds those observed semantics into P15 equivalence.

When no observation profile is supplied, P14 uses the WorkflowSpec-authorized structural/projected fallback. Targets without an admitted inverse semantic interpreter, currently Markdown, remain explicitly observed but are excluded from semantic-equivalence claims with a typed blocker. Changing only the observation profile reruns verification without rewriting unchanged artifacts.

## Full self-compilation

Version 0.7.0 removed the bespoke repository-surface templates from the self-host path. The compiler now compiles its own ProductTopology, RepositorySpec, and WorkflowSpec through the generic compiler pipeline, then produces README owned regions, agent instruction surfaces, architecture projection, and ownership projection through explicit compiler-owned bindings declared by `profiles/repository-self-host.yaml`. A second self-host run must reach byte-stable `NO_CHANGE`.

The self-host repository projection uses the same target-observation mechanism as ordinary compilation, including the digest-bound `filesystem/v1` observer for actual emitted repository surfaces. `SELF_HOST_PROOF.yaml` is verification evidence produced by the self-host command and remains generated rather than source authority.

## Adversarial hardening

Version 0.9.3 is the PR-audit remediation release built on the GAR architecture repair that makes this repository explicitly the installable Semantic Compiler core rather than the deployable node body. ProductTopology is now a Dependency using `l9.dependency-archetype/semantic-subsystem@1`; Gate, TransportPacket, constellation runtime, health/readiness, and runtime budget/deadline policy are downstream responsibilities. ProductManifest now proves the exact bound ProductTopology schema/revision/digest plus a machine-consumable local core-contract catalog and repository boundary instead of resolving by placeholder checks. SemanticRegistry duplicate identities fail closed, P5 semantic transforms require exact P2-resolved Semantic Algebra and Domain Calculus authority, resumable binding currentness includes exact binding definitions, and product/self-host generated evidence uses atomic replace-if-changed writes.

Prior compilation receipts are digest-validated and subject-bound before they can influence incremental currentness. Duplicate output paths and artifact identities fail closed. A target binding whose declared source IR does not match the actual SemanticIR is rejected at P9. Compiler-owned Markdown regions reject malformed or duplicate boundary markers rather than guessing which region to mutate. Canonical compilation receipts now include exact ref+digest bindings for concrete target bindings, requested output contracts, and target-observation profiles where applicable.

## Reference integrity

Canonical `Quantum-L9/.github` ledgers refer to one another with the form `<ledger>.yaml#a.b.c` (for example `strategic_cognition_model.yaml#concepts.strategy`). P2 validates every such reference declared by the compilation subject or by any P2-resolved semantic input, after the exact identity, revision, digest, and semantic owner of every dependency are frozen. The only interpretation applied is the one the canonical validator applies at the pinned authority revision: the text before `#` names a ledger file, and the text after `#` is a dotted path of mapping keys inside that ledger. A reference resolves only when exactly one bound dependency self-declares that file as its `canonical_source.artifact`, that source is canonical and its `authority.owner` matches the resolved semantic owner, the anchor descends existing keys to a non-null value, and no `owned_here` claim transfers ownership of a concept defined in another ledger. A holder that is itself a canonical ledger must likewise agree with its own coordinate's owner; ordinary dependencies and the subject are not required to carry the ledger shape. Discovery is limited to declared reference fields: a `*_ref` key whose value contains `.yaml#` is a declared reference, and a malformed one is an unsupported form rather than prose, while a string under any other key is literal content and is never interpreted. Unregistered sources, missing or null concepts, ambiguous bindings, owner disagreement, unsupported reference forms, and ownership transfer fail closed at P2 with typed diagnostics.

The check is structural. It proves that a reference lands on an exact digest-bound source; it never claims that the referenced natural-language definition is complete, non-circular, or semantically correct. The carried specimen under `tests/specimens/github-semantics-1a62544e/` is digest-bound evidence from `.github@1a62544e`, not semantic authority.

## Real-consumer compilation path

The l9-state specimen under `tests/specimens/l9-state/` is also driven through the public `compile` command: the consumer's RepositorySpec is the subject, its ProductTopology and WorkflowSpec are exact semantic inputs, and the ProductManifest and the compilation receipt are bound to each other only through those digests. A request entry's `path` locates a source for the registry and is transport, never semantics: only the exact coordinates (ref, revision, digest, semantic owner) enter the SemanticIR, so rendered artifacts, observed semantics, and receipts are independent of checkout location. The compiler's own repository projection bindings select from `l9.semantic-compiler` and fail closed at P9 on any other product; a consumer that declares no projection receives raw target lowering only.

`project` executes one source class of a canonical `Quantum-L9/.github` projection profile under `semantics/projection_engine_contract.yaml` (`l9.compiler/projection-engine@1`). It is a producer only: it reads an authority checkout, emits an `l9.projection-artifact/v1` and an `l9.compiler-receipt/v1` (operation `projection`), and has no knowledge of who consumes them. Validating, publishing, distributing and binding those artifacts are separate steps that do not run the compiler.

It resolves the source through `canonical_sources.yaml` and the profile catalog's `source_classes`, and resolves artifact schemas through `generic_compiler_manifest.yaml`. It digests the source as raw bytes and the profile entry as canonical JSON (sorted keys, compact separators, UTF-8), then executes the declared selector with the core selector engine.

The contract lists the canonical source digest and the projection profile digest as required inputs, so `--expect-source-digest` and `--expect-profile-digest` are mandatory. Pin them from an independent record, never from a run of the command being checked. A run that lacks either pin is refused before anything is read or written.

It fails closed on:

- a missing digest pin, or a pin that does not match;
- a missing profile or source class;
- a source without projection permission;
- a schema identity mismatch;
- an empty selection;
- a multi-selector class, since upstream declares no payload shape for one;
- non-JSON content;
- an existing output whose bytes differ.

The pair is written to `<output-dir>/<source-class>/<receipt-digest-hex>/projection.json` and `receipt.json`. Both files are written with the immutable-publish primitive used for stage checkpoints, and the receipt is written last. A receipt therefore exists only next to the artifact it binds, an interrupted run leaves no receipt, and a published pair is never overwritten.

The receipt records `--authority-revision` as a caller assertion, because the core never shells out. Its digests are unkeyed: they bind content, not producer authenticity.

```bash
python -m l9_semantic_compiler project --authority-root <.github checkout> \
  --profile <projection profile ref> --source-class <source class> \
  --output-dir build/projection --authority-revision <asserted .github revision> \
  --expect-source-digest <pinned source digest> --expect-profile-digest <pinned profile digest>
```

## Install and run

From a clean checkout, install the package before invoking the module or CLI:

```bash
python -m pip install -e '.[dev]'
python -m l9_semantic_compiler validate-seeds
python -m l9_semantic_compiler product-build
python -m l9_semantic_compiler self-host
pytest -q
```

<!-- L9:BEGIN identity -->
- **Archetype**: l9.dependency-archetype/semantic-subsystem@1
- **Kind**: dependency
- **Product**: l9.semantic-compiler
<!-- L9:END identity -->

<!-- L9:BEGIN mission -->
Provide one deterministic installable L9 semantic-compilation core that transforms approved semantic specifications and exact revision-bound semantic inputs through canonical IR, explicit target bindings, deterministic lowering, rendering, validation, and provenance-bound receipts inside a consuming product runtime.
<!-- L9:END mission -->

<!-- L9:BEGIN architecture_summary -->
- l9.pattern/dependency-package@1
- l9.pattern/reference-model-conformance@1
- l9.pattern/incremental-semantic-recompilation@1
<!-- L9:END architecture_summary -->

<!-- L9:BEGIN capabilities -->
- l9.capability/semantic-compilation
<!-- L9:END capabilities -->

<!-- L9:BEGIN status -->
# material_unknowns
- **product**: []
- **repository**: []
- **workflow**: []
# self_host_inputs
- product-topology.yaml
- repository-spec.yaml
- workflow-spec.yaml
<!-- L9:END status -->
## Repository layout

```text
l9-semantic-compiler/
├── product-topology.yaml
├── repository-spec.yaml
├── workflow-spec.yaml
├── semantics.lock.yaml
├── authority/
│   ├── admitted/semantic-compiler-foundation/
│   ├── admitted/l9-assurance/
│   └── resolutions/
├── contracts/
│   └── compiler-core.yaml
├── pyproject.toml
├── README.md
├── AGENTS.md
├── CLAUDE.md
├── examples/
├── src/
│   └── l9_semantic_compiler/
│       ├── compiler.py
│       ├── cli.py
│       ├── engine/
│       ├── ir/
│       ├── passes/
│       ├── product/
│       ├── selfhost/
│       └── resources/
└── tests/
```

`build/`, `.l9/`, and `SELF_HOST_PROOF.yaml` are generated by execution/self-hosting and are intentionally not shipped as source.
