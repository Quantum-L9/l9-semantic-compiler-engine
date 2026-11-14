# ADR-0005: Compiled node documentation (README.md, AGENTS.md, llm.txt, ARCHITECTURE.md)

## Status

Proposed (candidate). Source: campaign lane K1 (operator decision, 2026-11-14: "A born node must be
complete and ready to deploy. Its `README.md`, `AGENTS.md`, `llm.txt` and `ARCHITECTURE.md` are
COMPILED by this engine from the node's semantic inputs … not hand-written, and not copied from the
template").

Supersedes in part: [ADR-0004](0004-birth-ready-node-package.md), section "Emitted repository
contracts (0.13.0)", the design decision "AGENTS.md is product-authored prose, so no AGENTS.md
(whole or fragment) is emitted", and the standalone `repo-contracts` behavior of writing
`<dir>/AGENTS.md` by applying the contracts block to `--agents-md` text. Everything else in
ADR-0004 stands. ADR-0004 itself is not rewritten; it carries a forward link to this record.

## Context

The first State node's `README.md`, `AGENTS.md` and `llm.txt` were hand-written, and its
`ARCHITECTURE.md` was the template's generic file. ADR-0004 kept AGENTS.md product-authored and
only inserted a contracts block, so a born node still needed hand-made documents and nothing
detected when they drifted from the specs.

## Decision

- `node-build` emits four root documents at the node package root, through the same transactional
  plan/render/observation path as every birth file, recorded in `birth.artifacts` with digests and
  attested by `verify_node_build`: `README.md`, `AGENTS.md`, `llm.txt`, `ARCHITECTURE.md`. The
  standalone `repo-contracts` command emits the same four from the declared inputs alone.
- Inputs (and only these): the compiled ProductManifest (identity, kind, archetype, capabilities,
  `interfaces.actions` / `forbidden_actions`, `effects.consequential_operations`, ports, adapters,
  lifecycle, `requirements.hard_constraints`, `identity.bindings`/`dimensions`,
  `conformance.required_classes`), the ProductTopology IR (`product.status`, `purpose`,
  `boundary.does_not_own`), the RepositorySpec IR (`repository`, `mission`, `ownership`,
  `authority_order`, `product_binding.rules`, `commands.validate`,
  `commands.repository_execution`), the ProductKind entry the pinned, byte-verified
  `product_kinds.yaml` binds the declared kind to (its `requires`, `forbidden`,
  `required_patterns`, quoted as tokens), the repository-contract index of the same build, and,
  for `node-build` only, the node facts (package, node distribution, ASGI entrypoint with the SDK
  health/readiness/port facts of ADR-0004, the target binding and its catalog `rules`).
- Gate/TransportPacket law is stated exactly as those inputs give it: ProductKind tokens verbatim,
  product hard constraints and identity bindings verbatim, target-binding rules verbatim. The
  compiler adds no paraphrase of its own.
- Anything the inputs do not determine is rendered `` `unresolved`: <reason> `` (an undeclared
  mission, phases, identity dimension `Unknown`, or a node fact in the product-only path); nothing
  is defaulted. Same inputs produce byte-identical documents (no clock, no host, no compiler version).
- Each document starts with a `<!-- l9:compiled-document schema=l9.compiled-documents/v1 … -->`
  provenance header and names its authority inputs; the documents are derived and
  non-authoritative (`L9-DERIVED-001`): where they and the inputs disagree, the inputs win.
- `AGENTS.md` keeps the ADR-0004 marker-delimited contracts block
  (`render_agents_contracts_block`), now inside a compiled file.

### Product-authored prose (minimal declaration, no new RepositorySpec field)

A product declares prose for a document with an existing structure only: a
`source_surfaces.authoritative.<group>[]` entry `{path, semantic_role: compiled_document_prose}`
whose file name is the document it feeds (`README.md`, `AGENTS.md`, `llm.txt` or
`ARCHITECTURE.md`) and whose path lies under a declared `repository_structure.documentation_roots`
entry. This mirrors the existing compiler-recognized role `compiler_core_contract_catalog`; no
`.github` schema field is added (open CTO question until confirmed). The prose is carried into one
region, `<!-- l9:product-prose:begin source=<path> digest=sha256:<hex> -->` …
`<!-- l9:product-prose:end -->`. Refused, naming the field: no documentation root, a path outside
every root or escaping the repository, a file name naming no document, two files for one document
(`AmbiguousSemantics`), a missing or non-UTF-8 file, or prose carrying an `l9:` marker. Everything
outside the region is compiler-owned and refreshed on every compile; a hand edit outside it is
drift.

### Ownership, index and drift

- `.l9/ownership.yaml` lists the four documents under `compiler_derived`.
- `.l9/repo-contracts.json` gains `compiled_documents: [{path, sha256}]`, sorted by path, exactly
  the four documents, `sha256` in the engine's `sha256:<64 hex>` form. This is the interface the
  factory consumes (lane F4): install the files, refuse a payload copy whose digest differs, and
  detect drift.
- Drift checks, both observational (they repair nothing):
  - `l9_semantic_compiler.repo_contracts.check_compiled_documents(root)` compares a repository's
    documents with the recorded digests and returns `{path, status: missing|modified}`;
  - `l9-semantic-compiler repo-contracts --check …` recompiles and diffs every planned file
    (contracts and documents) against `--output-dir`, writing nothing; exit 1 on drift.
- `repo-contracts --agents-md` is retired: AGENTS.md text is no input. The flag is refused (exit 2,
  `InvalidRequest`, `{field: agents_md, adr: ADR-0005}`). `apply_agents_contracts_block` stays in
  the stable module for 0.13.0 consumers.

## Consequences

- A born node carries its four documents with zero hand edits; org CI or the activation stage can
  detect drift from the index alone.
- State at Quantum-L9/l9-wip `ec92985b` (PR #40) is refused by `node-build` (its inbound adapter
  `implementation_ref` names a module, not a registration callable), so its documents are proven
  through `repo-contracts` (`tests/golden/l9-state-ec92985`), where node facts are `unresolved`;
  the node-build path is proven on the State implementation specimen with ADR-0004's overlays.
- The binding `l9.binding/node-birth-package@1` stays `candidate_not_admitted`.

## Evidence

- `src/l9_semantic_compiler/passes/node_docs.py`; `passes/node_birth.py`
  (`repository_contract_documents(documents_for=…)`, `repo_contracts(compiled_documents=…)`);
  `product/compiler.py` (`_documents_for`, `check_repo_contracts`); `repo_contracts.py`
  (`compiled_document_entries`, `check_compiled_documents`)
- `tests/specimens/l9-state-ec92985`, `tests/golden/l9-state-ec92985`, `tests/test_node_docs.py`,
  `tests/test_node_repo_contracts.py`, `tests/test_node_birth.py`
