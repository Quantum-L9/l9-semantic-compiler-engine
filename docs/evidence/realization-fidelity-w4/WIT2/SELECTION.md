# W4-WIT2 — second realization witness: selection

## Outcome: no candidate is sufficient for birth-closure; the lane stops here

None of the seven candidates declares any of the five authoritative declaration
inputs `birth-closure` reads (`product-topology.yaml`, `repository-spec.yaml`,
`workflow-spec.yaml`, `semantics.lock.yaml`, `contracts/compiler-core.yaml`;
`src/l9_semantic_compiler/cli.py:64-70` `NODE_INPUT_FILES`), and none declares a
fixture-case catalog or a conformance driver. Per `LANE-SPEC.md` no witness is
chosen, no specimen is cut, no rehearsal is run and no input is invented. The
closest candidates and their missing declarations, by owner, are in §5.

## 1. Revisions read

Every candidate was read at its default-branch head (shallow clone, read-only,
2026-12-04). Nothing was written to any candidate.

| Candidate | Revision read | Committed |
|---|---|---|
| Quantum-L9/Constellation.Gate | `1b599afb19e82d973463f85f999cd690e258bc79` | 2026-12-04T04:11:59Z |
| Quantum-L9/Enrichment.Inference.Engine | `3c58141e47238b73ea7389bfbdde0d45d0d31c39` | 2026-12-04T21:40:11Z |
| Quantum-L9/Cognitive.Engine.Graphs | `f33e91ebdf8e9a70f8316ceb6a1a790b3d1ac550` | 2026-12-04T22:15:49Z |
| Quantum-L9/platform-state-service | `bafb98b5d9a3aaea0c27ea9766c9488625e0d1c8` | 2026-04-10T17:08:20Z |
| Quantum-L9/l9-observability-core | `45d925fc10a2b75d7973879ca3e754f44dd61201` | 2026-11-25T04:15:57Z |
| Quantum-L9/Gate_SDK | `12a0f0e230dbf0eaff604d68357f503cced86dcd` | 2026-11-24T21:04:10Z |
| Quantum-L9/SEO-Bot | `60be6112035cc904d44b9b7c5fdf36cec08b3ad5` | 2026-12-04T20:32:05Z |

**State reference.** The brief compares against l9-state `354a177`.
`Quantum-L9/l9-state` is outside this lane's repository set, and this lane had
no read access to it (anonymous git read refused; REST `403 not enabled for this
session`). Decision D4 granted read access to the audit lane only. The State
column below is therefore read from this repository's State specimen
`tests/specimens/l9-state-711da68` (`Quantum-L9/l9-wip@711da684`, the E02
baseline subject) as a stand-in for `354a177`. The auditor checked that stand-in
against l9-state `main` at `354a177e`: it matches on every scored dimension
(audit of #92, `tests/audit/test_audit_92_runtime_shape.py` docstring).

## 2. Method

1. Name search at the revision: `find` for the five input filenames plus
   `*FIXTURE_CASES*` and `*conformance*`, excluding `.git` and `node_modules`.
2. Content search at the revision for the declaration schemas
   (`schema: l9.product-topology/v1`, `schema: l9.repository-semantics/v1`, any
   `l9.*lock` schema) and the fields `conformance_driver` and
   `final_conformance_required`.
3. Organisation code search (default branches, `gh api search/code`) for
   `"l9.repository-semantics/v1"`, `"l9.product-topology/v1"`,
   `filename:semantics.lock.yaml` and `conformance_driver`. Hits are confined
   to `Quantum-L9/l9-state`, this repository, `Quantum-L9/.github`,
   `Quantum-L9/l9-conformance`, `Quantum-L9/l9-graphiti-memory`
   (`product-topology.yaml` only), and the Gate fixture in §3. No hit names a
   candidate's own declaration.
4. Representational dimensions are read from manifests and source; each cell
   cites one path:line.

## 3. Authoritative compiler inputs

`—` means absent at the revision under all three searches. A file that exists
but belongs to another owner is named with its owner.

| Candidate | product-topology.yaml | repository-spec.yaml | workflow-spec.yaml | semantics.lock.yaml | contracts/compiler-core.yaml | fixture cases | conformance driver |
|---|---|---|---|---|---|---|---|
| Constellation.Gate | — (¹) | — | — | — | — | — | — |
| Enrichment.Inference.Engine | — | — | — | — | — | — | — |
| Cognitive.Engine.Graphs | — | — | — | — | — | — | — |
| platform-state-service | — | — | — | — | — | — | — |
| l9-observability-core | — | — | — | — | — | — | — |
| Gate_SDK | — | — | — | — | — | — | — (²) |
| SEO-Bot | — | — | — | — | — | — | — (³) |

¹ `constellation-gate/tests/fixtures/node_topologies/l9-state.product-topology.yaml:1`
(`schema: l9.product-topology/v1`) is State's topology, carried by Gate as a
test fixture for node-action registration
(`constellation-gate/tests/architecture/test_state_action_ownership.py`). Its
semantic owner is `Quantum-L9/l9-state`; it is not Gate's declaration and is
not used as one.

² `tests/integration/test_canonical_rail_conformance.py` is a repository test
of the SDK's own rail, not an l9-conformance driver factory
(`repository_structure.conformance_driver`, `module:factory`).

³ `tests/build-intelligence/structured-content-checklist-conformance.test.ts`
is a vitest suite, not an l9-conformance driver.

## 4. Representational dimensions and scored matrix

### 4.1 Scoring rule (fixed before any score)

1. **Sufficiency gate.** A candidate is eligible only if all five declaration
   inputs, a fixture-case catalog and a conformance driver are declared by the
   candidate's own owner at the revision read. `missing` = count of those seven
   that are absent (0–7).
2. **Representational difference** `R` (0–7): one point for each dimension —
   port kinds, provider families, persistence, transport, runtime shape, data
   model, language — on which the candidate differs from State. A dimension
   that cannot be read (not implemented) scores nothing and is marked
   `UNKNOWN`.
3. **Selection.** Among eligible candidates, maximise `R`; ties break toward
   fewer `missing` (by construction 0 for every eligible candidate).
4. **No eligible candidate.** Record that, and name the closest candidate(s):
   fewest `missing`; ties break by **precursor count** `P` (0–6), one point
   each for P1 a Python import root (the rehearsal runner puts the declared
   import root on `PYTHONPATH`, `tools/build_rehearsal_venv.py` docstring),
   P2 a Python manifest with runtime dependencies (the source of
   `packaging.runtime_dependencies`), P3 a Gate SDK node handler registration
   (what a `node-build` inbound-adapter reference names), P4 a machine-readable
   contract or schema catalog, P5 a fixture-data directory, P6 contract or
   conformance tests; then by higher `R`. A remaining tie names every tied
   candidate.

### 4.2 Dimensions

| Dimension | State (proxy, specimen 711da68) | Constellation.Gate | Enrichment.Inference.Engine | Cognitive.Engine.Graphs | platform-state-service | l9-observability-core | Gate_SDK | SEO-Bot |
|---|---|---|---|---|---|---|---|---|
| Port kinds | inbound Gate action port, outbound StateStore / ContractCatalog / ScopeAuthorization (`product-topology.yaml:303-342`) | HTTP ingress API + outbound node dispatch; it is the router, not a node (`src/constellation_gate/api/main.py:72`, `routing/dispatch.py:12`) | Gate action handlers + REST routes + outbound LLM (`app/services/chassis_handlers.py:14`, `app/api/v1/converge.py:83`) | Gate action handlers + outbound graph and LLM (`engine/handlers.py:5704`, `engine/security/P2_9_llm_schemas.py:218`) | UNKNOWN (spec only, `platform_state_service.yaml:7` `implementation_status: not_implemented`) | none; library API | library: the node runtime and handler registry others realize (`src/constellation_node_sdk/runtime/app.py:256`) | HTTP API + job-queue workers (`src/api/index.ts:20`, `src/modules/link-building/index.ts:34`) |
| Provider families | MongoDB document store, private (`product-topology.yaml:354`) | none (in-process `NodeRegistry`, `routing/node_registry.py:99`) | PostgreSQL (SQLAlchemy async), Redis, Perplexity (`app/services/pg_store.py:51`, `app/services/idempotency.py:29`, `app/services/providers/transport.py:3`) | Neo4j, PostgreSQL (asyncpg), OpenAI (`engine/graph/driver.py:23`, `engine/boot.py:109`) | UNKNOWN (`platform_state_service.yaml:22` `concrete_storage_engine` unknown) | none (`pyproject.toml:16`, pydantic only) | none | PostgreSQL (drizzle), Redis/BullMQ (`src/services/submission-receipt-store.ts:17`) |
| Persistence | durable revisioned state, provider-neutral port | none durable | relational + Alembic migrations | property graph + relational | UNKNOWN | none | none | relational (`src/core/database/schema-extensions.ts:25`) |
| Transport | Gate TransportPacket inbound only (`product-topology.yaml:246`) | TransportPacket routing + HTTP ingress | TransportPacket `/v1/execute` + REST (`app/main.py:9`) | TransportPacket via SDK (`engine/config/settings.py:323`) | UNKNOWN (`platform_state_service.yaml:23` `concrete_event_bus`) | none | defines TransportPacket (`src/constellation_node_sdk/transport/packet.py:26`) | HTTP (Fastify), no TransportPacket |
| Runtime shape | one independent long-running process (`product-topology.yaml:226-228`) | one independent process (`constellation-gate/scripts/entrypoint.sh:9` `exec uvicorn`) | one independent process; migration is an operator release step outside it (`Dockerfile.prod:68-70`) | one independent process; GDS scheduler started inside it (`engine/boot.py:256` at `f33e91e`) | UNKNOWN | library (no process) | library (no process) | one independent process; BullMQ workers inside it (`package.json` `start: node dist/index.js`; `src/core/scheduler.ts:349`) |
| Data model | revisioned state records, events, cursors (`contracts/schemas/*.schema.json`) | node registry, routing tables (`contracts/transport-packet.schema.json`) | enrichment / convergence records (`contracts/converge_request.json`) | graph entities and inference rules (`contracts/contract_01.yaml`) | UNKNOWN | telemetry events (`schemas/v1/attempt-event.schema.json`) | packet envelope | website / content intelligence (`contracts/WEBSITE_INTELLIGENCE_LOCK.json`) |
| Language | Python | Python (`constellation-gate/pyproject.toml:10`) | Python (`pyproject.toml:10`) | Python (`pyproject.toml:7`) | none (YAML spec) | Python (`pyproject.toml:10`) | Python (`pyproject.toml:10`) | TypeScript (`package.json`) |

**Runtime-shape criterion.** The dimension compares the process model of the
deployed unit: how many independent long-running processes the product runs,
or none for a library. An in-process component (a scheduler or queue worker
started inside the same process) does not change the shape. Neither does an
out-of-band operator step (a release-time migration). The router/node role is
scored under port kinds, not here.

Same-as-State cells: Gate language, runtime shape; EIE language, runtime shape;
CEG transport, language, runtime shape; observability-core language; Gate_SDK
transport family, language; SEO-Bot runtime shape.

### 4.3 Scores

| Candidate | missing (of 7) | eligible | R (of 7) | P (of 6) |
|---|---|---|---|---|
| Constellation.Gate | 7 | no | 5 | 5 (P1 P2 P4 P5 P6) |
| Enrichment.Inference.Engine | 7 | no | 5 | 6 |
| Cognitive.Engine.Graphs | 7 | no | 4 | 6 |
| platform-state-service | 7 | no | 0 + 6 UNKNOWN | 0 |
| l9-observability-core | 7 | no | 6 | 4 (P1 P2 P4 P6) |
| Gate_SDK | 7 | no | 5 | 4 (P1 P2 P4 P6) |
| SEO-Bot | 7 | no | 6 | 3 (P4 P5 P6) |

No candidate passes the sufficiency gate, so rule 3 selects nothing.
SEO-Bot ties observability-core for the highest R but has no Python import
root, so even with declarations it would need a non-Python rehearsal path this
repository's runner does not provide; that is recorded, not scored.

**Correction (audit F92-1).** The first version of this table (head `eb04081`)
scored runtime shape without a stated criterion. It counted EIE as same-as-State
and CEG, Gate and SEO-Bot as different. Under the criterion above, all four are
one independent process, so their runtime shape matches State's. R changes for
Gate (6 → 5), CEG (5 → 4) and SEO-Bot (7 → 6); EIE stays at 5.

## 5. Closest candidates and missing declarations (rule 4)

All seven tie on `missing` = 7. On `P`, Enrichment.Inference.Engine and
Cognitive.Engine.Graphs tie at 6. On `R`, EIE has 5 and CEG has 4.
**Rule 4 names Enrichment.Inference.Engine alone.** The `eb04081` version
reported an EIE/CEG tie; audit F92-1 showed that tie came from scoring runtime
shape inconsistently (§4.3). CEG's column is kept below as the runner-up's
evidence.

**Selector outcome vs. the chosen product.** This selector names EIE. The
product actually prepared is CEG, and that choice did not come from this
selector. It came from the operator directive D6, which made CEG the strategic
tie-breaker when the selector reported a tie. The CEG work order (#94) was
written and merged on that basis, and CEG accepted it under its operator's D14.
Both facts stand as recorded; neither is rewritten here. Whether to revisit the
D6 choice now that the selector no longer reports a tie is for the campaign
CTO.

| Missing declaration | Owner | Enrichment.Inference.Engine precursor | Cognitive.Engine.Graphs precursor |
|---|---|---|---|
| `product-topology.yaml` (product id, kind, archetype, ports, providers, `conformance.final_conformance_required: true`, inbound adapter `implementation_ref` naming the handler-registration callable) | the candidate repository | `app/services/chassis_handlers.py:14` | `engine/handlers.py:5704` |
| `repository-spec.yaml` (`packaging.runtime_dependencies` with `constellation-node-sdk` pinned to a 40-hex commit; `repository_structure.conformance_driver`) | the candidate repository | `pyproject.toml:104` (SDK sourced from the moving `v1` tag) | `pyproject.toml:84` (SDK sourced from the moving `v1` tag) |
| `workflow-spec.yaml` | the candidate repository | none | none |
| `semantics.lock.yaml` (authority lock on admitted `Quantum-L9/.github`) | the candidate repository, against authority owned by `Quantum-L9/.github` | none | none |
| `contracts/compiler-core.yaml` (contract catalog) | the candidate repository | `contracts/converge_request.json` | `contracts/contract_01.yaml` |
| fixture-case catalog (the form of State's `fixtures/conformance/STATE_FIXTURE_CASES.yaml`) | the candidate repository; profile `l9.fixture-profile/core@1` owned by `Quantum-L9/l9-conformance` | `tests/fixtures/` (unit fixtures, not cases) | `tests/fixtures/` (unit fixtures, not cases) |
| conformance driver factory under a declared harness root | the candidate repository | none | none |

Gap class for every row: **missing product declaration**. None is filled
locally: authoring a candidate's topology or lock here would make this lane a
semantic owner it is not (`L9-OWNER-001`) and would rehearse inputs no owner
admitted.

## 6. What this leaves undone

- No specimen `tests/specimens/witness2-*`, no `rehearsal-<sha7>/` and no
  `WITNESS2-realization.md`: each depends on a selected witness.
- The State comparison is proxied (§1). D4 granted read access to
  `Quantum-L9/l9-state` to the audit lane only; the WIT2 lane had none. The
  auditor checked the proxy against `354a177e`: it matches on every scored
  dimension.
