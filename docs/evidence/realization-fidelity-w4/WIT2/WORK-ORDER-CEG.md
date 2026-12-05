# W4-WIT2b — product-owner work order: Cognitive.Engine.Graphs to compiler realization

**Status:** proposal, read-only discovery. Nothing here is dispatched into Quantum-L9/Cognitive.Engine.Graphs.
The CTO of this campaign routes it to the CEG CTO; nothing lands in CEG unless that CTO admits it.
Every new top-level file named below is a **new surface** for the CEG CTO to judge, and may need the operator.

- Product: `Quantum-L9/Cognitive.Engine.Graphs` (CEG) at `main` `290e58ab8cb497b5d36e097207420ec85aa2e89c` (2026-12-04T23:07:16Z).
- Compiler: this repository at `main` `11fb69d` (the lane base).
- Comparator read: `Quantum-L9/Enrichment.Inference.Engine` (EIE) at `main` `3c58141e47238b73ea7389bfbdde0d45d0d31c39`.
- Predecessor: [SELECTION.md](SELECTION.md) (PR #92). It found no candidate sufficient for birth-closure, and EIE and CEG tied as the closest.
- Reference product: the State specimen `tests/specimens/l9-state-711da68`. It is labelled as a stand-in for l9-state `354a177`, per the CTO answer on #92.

## 1. Contract this work order serves

`birth-closure` reads five declaration inputs (`src/l9_semantic_compiler/cli.py:64-70`, `NODE_INPUT_FILES`):
`product-topology.yaml`, `repository-spec.yaml`, `workflow-spec.yaml`, `semantics.lock.yaml`,
`contracts/compiler-core.yaml`.

ADR-0007 (`docs/adr/0007-birth-closure.md`) makes a closure *required* exactly when the topology declares
`conformance.final_conformance_required: true`. A required closure is built in full or refused (exit 2,
`UNSATISFIED_PRECONDITION`, every typed refusal named). It also needs:

- `--source-revision`;
- a fixture-case catalog (Stage 8, `l9.fixture-ir/v1`);
- a conformance driver declared in RepositorySpec as `repository_structure.conformance_driver`
  (`module:factory`), checked statically and never imported (refusal `conformance_driver_not_declared`);
- a node-build whose inbound-adapter `implementation_ref` names a resolvable registration callable (State's
  refusal was `UNRESOLVED_REFERENCE` because its ref was path-only).

Nothing below weakens these. `contracts/compiler-core.yaml` is **conditional**. It is consumed only when the
RepositorySpec declares a source surface with `semantic_role: compiler_core_contract_catalog`
(`src/l9_semantic_compiler/product/compiler.py:797-808`, `2279-2281`). State declares none, and this order
proposes none (item W9).

## 2. Choice: CEG (the strategic tie-breaker holds)

EIE is chosen over CEG only if it qualifies materially faster and does not disturb `eie-dn-dogfood`. It does
neither.

| Measure | CEG `290e58ab` | EIE `3c58141e` |
|---|---|---|
| Missing required declarations (5 inputs minus the conditional catalog, plus fixture cases and driver) | 6 of 6 | 6 of 6 |
| Inbound surfaces to declare | 1: SDK `/v1/execute`, Gate-only (`chassis/node_app.py:41`) | 2: SDK `/v1/execute` plus ≈25 REST routes (`app/main.py:664,682`; `app/api/v1/converge.py:651`; `app/score/score_api.py:216-557`). Whether REST counts as an adapter is an extra owner decision. |
| Registration callables (`implementation_ref` candidates) | 1: `chassis/handler_registration.py:172` `register_engine_handlers` | 2: `app/engines/orchestration_layer.py:40` `register` and `app/services/chassis_handlers.py:122` `register_all_handlers` |
| Registered actions | 10 (`engine/handlers.py:5682-5693`); 6 Gate-advertised (`engine/spec.yaml:51-57`) | 12 (`orchestration_layer.py:50-60`; `chassis_handlers.py:127-129`) |
| Existing typed payload contracts with valid and invalid examples | 7 schemas, 7 examples, 6 negative examples (`contracts/payloads/`) | 2 converge JSON schemas plus 2 schema families (`contracts/`) |
| Existing input→expected case catalogs | 0 | 1: `tests/fixtures/odoo_parity/mapper_cases.json`, 12 cases. Odoo/CRM is an off-limits surface (`app/services/crm/*`). |
| Test files | 413 | 351 |
| Fixture files | 58 (`tests/fixtures`) | 15 (`tests/fixtures`) plus 39 (`tests/contracts/fixtures`) |
| Repository already compiled by the topology toolchain | yes: S2 receipt (§5) | no |
| Off-limits overlap with the active campaign on the proposed paths | 0 (§6) | 0 on paths. The off-limits code (`app/engines/convergence/**`, `app/services/crm/*`) is the core of 2 of EIE's main actions (converge, writeback), so fixture cases for them would read live campaign surfaces. |

The required declarations tie at 6 and 6. EIE carries more inbound surface to decide and its only case catalog
sits on an off-limits surface, so it is not materially faster. The tie-breaker stands: **CEG**.

## 3. Facts already held by CEG (reuse, do not re-derive)

| Fact | Where |
|---|---|
| Product kind `node` | `.l9/ci.json` (`"product_kind": "node"`) |
| Node id `graph`, version `1.1.0`, owner `ceg`, health endpoint | `engine/spec.yaml` header |
| Package `l9-engine` `0.1.0`, "Domain-agnostic graph-native matching engine" | `pyproject.toml:2-4` |
| Runtime dependencies (16) | `pyproject.toml:9-26` |
| SDK source: moving tag `v1` | `pyproject.toml:81-84`; commit recorded in `uv.lock` |
| Import roots `engine/`, `chassis/` | package dirs |
| Inbound adapter registration callable | `chassis/handler_registration.py:172-175` (`register_engine_handlers`, wraps each handler with packet audit) |
| Action registry | `engine/handlers.py:5682-5693` (`ACTION_HANDLERS`) |
| Gate-advertised actions | `engine/spec.yaml:51-57` |
| App factory, liveness and readiness | `chassis/entrypoint.py:84` (`create_app`); `Dockerfile.prod:67`; `chassis/health.py:20-24` (`/v1/health`, `/v1/ready`) |
| Graph provider (Neo4j) | `engine/graph/driver.py:208` (`GraphDriver`), `:261` |
| Packet store and append-only audit (Postgres) | `engine/packet/packet_store.py:280`; `engine/packet/packet_store.sql:24`, `:135-137` |
| LLM ports with Protocols | `engine/traversal/multihop.py:59` (`LLMClient`); `engine/traversal/pseudo_query.py:117,145` |
| Scheduler (APScheduler) | `engine/gds/scheduler.py:38,242` |
| Domain-neutral contract types | `engine/config/schema.py:1832` (`DomainSpec`); `engine/models/payloads.py:90` (`DomainContract`); `docs/adr/ADR-112-ceg-domain-neutral-core.md:3` (Accepted) |
| Typed payload contracts | `contracts/payloads/*.schema.yaml` (7), `examples/` (7), `negative_examples/` (6) |
| Governance contracts | `contracts/contract_01.yaml` … `contract_24.yaml`; `docs/contracts/` (41 entries) |
| Deployment profile | `.l9/deployment.yaml` (`l9.deployment-profile/v2`) |
| Repository execution | `.l9/repo-workflow.json` (`l9.repo-execution/v2`) |
| Request and feedback flow | `ARCHITECTURE.md:66-90` (the HTTP path it shows is stale against SDK `/v1/execute`) |

## 4. Facts only the CEG owner can decide

None of these is defaulted here.

| ID | Decision | Why it is open (evidence) |
|---|---|---|
| D-1 | Canonical product id and versioning family | Three identities disagree: `l9-engine` 0.1.0 (`pyproject.toml:2-3`), node `graph` 1.1.0 (`engine/spec.yaml`), `cognitive-engine-graphs` (`.l9/deployment.yaml`) |
| D-2 | `product.archetype_ref` | None declared. `archetype:` in `graph-cognitive-engine-spec-v1.1.0.yaml:1681,1692` names domain-matching archetypes, not a product archetype. |
| D-3 | `conformance.required_classes`, `profile_refs`, `final_conformance_required` | Not declared. State uses `core, capability, runtime, adapter` with `profile_refs: []`; that is State's choice, not a default. |
| D-4 | Which actions are in the conformance subject | 10 registered vs 6 advertised (`engine/handlers.py:5682`; `engine/spec.yaml:51-57`) |
| D-5 | Per-action effect class and failure semantics | Not declared anywhere |
| D-6 | Port/provider separation for Neo4j, Postgres and the scheduler | No Protocol fronts them. Introducing one is an `engine/**` change, which is off-limits ("Ask First"), so this order records it and proposes no code. |
| D-7 | Gate SDK commit for the declaration | The manifest names moving tag `v1`. The rehearsal pins it with `--pin` (`tools/build_rehearsal_venv.py`), so the declaration may keep `v1`; the owner decides. |
| D-8 | Conformance harness root path | It must lie outside `engine/**` and `chassis/**` (off-limits). The path is the owner's choice. |
| D-9 | Action-level state machine for `workflow-spec.yaml` | Not found; only request flow prose (`ARCHITECTURE.md:66-90`) |

Inherited open findings, from the existing S2 receipt `docs/campaigns/ceg-domain-neutral-dogfood-12-04-26/lanes/S2/COMPILE-RECEIPT.md`:

- **F3** (`:97`): `verify-determinism` reports `artifact_hash_equal: false` while `semantic_hash` and every payload
  hash are equal. Cause unknown; owner `Quantum-L9/l9-constellation-topology`.
- **F6** (`:100`): `primary_role` is inferred, not declared; being fixed additively.

The same receipt pins topology at `1adca2d47572b4876c02a0d1c4efe5c7fce7848c` and meta at
`540e13f7d80969551b76a0e9120658d9cd09864e` (`:32-33`). Its topology `semantic_hash` is `sha256:b8162bac…e8d9`
(`:19`). Its declared dependencies are Gate, EIE and Gate_SDK, with none on Topology or Meta
(`lanes/S2/LOWER-RECEIPT.md:59-62`). D-1 and D-6 should agree with those receipts, not re-derive them.

## 5. Ordered work items

Sizes are estimates against the State analog's line counts (topology 541, RepositorySpec 280, WorkflowSpec 346,
invariants 56, harness surface 47, fixture cases 9256 lines for 74 cases; lock 41). They are not commitments.

Acceptance runs are by this compiler lane, outside the CEG tree:
`python -m l9_semantic_compiler birth-closure --output-dir <out> --source-root <CEG checkout> --source-revision <sha>`.

| # | Item | Owner | Inputs (existing facts) | Genuinely missing (owner decides) | Acceptance test | Size |
|---|---|---|---|---|---|---|
| W1 | Owner decisions D-1…D-9 recorded in one CEG decision record | CEG CTO (operator where they say so) | §3, §4 | all of §4 | each D has a recorded answer; none reads `unknown` without a typed Unknown entry | S |
| W2 | `semantics.lock.yaml` (new surface) | CEG, against authority owned by `Quantum-L9/.github` | form: this repo's `semantics.lock.yaml`; `tests/specimens/l9-state-ae0c3f8/semantics.lock.yaml` (`l9.semantic-compiler-authority-lock/v3`) | which admitted `.github` revision CEG binds to | `implementation_authority()` loads it and `resolve_target_binding` resolves for `product.kind: node` (today the run crashes at `cli.py:753`, see §7) | S (≈40 lines) |
| W3 | `product-topology.yaml` (new surface) | CEG | `.l9/ci.json`; `engine/spec.yaml`; §3 rows on adapter, ports, providers, persistence, runtime; `contracts/payloads/*` as contract refs | D-1, D-2, D-3, D-4, D-5, D-6 | `product-build` Stages 1-6 compile; the inbound adapter `implementation_ref` names `chassis/handler_registration.py::register_engine_handlers`, so no `UNRESOLVED_REFERENCE` | L (≈500 lines) |
| W4 | `repository-spec.yaml` (new surface) | CEG | `pyproject.toml:9-26` → `packaging.runtime_dependencies`; import roots `engine/`, `chassis/`; `.l9/repo-workflow.json`; `docs/contracts/` as source surfaces | D-7, D-8; `repository.birth_class` (else defaulted `org_seeded_self_governed` for a node, ADR-0007) | `tools/build_rehearsal_venv.py` accepts it with `--pin constellation-node-sdk=…@5c1cfc2049b7d8d762d6a08289b465929d6f732e` (v1.3.4, the commit CEG locks: `uv.lock:181` at `a591f907`; corrected 2026-12-05, see note below); birth-closure no longer refuses `conformance_driver_not_declared` | M (≈250 lines) |
| W5 | `workflow-spec.yaml` (new surface) | CEG | `ARCHITECTURE.md:66-90`; `chassis/handler_registration.py:52` (`_with_packet_audit`); `engine/handlers.py:5682` | D-9 | Stage 1 validates it against `l9.workflow-spec/v1`; it restates no product invariant (State's pattern, `workflow-spec.yaml:9-18`) | M (≈300 lines) |
| W6 | Invariant catalog and harness surface contract (CEG analogs of State `invariants.yaml` and `contracts/STATE_HARNESS_SURFACE.yaml`) (new surfaces) | CEG | `contracts/contract_01..24.yaml` (as candidate law sources); `engine/packet/packet_store.sql:135-137` (append-only) | which laws CEG asserts; harness controls and observations | `law_index` entries verify against their declared sources on raw bytes | M |
| W7 | Fixture-case catalog `l9.fixture-ir/v1` (new surface, path per D-8) | CEG | `contracts/payloads/examples/*.json` (7 valid), `contracts/payloads/negative_examples/*.json` (6 invalid), `tests/fixtures/payloads/{match,outcomes,sync}_request.json` | expected outcome of every case (owner-authored; never derived from current behaviour) | Stage 8 lowers it; Stage 12 conformance IR builds; every case maps to a declared law | L (State: 74 cases) |
| W8 | Conformance driver `module:factory` under the harness root (new surface) | CEG | SDK handler registry via `register_engine_handlers`; app factory `chassis/entrypoint.py:84` | D-8; harness controls from W6 | birth-closure resolves the factory statically. The driver imports CEG and is never imported by it. It calls the registered handlers and carries no business logic, no Gate action and no copy of `engine/**`. | M |
| W9 | `contracts/compiler-core.yaml` | — | — | — | **Not proposed.** Conditional input (§1). Proposing it requires a source surface with role `compiler_core_contract_catalog`, which nothing calls for. | 0 |
| W10 | Rehearsal of the declared product | this compiler lane | W2-W8 merged in CEG at a pinned SHA; Gate SDK `5c1cfc2049b7d8d762d6a08289b465929d6f732e` (v1.3.4, `uv.lock:181` at `a591f907`; corrected 2026-12-05); harness `l9-conformance@af00129cd6163be41c8fe858baf964fd4424a0f2` | — | venv receipt; birth-closure exit 0 with `closure.json`; `l9-conformance-run` receipt with per-case verdicts, stored under `WIT2/rehearsal-<sha7>/` | M |

**Correction (2026-12-05): stale Gate SDK pin.** As merged in #94, W4 and W10 pinned the Gate SDK at
`bc1c74c06d70126e82eba73c47df8f2f2af4bc2b` (v1.3.2). That is the campaign's rehearsal pin for the State
specimen. It is not the commit CEG resolves. CEG's `uv.lock` already pinned `constellation-node-sdk` 1.3.4 at
`5c1cfc2049b7d8d762d6a08289b465929d6f732e` at the revision this order read (`290e58ab`), and still does at
`a591f907` (`uv.lock:179-181`, CEG #678, W1 decision record). The versions were checked against Gate_SDK's own
`pyproject.toml` at each commit. The defect escaped the review of #94 and was reported by the CEG CTO under
D-7. W4 and W10 now name the locked commit. D-7 still decides what the declaration itself pins.

**Correction (2026-12-05): W4 omits the invariant catalog's coordinate.** W6's laws are verified against
their declared source. The RepositorySpec must therefore declare the invariant catalog as a source surface
with a `coordinate`, as State does (`tests/specimens/l9-state-711da68/repository-spec.yaml:90-92`, `path:
invariants.yaml`, `coordinate: l9.state/invariants.yaml`). The W4 row does not list that entry. The CEG CTO
flagged the gap, and CEG is adding the entry in CEG #681. W4's acceptance test is unchanged.

**Ruling (2026-12-05): W2 lock catalogs are committed as generated files.** The `semantics.lock.yaml` catalogs
(about 1272 lines of product-lock output) are committed in CEG as generated files, each carrying its
provenance (option A). Option C would have the compiler resolve the catalogs by blob SHA instead. It was
rejected because the compiler has no such resolution, and building one is outside this campaign's scope.
W2's row and acceptance test are unchanged.

**Status (2026-12-05), from the CEG CTO's handoff of 2026-12-05.** CEG paused all compiler work by operator
directive at about 20:40 ET on 2026-12-04. It does not resume without the operator's explicit authorization.

| Item | State | Where |
|---|---|---|
| W1 | done | CEG #678 (`a591f907`) |
| W4 | done | CEG #680 (`37769cba`) |
| W5 | done; `calculus_ref: l9.workflow-calculus/global@1` (`workflow-spec.yaml:28`) | CEG #682 (`625350373eacef96033d89ce18bd31c130420442`) |
| W6 | done; `invariants.yaml` (56 laws, reported verifying via `_verify_law` at SCE `6bc49d8`), `CEG_HARNESS_SURFACE`/`CONTRACTS`, `tests/conformance/harness.py`, RepositorySpec conformance coordinates; U-W6-2 (fault injection) stays a typed Unknown | CEG #681 (`975ff5fdc547c768386ada6be7dd515d57c29fa5`) |
| W2 | HELD by operator directive D10; stopped unpublished; not owed by CEG | — |
| W3, W7, W8 | HELD by operator directive D10; not started; not owed by CEG | — |
| W10 | HELD by operator directive D10 (was held by this compiler lane) | — |

Verified by this lane at CEG `975ff5f`: both merge commits are on CEG `main`. `birth-closure` (compiler `main`
`6bc49d8`) exits 2 with `UNSATISFIED_PRECONDITION` and names the two missing inputs, `product-topology.yaml` (W3)
and `semantics.lock.yaml` (W2). The W2 branch coordinates are still to come from CEG. The W2 ruling (option A) and the W4 coordinate correction above are part of this status. Apart from that check, the states
are as the CEG CTO reported them.

**Closing record (2026-12-05), operator directive D10.** The CEG witness exercise is paused and closed.
CEG capacity is released back to the CEG CTO. Nothing further is requested from CEG under this work order.

- **Merged in CEG:** W1 (#678, `a591f907`), W4 (#680, `37769cba`), W5 (#682, `625350373eacef96033d89ce18bd31c130420442`)
  and W6 (#681, `975ff5fdc547c768386ada6be7dd515d57c29fa5`).
- **Held by D10, not owed by CEG:** W2, W3, W7, W8 and W10.
- **Owner decisions unanswered and held:** D-1 and D-3.
- **Corrections made to this order:** the stale Gate SDK pin (W4, W10; correction dated 2026-12-05 above), the
  missing invariant-catalog coordinate in W4, and the W2 ruling (option A).
- **Compiler defects found through CEG:**
  - the stale SDK pin in this work order, found by CEG under D-7;
  - a Stage 1 gap in handling the WorkflowSpec `calculus_ref`, which W5 surfaced. It is routed to compiler lane G10,
    as the campaign CTO reported it. This lane did not reproduce it.

Order: W1 gates everything. W2 and W4 come before W3, because the lock resolves the target binding and the
RepositorySpec binds the import roots that W3's refs resolve under. W6 precedes W7. W7 and W8 precede W10.

## 6. Off-limits check

`cto_claims.py check`: **NOT RUN**. It reads the claim registry over REST
(`repos/<repo>/issues?labels=l9-cto-registry`). Both repositories were re-attached with `access: read`
(2026-12-04, per the campaign CTO). That grants anonymous git reads only, and the REST read is still refused
(`403 not enabled for this session`) for CEG and EIE alike. The product CTOs' off-limits lists (relayed
2026-12-04) take precedence and are applied to every path this order proposes.

| Proposed path | CEG off-limits rule hit | Result |
|---|---|---|
| `semantics.lock.yaml` | none | new surface, needs CEG CTO |
| `product-topology.yaml` | none | new surface, needs CEG CTO |
| `repository-spec.yaml` | none | new surface, needs CEG CTO |
| `workflow-spec.yaml` | none | new surface, needs CEG CTO |
| invariant catalog and harness surface contract (path per D-8) | none, provided D-8 places them outside `engine/**`, `chassis/**`, `docs/campaigns/**` | new surface |
| fixture-case catalog (path per D-8) | none, provided D-8 places it outside `tests/fixtures/design_packs/l9-org/**` | new surface |
| conformance driver (path per D-8) | none, provided D-8 places it outside `engine/**`, `chassis/**` | new surface |
| `contracts/compiler-core.yaml` | none | not proposed (W9) |

Read-only references this order cites, all permitted: `pyproject.toml`, `.l9/*.json`, `engine/**` and
`chassis/**` (read only, citation only), `docs/contracts/`, `lanes/S2/COMPILE-RECEIPT.md`, `lanes/S2/LOWER-RECEIPT.md`.
No `lanes/VERIFY/**` file was read.

**Overlap count: 0** under the relayed lists. One live coupling, not an overlap: `pyproject.toml:84` (SDK source)
is cited by the CEG campaign. W4 reads it and proposes no change to it.

## 7. Compiler defect found during the baseline (fixed separately)

`birth-closure` on a source root without `semantics.lock.yaml` exits **1** with an uncaught `FileNotFoundError`
(`src/l9_semantic_compiler/cli.py:753` → `product/compiler.py:2859` → `:1250`). It should refuse with exit 2 and
a typed failure naming the missing input. ADR-0007 says a required closure is built in full or refused with
every typed refusal named. The same happens for CEG and EIE at the heads above, so neither product's full gap
list can be printed by the compiler today.

Minimal reproduction at `main` `11fb69d`:

```
mkdir empty && python -m l9_semantic_compiler birth-closure --output-dir out --source-root empty \
  --source-revision 0000000000000000000000000000000000000000   # exit 1, FileNotFoundError
```

The campaign CTO assigned the fix to this lane (D7). It ships separately as PR #97, independent of this
work order.

## 8. Not done

- Nothing written to CEG or EIE; no Memory writes (D3).
- No rehearsal (W10 waits on W2-W8).
- `cto_claims.py check`: NOT RUN (§6).
