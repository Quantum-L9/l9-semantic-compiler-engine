# ADR-0004: Birth-ready node package from declared specs only

## Status

Proposed (candidate). Source: campaign L9-NODE-PIPELINE-01, lane P3 (operator decision recorded
2026-11-13: "The compiler must finish with a node that is ready for l9-repo-template … l9-deploy …
Active instantiated admitted node"; "This must become a repeatable pipeline"). The RepositorySpec
`node_runtime` field and the compiler-local binding below are open CTO questions until answered.

Superseded in part by [ADR-0005](0005-compiled-node-documentation.md) (0.14.0): the decision
below that AGENTS.md is product-authored prose and never emitted, and `repo-contracts --agents-md`.
AGENTS.md, README.md, llm.txt and ARCHITECTURE.md are now compiled. The rest of this record stands.

## Context

The first State node needed hand-made files after `node-build`: a `Repo.mk`, `.l9/ci.json`, an
ASGI composition root that built the provider adapter, hand-set `L9_ALLOWED_ACTIONS` and
`L9_REQUIRE_IDEMPOTENCY_FOR_ACTIONS`, a Gate registration payload, and nothing for l9-deploy.
The compiler stays the Semantic Compiler core (README §0.9.3): it emits declared artifacts and
writes no product behavior.

The admitted binding catalog at `Quantum-L9/.github@dcd9d009` names no target for these files
(`repository-operations-makefile@1` renders only build/test/validate and requires a successor
version for anything else). The admitted revision is not changed.

## Decision

- `node-build` emits a birth package under the compiler-local candidate binding
  `l9.binding/node-birth-package@1`, recorded `candidate_not_admitted` in the node manifest
  (`birth`) and digest-attested by `verify_node_build`. Every file goes through the existing
  transactional plan/render/observation path and is byte-deterministic.
- Files and their only inputs:

  | File | Determined by |
  | --- | --- |
  | `Repo.mk` | `packaging.node_distribution.extras` and the requirements of `packaging.optional_dependencies.dev` (repo-setup), the generated package (repo-validate), Core's ACTIVATION.md ruff/mypy leaves and the `repository_structure` implementation and validation roots that hold Python mypy reads (repo-check), `commands.validate` (repo-test). For a dependency see [ADR-0014](0014-dependency-conformance-closure.md), decision 8 |
  | `.l9/ci.json` | ProductManifest `product.kind`; `repo_class: python` by `python-gate-node@1` |
  | `src/<package>/asgi.py` | RepositorySpec `node_runtime` (below), rendered through `ast` |
  | `.l9/node-runtime.json` | `node_runtime` env names, the IR action surface, and SDK facts of `gate_sdk_node_app_factory` (health `/v1/health`, readiness `/v1/ready`, `PORT`/8000, signed-ingress preflight) |
  | `.l9/gate-registration.json` | IR actions, forbidden actions, consequential actions, `identity.semantic_owner` |

- New optional RepositorySpec field `node_runtime` (`schema: l9.node-runtime/v1`):
  `inbound: {<inbound port_ref>: <object id>}` and an ordered `objects` list of
  `{id, call, adapter_ref?, args?, kwargs?}`. `call` is a product coordinate `<path>::<Symbol>`
  (AST-verified top-level class or function under a declared implementation root) or an external
  `<module>:<attr>` (never a product module; covered by a declared dependency through ADR-0003's
  import coverage). Arguments are `{ref}` (an earlier object), `{env, secret?, encoding?}` or a
  scalar `{value}`. Refused, naming the field: a wrong schema; unknown fields; a forward or dangling
  ref; an unused object; an `adapter_ref` that is not a bound IR adapter or whose source differs
  from `call`; an inbound object not calling its port's `implementation_ref`; a required bound
  outbound port without exactly one constructing adapter.
- `build_app()` checks every required variable before constructing anything, constructs the
  objects in order, and calls the generated `create_app(..., config=get_runtime_config())`, whose
  `runtime_config` sets the allowed actions and idempotency actions itself.
- Absent inputs are typed Unknowns in `birth.unknowns`, and the dependent file is not emitted: no
  `node_runtime` (no entrypoint or runtime contract), no `commands.validate` or distribution (no
  `Repo.mk`). Always Unknown here: the l9-deploy v2 deployment profile (its schema is not a
  compiler input) and an image build contract (`python-gate-node@1` fixes no base image). The Gate
  `node_id` and `internal_url` are Unknowns in the registration manifest: constellation identity is
  dynamic (`identity.dimensions.constellation`) and the URL is per-environment.
- Core-owned files (`.l9/repo-workflow.json`, `Makefile`, `requirements-ci.txt`, tool configs) are
  never emitted; Core's `tools.l9_repo stamp` provides them at birth.

## Emitted repository contracts (0.13.0)

A born node repository must carry validated repository contracts emitted by the compiler; the
first State node had `.l9/architecture.yaml` and an AGENTS.md contracts line added by hand.

- `node-build` also emits, through the same plan/render/observation path, recorded in
  `birth.artifacts` and digest-attested by `verify_node_build`:

  | File | Determined by |
  | --- | --- |
  | `.l9/architecture.yaml` (`l9.architecture-spec/v1`) | RepositorySpec `repository.id` (metadata.repository), `repository.status`, `mission.summary`, `product_binding.product_ref`, `ownership.owns` / `ownership.does_not_own` (boundaries); ProductManifest `product.kind` (role: `node` -> `l9-product-node`) and `product.id`; the repository-relative paths of the topology, RepositorySpec, WorkflowSpec and authority lock the build read; the lock's `authority.repository` (upstream semantic authority) |
  | `.l9/ownership.yaml` (`l9.ownership-spec/v1`) | the same coordinate and ownership lists; `identity.semantic_owner` (product meaning); the lock's `authority.repository`; the Core-owned files this package never emits; the birth files it does emit |
  | `.l9/repo-contracts.json` (`l9.repo-contracts/v1`) | the sorted `{path, schema}` of every emitted contract file, each schema read from the emitted document itself (Core-owned `.l9/repo-workflow.json` is never emitted, so never listed) |

- Refused, naming the field: no `<owner>/<name>` `repository.id` (`UnresolvedReference`);
  `repository.canonical_repository`, the product identity's `canonical_repository`, or
  `product_binding.product_ref` disagreeing with it (`AmbiguousSemantics`); malformed or
  self-contradictory `ownership` lists.
- Typed Unknowns in `birth.unknowns` (the dependent key is omitted, never defaulted): an
  undeclared `ownership.owns` / `ownership.does_not_own`, `repository.status` or `mission.summary`;
  a lock with no `authority.repository`; an input path not supplied to `compile_node` (the CLI
  always supplies them) or outside the product repository root; a product kind with no
  repository role (the architecture file is then not emitted).
- The architecture spec is an index. It copies declared values and names the authority files; it
  restates no product meaning, and says that where it and those files disagree, they win.
- Design decision: AGENTS.md is product-authored prose, so no AGENTS.md (whole or fragment) is
  emitted. The stable module `l9_semantic_compiler.repo_contracts` exposes two pure functions:
  `render_agents_contracts_block(contracts)` returns the block between
  `<!-- l9:repo-contracts:begin -->` and `<!-- l9:repo-contracts:end -->` listing the contracts
  (the `l9.repo-contracts/v1` document or its list); `apply_agents_contracts_block(text, block)`
  replaces an existing block in place, appends it after one blank line when absent, or creates
  `# Agent contract` plus the block when `text` is `None`. Both are idempotent and refuse, never
  repair, malformed entries or unpaired, repeated or out-of-order markers. Applying the block is
  a birth or product step, not a node-build output.
- The binding `l9.binding/node-birth-package@1` remains `candidate_not_admitted`: these contracts
  are derived and non-authoritative until a `.github` binding admits them.

### Standalone `repo-contracts` command

`node-build` refuses a product whose implementation does not resolve (State at l9-wip `ae0c3f89`:
an inbound adapter `implementation_ref` names a module, and an obligation is unresolved), yet the
birth factory needs the contracts for any declared product. Decision:

- `l9-semantic-compiler repo-contracts --topology … --repository-spec … --workflow-spec …
  --authority-lock … --output-dir <dir> [--agents-md <AGENTS.md>]` runs Stage 1 product
  compilation only (`compile_product`, then `compile_repo_contracts`), never the implementation
  or node stages, and builds the documents through the same
  `node_birth.repository_contract_documents` builder `node-build` uses; for the same inputs the
  two emit a byte-identical `.l9/architecture.yaml`.
- It writes only `<dir>/.l9/architecture.yaml`, `<dir>/.l9/ownership.yaml`,
  `<dir>/.l9/repo-contracts.json` and `<dir>/AGENTS.md` (`apply_agents_contracts_block` on the
  `--agents-md` text, or a minimal file). Bytes are computed before anything is written; reruns are
  byte-identical and rewrite nothing.
- Its index lists only those three contract files. `.l9/ci.json` is not listed: this command does
  not emit it (it is part of the node package), and an index naming an absent file would be false.
  `.l9/repo-workflow.json` is Core-owned and never emitted by this compiler.
- The ProductManifest's own resolution is reported (`product_resolved`) but not required: every
  value read is a seed-validated declaration (repository coordinate, ownership, kind, product id,
  semantic owner, the lock's source repository), none a resolved-closure fact.
- Exit 0 on success; exit 2 with a typed failure for the same refusals as `node-build` (missing or
  ambiguous repository coordinate), an output directory inside the product source tree, an
  unreadable `--agents-md`, or malformed contract markers in it.
- Evidence: `tests/specimens/l9-state-ae0c3f8` carries State's declared inputs and AGENTS.md at
  `ae0c3f89` (no implementation source), exercised by `tests/test_node_repo_contracts.py`.

## Consequences

- With State's declared `packaging` and a `node_runtime` declaration, `node-build` emits the
  package with zero hand edits, and the node starts on the real Gate SDK from the runtime contract's
  inputs alone (`tests/test_node_birth.py::test_state_node_starts_from_the_runtime_contract_alone`).
- Signed Gate ingress (`L9_REQUIRE_SIGNATURE=true` plus a signing key) is required by the SDK
  preflight outside dev mode; it is listed as environment-provisioned, never set by generated code.
- These artifacts stay derived and non-authoritative until a `.github` binding admits them.

## Evidence

- `src/l9_semantic_compiler/passes/node_birth.py`, `passes/python_node.py` (`_asgi_module`),
  `product/compiler.py` (`_birth_plan`, `verify_node_build`)
- `src/l9_semantic_compiler/repo_contracts.py` (`render_agents_contracts_block`,
  `apply_agents_contracts_block`)
- `tests/test_node_birth.py`, `tests/test_node_output_attestation.py`,
  `tests/test_node_repo_contracts.py`

## Amendment 2026-12-07: a resolved non-node kind keeps `.l9/architecture.yaml` (W2-RG0405, RG-04)

This amends the Unknowns clause above, which said that "a product kind with no repository role (the
architecture file is then not emitted)".

- **Resolved kind with no determined role.** A kind the manifest resolved against the admitted
  ProductKind catalog (gate `product_kind_resolved` is `true`) keeps `.l9/architecture.yaml` even
  when no admitted record determines its repository role.
  - The role is omitted from `metadata.role` and `identity.role`.
  - It is named as the Unknown `repository.role`, never defaulted.
  - No admitted record determines a non-node role: `product_kinds.yaml`@95015fcb carries no role
    field, and `repository_classes.yaml` forbids inferring a repository class from a product kind.
  - `l9-product-node` remains this ADR's compiler-local Node token.
- **Kind that is not resolved, absent or empty.** The file is still withheld, with the Unknown
  `product.kind`.
- **Evidence.** `passes/node_birth.py` (`architecture_spec`, `_kind_resolved`) and
  `tests/test_nonnode_architecture_spec.py`. Spec:
  `docs/campaigns/scu-2026-12/W2-RG0405.spec.md`.
