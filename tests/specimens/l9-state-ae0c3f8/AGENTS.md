# Agent contract

Implementation authority is `l9-state-final-dev-pack-v2.0.0`, augmented only by the user-approved STATE-02A operation-execution architecture delta and the settled organization semantic foundation frozen for this build at `Quantum-L9/.github@08912f391c0a6672957f40cbd9b0db285f82ed86`.

The upstream semantic foundation classifies State as `product.kind=node` with `l9.node-archetype/authoritative-state@1`. Product-specific State meaning remains owned here; upstream patterns constrain architecture without becoming State domain semantics.

Do not expand architecture. Gate_SDK owns transport and request-budget authority. State owns provider-neutral state mechanics, durable OperationKey outcomes, claims/fencing, the canonical pull journal, consumer checkpoints, and bounded reconciliation. MongoDB is a private provider. Mongo `$$NOW` owns lease time. Public cursors are State-issued and provider-independent. Pull journal recovery defines v1 correctness; Change Streams may not define correctness.

Node birth/admission may proceed later but is not a blocker to continued staging implementation. This repository does not own birth machinery. No publish, merge, release, deployment, or sibling-repository mutation is authorized by this staging build.
## STATE-04 retention boundary

State owns tombstone, retained restore, erased identity representation, provider-neutral hard-erasure mechanics, payload scrubbing, and replay/ABA preservation. State does not own retention periods, legal holds, deletion schedules, or external policy decisions. `hard_erase` is internal-only and MUST NOT be registered with Gate or exposed by `StateClient`. A RetentionExecutor MUST remain unbound until an exact externally owned retention-decision contract is available.

## Authority pin amendment (2026-11-11, R5 contract L9-STATE-R5-C-003) — supersedes the `08912f39` pin above
The organization semantic foundation is re-pinned to `Quantum-L9/.github@dcd9d0092740756c19ac681d399bd438409bdc52` (Semantic Foundation v3.36.0) in `invariants.yaml`, `product-topology.yaml`, `README.md` and `INVARIANTS.md`. `l9.node-archetype/authoritative-state@1` resolves there. Legacy aliases L9-008/009/010 are retired (no global target). The dangling `calculus_ref: l9.workflow-calculus/global@1` was removed from `workflow-spec.yaml`. State operation behavior is specified in `contracts/STATE_OPERATION_SEMANTICS.yaml` and witnessed by `fixtures/conformance/STATE_FIXTURE_CASES.yaml`.

## Fixture IR amendment (2026-11-11, R5 contract L9-STATE-R5-C-003)
`fixtures/conformance/STATE_FIXTURE_CASES.yaml` is now an `l9.fixture-ir/v1` document (fixture_ir@1, Quantum-L9/.github candidate 1d3255e, schema sha256 `fa9eba76…09e0e0`); it replaces the provisional-1 shape. `product-topology.yaml` binds it through `conformance.fixture_case_refs` (ref + digest) and names `contracts/STATE_HARNESS_SURFACE.yaml` through `conformance.harness_surface_ref`. Harness controls and observations are never Gate actions. State-local working assumptions A1–A7 (fixture file header) cover what fixture_ir@1 does not pin; none is admitted. `tests/fixture_case_runner.py` executes the document against the real Gate handlers.

## Fixture IR / harness-surface amendment (2026-11-12, R5 contract L9-STATE-R5-C-003) — supersedes the 1d3255e shape above
`fixtures/conformance/STATE_FIXTURE_CASES.yaml` follows the amended fixture_ir@1 (Quantum-L9/.github agent/r5/F1 15faa58, schema sha256 `8d9443ba…4a14`): `subject`/`provenance` bind `closure_digest` (State stand-in A1 until a ProductManifest exists), every `law_index` entry carries `statement` and `verification_class`, `count_where` operands are `{where, count}`, and every Gate action step and interface_action observation carries its own invocation context. `contracts/STATE_HARNESS_SURFACE.yaml` is an `l9.harness-surface/v1` document (schema sha256 `e7182ace…efe7b`) bound by `conformance.harness_surface_ref {ref, digest}`; each entry's `implementation_ref` names code in `src/l9_state_conformance_harness/`, a conformance-only package that imports `l9_state`, is never imported by it, and ships in no wheel. Request/result shapes and the fixture environment moved to `contracts/STATE_HARNESS_CONTRACTS.yaml`. Tests import the tree under test (`pythonpath = ["src"]`).

## Law source amendment (2026-11-12, R5 contract L9-STATE-R5-C-003, decision A9) — supersedes the `subject`/`provenance` sentence above
`invariants.yaml` is `l9.state.invariants/v3` (revision `l9.state.root/invariants@v3`, RepositorySpec coordinate `l9.state/invariants.yaml`); each invariant carries `statement` and `verification_class`, and the compiler takes both from it when it verifies the fixture `law_index`. The fixture document no longer carries `subject`, `authority` or `provenance`: the compiler derives that header. Fixture sha256 `90e55346…b1e8` supersedes `254c0ab8…`.

## Repository contracts

Machine-readable repository contracts: `.l9/architecture.yaml` (repository role and boundaries, an index over `product-topology.yaml` and `repository-spec.yaml`), `.l9/ownership.yaml` (organization ownership, seeded at birth), `.l9/repo-workflow.json` (Core repository execution V2) and `.l9/ci.json` (Core consumer metadata).
