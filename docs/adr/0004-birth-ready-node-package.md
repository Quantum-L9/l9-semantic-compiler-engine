# ADR-0004: Birth-ready node package from declared specs only

## Status

Proposed (candidate). Source: campaign L9-NODE-PIPELINE-01, lane P3 (operator decision recorded
2026-11-13: "The compiler must finish with a node that is ready for l9-repo-template … l9-deploy …
Active instantiated admitted node"; "This must become a repeatable pipeline"). The RepositorySpec
`node_runtime` field and the compiler-local binding below are open CTO questions until answered.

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
  | `Repo.mk` | `packaging.node_distribution.extras` (repo-setup), the generated package (repo-validate), Core's ACTIVATION.md ruff/mypy leaves (repo-check), `commands.validate` (repo-test) |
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
- `tests/test_node_birth.py`, `tests/test_node_output_attestation.py`
