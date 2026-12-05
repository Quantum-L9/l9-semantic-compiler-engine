# P1: who decides which invariants and contracts a projection carries

Campaign `scu-2026-12`, workstream P (projection resilience), lane P1. Spec: [`P1-membership-dependency-census.spec.md`](P1-membership-dependency-census.spec.md).

**Revisions read**
- Compiler: `Quantum-L9/l9-semantic-compiler-engine` @ `08e7f34` (v0.19.0).
- Authority: `Quantum-L9/.github` @ `7ed3ac561c24443b4d687511beab8be940ef527f`, which is `origin/main` at read time, from a non-shallow authority checkout.

Unless prefixed, `.github` paths below are relative to its `semantics/` directory, and `PP` = `semantics/projection_profiles.yaml`, `CP` = `semantics/composition_profiles.yaml`. Compiler paths are relative to `src/l9_semantic_compiler/`.

**Governing projection for this lane:** `l9.projection/coding-agent-execution@1`, bundle `@acbd296b0714`, ADMITTED_AND_CURRENT.
- Source classes applied:
  - `l9.source/authority-model@1`: `agent_must_not_self_expand_authority`, `candidate_generation_is_not_admission`.
  - `l9.source/contracts@1`: `l9.contract/authority-boundary@1`, `l9.contract/monotonic-subordination@1`.
- Invariants cited: L9-MONOTONIC-001 (no weakening), L9-PROMOTION-001 / L9-DERIVED-001 (a census finding is not admission).

**Context gap (UNKNOWN).** The campaign context documents in `.github` PR #308 (`docs/campaigns/01-foundation-compiler-cto-campaign.md`, `docs/roadmap/12-05-26/01-activating-the-semantic-foundation.md`) were not readable from this surface:
- REST returns 403 because `.github` is outside the session scope.
- The sanctioned git transport reaches only the default branch.
- Neither file exists on `main` @ `7ed3ac5`.

This census relies on the lane brief alone.

## 0. Findings

1. **The compiler hard-codes no invariant id, contract id, or membership count (§2).**
   - Membership lives in `.github` data in two places: profile selectors and payload schemas.
   - The compiler has no contract closure. No code reads a contract's `source_invariants`.
2. **13 projection profiles, and their 13 compose twins, state membership twice.** The profile selector lists N invariant ids and M contract ids. The payload schema then repeats the same ids as an `enum` (or `const`) and the same counts as `min_items` (§4).
   - The set equality was checked mechanically for all 13 profiles.
   - `pr-audit@1` is a partial case: only its composition schema repeats the counts (§5).
3. **The selector is the authoritative side**, but only prose says so (§4.1).
   - Selectors execute before validation, and the payload schema's own `purpose` says "the schema adds no authority".
   - No machine rule decides which side wins if the two diverge.
4. **Two profiles already fail contract closure today** (§7.1).
   - `l9.projection/strategic-planner-value@1` selects `l9.contract/projection@1`, whose `source_invariants` include `L9-DERIVED-001` (`contracts.yaml:467`). The profile does not select `L9-DERIVED-001` (PP:2694-2705).
   - `l9.projection/contracts-conformance@1` selects the whole contract catalog (`$.contracts`, 32 contracts). That catalog includes `l9.contract/independent-audit@1`, whose `source_invariants` cite `L9-AUDIT-001`. None of the profile's 33 exact-id invariant selectors names it. This is the gap P0 (#115) witnesses.
   - `l9.projection/contracts-conformance@2` already selects `L9-AUDIT-001` explicitly; it is the hand-edited successor.
5. **Under P2 the duplicated schema enum is not merely redundant: it blocks the closure.**
   - Probe: adding the `L9-DERIVED-001` record that P2 would compute to the real projected payload fails the v1 schema with `$.invariants[12].id: value not in declared enum` (§7.2).
   - So for that profile P2 cannot ship without a successor schema.
6. **`enum` + `min_items` does not force an exact set.**
   - No payload schema uses `max_items`, `uniqueItems` or `contains`, and the in-house validators implement none of them.
   - A payload that duplicates a selected record still passes (probe in §7.2).
   - Exact membership therefore rests on selector equivalence alone. The schema duplicates the selector without strengthening it.

## 1. What the compiler consumes, and at which revision

| Path | Reads | Revision binding | Evidence |
|---|---|---|---|
| Projection / composition engine (`project`, `compose`, `verify-projection`, `projection-coordinates`) | `semantics/generic_compiler_manifest.yaml` → contract `l9.compiler/generic@1` → `inputs.profiles` (PP, CP) and `inputs.canonical_sources.registry` → each catalog's `source_classes.*.canonical_artifact`; payload schemas from `requires.artifact_schemas` | Caller-supplied `--revision` / `authority.revision` (exact 40-hex commit), read from a git object store, never from a working tree. Optional per-request profile and source digest pins. | `engine/registry.py:202` (manifest path), `:584-659` (`CanonicalAuthority`), `:636` (`l9.compiler/generic@1`); `cli.py:445-447`; `engine/compiler.py:194-205` |
| Product compiler (`product-build`, `product-lock`, …) | 9 vendored catalogs under `authority/admitted/.github/`. None of them is a projection or composition profile or a payload schema. | `_CANONICAL_AUTHORITY_REVISION = 95015fcb…` and `_CANONICAL_CATALOG_PINS` | `product/compiler.py:134`, `:136-196`, `:292-338` |
| `semantics.lock.yaml` | Pins `projection_profiles.yaml` only as `blob_sha: 82965d15…` (no path, digest or revision) | **Not enforced.** `_pinned_catalog` ignores it, and it is stale against `7ed3ac5`, where the blob is `d1886eee…`. | `semantics.lock.yaml:56`; `git rev-parse 7ed3ac5:semantics/projection_profiles.yaml` |

So the profiles and schemas "consumed at current main" are whatever the authority revision passed by the caller declares. For this census that is `7ed3ac5`, where PP blob = `d1886eee`, CP blob = `7b295658`, `selector_model.yaml` blob = `2cbd9079`, and `generic_compiler_manifest.yaml` blob = `2ecbb3d2`.

The profiles in scope are every `l9.projection/*` entry in PP, about 60 records (§4, §5), and every `l9.compose/*` entry in CP. The payload schemas in scope are every `*_projection.schema.yaml` and `*_composition.schema.yaml` listed under `requires.artifact_schemas` (`generic_compiler_manifest.yaml:68ff`).

## 2. Compiler code: hard-coded ids and counts (A4)

**Invariant ids.** No `L9-*-NNN` literal is used in logic. Every occurrence is in a docstring:

| file:line | literal |
|---|---|
| `passes/birth_requirements.py:14-15` | `L9-UNKNOWN-001`, `L9-PROMOTION-001` |
| `passes/node_docs.py:8` | `L9-UNKNOWN-001` |
| `product/birth_closure.py:32-33` | `L9-DERIVED-001`, `L9-EVIDENCE-001` |
| `passes/node_birth.py:3`, `passes/node_deploy.py:3` | `L9-NODE-PIPELINE-01` (a campaign name) |

**Contract ids.** None is used for membership.

| file:line | literal | use |
|---|---|---|
| `engine/stages.py:21` (used at 402, 753, 768) | `l9.contract/semantic-compiler-resumable-stage@1` | stamped into receipts as `contract_ref`; never checked |
| `passes/node_docs.py:8` | `l9.contract/projection@1`, `l9.contract/derived-artifact@1` | docstring |
| `product/compiler.py:473` | `l9.contract/product-release@1` | comment |

**Counts.** No code compares a count of invariants or contracts.
- About 50 `len(...)` comparisons are uniqueness or ambiguity checks.
- `passes/realization_closure.py:269` (`len(base_images) != 2`) counts Dockerfile stages.
- `min_items` is evaluated only when a governing descriptor declares it: `passes/validate.py:231-233`, `passes/schema_candidate_v2.py:473`, `engine/schema_grammar_projection.py:374,385`.
- The literal `min_items: 1` entries at `passes/schema_capabilities.py:69-201` are dialect self-test probes.

**Hard-coded refs that P2 must cross.** These are not membership, but they constrain how a closure step could be introduced:

| file:line | literal | why P2 cares |
|---|---|---|
| `passes/projection.py:248`, `:261-273`, `_require_pipeline` `:368-391` | `l9.compiler/projection-engine@1`, plus the fixed 11-step tuple `_PROJECTION_STEPS` | The tuple must equal `projection_engine_contract.yaml:15-25`. A closure step needs a successor engine contract **and** this tuple, in lockstep. |
| `passes/projection.py:249`, `:274-287` | `l9.compiler/composition-engine@1`, the 12-step tuple | Same, if composition must re-derive closure. |
| `passes/projection.py:250, 256`, `_require_selector_language` `:394-405` | `l9.selector-model/global@1`, `{"name":"l9.selector","version":1}` | A closure operator added to the selector model is a new language version, and this pin refuses it. |
| `passes/projection.py:290-345`, `_check_profile_fields` `:1001-1006` | closed sets `_PROJECTION_MECHANICAL` / `_DECLARED` | A new profile field (e.g. one that declares closure) raises `UnknownSemanticOperator` until it is added here. |
| `passes/payload_validation.py:52-54`, `:66-86` | `l9.payload-validation/source-class-dispatch@1`, candidate-v2 key sets (legacy `const`/`enum` refused) | The successor dialect P3 would target. |
| `tools/build_schema_grammar_candidate.py:67-68, 98, 165` | default pair `l9.projection/architecture-intelligence@1` / `l9.compose/...@1`, plus `OVERLAY` with `required: [interfaces, effects]` | A tooling default, not a membership check. |

## 3. How membership is decided in the compiler today

| Step | Site | Decides membership? |
|---|---|---|
| Profile lookup by exact `id` across profile catalogs | `engine/registry.py:868-892` | no |
| `source_pins` must equal the declared sources | `passes/projection.py:1149-1157` | no (STRUCTURAL) |
| **Selector execution.** `select_records(source_doc, profile.sources[cls].selectors)` takes the union of selectors; any selector that does not resolve fails closed. | `passes/projection.py:1168-1171`, `engine/selectors.py:233-264` (grammar `:9-11`) | **yes: the authoritative membership decision** |
| Registered-schema source classes must equal the profile classes, in order | `passes/payload_validation.py:324-338` | no (STRUCTURAL) |
| Payload validation, dispatch protocol (candidate-v2: `const`, `enum`, `min_items`; no `max_items` / `uniqueItems`) | `passes/projection.py:1172-1179` → `passes/schema_candidate_v2.py:465-494` | re-checks only what the schema restates |
| Payload validation, legacy v1 path (on `verify`, and per-artifact criterion): `schema_defining` by `properties.schema.const`, then `validate.schema_violations` (`const`/`enum`/`required`/`min_items`) | `passes/projection.py:927-950`, `:1305-1310`; `engine/registry.py:830-843`; `passes/validate.py:197-245` | re-checks only what the schema restates |
| Contract `source_invariants` closure | none. `passes/projection.py:70-71` says contract closure "stays the manifest's gate claim". | **absent** |

Run evidence:
- `project` was run against `7ed3ac5` for `l9.projection/authority-resolution@1` and `l9.projection/strategic-planner-value@1`.
- It emitted one artifact per source class.
- Every receipt reports `payload_schema: pass` against the v1 schema (`l9.projection.authority-resolution/v1`, `l9.projection.strategic-planner-value/v1`) and `selection_equivalence: pass`.
- So the duplicated v1 enums are live, enforced constraints, not dead text.

## 4. Double-enforcement sites (A2)

### 4.1 Authoritative side: the selector

| Evidence | Citation |
|---|---|
| The pipeline runs `execute_selectors` before `validate_projected_payload`; the guarantee is `projection_non_authoritative` | `projection_engine_contract.yaml:19, 21, 31` |
| Profiles are canonical; projections create no authority | PP:12, PP:14 |
| The output schema is resolved from the verified profile and source class, never from the payload | PP:3772-3773 (PROJECTION-017) |
| Each double-enforced payload schema's `purpose`: "Exact selected membership is independently governed by selector equivalence; the schema adds no authority." | e.g. `authority_resolution_projection.schema.yaml:13-14`; same sentence at lines 14-15 of the architecture-break-test, evidence-assessment, globalization-assessment, hard-constraint-context, identity-assurance, semantic-change-context, strategic-metacognition, strategic-planning-context and work-state-continuity projection schemas |
| "selection equivalence, not this schema, proves the payload is the declared selection" | `docs/adr/ADR-020-…md:18`; also `docs/adr/ADR-019-…md:37` |

**Gap.** No machine-checkable rule names the winner on divergence. In `domain_consumer_bindings.yaml` the closest rules are `a_binding_creates_no_semantics` (:34) and COMPOSE-001 (:325). Today a divergence fails closed on whichever check trips first; nothing records why. This is CTO-QUESTION candidate Q5 (§8).

### 4.2 Full double enforcement: selector ids = schema `enum`, and selector count = `min_items`

- **Projection columns (inv, con).** Set equality of selector ids and schema enum was verified mechanically (`enum_eq_sel = true` for both arrays in all 13 projection schemas). `min_items` equals the selector count in every row. The cells give `min_items` line / `enum` line in that schema.
- **Compose twin.** The compose profile binds the same membership through `composes.projection_profile`. Its composition schema repeats the pin under the source-class namespace. The cell gives `min_items` line / `enum` line in `<stem>_composition.schema.yaml`.

| Projection profile (PP line) | Selector inv (n, PP lines) | Selector con (n, PP lines) | `<stem>_projection.schema.yaml` inv | … con | Compose twin (CP line) | Composition schema inv; con |
|---|---|---|---|---|---|---|
| architecture-break-test@1 (2250) | 11, 2258-2268 | 4, 2271-2274 | 58 / 69 | 91 / 108 | 139 | 69 / 80; 107 / 124 |
| authority-resolution@1 (2134) | 12, 2142-2153 | 4, 2156-2159 | 21 / 31 | 52 / 67 | 97 | 32 / 42; 68 / 83 |
| evidence-assessment@1 (2176) | 9, 2184-2192 | 4, 2195-2198 | 54 / 65 | 85 / 102 | 111 | 64 / 75; 100 / 117 |
| semantic-change-context@1 (2214) | 8, 2222-2229 | 4, 2232-2235 | 54 / 65 | 84 / 101 | 125 | 64 / 75; 99 / 116 |
| globalization-assessment@1 (2296) | 9, 2304-2312 | 3, 2315-2317 | 58 / 69 | 89 / 106 | 153 | 69 / 80; 105 / 122 |
| work-state-continuity@1 (2336) | 10, 2343-2352 | 4, 2355-2358 | 62 / 73 | 94 / 111 | 167 | 74 / 85; 111 / 128 |
| strategic-planning-context@1 (2380) | 10, 2388-2397 | 3, 2400-2402 | 74 / 85 | 106 / 123 | 181 | 89 / 100; 126 / 143 |
| strategic-metacognition@1 (2484) | 9, 2492-2500 | 3, 2503-2505 | 62 / 73 | 93 / 110 | 195 | 74 / 85; 110 / 127 |
| identity-assurance@1 (2539) | 12, 2547-2558 | 4, 2561-2564 | 62 / 73 | 96 / 113 | 209 | 74 / 85; 113 / 130 |
| hard-constraint-context@1 (2617) | 7, 2624-2630 | 3, 2633-2635 | 54 / 65 | 83 / 100 | 223 | 64 / 75; 98 / 115 |
| strategic-planner-value@1 (2652) | 12, 2694-2705 | 4, 2708-2711 | 1218 / 1228 | 1249 / 1265 | 237 | 1257 / 1267; 1293 / 1309 |
| strategic-planner-interaction@1 (2724) | 6, 2746-2751 | 1, 2754 | 158 / 168 (`strategic_interaction_projection`) | 183 / `const` 199 | 262 | 173 / 183; 203 / `const` 219 |

`authority-resolution` was hand-checked line by line (PP:2142-2159; schema :21, :31, :52, :67). The other rows come from a census read and agree with the mechanical set check.

### 4.3 Secondary double enforcement inside `strategic_planner_value_*`

| Site | Constraint | Duplicates |
|---|---|---|
| `governed_by.invariants` (projection :53/:56; composition :82/:85) | `enum` of the same 12 ids, `min_items: 12` | the selector's 12 ids, restated as a value list selected through `$.governed_by` (PP:2664) |
| `governed_by.contracts` (projection :71; composition :100) | `min_items: 3`, no enum | a count only |
| Nested `governing_invariants` (projection :833, 880, 927, 974, 1021, 1070; composition :862, 909, 956, 1003, 1050, 1099) | the 12-id `enum`, `min_items: 1` | referential domain = the selected set |
| `required:` key lists L9-SV-003…014 (projection :519; composition :548), L9-SV-015…020 (:799; :828), plus `source_candidate_id: const L9-SV-0xx` | key presence | wholesale selectors `$.retained_former_candidate_semantics`, `$.relocated_additional_candidate_semantics` (PP:2676-2677) |

## 5. Partial and non-duplicated sites

| Profile | Selector | Schema | Status |
|---|---|---|---|
| pr-audit@1 (PP:1987), compose (CP:79) | inv 24 ids (2034-2057), con 16 ids (2060-2075) | projection: `min_items: 1` (:57, :72), `id: {type: string}`; **composition: `min_items: 24` (:108), `min_items: 16` (:128)**, no enum | PARTIAL: the counts duplicate selector cardinality, the ids do not |
| coding-agent-execution@1 (1495) | 19 / 10 ids | arrays at :25 / :34, required fields only | not duplicated |
| auditor-execution@1 (1555) | 23 / 14 ids | :25 / :34, required fields only | not duplicated |
| architecture-intelligence@1 (1626), compose (CP:62) | wildcard + whole collection (1724-1744) | no min / enum | not duplicated |
| cursor-governance-operating-plane@2 (511) | `scope=="global"` filter (598) / wildcard (602-612) | required fields only (:68, :75) | not duplicated |
| 13 dispatch-protocol profiles, with compose twins: identity-assurance@2, strategic-planning-context@2, strategic-metacognition@2, architecture@1, strategic-value@1, signals@1, governance@1, evidence-provenance@1, contracts-conformance@1/@2, capabilities-dependencies@1, identity-attribution@1, technical-coordination@1 | exact-id selectors (PP:2759-3587) | candidate-v2 `source_shapes[].descriptor`; id `type: string`; `additional_properties: true` | **not duplicated.** These are already the de-duplicated pattern P3 targets. |
| Selector-only profiles with no schema file for `output.schema`: gar-architecture-observer@1, conformance-system@1, cursor-governance-operating-plane@1, stage-global-baseline@1, stage-project-contracts@1, stage-laws@1, stage-ports@1, stage-requirement-resolution@1, stage-product-topology@1/@2, stage-semantic-resolution@1/@2, stage-product-manifest@1; compose stage-context@1 (CP:29), consumer-view@1 (CP:48) | as declared | none (legacy criterion `unresolved`, `passes/projection.py:933-938`) | not duplicated |

## 6. Constraint classification (A3)

| Constraint family | Sites | Class | Justification |
|---|---|---|---|
| Profile `sources.<cls>.selectors` (exact-id, scope-filter, wildcard, whole-collection) | PP, every profile | SELECTION-MEMBERSHIP (authoritative) | They are the membership decision. `select_records` executes them first and fails closed. |
| `invariants[].id` / `contracts[].id` `enum` equal to the selector set | §4.2, 26 schema files | SELECTION-MEMBERSHIP (duplicate) | Restates the selector set; the schema purpose says it "adds no authority". |
| `invariants` / `contracts` `min_items` equal to the selector count | §4.2; pr-audit composition :108, :128 | SELECTION-MEMBERSHIP (duplicate) | Restates selector cardinality; it is not exact without `max_items` / `uniqueItems`. |
| Single-contract `const` (strategic_interaction projection :199, composition :219) | §4.2 | SELECTION-MEMBERSHIP (duplicate) | Same as the enum, for one id. |
| `governed_by.invariants` enum + `min_items` (spv) | §4.3 | SELECTION-MEMBERSHIP (duplicate) | Same 12 ids, restated as a value list. |
| Nested `governing_invariants` enum (spv) | §4.3 | SELECTION-MEMBERSHIP (referential, derived) | Its value domain is defined as "the selected invariant set". It should be computed from `I_effective`, not hand-listed. |
| `required:` candidate keys L9-SV-0xx + `source_candidate_id` const (spv) | §4.3 | SELECTION-MEMBERSHIP (duplicate) | Restates which records the wholesale selector already carries. |
| `min_items: 1` (pr-audit projection :57, :72; nested `governing_invariants`) | §5, §4.3 | STRUCTURAL | Non-emptiness; it names no member. |
| Item `required: [id, statement, scope, owner]` / `[id, purpose, …, outcomes]`, `type`, `properties.schema.const`, `additional_properties` | every v1 schema | STRUCTURAL | Shape and envelope identity; record-agnostic. |
| Compiler pin equality and class coverage: `source_pins == declared` (`passes/projection.py:1149`); schema classes == profile classes (`passes/payload_validation.py:328`); requested classes ⊆ declared (`passes/projection.py:1042-1079`); field allowlists (`:290-345`) | compiler | STRUCTURAL | Coverage and shape of the request, not record membership. |
| Per-record `scope: const global`, `owner: const Quantum-L9/.github` | every v1 invariant/contract array in the 13 double-enforced pairs and pr-audit | NORMATIVE | Encodes L9-OWNER-001 and the global-law boundary (a local record must not pose as global law). It is not derivable from an exact-id selector and must be kept in any successor. |
| `forbidden_constraints.definitions.*.excluded_selections` (e.g. `repository_local_policy_as_global_law`, PP:3692; `sv_semantic_records_excluded_from_gt_projection`, PP:3734-3738) | PP:3656-3738 | NORMATIVE | Canonical prohibitions on content; never weakened. |
| Referential consts: `invariant_ref: const L9-STRATEGY-001` (strategic_metacognition_projection :188, :273; strategic_planning_context_projection :201, :513, and compose equivalents); `const l9.contract/identity-resolution@1` (identity_assurance_projection :639, :651; composition :707, :929); `const l9.contract/admission-and-promotion@1` (evidence_assessment_projection :418; composition :438) | listed | NORMATIVE | They bind a field's meaning to one named law. They are not membership of the projection. |
| Selector-model rule `missing_required_selector_result_is_invalid: true` | `selector_model.yaml:30` | NORMATIVE | The fail-closed law that makes the selector authoritative. |

## 7. Under P2: what becomes derivable (A6)

### 7.1 Closure arithmetic

Definitions, per profile, at `7ed3ac5`:
- `I_explicit` = the invariant ids the profile's `invariants` selectors select.
- `C` = the contract ids the profile's `contracts` selectors select.
- `I_req` = ∪ `contracts.yaml[c].source_invariants` for c in C.

Every selector form is evaluated, not only exact-id: exact-id, whole collection (`$.contracts`), `[*].field` wildcard, and `scope` filter. Each profile's selectors were executed over the canonical ledgers with the compiler's own `engine/selectors.py:select_records`. An earlier revision of this table counted only exact-id contract selectors, which hid `contracts-conformance@1` (audit finding F114-1).

The table covers every profile that declares a `contracts` source class.

| Profile | \|I_explicit\| | \|C\| | \|I_req\| | `I_req \ I_explicit` (P2 adds) | `I_explicit \ I_req` (explicit-only) |
|---|---|---|---|---|---|
| authority-resolution@1 | 12 | 4 | 12 | — | — |
| evidence-assessment@1 | 9 | 4 | 9 | — | — |
| architecture-break-test@1 | 11 | 4 | 11 | — | — |
| globalization-assessment@1 | 9 | 3 | 9 | — | — |
| work-state-continuity@1 | 10 | 4 | 10 | — | — |
| identity-assurance@1, @2 | 12 | 4 | 12 | — | — |
| hard-constraint-context@1 | 7 | 3 | 7 | — | — |
| strategic-planner-interaction@1 | 6 | 1 | 6 | — | — |
| coding-agent-execution@1 | 19 | 10 | 19 | — | — |
| pr-audit@1 | 24 | 16 | 24 | — | — |
| semantic-change-context@1 | 8 | 4 | 7 | — | L9-COMPAT-001 |
| strategic-planning-context@1, @2 | 10 | 3 | 8 | — | L9-STRATEGY-001, L9-UNKNOWN-001 |
| strategic-metacognition@1, @2 | 9 | 3 | 8 | — | L9-STRATEGY-001 |
| auditor-execution@1 | 23 | 14 | 21 | — | L9-INTEGRATION-001, L9-SCOPE-001 |
| **strategic-planner-value@1** | 12 | 4 | 13 | **L9-DERIVED-001** (via `l9.contract/projection@1`, `contracts.yaml:465-469`) | — |
| strategic-value@1 | 15 | 1 | 12 | — | L9-COMPAT-001, L9-SVQ-001, L9-SVQ-002 |
| governance@1 | 15 | 4 | 10 | — | L9-COMPAT-001, L9-PROJECTION-001, L9-PROV-001, L9-REVISION-001, L9-UNKNOWN-001 |
| evidence-provenance@1 | 13 | 5 | 9 | — | L9-AUTH-001, L9-COMPAT-001, L9-IDENTITY-006, L9-PROJECTION-001 |
| capabilities-dependencies@1 | 8 | 2 | 6 | — | L9-PROJECTION-001, L9-PROV-001 |
| identity-attribution@1 | 13 | 2 | 8 | — | L9-AUTH-001, L9-COMPAT-001, L9-EVIDENCE-001, L9-IDENTITY-001, L9-PROJECTION-001 |
| technical-coordination@1 | 22 | 5 | 14 | — | L9-AUTONOMY-001/002, L9-CAPABILITY-001, L9-HARD-001, L9-INTEGRATION-001, L9-MONOTONIC-001, L9-SIGNAL-004, L9-STRATEGY-001 |
| **contracts-conformance@1** | 33 (exact-id) | 32 (whole `$.contracts`) | 34 | **L9-AUDIT-001** (via `l9.contract/independent-audit@1`) | — |
| contracts-conformance@2 | 34 (exact-id, `L9-AUDIT-001` hand-added) | 32 (whole `$.contracts`) | 34 | — | — |
| gar-architecture-observer@1, conformance-system@1, architecture-intelligence@1, stage-laws@1 | 45 (whole collection or `[*]` wildcard) | 32 (whole or `[*]`) | 34 | — | 11 (`INV-VALIDATION-MONOTONICITY`, `L9-SVQ-*`, `L9-SIGNAL-*`, `L9-INTEGRATION-001`, `L9-AUTONOMY-*`) |
| cursor-governance-operating-plane@1, @2, stage-global-baseline@1, stage-project-contracts@1 | 44 (`scope=="global"` filter) | 32 (whole, `[*]` or `scope` filter) | 34 | — | 10 (`L9-SVQ-*`, `L9-SIGNAL-*`, `L9-INTEGRATION-001`, `L9-AUTONOMY-*`) |
| stage-requirement-resolution@1 | 45 (whole `$.invariants`) | 1 | 6 | — (whole collection ⊇) | 39 |
| stage-product-topology@1, @2 | 0 (no `invariants` source class) | 2 | 13 | 13 (no invariants class to add them to) | — |
| stage-semantic-resolution@1, @2 | 0 (no `invariants` class) | 1 | 8 | 8 (same) | — |
| stage-product-manifest@1 | 0 (no `invariants` class) | 1 | 7 | 7 (same) | — |
| stage-ports@1 | 0 (no `invariants` class) | 32 (whole) | 34 | 34 (same) | — |

How to read this:
- An explicit-only column is not a defect. `I_explicit` is kept under P2; it carries profile-specific law.
- Exactly two profiles **change membership** under P2 at `7ed3ac5`: `strategic-planner-value@1` (adds `L9-DERIVED-001`) and `contracts-conformance@1` (adds `L9-AUDIT-001`). `contracts-conformance@2` already carries `L9-AUDIT-001` explicitly.
- P2's root set must therefore be every contract the profile's selectors select, whatever the selector form, not only exact-id contract selectors.
- The `stage-*` rows are out of P2's arithmetic until their profiles declare an `invariants` source class. That is a profile successor (Q4).

### 7.2 Probe: the v1 enum rejects the P2 closure

The probe ran against the real `strategic-planner-value@1` invariants artifact projected from `7ed3ac5`, using the compiler's own `passes/validate.py:schema_violations`:

```text
baseline payload (12 selected records)            -> []
+ L9-DERIVED-001 record (what P2 computes)        -> ['$.invariants[12].id: value not in declared enum']
+ a duplicate of a selected record                -> []
```

The first line confirms the schema is live. The second shows the duplicated enum blocks P2. The third shows the enum + `min_items` pair is not an exact-set check.

### 7.3 Schema constraints that become derivable from the selector under P2

These are the SELECTION-MEMBERSHIP duplicates. Each is computable from `I_effective` and `C`, so a P3 successor schema can drop the hand-written copy or have the compiler generate it from the profile.

| Constraint | Derivation under P2 | Sites |
|---|---|---|
| `invariants[].id` `enum` | `= I_effective` | §4.2: 13 projection + 13 composition schemas |
| `invariants` `min_items` | `= \|I_effective\|` (add `max_items` + uniqueness only if the dialect gains them; P1 proposes neither) | same |
| `contracts[].id` `enum` / `const` | `= C` | same |
| `contracts` `min_items` | `= \|C\|` | same, plus pr-audit composition :108, :128 |
| spv `governed_by.invariants` enum + `min_items` | `= I_effective` restricted to the `governed_by` value list | §4.3 |
| spv nested `governing_invariants` enum | `⊆ I_effective` (referential) | §4.3, 12 sites |
| spv `required` L9-SV-0xx keys + `source_candidate_id` const | from the wholesale selector's source records | §4.3 |

**Not derivable, carry forward unchanged (NORMATIVE):** `scope`/`owner` consts, referential `const` law bindings, `forbidden_constraints`, and the selector-model fail-closed rule.

**Not derivable, keep (STRUCTURAL):** `required` field names, `type`, `properties.schema.const`, `min_items: 1` non-emptiness.

## 8. CTO-QUESTION candidates: `.github` successor records (A5; none written)

Each item names the record and the evidence. All are decisions for the Foundation lane under D3/D6; this lane writes none of them.

**Q1. `l9.projection/strategic-planner-value@1` closure gap.**
- Evidence:
  - The profile selects `l9.contract/projection@1` (PP:2708-2711).
  - That contract requires L9-DERIVED-001 (`contracts.yaml:467`).
  - The profile does not select L9-DERIVED-001 (PP:2694-2705).
  - Probe §7.2.
- Records:
  - `l9.projection/strategic-planner-value@1` (PP:2652).
  - `l9.compose/strategic-planner-value@1` (CP:237).
  - `l9.schema/strategic-planner-value-projection@1` (enum at :1228, `governed_by` :56, nested enums §4.3).
  - `l9.schema/strategic-planner-value-composition@1` (:1267, :85).
- Decision needed: is L9-DERIVED-001 intended membership, meaning a successor profile + schema pair, or is the contract selection wrong? Either way, P2 cannot be enabled for this profile while the v1 enum stands.

**Q2. Where P2 closure is declared and executed.**
- Records:
  - `l9.selector-model/global@1` (`selector_model.yaml`; a closure operator would be a selector-language successor, which the compiler refuses at `passes/projection.py:250,256`).
  - **or** a new profile field in the PP catalog (refused by `_check_profile_fields`, `passes/projection.py:1001`, until it is admitted).
  - **and** `l9.compiler/projection-engine@1` (`projection_engine_contract.yaml:15-25`): adding a closure step after `execute_selectors` changes the 11-step pipeline the compiler pins in lockstep (`passes/projection.py:261-273`, `:368-391`).
- Evidence: §2 (P2-crossing pins), §3 (no closure exists).

**Q3. P3 de-duplicated successor schemas** for the 13 fully double-enforced pairs.
- The successors would remove or derive the SELECTION-MEMBERSHIP rows of §6 and keep every NORMATIVE and STRUCTURAL row.
- The candidate-v2 dispatch profiles (§5) are the existing precedent.
- Records (26):
  - `l9.schema/architecture-break-test-projection@1`, `…-composition@1`
  - `l9.schema/authority-resolution-projection@1`, `…-composition@1`
  - `l9.schema/evidence-assessment-projection@1`, `…-composition@1`
  - `l9.schema/semantic-change-context-projection@1`, `…-composition@1`
  - `l9.schema/globalization-assessment-projection@1`, `…-composition@1`
  - `l9.schema/work-state-continuity-projection@1`, `…-composition@1`
  - `l9.schema/strategic-planning-context-projection@1`, `…-composition@1`
  - `l9.schema/strategic-metacognition-projection@1`, `…-composition@1`
  - `l9.schema/identity-assurance-projection@1`, `…-composition@1`
  - `l9.schema/hard-constraint-context-projection@1`, `…-composition@1`
  - `l9.schema/strategic-planner-value-projection@1`, `…-composition@1`
  - `l9.schema/strategic-interaction-projection@1`, `…-composition@1`
  - `l9.schema/pr-audit-composition@1` (counts only)
- Each new schema id needs a matching successor profile pair, because `output.schema` is pinned by the profile (PP `output.schema`) and the schema's `governed_by` points back (lines 11-14 of each file).
- Note: three of these lines already have `@2` dispatch successors (identity-assurance, strategic-planning-context, strategic-metacognition). The question is whether the remaining `@1` lines are succeeded or retired in favour of them.

**Q4. `stage-*` profiles that select contracts but declare no `invariants` source class.**
- Records: `l9.projection/stage-product-topology@1`, `@2` (PP:1171, 1212); `stage-semantic-resolution@1`, `@2` (PP:1287, 1332); `stage-product-manifest@1` (PP:1379); `stage-ports@1` (PP:960).
- Evidence: §7.1 (13 / 8 / 7 / 34 required invariants with no class to receive them).
- Decision: are they in P2 scope (a successor adding an `invariants` class) or explicitly exempt?

**Q5. A machine-checkable rule naming the selector as the authoritative membership side.**
- Today this lives only in schema `purpose` prose (§4.1).
- Candidate records: a `global_rules` entry in the PP catalog (beside PP:12-14) and/or a guarantee in `l9.compiler/projection-engine@1` (`projection_engine_contract.yaml:29-33`).

**Q6. Stale, unenforced lock entry (compiler-local, not `.github`).**
- `semantics.lock.yaml:56` pins `projection_profiles.yaml` blob `82965d15`; current is `d1886eee`. No code reads it (§1).
- This is in the compiler repository and outside this read-only lane's write paths. It is reported for the compiler CTO to route.

## 9. Validation

- **Mechanical checks** ran over PP and `contracts.yaml` at `7ed3ac5`:
  - selector-id ⇔ schema-enum set equality for the 13 profiles;
  - the closure arithmetic of §7.1;
  - extraction of the schema artifact ids.
- **Compiler runs:** `projection-coordinates` + `project` for two profiles, plus the validator probe of §7.2. All read-only, with outputs in a scratch directory.
- **Tests:** NOT RUN. The lane changes no code.
