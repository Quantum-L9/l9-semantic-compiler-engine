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

Version 0.4.0 introduced the P14 observation mechanism. In 0.6.0 it remains rebound to the assumed-admitted `l9.contract/semantic-compiler-target-observation@1` and `l9.schema/target-observation@1` semantic surface. Callers may supply an exact digest-bound executable observation profile. The admitted implementation mechanism currently supports `filesystem/v1`: after rendering, the compiler rereads the actual emitted artifact bytes, verifies them against the compiled artifact bytes, records exact content digests and observation provenance, mechanically projects JSON and YAML targets back to semantics, and feeds those observed semantics into P15 equivalence.

JSON Schema is not read back as semantics. A schema of `l9.binding/json-schema-2020-12@1` enforces nothing of its source, so it is observed as undecided and its report is `UNRESOLVED`, never a pass. `l9.binding/json-schema-2020-12@2` is a Foundation candidate and is not admitted. `compile` reaches it only with `--pending-admission-gate`, `--candidate-authority-root` and `--candidate-authority-revision` together, compares the keywords the schema enforces with the contract, and labels every result `admitted: false`. See [ADR-0018](docs/adr/0018-enforcing-json-schema.md).

When no observation profile is supplied, P14 uses the WorkflowSpec-authorized structural/projected fallback. Targets without an admitted inverse semantic interpreter, currently Markdown, remain explicitly observed but are excluded from semantic-equivalence claims with a typed blocker. Changing only the observation profile reruns verification without rewriting unchanged artifacts.

## Full self-compilation

Version 0.7.0 removed the bespoke repository-surface templates from the self-host path. The compiler now compiles its own ProductTopology, RepositorySpec, and WorkflowSpec through the generic compiler pipeline, then produces README owned regions, agent instruction surfaces, architecture projection, and ownership projection through explicit compiler-owned bindings declared by `profiles/repository-self-host.yaml`. A second self-host run must reach byte-stable `NO_CHANGE`.

The self-host repository projection uses the same target-observation mechanism as ordinary compilation, including the digest-bound `filesystem/v1` observer for actual emitted repository surfaces. `SELF_HOST_PROOF.yaml` is verification evidence produced by the self-host command and remains generated rather than source authority.

## Adversarial hardening

Version 0.18.0 emits each node's deploy artifacts (ADR-0009): the product-determined `.l9/deployment.yaml`, validated against the pinned l9-deploy `l9.deployment-profile/v2` schema (never `targets`), and a `Dockerfile` that serves the generated `asgi:build_app` composition root through the candidate binding `l9.binding/python-gate-node-image@1`. Values that no input determines stay typed Unknowns, and the file they block is not emitted.

Version 0.17.0 adds per-class conformance (ADR-0008). A node with several conformance classes binds one verified profile coordinate per class in its lock (`product-lock --conformance-root/--conformance-revision`) and declares one fixture-case set per class. The sets are combined deterministically into one conformance closure that records each set and profile digest. Profiles stay `candidate_not_admitted`.

Version 0.16.1 packages the full import closure of the declared conformance driver into the compiled node (harness source itself stays excluded), refusing when a harness-imported product module cannot be included.

Version 0.16.0 adds `birth-closure` (ADR-0007): for every factory birth it emits `birth-requirements.json` (birth class, conformance requirement, profile admission candidates) and, when the product declares `conformance.final_conformance_required: true`, a digest-bound conformance closure (`closure.json`, conformance IR, fixture IR, pytest/v2 suite, node artifact) for the l9-conformance runner, or refuses with every typed gap; it never omits a required closure. Its IR schemas are the v3.40.0 candidates, so closures are `candidate_not_admitted`.

Version 0.15.0 adds `tooling_profile` (`python`, `typescript` or `python+typescript`) to `.l9/repo-contracts.json`, beside `compiled_documents`, derived only from the ProductTopology's declared `distribution.artifact_forms` (ADR-0006), never from file shapes; undeclared or unmapped ecosystems omit it and record a typed Unknown so the factory refuses. State is `python`.

Version 0.14.0 compiles the born node's root documents (ADR-0005, superseding ADR-0004's product-authored AGENTS.md): `node-build` and `repo-contracts` emit `README.md`, `AGENTS.md`, `llm.txt` and `ARCHITECTURE.md` rendered only from compiled facts (identity, kind and archetype, mission, public actions and contracts, ports and adapters, lifecycle and status, the pinned ProductKind's Gate law, make-v1 phases, Core CI ownership, the contract index, conformance classes, what the node does not own). A value the inputs do not determine is rendered `unresolved`, never invented. Declared product prose (a `source_surfaces` entry with `semantic_role: compiled_document_prose`) is carried into one marker-delimited region with its source and digest. `.l9/repo-contracts.json` records `compiled_documents: [{path, sha256}]`; `repo_contracts.check_compiled_documents` and `repo-contracts --check` detect drift without repairing it. `--agents-md` is retired.

Version 0.13.0 makes the birth package also carry the born repository's own contracts, emitted rather than hand-written (ADR-0004, "Emitted repository contracts"): `.l9/architecture.yaml` (`l9.architecture-spec/v1`: the RepositorySpec `repository.id` coordinate, refused when absent, the repository role of the product kind, and the input files the build actually read), `.l9/ownership.yaml` (`l9.ownership-spec/v1`: the RepositorySpec `ownership` lists versus the upstream owners), and the index `.l9/repo-contracts.json` (`l9.repo-contracts/v1`). AGENTS.md stays product-authored: `l9_semantic_compiler.repo_contracts.render_agents_contracts_block` / `apply_agents_contracts_block` render and insert an idempotent, marker-delimited contracts block. The standalone `repo-contracts` command emits the same three contracts plus `AGENTS.md` from the declared product inputs alone, with no implementation stage, so a product whose implementation does not yet resolve still gets them. The binding stays `candidate_not_admitted`.

Version 0.12.0 makes `node-build` emit a birth-ready node package (ADR-0004), under the compiler-local candidate binding `l9.binding/node-birth-package@1` (`candidate_not_admitted`): `Repo.mk` (the four make-v1 leaves), `.l9/ci.json`, a generated ASGI entrypoint `src/<package>/asgi.py:build_app` built from the new optional RepositorySpec `node_runtime` declaration (`l9.node-runtime/v1`), the runtime environment contract `.l9/node-runtime.json`, and the Gate registration manifest `.l9/gate-registration.json`. Every value comes from the RepositorySpec, ProductManifest or ImplementationIR. Anything those do not determine (the l9-deploy deployment profile, an image build contract, the Gate node id) is a typed Unknown in the node manifest, never a placeholder. Core-owned CI files are never emitted.

Version 0.11.0 moves the single admitted canonical authority revision from `Quantum-L9/.github@b085dba0` to `Quantum-L9/.github@dcd9d009` (Semantic Foundation v3.36.0, ADR-033), as the repository owner directed. Every pinned catalog (ProductKind, node and dependency archetypes, AuthorityModel, ProductTopology schema, repository registry, binding catalog, ImplementationIR schema, technology registry) is byte-identical at both revisions, so no compiled meaning changes. The compiler still admits exactly one revision: a derived product lock must now name `dcd9d009`, and `b085dba0` is refused with `REVISION_MISMATCH`.

Version 0.10.0 marks the source-class dispatch payload-validation protocol (`l9.payload-validation/source-class-dispatch@1`): a profile that declares `payload_validation` has its output schema resolved from the verified profile and the verified source class, through a registered `l9.source-class-payload-schema/v1` document, never from a field of the projected payload. Profiles that do not declare it keep the 0.9.3 behaviour unchanged. The release also carries the schema grammar candidate builder for any source-namespaced profile pair.

Version 0.9.3 is the PR-audit remediation release built on the GAR architecture repair that makes this repository explicitly the installable Semantic Compiler core rather than the deployable node body. ProductTopology is now a Dependency using `l9.dependency-archetype/semantic-subsystem@1`; Gate, TransportPacket, constellation runtime, health/readiness, and runtime budget/deadline policy are downstream responsibilities. ProductManifest now proves the exact bound ProductTopology schema/revision/digest plus a machine-consumable local core-contract catalog and repository boundary instead of resolving by placeholder checks. SemanticRegistry duplicate identities fail closed, P5 semantic transforms require exact P2-resolved Semantic Algebra and Domain Calculus authority, resumable binding currentness includes exact binding definitions, and product/self-host generated evidence uses atomic replace-if-changed writes.

Prior compilation receipts are digest-validated and subject-bound before they can influence incremental currentness. Duplicate output paths and artifact identities fail closed. A target binding whose declared source IR does not match the actual SemanticIR is rejected at P9. Compiler-owned Markdown regions reject malformed or duplicate boundary markers rather than guessing which region to mutate. Canonical compilation receipts now include exact ref+digest bindings for concrete target bindings, requested output contracts, and target-observation profiles where applicable.

`node-build --birth-ready` (ADR-0010) is the strict mode of the same command. Without the flag nothing changes: a product that declares no `node_runtime` still compiles to a partial package plus a typed Unknown. With it the command proves the written package byte-for-byte, refuses any artifact missing a canonically applicable runtime, packaging, registration, contract or conformance obligation -- naming the obligation -- and, when it accepts, binds the closure of that same artifact, requiring both manifests to share one digest. The coordinates this compiler must never fabricate (`node_id`, `internal_url`, and the `deployment` family of the l9-deploy deployment profile: `deployment`, `deployment.<field>`, `deployment.environment.<NAME>`) are reported, not refused. `--source-root` resolves the five declaration inputs under one bounded source root, and `--target-binding` is optional only when the pinned catalog declares exactly one applicable binding.

## Reference integrity

Canonical `Quantum-L9/.github` ledgers refer to one another with the form `<ledger>.yaml#a.b.c` (for example `strategic_cognition_model.yaml#concepts.strategy`). P2 validates every such reference declared by the compilation subject or by any P2-resolved semantic input, after the exact identity, revision, digest, and semantic owner of every dependency are frozen. The only interpretation applied is the one the canonical validator applies at the pinned authority revision: the text before `#` names a ledger file, and the text after `#` is a dotted path of mapping keys inside that ledger. A reference resolves only when exactly one bound dependency self-declares that file as its `canonical_source.artifact`, that source is canonical and its `authority.owner` matches the resolved semantic owner, the anchor descends existing keys to a non-null value, and no `owned_here` claim transfers ownership of a concept defined in another ledger. A holder that is itself a canonical ledger must likewise agree with its own coordinate's owner; ordinary dependencies and the subject are not required to carry the ledger shape. Discovery is limited to declared reference fields: a `*_ref` key whose value contains `.yaml#` is a declared reference, and a malformed one is an unsupported form rather than prose, while a string under any other key is literal content and is never interpreted. Unregistered sources, missing or null concepts, ambiguous bindings, owner disagreement, unsupported reference forms, and ownership transfer fail closed at P2 with typed diagnostics.

The check is structural. It proves that a reference lands on an exact digest-bound source; it never claims that the referenced natural-language definition is complete, non-circular, or semantically correct. The carried specimen under `tests/specimens/github-semantics-1a62544e/` is digest-bound evidence from `.github@1a62544e`, not semantic authority.

## Real-consumer compilation path

The l9-state specimen under `tests/specimens/l9-state/` is also driven through the public `compile` command: the consumer's RepositorySpec is the subject, its ProductTopology and WorkflowSpec are exact semantic inputs, and the ProductManifest and the compilation receipt are bound to each other only through those digests. A request entry's `path` locates a source for the registry and is transport, never semantics: only the exact coordinates (ref, revision, digest, semantic owner) enter the SemanticIR, so rendered artifacts, observed semantics, and receipts are independent of checkout location. The compiler's own repository projection bindings select from `l9.semantic-compiler` and fail closed at P9 on any other product; a consumer that declares no projection receives raw target lowering only.

## Canonical projection and composition

`project` compiles an admitted `Quantum-L9/.github` projection profile into `l9.projection-artifact/v1` artifacts, and `compose` combines verified projection artifacts under an admitted composition profile into an `l9.composed-projection/v1` view. The request names one exact authority commit and pins the profile digest and every declared source digest. All canonical bytes are read from that commit's git object store (stdlib reader, every object checked against its SHA-1), never from a working tree. What the compiler consumes is named by the authority itself: the generic compiler manifest, the compiler contract, the source registry, the profile catalogs, the engine contracts, the selector model and the artifact schemas. A projection artifact carries exactly one source coordinate, so a profile declaring several source classes yields one artifact per source, and a consumer's multi-source view is their composition.

Selection is record-preserving under the existing `l9.selector/v1` grammar: each selected collection item remains one source record carrying exactly the selected fields it holds, in source order. Absent fields are never invented, and a missing required result fails closed. Composition re-verifies every component against the authority, which covers envelope schema, digest, source and profile currentness, and independent re-selection. Mappings deep-merge only where disjoint; a scalar collision at one path conflicts even when the values are equal; and identity-bearing records must be canonically equivalent. Every emitted file is read back, verified, and bound in an `l9.compiler-receipt/v1` receipt that is validated against the canonical receipt schema. The receipt `result` is `pass` only when every applicable criterion passed. Criteria the engine cannot evaluate mechanically, such as an output schema no artifact schema defines or a declared `forbidden` category, are listed as unresolved and yield `unknown`. The CLI exits 0 for a complete PASS, 3 for produced-but-not-PASS, and 2 for a typed failure. The specimen under `tests/specimens/github-semantics-f9993ed1/` is digest-bound evidence from `.github@f9993ed1`, not semantic authority.

## Experimental schema-synthesis diagnostic

`schema-synthesis-diagnose` inspects a versioned projection profile and its namespaced composition profile at a specified authority Git revision. It reports selector coverage, observed source and profile digests, and observations from the existing payload-schema interpreter. It does not synthesize, emit, register, or admit schemas, perform producer qualification, or run the composition verifier. It always reports `unknown` and exits 3 when the diagnostic completes; typed failures exit 2.

```bash
l9-semantic-compiler schema-synthesis-diagnose \
  --authority-root /path/to/authority-checkout \
  --authority-revision "$AUTHORITY_COMMIT" \
  --repository Quantum-L9/.github \
  --profile "$PROJECTION_PROFILE" \
  --composition-profile "$COMPOSITION_PROFILE" \
  --compiler-revision "$COMPILER_COMMIT"
```

The authority revision anchors Git objects, but repository identity and compiler revision are caller-asserted; source and profile digests are observed rather than checked against independently supplied pins. No claim of external admission follows. An interpreter reporting no violations for observed instances does not establish schema equivalence or enforcement of every schema keyword. The report leaves governing synthesis, field-grammar binding, source dispatch, forbidden criteria, and composition conflicts unresolved.

The in-memory `experimental.grammar_projection` compatibility import exercises a **synthetic, caller-supplied** field grammar; the promoted selector-backed implementation now lives in `engine.schema_grammar_projection` and is also used by the separate candidate operation below. The experiment itself has no CLI or authority binding and cannot generate, register, or validate production schemas. Its descriptors do not prove exact selection, qualification, or admission; the legacy interpreter does not support all their types. Missing grammar, unsupported operators, unprovable transformations, and unsafe input trees fail closed. Neither the experiment nor the candidate operation is an approved governed synthesis operation.

## Candidate schema synthesis

`schema-synthesize REQUEST` is a separate, implemented **noncanonical, non-admitted candidate** operation. With complete independently pinned inputs it produces a source-dispatched projection schema candidate, a namespaced composition schema candidate, and provenance; it reuses the existing selector semantics and preserves source order, masks, filters, optional fields, and absence. Unsupported or missing grammar is `unknown`, not a permissive schema. It does not change `project`, `compose`, the v1 interpreter, admitted profiles, or source authority, and does not register schemas. Candidate success is not governance approval, producer qualification, consumer acceptance, or release admission.

`REQUEST` is a UTF-8 JSON or YAML mapping with **exactly** these required top-level keys; nested mappings also require their specified keys and no others:

- `mode`: `candidate`.
- `authority`: `root`, `repository`, `revision`; the root locates the local authority Git object store and the revision is a full lowercase 40-hex commit.
- `projection_profile` and `composition_profile`: each has `ref` and `digest`, independently pinned to the canonical profile-record JSON digest.
- `selector_model`: independently pinned `ref`, repository-relative `path`, and raw-blob `digest`. In addition to matching the authority blob, its digest must match the implementation's supported fingerprint, which currently covers only exact known bytes; a new pin alone does not establish compatibility.
- `source_order`: the nonempty ordered list of source classes exactly as declared by the projection profile. This separate pin matters because profile-record canonicalization sorts mapping keys.
- `sources`: one entry per declared source class, each with `source_class`, `ref`, repository-relative `path`, `revision`, and raw-blob `digest`. Each source revision must equal the authority revision.
- `governance`: `root`, `repository`, `revision`, `operation`, `dialect`, `bindings`, and `grammars`. Each of `operation`, `dialect`, and `bindings` has `ref`, repository-relative `path`, `owner`, and raw-blob `digest` at the governance revision. Each entry in `grammars` additionally supplies its own independently pinned `revision`, which need not equal the governance revision, in the same Git object store. Bindings and grammar documents must match the source coordinates and cover every selected selector.
- `compiler`: caller-asserted `repository`, `revision`, and `executable_digest`.

Refs are versioned identifiers, not secrets or authentication tokens; do not put credentials in request fields. SHA-256 pins use `sha256:` plus lowercase hex. Git object bytes and supplied pins are checked, but repository and owner identities, declared candidate status, and compiler identity are not externally authenticated. An independently pinned commit can support replay of those bytes; it does not prove the commit is current or fresh.

For an already prepared request and a caller-chosen candidate path **outside the worktree**, the command shapes are:

```bash
if l9-semantic-compiler schema-synthesize "$REQUEST" > "$CANDIDATE"; then
  l9-semantic-compiler schema-candidate-check "$CANDIDATE"
fi
```

The commands write JSON to stdout; redirection is the caller's choice. Synthesis exits 0 for a completed candidate, 3 for an unresolved or unsupported input, and 2 for a typed failure; an unexpected internal error is reported as a typed `INTERNAL_FAILURE` with exit 2, never a traceback. On failure the JSON is an error, not a candidate pair, and no partial schemas are emitted. The checker verifies candidate-pair structure and its self-reported digest consistency, **not authenticity**: a modified candidate and recomputed manifest can agree. It does not reverify input pins, authenticate provenance claims, or establish admission or consumer qualification.

The corresponding Python API is the single entry point `passes.schema_candidate_synthesis.synthesize_candidate(request)`, with `candidate_bytes(result)` and `verify_candidate_pair(result)`, under `l9_semantic_compiler`. `synthesize_candidate` resolves the request and checks every input pin itself in the same call; it accepts no pre-resolved input, and the assembler that consumes resolved data is private. `passes.schema_synthesis_binding.resolve_candidate_inputs(request)` remains available as a read-only resolver, but its output is not an input to synthesis. Python callers parsing a request must reject duplicate keys themselves. The standalone `passes.schema_candidate_v2.validate_candidate_projection` and `validate_candidate_composition` check candidate conformance only; projection dispatch requires separately supplied, externally verified envelope `source_class` and `source_ref`, not an identity inferred from the payload. Whole-document `$` selections and payload `schema` fields remain data.

`candidate_bytes` emits sorted-key canonical JSON as UTF-8 followed by one newline. The manifest hashes those exact bytes separately for `projection_schema`, `composition_schema`, and `provenance`, not the manifest recursively; provenance includes input coordinates, selected-payload digests and constraint-level traces. Profile-record and selected-payload digests instead use canonical JSON without a newline. Identical pinned logical inputs yield identical candidate bytes, but their hashes are not signatures.

The CLI request and checker input are limited to 2,000,000 bytes and reject duplicate or non-string mapping keys, YAML aliases and merges. Authority and governance document preflight has a 4 MiB document limit and additional depth, event, node, and alias-expansion bounds; candidate validation also has traversal and work budgets. Git-object decompression happens upstream of tree and document size checks, so those limits do not bound decompression of an untrusted object store.

**Rollout remains blocked.** In a real legacy-binary probe, a mutated canonical-looking v2-like descriptor with a v1 schema marker was resolved by the old producer, which returned PASS despite a missing v2-like required field. The old consumer reported only non-authoritative candidate-mode verification (exit 5), not admission or v2 validation. A separately reviewed boundary and real old-producer/consumer fail-closed replay, including masquerades, are required before integration or registration. Real owner-reviewed governance and field grammars remain unavailable, so this candidate operation does not generate the 18 campaign schema artifacts; normative constraints need owner-reviewed grammars; `schema-derive` only reports observations and the grammars that are missing. Exact selection, forbidden criteria, identity conflicts, source coverage, real independent consumer replay, and admission remain separate checks; none is inferred from candidate success.
## Payload-schema observation, dispatch and dialect capabilities

Normative payload-schema constraints come only from a governing grammar, through `schema-synthesize` (see Candidate schema synthesis). Every emitted `required`, `const`, `enum` and `min_items` there carries a constraint trace to its grammar coordinate, and a grammar that does not cover a selected field is `unknown`.

`schema-derive` never emits a schema. It reports what the payloads a profile pair selects at an exact authority revision look like, and what governing input would be needed:

```bash
l9-semantic-compiler schema-derive \
  --authority-root /path/to/authority-checkout \
  --revision "$AUTHORITY_COMMIT" \
  --repository Quantum-L9/.github \
  --profile l9.projection/<name>@1 \
  --composition-profile l9.compose/<name>@1 \
  [--observations-out /path/outside/the/worktree/observations.json]
```

The report holds observed structural facts only, marked `normative: false`: the JSON kinds per field path, occurrences, observed array lengths and distinct scalar counts. Observations never become constraints: identical values do not become `const`, observed ids do not become an `enum`, universal presence does not become `required`, and observed counts do not become `min_items`. The command exits 3 (`unknown`) and lists, per source class and selected field path, the governing source-field grammar that was not supplied. It never overwrites a file.

`passes.schema_candidate_dispatch` validates v1 projection and composed artifacts against a candidate pair by envelope identity, never by payload fields. `validate_projection_artifact(pair, artifact)` checks:

- the pair's structure and digests;
- the exact envelope schema, with its digest recomputed;
- the pinned profile ref and digest;
- exactly one pinned source by ref and raw-blob digest, which names the source class whose shape alone validates the payload.

A whole-document `$` selection therefore keeps the source's own `schema` field as data. Sources sharing a field name keep separate shapes. `validate_composed_artifact(pair, composed)` additionally requires every pinned source exactly once and exactly the pinned namespaces.

`passes.schema_capabilities` holds machine-tested capability matrices:

- **v1 (`l9.schema-definition/v1`):** the historical interpreter, unchanged. It silently ignores `min_items` and `items` on `string_list`, `additional_properties`, `required` on non-objects, unknown keywords, and null values of non-required properties. It rejects every value of type `integer` or `number`.
- **Candidate v2:** the strict successor. Every supported keyword is enforced, and unknown keywords or unsupported combinations fail closed.

`v1_unenforced_constraints(descriptor)` lists what a v1 descriptor declares but v1 would not enforce. The successor stays candidate-only: it is not registered, and it does not change v1 interpretation.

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
