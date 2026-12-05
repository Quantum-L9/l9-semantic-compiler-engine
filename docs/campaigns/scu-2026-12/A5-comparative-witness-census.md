# A5 — Comparative witness census: State topology and Cog dependency topology

**Outcome:** both witnesses can be expressed as product-independent inputs to
`l9.derivation/pattern-to-port-obligations@1`. The census found no element that
*requires* a product-specific branch, provided A3 follows the four generic rules
in §6. Four canonical-representation gaps can only be closed by `.github`
successors. They are listed as CTO-QUESTIONs in §8 and must stay `UNRESOLVED`
in A3 until then.

Spec: [`A5-comparative-witness-census.spec.md`](A5-comparative-witness-census.spec.md).

## 0. Pins and sources

| Subject | Repository | Commit read | Source class |
|---|---|---|---|
| W-STATE | `Quantum-L9/l9-state` | `354a177e0fa7e3e50d7954df00ea9b5f796fccf7` (2026-11-20) | read-only witness (D5) |
| W-COG donor | `Quantum-L9/l9-cognitive-runtime` | `50621935a3b745c52313f443fd802212b6a5daa9` (2026-11-01) | read-only witness (D5) |
| W-COG declared | this repo, `docs/evidence/cog-rebirth-01/pack-v0.4/semantic-source/product-topology.yaml` @ `08e7f3422d4a` | sha256 `ad01c86c…328531d` | candidate ProductTopology. Its `provenance.source_revision` is the donor commit above (line 235) |
| Authority | `Quantum-L9/.github` `origin/main` | `7ed3ac561c24443b4d687511beab8be940ef527f` (non-shallow, HEAD = origin/main) | canonical (`semantics/`) |
| Mode binding | `l9.projection/coding-agent-execution@1` | bundle `@acbd296b0714`, ADMITTED_AND_CURRENT | projection (L9-AUTH-001/002, L9-UNKNOWN-001, L9-DERIVED-001 applied) |

Canonical records consumed (sha256 at the authority pin):

| Record | Path | sha256 |
|---|---|---|
| `l9.derivation-profiles/global@1` | `semantics/derivation_profiles.yaml` | `98c3d744…0f169b` |
| `l9.architecture-patterns/global@1` | `semantics/architecture_patterns.yaml` | `c4adbeff…e2a323` |
| `l9.product-kinds` | `semantics/product_kinds.yaml` | `294ae7a4…9ace13` |
| `l9.node-archetypes` | `semantics/node_archetypes.yaml` | `57bb4940…132bc` |
| `l9.dependency-archetypes/global@1` | `semantics/dependency_archetypes.yaml` | `31d846c5…e0a8d7` |
| `l9.architecture-rules/global@1` | `semantics/architecture_rules.yaml` | `70265972…cbe` |
| `l9.ir-catalog/global@1` | `semantics/ir_catalog.yaml` | `271ec423…48654` |
| `l9.port-catalog/global@1` | `semantics/port_catalog.yaml` | `f53354d3…07098` |

The State witness topology is byte-identical to the compiler specimen
`tests/specimens/l9-state-354a177/product-topology.yaml` (`diff` silent), so A3
can bind fixtures to that existing specimen instead of copying it.

## 1. The derivation contract A3 consumes

`semantics/derivation_profiles.yaml:37-51`:

- `source_semantic_class: architecture_pattern` produces `port_obligation`.
- Operators: `structural_requirement`, `capability_requirement`, `forbidden_surface`.
- `requires: [admitted_pattern, selected_pattern_identity]`.
- Rules: `obligation_must_follow_from_pattern_structure_or_guarantees` and
  `no_provider_specific_semantics_unless_pattern_explicitly_requires_them`.

### 1.1 Operator-to-field mapping (uniform fields only)

The census uses the following mapping, chosen in this lane. It reads only
fields whose shape is the same across all records. That is what keeps it free
of pattern-ID logic.

| Operator | Consumes | Obligation id form |
|---|---|---|
| `structural_requirement` | `structure.nodes[]` (role presence), `structure.edges[]` (`from`-`relation`->`to`), `structure.layers[]` | `<pattern>#structural_requirement/role:<n>` and `/edge:<from>-<rel>-><to>` |
| `capability_requirement` | `guarantees[]`, `architecture_obligations[]` | `<pattern>#capability_requirement/guarantee:<g>` and `/architecture_obligation:<o>` |
| `forbidden_surface` | `forbidden[]` | `<pattern>#forbidden_surface/forbidden:<f>` |
| (selection gate, not an obligation) | `preconditions[]` | checked under ARCH-PATTERN-008 (`architecture_patterns.yaml:852`) |
| not consumed | `purpose`, `class`, `compatible_with`, `common_examples`, `examples` | `semantic_compiler` projection profile (`architecture_patterns.yaml:792`) excludes the examples |

Fields that are **not** uniform appear only on some records, and their shape
differs: `atomic_unit`, `invariant`, `rules`, `lifecycle`, `runtime_identity`,
`admission_rule`, `formula`, `workflow`, `composition`, `canonical_roles`,
`relations`, `validity` and `required_components`. Interpreting any of them
means writing a per-pattern template, which the campaign non-goals forbid.
They surface as `UNRESOLVED: non-uniform field not consumed: <field>`.

### 1.2 Field coverage of the catalog (ARCH-PATTERN-004/006 conformance)

Of the 24 patterns, only these declare all of `structure`, `preconditions` and
`forbidden`: semantic-core-provider-adapter, semantic-core-gate-adapter,
dependency-package, runnable-node, reference-model-conformance,
fixture-backed-conformance, canonical-source-derived-projections and
federated-authority-graphs. ARCH-PATTERN-004 ("every pattern declares
preconditions") and ARCH-PATTERN-006 ("every pattern declares forbidden uses"),
at `architecture_patterns.yaml:844-849`, are **not met** by 15 and 13 records
respectively. Four of those records are selected by W-STATE (§3).

## 2. W-STATE observed topology (`Quantum-L9/l9-state` @ `354a177e`)

Declared ProductTopology: `product-topology.yaml`. Kind `node` (line 4).
Archetype `l9.node-archetype/authoritative-state@1` (line 5).

### 2.1 Components

| Component | Evidence |
|---|---|
| Semantic core `StateService` (constructor takes only ports) | `src/l9_state/service.py:65-77` |
| Inbound Gate binding (`bind_handlers`, 13 `@register_handler("state.*")`) | `src/l9_state/bindings/gate.py:156-273` |
| Runtime construction (`create_app`, then `create_node_app`) | `src/l9_state/bindings/gate.py:297-318` |
| Runtime lifecycle hook | `src/l9_state/startup.py:18,23` |
| Gate-only typed client `StateClient` (uses `GateClient`) | `src/l9_state/client.py:5,37` |
| Provider adapter `MongoStateStore` | `src/l9_state/adapters/mongodb.py:8,68` |
| In-process adapter `InProcessStateStore` | `src/l9_state/adapters/memory.py:47` |
| Integration adapter `ConfiguredContractCatalog` | `src/l9_state/catalog.py:9` |
| Conformance harness package | `src/l9_state_conformance_harness/` (declared `product-topology.yaml:480-482`) |

### 2.2 Ports and surfaces

| Surface | Kind | Evidence |
|---|---|---|
| `urn:l9:state:port:GateActions:1.0` (13 request contracts) | inbound port | `product-topology.yaml:304-322` |
| `urn:l9:state:port:StateStore:1.0` (`StateStorePort` Protocol) | outbound, `provider_neutral_persistence` | `product-topology.yaml:324-330`; `src/l9_state/ports.py:116` |
| `urn:l9:state:port:ContractCatalog:1.0` | outbound | `product-topology.yaml:331-336`; `src/l9_state/ports.py:309` |
| `urn:l9:state:port:ScopeAuthorization:1.0` (optional) | outbound | `product-topology.yaml:337-342`; `src/l9_state/ports.py:98` |
| `GateSDK` inbound adapter (realizes GateActions) | adapter | `product-topology.yaml:345-348` |
| `MongoStateStore` / in-memory (realize StateStore) | provider adapters | `product-topology.yaml:350-360` |
| Forbidden actions `state.hard_erase`, `state.hard_delete` | declared forbidden surface | `product-topology.yaml:298-300`. `hard_erase` exists only on the port (`ports.py:198`); it is absent from `bindings/gate.py`, `client.py` and `service.py` (grep empty) |
| Forbidden adapter `gate_registered_hard_erase` | declared forbidden surface | `product-topology.yaml:366-367` |
| Forbidden communication paths | declared | `product-topology.yaml:411-414` |
| Forbidden consumption modes | declared | `product-topology.yaml:221-224` |
| Receipts emitted (3) | surface | `product-topology.yaml:428-435` |
| Health/readiness contract refs `[]` (non-material Unknown) | surface | `product-topology.yaml:406-407,516-520` |

### 2.3 Dependency edges

Internal imports (AST, top-level modules under `src/l9_state`):

- `service` imports `cursor`, `digests`, `errors`, `execution`, `models`,
  `ports` and `timestamps`. It does not import `adapters`, `bindings` or any
  third-party package (`service.py:1-50`).
- `bindings` imports `execution`, `models` and `service`, plus the external
  `constellation_node_sdk` and `fastapi` (`bindings/gate.py:7-18`).
- `adapters` imports `ports`, `models`, `lifecycle` and `outcomes`, plus the
  external `pymongo` (`adapters/mongodb.py:8-49`).
- `client` imports `models` and `constellation_node_sdk` (`client.py:5`).

Package edges (`pyproject.toml:10-20`):

- Base: `constellation-node-sdk@Gate_SDK v1`, `fastapi`, `jsonschema`,
  `pydantic`, `pyyaml`, `rfc8785`.
- `server` extra: `pymongo==4.18.2`. The base package carries no Mongo
  driver, matching `product-topology.yaml:235-236`.

Product edges: `relationships.products: []` (`product-topology.yaml:369`).

## 3. W-STATE pattern selection and expected obligations

### 3.1 Selection

| Pattern | Source of selection | Status |
|---|---|---|
| `l9.pattern/runnable-node@1` | declared `product-topology.yaml:239`; kind `product_kinds.yaml:51-53`; archetype `node_archetypes.yaml:37-40`; `l9.compose/product-kind-node@1` (`architecture_patterns.yaml:704`) | **selected** |
| `l9.pattern/semantic-core-gate-adapter@1` | declared `:240`; kind; archetype; compose rule | **selected** |
| `l9.pattern/authority-candidate-admission@1` | declared `:241`; archetype semantic-capability; compose rule | **selected** |
| `l9.pattern/immutable-revisioned-state@1` | declared `:242`; archetype authoritative-state (`node_archetypes.yaml:105-106`); `l9.compose/node-archetype-authoritative-state@1` (`:723`) | **selected** |
| `l9.pattern/provider-neutral-persistence@1` | declared `:243` (archetype marks it optional, so declaring it strengthens: monotonic) | **selected** |
| `l9.pattern/atomic-state-receipt-journal-outbox@1` | declared `:244` (optional → declared) | **selected** |
| `l9.pattern/semantic-core-provider-adapter@1` | compose-rule *recommend* only; the structure is exhibited (StateStorePort and MongoStateStore) | **not selected**: must derive nothing |
| `l9.pattern/reference-model-conformance@1`, `fixture-backed-conformance@1` | compose-rule *recommend* only | **not selected** |

### 3.2 Expected obligations (pure function of the selected records)

Counts are given as structural / capability / forbidden. "U" lists the
UNRESOLVED markers A3 must emit.

| Pattern record | structural_requirement | capability_requirement | forbidden_surface | U |
|---|---|---|---|---|
| `runnable-node@1` (`architecture_patterns.yaml:175-210`) | role: `semantic_core`, `node_adapter`, `gate_sdk`, `runtime_identity`, `health_surface` (5) | guarantee: `independent_deployment`, `independent_health_and_readiness`, `independent_runtime_identity`, `independent_scaling_boundary`, `explicit_gate_admission`, `canonical_consumption_is_remote_invocation`, `canonical_deployment_is_independent_runtime`; architecture_obligation: `gate_transport`, `health_readiness`, `capability_manifest`, `receipt_support` (11) | `peer_import_of_server_implementation`, `implicit_authority_inheritance` (2) | `structure.edges` absent |
| `semantic-core-gate-adapter@1` (`:103-139`) | role: `semantic_core`, `capability_adapter`, `gate_sdk`, `gate`; edge: `capability_adapter-invokes->semantic_core`, `capability_adapter-uses->gate_sdk`, `gate_sdk-routes_through->gate` (7) | `transport_does_not_become_semantic_owner`, `node_does_not_require_peer_urls`, `gate_remains_routing_authority`, `TransportPacket_is_used_for_routed_work` (4) | `direct_peer_routing_when_gate_is_required`, `transport_specific_semantics_in_domain_core`, `application_constructs_transport_authority` (3) | none |
| `authority-candidate-admission@1` (`:363-385`) | none (0) | `candidate_generation_does_not_equal_authority`, `approval_is_bound_to_exact_candidate_revision`, `changed_candidate_requires_new_authority_decision` (3) | `floating_approval`, `self_admission_without_grant` (2) | `structure` absent; `admission_rule`, `lifecycle` not consumed; `preconditions` absent |
| `immutable-revisioned-state@1` (`:386-404`) | role: `current_revision`, `operation_receipt`, `journal`, `historical_revisions` (4) | `reproducible_history`, `resumable_work`, `surgical_repair_without_history_loss` (3) | **UNRESOLVED** (0 derived) | edges absent; `rules` not consumed; `forbidden` and `preconditions` absent |
| `provider-neutral-persistence@1` (`:426-443`) | role: `semantic_owner`, `storage_port`, `storage_adapter`, `database_provider` (4) | `database_is_not_semantic_owner`, `backend_replacement_is_conformance_problem`, `public_contract_is_provider_neutral` (3) | **UNRESOLVED** | edges absent; `forbidden` and `preconditions` absent |
| `atomic-state-receipt-journal-outbox@1` (`:405-425`) | none (0) | `no_state_without_receipt`, `no_receipt_without_committed_state`, `event_delivery_can_recover_from_outbox` (3) | **UNRESOLVED** | `structure` absent; `atomic_unit`, `invariant` not consumed; `forbidden` and `preconditions` absent |

Totals: 20 structural, 27 capability, 7 forbidden_surface, and 3 patterns
whose `forbidden_surface` is UNRESOLVED. Duplicate role names across patterns
(`semantic_core` ×2, `gate_sdk` ×2) stay as distinct obligations, keyed by
pattern. Merging them would need a role identity that the catalog does not
define (§6, P5).

### 3.3 Precondition gate (ARCH-PATTERN-008), expected

| Precondition | Pattern | Expected | Evidence |
|---|---|---|---|
| `capability_identity_is_registered` | gate-adapter | **UNRESOLVED** | `product-topology.yaml:525-528`: "the global capability ledger admits no capabilities" |
| `health_contract_exists` | runnable-node | **UNRESOLVED** | `health_contract_refs: []`, `:406-407,516-520` |
| `runtime_identity_is_declared` | runnable-node | declared as a *dynamic* dimension, ref `Unknown` | `:25-32` |
| `semantic_capability_contract_exists` | runnable-node, gate-adapter | satisfied (declared) | `:168-196` |
| `gate_sdk_contract_is_available`, `gate_admission_is_supported` | gate-adapter, runnable-node | declared; runtime unproven | `:386-387`, `:454` |

A3 must report these. It must not drop a selected pattern for an unresolved
precondition, and it must not pass it either (L9-UNKNOWN-001).

### 3.4 Expected satisfaction against observed topology (qualification, downstream of A3)

These verdicts need a role-to-topology binding that no canonical record defines
(§6, P5). They are evidence pointers for a later qualification stage. They are
not A3's output.

| Obligation | Provisional verdict | Evidence |
|---|---|---|
| gate-adapter `role:semantic_core` / runnable-node `role:semantic_core` | realized | `service.py:65` |
| `role:capability_adapter` / `role:node_adapter` | realized | `bindings/gate.py:156` |
| `role:gate_sdk` | realized | `bindings/gate.py:7-14` |
| `edge:capability_adapter-invokes->semantic_core` | realized | import `bindings` → `service` |
| `role:runtime_identity`, `role:health_surface` | UNRESOLVED | dynamic identity; health contract Unknown |
| `forbidden:peer_import_of_server_implementation` | not realized | `client.py:5,37` Gate-only; `:221-224` |
| `forbidden:direct_peer_routing_when_gate_is_required` | not realized | `:411-414`; `relationships.products: []` |
| `forbidden:implicit_authority_inheritance` | UNRESOLVED | no topology slot binds it |
| provider-neutral-persistence `role:storage_port`, `role:storage_adapter`, `role:database_provider` | realized | `ports.py:116`; `adapters/mongodb.py:68`; `providers.allowed` `:372-380` |
| `guarantee:public_contract_is_provider_neutral` | realized (declared) | `:159`, `:378-379` |
| atomic-state guarantees | declared, unproven | `:153-154`, conformance fixtures `:477-480` |

## 4. W-COG observed topology (`Quantum-L9/l9-cognitive-runtime` @ `50621935`)

The donor repository declares **no** ProductTopology, product kind, archetype
or pattern reference. A grep for `l9.pattern/`, `product_kind` and
`archetype` in the donor returned nothing. The only declared selection is the
candidate specimen (§0) for a *different* subject identity,
`Quantum-L9/l9-cognitive-runtime-next` (specimen lines 10-12). That
repository is not in `repository_registry.yaml`.

### 4.1 Components

| Component | Evidence |
|---|---|
| Semantic core `CompilePipeline` (sole spine) | `src/l9_cognitive_runtime/compiler/pipeline.py:172`; `INVARIANTS.md:21-55` |
| Public programmatic facade `CognitiveRuntimeService` + `BundleRepository` Protocol seam | `src/l9_cognitive_runtime/service.py:32,38,48-101` |
| CLI entry | `src/l9_cognitive_runtime/cli.py:100`; `pyproject.toml:30` |
| MCP server (stdio) with 6 tools | `src/l9_cognitive_runtime/mcp/__init__.py:168,268-360`; `pyproject.toml:31` |
| MCP Streamable HTTP app with `/healthz`, `/readyz` and `/v1/mcp` | `src/l9_cognitive_runtime/mcp/http.py:3,190,208-232`; `pyproject.toml:33` |
| Hosted auth (JWT verifier) | `src/l9_cognitive_runtime/mcp/http.py:141,250`; `mcp/auth.py:41-42` |
| Manus MCP adapter | `src/l9_cognitive_runtime/mcp/manus_adapter.py:31`; `pyproject.toml:32` |
| Host adapter renderers (`claude_code`, `cursor`, `codex`) | `src/l9_cognitive_runtime/compiler/adapters.py:45-47` |
| In-memory run store (bounded, TTL) | `src/l9_cognitive_runtime/mcp/run_store.py:40-47` |
| Sealed deployment pack builder | `src/l9_cognitive_runtime/deployment.py:1-14,147` |
| Container image (hosted MCP) | `Dockerfile:2,51-56` (`EXPOSE 8080`, `HEALTHCHECK /healthz`, `CMD … mcp.http`) |

### 4.2 Ports and surfaces

| Surface | Kind | Evidence |
|---|---|---|
| Python API (`CognitiveRuntimeService.compile_runtime` / `plan_context`) | inbound, local composition | `service.py:66-101` |
| CLI | inbound | `cli.py:100` |
| MCP stdio tools | inbound, remote | `mcp/__init__.py:268-360` |
| MCP Streamable HTTP + health/readiness | inbound, remote, **independent runtime** | `mcp/http.py:208-232`; `Dockerfile:51-56` |
| `BundleRepository` (DI seam, Protocol) | outbound port | `service.py:32-35` |
| Gate / Constellation | **absent** (grep: no `gate` or `constellation` imports) | `INVARIANTS.md:568` disclaims Gate ownership |
| External acquisition | forbidden in core | `INVARIANTS.md:128-132,366-370` |

### 4.3 Dependency edges

Internal imports (AST, top-level modules):

- `compiler` imports `graph`, `models`, `pack`, `parsing` and `types`.
- `service` imports `compiler`, `models`, `pack` and `types`.
- `mcp` imports `models`, `pack` and `service`.
- `cli` imports `models` and `service`.
- `deployment` imports `models`, `pack`, `parsing` and `service`.

`compiler` never imports `mcp`, `cli` or `deployment`, so the core stays
isolated from transport.

External: `mcp` brings in `mcp`, `starlette`, `uvicorn`, `jwt` and `anyio`.
`models` and `parsing` bring in `pydantic` and `yaml`. Base dependencies
(`pyproject.toml:23-26`) are `mcp>=2.2.0`, `pydantic`, `PyYAML`, so the MCP
transport is in the **base** install, not an extra. `jwt` is imported
(`mcp/auth.py:41`) but not declared directly.

### 4.4 Declared topology (specimen) for the same commit

The specimen declares:

- kind `dependency` and archetype `l9.dependency-archetype/semantic-subsystem@1`
  (lines 4-5);
- consumption `local_composition`, forbidding
  `remote_invocation_as_canonical_consumption` and `implicit_gate_registration`
  (105-117);
- deployment `consumer_bound_artifact`, "No independent service, Node, runtime
  identity, Gate registration, Docker or hosted deployment is required"
  (118-128);
- `required_pattern_refs: [l9.pattern/dependency-package@1]` and
  `optional_pattern_refs: [l9.pattern/reference-model-conformance@1]` (129-133);
- inbound port `l9.cognitive-runtime.port/mission-demand` and no outbound
  ports (159-165);
- communication forbidding `gate_registration`, `remote_agent_gateway` and
  `implicit_constellation_identity` (190-196);
- a future hosted service as a deferred non-material Unknown (246-248).

## 5. W-COG pattern selection and expected obligations

### 5.1 Selection

| Input | Selection | Expected A3 result |
|---|---|---|
| **C0**: donor @ `50621935`, no ProductTopology | none declared | **REFUSE / UNRESOLVED**: `requires.selected_pattern_identity` is not satisfied. Inferring `dependency-package` from the package shape, or `runnable-node` from the Dockerfile, is forbidden (`architecture_synthesis_may_only_select_admitted_patterns`; L9-UNKNOWN-001). |
| **C1**: specimen selection | `dependency-package@1` required; kind `product_kinds.yaml:100-101`; archetype `dependency_archetypes.yaml:34-36`; `l9.compose/product-kind-dependency@1` (`architecture_patterns.yaml:715`) | **selected** |
| C1 optional | `reference-model-conformance@1` (`optional_pattern_refs`) | **not selected**. Optional is not selection. A3 derives nothing unless selection is explicit. |
| C1 recommended | `semantic-core-provider-adapter@1` (compose recommend; archetype optional) | not selected |

### 5.2 Expected obligations (C1)

| Pattern record | structural_requirement | capability_requirement | forbidden_surface | U |
|---|---|---|---|---|
| `dependency-package@1` (`architecture_patterns.yaml:140-174`) | role: `semantic_core`, `public_api`, `consuming_process`; edge: `consuming_process-imports->public_api`, `public_api-exposes->semantic_core` (5) | `no_independent_constellation_identity`, `consumer_owns_process_lifecycle`, `semantic_owner_can_remain_independent_of_consumer`, `canonical_consumption_is_local_composition`, `canonical_deployment_is_consumer_bound_artifact` (5) | `implicit_gate_registration`, `separate_runtime_identity_without_explicit_node_binding` (2) | `lifecycle` (`:157`) and `runtime_identity` (`:159`) not consumed |

Preconditions: `public_programmatic_contract_exists` is satisfied (declared,
specimen 153-157). `independent_deployment_not_required` is satisfied as
declared (specimen 128).

### 5.3 Expected satisfaction of C1 obligations against the *donor's* observed topology (qualification)

| Obligation | Provisional verdict | Evidence |
|---|---|---|
| `role:semantic_core` | realized | `compiler/pipeline.py:172` |
| `role:public_api`; `edge:public_api-exposes->semantic_core` | realized | `service.py:48`; `service` → `compiler` import |
| `role:consuming_process`; `edge:consuming_process-imports->public_api` | UNRESOLVED | the consumer is outside the subject |
| `forbidden:implicit_gate_registration` | not realized | no Gate imports |
| `forbidden:separate_runtime_identity_without_explicit_node_binding` | **violation candidate** | hosted HTTP runtime `Dockerfile:51-56`, `mcp/http.py:208-232`, no node binding |
| `guarantee:consumer_owns_process_lifecycle` | **conflicted** | holds for Python API and CLI; fails for the hosted HTTP image |
| `guarantee:canonical_consumption_is_local_composition` | UNRESOLVED on donor | four entry surfaces, none declared canonical in donor |
| `guarantee:no_independent_constellation_identity` | realized | no Gate or Constellation |

This is the discriminating comparative witness. The same derived obligations
are satisfied in W-STATE's style by the declared Cog subject, and are in
tension with the donor's hosted surface. That tension has to come out as a
verdict. It must not be resolved by a Cog-specific rule (P2, P7).

## 6. Product-specific handling inventory

The census found no element that *requires* a product-specific branch. Each
item below would tempt one, and each has a generic resolution:

| # | Element | Why it tempts a branch | Generic resolution (A3) | Evidence |
|---|---|---|---|---|
| P1 | Product names inside pattern records (`l9-state_to_mongodb`, `l9-memory_to_graph_provider`, …) | could be read as per-product templates | do not consume `common_examples` or `examples`; the `semantic_compiler` projection excludes them | `architecture_patterns.yaml:94-97,441-443,792-801` |
| P2 | `l9.product-kind-exception/memory-hosted-service@1` displaces `dependency-package` obligations for **one** product, and the Cog donor's hosted MCP shape matches it | apply the exception by shape similarity | apply exceptions only on an exact `subject.product_ref` match. No exception binds `l9.state` or `l9.cognitive-runtime` | `product_kinds.yaml:192-…` (subject `l9-graphiti-memory`); `architecture_rules.yaml:71-87` forbids claiming one without exact subject binding |
| P3 | Non-uniform structural fields used by only some patterns (`atomic_unit`, `rules`, `invariant`, `lifecycle`, `runtime_identity`, `admission_rule`) | a per-pattern interpreter is a pattern-ID template | emit `UNRESOLVED: non-uniform field not consumed` | §1.1; affects 4 of the 6 State-selected patterns and `dependency-package` |
| P4 | Absent `forbidden` / `preconditions` on `immutable-revisioned-state`, `provider-neutral-persistence`, `atomic-state-…` and `authority-candidate-admission` | fill them from State's own forbiddens (`hard_erase`, `providers.prohibited`, archetype `silent_revision_overwrite`) | keep product- and archetype-declared forbiddens as **separate inputs with their own provenance**; pattern `forbidden_surface` stays UNRESOLVED | `product-topology.yaml:298-300,366-367,377-379`; `node_archetypes.yaml` authoritative-state `forbidden` |
| P5 | No canonical binding from pattern role names (`semantic_core`, `storage_port`, `node_adapter`, …) to ProductTopology slots (`ports`, `adapters`, `providers`), and role names differ per pattern (`semantic_core` / `semantic_owner` / `authoritative_owner`) | hard-coding `StateStorePort ↔ storage_port` | derive role obligations **unbound**; binding needs a canonical representation (Q2) | `port_catalog.yaml:36-40` (`ports: []`); `product_topology.schema.yaml:172-177,198-212` |
| P6 | The Cog specimen subject (`…-next`, unregistered) differs from the donor repo | reconcile by name | treat C0 and C1 as distinct subjects; no name inference | specimen 10-12; `repository_registry.yaml:243-249` |
| P7 | The donor's hosted MCP surface contradicts its declared dependency kind | add a "Cog hosted" allowance | report a violation candidate or UNRESOLVED; only an admitted exception displaces obligations | §5.3 |
| P8 | `port_obligation_ir` is not an IR id in the catalog | invent `l9.port-obligation-ir/v1` locally | CTO-QUESTION Q1; do not mint an IR id | `ir_catalog.yaml:47-49` (only `l9.port-ir/v1`) |
| P9 | Existing compiler pattern handling | — | no product branch exists today: `src/` has no `l9-state` or `cognitive` literal, and the pattern check is set inclusion only | `src/l9_semantic_compiler/product/compiler.py:2401-2403,2476-2480,2549-2550` |

## 7. Fixture inputs for A3

### 7.1 Input shape

One fixture per case. Every value below comes from §3 and §5. Digests pin the
inputs.

```yaml
schema: a5.witness-case/v1          # census-local shape, not canonical
case_id: W-STATE/selected            # or W-COG/C0, W-COG/C1, M1..M8
authority:
  repository: Quantum-L9/.github
  revision: 7ed3ac561c24443b4d687511beab8be940ef527f
  records:
    architecture_patterns: sha256:c4adbeff6e953404aaafe275a13a387e9fdd0d9bd8dbe3adfa46af88cfe2a323
    derivation_profiles:   sha256:98c3d74473f099d68d777e0934d4fb8eab9b8daebc69b873a2273aafea0f169b
subject:
  topology_ref: tests/specimens/l9-state-354a177/product-topology.yaml   # C1: docs/evidence/cog-rebirth-01/pack-v0.4/semantic-source/product-topology.yaml
  topology_sha256: 32ce439de69f64fbaf21e2c2ccc9f9986cfc9a2c6ec98e6578a79bea0ccb3a32   # C1: ad01c86c32abc52767d72e96e6b05eefd7d42de01bea55f06b707379c328531d
  source: {repository: Quantum-L9/l9-state, revision: 354a177e0fa7e3e50d7954df00ea9b5f796fccf7}
selection:            # explicit; never inferred
  - l9.pattern/runnable-node@1
  - l9.pattern/semantic-core-gate-adapter@1
  - l9.pattern/authority-candidate-admission@1
  - l9.pattern/immutable-revisioned-state@1
  - l9.pattern/provider-neutral-persistence@1
  - l9.pattern/atomic-state-receipt-journal-outbox@1
expected:
  counts: {structural_requirement: 20, capability_requirement: 27, forbidden_surface: 7}
  obligations: [ "<pattern>#<operator>/<kind>:<item>", ... ]     # §3.2 verbatim
  unresolved:   [ "<pattern>#forbidden_surface: forbidden absent", ... ]
  preconditions_unresolved: [capability_identity_is_registered, health_contract_exists]
```

For W-COG/C1, `expected.counts` is `{5, 5, 2}`, and `unresolved` contains the
two non-uniform `dependency-package` fields. For W-COG/C0, `selection` is
`null` and the expected result is refusal on `selected_pattern_identity`.

### 7.2 Comparative and metamorphic cases

| Case | Property | Expected |
|---|---|---|
| M1 cross-subject invariance | select `semantic-core-provider-adapter@1` for both the State and C1 topologies | identical obligation multiset (7/6/3); only the subject coordinate differs |
| M2 subject relabel | rename `product.id` in either topology | obligations unchanged |
| M3 selection permutation | reorder `selection` | byte-identical canonical output |
| M4 recommended ≠ selected | State without `semantic-core-provider-adapter` in `selection` | zero obligations from that record, although its structure is exhibited |
| M5 missing selection | W-COG/C0 | refuse: `selected_pattern_identity` unresolved |
| M6 unadmitted pattern | `selection: [l9.pattern/not-in-catalog@1]` | refuse: `admitted_pattern` unresolved |
| M7 exception non-leakage | C1 plus the donor's hosted surface | no displacement from `memory-hosted-service@1` |
| M8 absent `forbidden` | `immutable-revisioned-state@1` alone | `forbidden_surface` UNRESOLVED, not an empty pass |

## 8. CTO-QUESTIONs (`.github` successors; none written here)

- **Q1.** `derivation_profiles.yaml:50` produces `port_obligation_ir`, but
  `ir_catalog.yaml` declares no such IR (only `l9.port-ir/v1`, lines 47-49).
  Does A3 emit into `l9.port-ir/v1`, or is an IR catalog successor required?
- **Q2.** There is no canonical role vocabulary, and no binding from pattern
  `structure.nodes` roles to ProductTopology slots. Without one, structural
  obligations cannot be checked against topology without a product-specific
  binding. A successor to `architecture_patterns.yaml` or
  `product_topology.schema.yaml` would be needed.
- **Q3.** ARCH-PATTERN-004/006 (`architecture_patterns.yaml:844-849`) are
  unmet by 15/13 records, including four W-STATE selections. Are successor
  records with `forbidden` and `preconditions` in scope for a phase gate, or
  does A3 keep them UNRESOLVED?
- **Q4.** Structural meaning carried in non-uniform fields (`atomic_unit`,
  `rules`, `invariant`, `lifecycle`, `runtime_identity`, `admission_rule`) has
  no uniform representation. Is a pattern-representation successor intended,
  or do these stay non-derivable?

## 9. Validation

- Pins: each SHA was read with `git rev-parse HEAD` on fresh clones. The
  authority checkout is non-shallow and HEAD = origin/main.
- Obligation tables: generated mechanically from the pinned
  `architecture_patterns.yaml` by a read-only script that applies the §1.1
  mapping, then transcribed.
- Import graphs: AST walk of `src/` in each witness (`python3 -I`).
- A3 fixtures and derivation code: **NOT RUN** (A3's lane).
