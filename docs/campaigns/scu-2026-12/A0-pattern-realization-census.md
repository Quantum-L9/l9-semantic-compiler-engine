# A0 — Pattern realization census

**Result.** All 24 admitted architecture patterns stop at selection. The compiler reads a pattern only as an
opaque id string. It checks that a topology declares every id its ProductKind and archetype require, and nothing
more. It never pins or parses `architecture_patterns.yaml`. It evaluates no precondition, composition rule or
guarantee. It derives no port obligation, and it has no Stage 9 `architecture` implementation. The realization
that does exist (Gate node runtime, fixtures, the compiler's own stage and incremental machinery) is written by
hand against bindings. None of it is derived from a pattern.

Both suspected blockers are **not live**. The mixed edge target was normalized in `.github` (ADR-028), and the
vocabulary projection ceiling was cleared in the compiler (`d691bc9`). Each verdict carries a reproducing command
below.

Spec: [`A0-pattern-realization-census.spec.md`](A0-pattern-realization-census.spec.md).

## Pinned coordinates

| Input | Coordinate |
|---|---|
| Authority | `Quantum-L9/.github` `main` @ **`7ed3ac561c24443b4d687511beab8be940ef527f`** (v3.47.0 admitted at `95015fc`; v3.48.0 candidate on top) |
| Pattern catalog | `semantics/architecture_patterns.yaml` blob `34514b74f464b52133ce2d58c33416a9bf967c5d`, sha256 `c4adbeff6e953404aaafe275a13a387e9fdd0d9bd8dbe3adfa46af88cfe2a323`, last changed `a960d98` (ADR-028) |
| Compiler | `Quantum-L9/l9-semantic-compiler-engine` `main` @ **`08e7f3422d4ab6a21e56cec21bea1d61cf84b325`** (v0.19.0) |
| Compiler-pinned catalogs | `authority/admitted/.github/{product_kinds,node_archetypes,dependency_archetypes}.yaml`, bound at `95015fc`. Their blobs equal `.github` `main` (`7f68d96`, `c1d0b42`, `88fb55a`), so the pins are current. |

## Stage definitions

The seven stages map to the campaign rubric levels (PR #308, `docs/campaigns/01-foundation-compiler-cto-campaign.md` §2.3).
That rubric is an audit aid, not canonical semantics.

| Stage | Question | Authority anchor |
|---|---|---|
| Selection | Does a product mechanically require the pattern, or only reference it? | `product_kinds.required_patterns`, archetype `requires.architecture_patterns`, `composition_rules`, topology `architecture.required_pattern_refs` |
| Applicability | Are its preconditions evaluated for the selecting product? | `ARCH-PATTERN-008` |
| Composition | Are composition rules and compatibility or conflict checked? | `composition_rules`, `compatible_with`, `ARCH-PATTERN-009` |
| Derivation | Do its structure, obligations and guarantees enter an IR? | `l9.derivation/pattern-to-port-obligations@1`, Stage 9 `architecture` → `l9.architecture-ir/v1` |
| Realization | Do bindings or generated artifacts implement those obligations? | binding catalog, node birth passes |
| Verification | Does independent evidence establish its guarantees? | `ARCH-PATTERN-010`, `graph-constraint-validator/v1` |
| Consumption | Does a named downstream reader use this specific pattern? | projection profiles, node docs, schemas |

A stage is **PRESENT** when the authority record and a compiler (or named consumer) connection that executes it are
both cited. It is **PARTIAL** when the authority record exists but the connection is absent, reduced (for example a
membership check in place of evaluation), or hand-built rather than pattern-derived. It is **MISSING** when neither
exists.

## Citation keys

`.github:` paths are in `Quantum-L9/.github` @ `7ed3ac5`. `AP` is `.github:semantics/architecture_patterns.yaml`.
All other paths are in the compiler @ `08e7f34`.

| Key | Citation | What it shows |
|---|---|---|
| K1 | `authority/admitted/.github/product_kinds.yaml:52-53` | kind `node` requires `runnable-node`, `semantic-core-gate-adapter` |
| K2 | `authority/admitted/.github/product_kinds.yaml:101` | kind `dependency` requires `dependency-package` |
| K3 | `authority/admitted/.github/node_archetypes.yaml:38-40` | `semantic-capability@1` (base of every node archetype) requires gate-adapter, runnable-node, authority-candidate-admission |
| K4 | `authority/admitted/.github/node_archetypes.yaml:106` | `authoritative-state@1` requires `immutable-revisioned-state` |
| K5 | `authority/admitted/.github/node_archetypes.yaml:55-58` | `semantic-capability@1` optional: provider-adapter, reference-model-conformance, fixture-backed-conformance, provider-neutral-persistence |
| K6 | `authority/admitted/.github/node_archetypes.yaml:113-114` | `authoritative-state@1` optional: atomic outbox, provider-neutral-persistence |
| K7 | `authority/admitted/.github/dependency_archetypes.yaml:36,57,73,92,109` | all five dependency archetypes require `dependency-package` |
| K8 | `authority/admitted/.github/dependency_archetypes.yaml:74` | `adapter-package@1` requires `semantic-core-provider-adapter` |
| K9 | `authority/admitted/.github/dependency_archetypes.yaml:40-42` | `semantic-subsystem@1` optional: provider-adapter, reference-model-conformance, fixture-backed-conformance |
| K10 | `product-topology.yaml:205-208` | the compiler's own topology declares dependency-package, reference-model-conformance, incremental-semantic-recompilation |
| SEL | `src/l9_semantic_compiler/product/compiler.py:2476-2478` (fed by `:369`, `:419`, `:431`) | `pattern_obligations = kind.required_patterns ∪ archetype requires.architecture_patterns`. `optional_patterns` is never read. |
| CR1–CR4 | `AP:704`, `AP:715`, `AP:723`, `AP:732` | `l9.compose/product-kind-node@1`, `…/product-kind-dependency@1`, `…/node-archetype-authoritative-state@1`, `…/compiled-projection-owner@1` |
| AR1, AR2 | `.github:semantics/architecture_rules.yaml:47-48`, `:65` | `l9.arch-rule/product-kind-node@1` and `…/product-kind-dependency@1` require the same patterns as K1 and K2 |
| CW | `compatible_with` in the pattern's own record (`AP:<line>` in the table) | declared compatibility, read by no compiler symbol |
| DP | `.github:semantics/derivation_profiles.yaml:37` | `l9.derivation/pattern-to-port-obligations@1` is declared for every `architecture_pattern`. Its `port_obligation_ir` has no schema under `.github:semantics/`, and the compiler has no symbol for it. |
| V1 | `src/l9_semantic_compiler/product/compiler.py:2549-2550` | `architecture_obligations_resolved := pattern_obligations ⊆ topology.required_pattern_refs`. This is a membership check; no guarantee is evaluated. Tests: `tests/test_product.py:546,561,591`, `tests/test_acceptance_l9_state.py:132`. |
| V2 | `src/l9_semantic_compiler/product/compiler.py:458` `_kind_coherent` | consumption and deployment model coherence with the kind |
| V3 | `src/l9_semantic_compiler/product/compiler.py:2560` | `admission_requirements_resolved` checks the topology's admission declaration |
| R1 | `src/l9_semantic_compiler/passes/node_birth.py:535` `runtime_contract` (health and readiness at `:560`), `:597` `gate_registration` | Gate node runtime, keyed on binding `l9.binding/python-gate-node@1`, not on a pattern |
| R2 | `src/l9_semantic_compiler/passes/fixture_ir.py:42`, `src/l9_semantic_compiler/passes/conformance.py:110` | fixture and conformance compilation, driven by `l9.derivation/law-to-fixture@1` (`.github:semantics/derivation_profiles.yaml:9`) |
| R3 | `src/l9_semantic_compiler/engine/compiler.py:15,38`, `src/l9_semantic_compiler/passes/equivalence.py:109` | the compiler compares its output with `reference_interpret`, a hand-built self-realization |
| R4 | `src/l9_semantic_compiler/engine/stages.py:41,76`, `src/l9_semantic_compiler/engine/compiler.py:726` | stage checkpoints and reusable stages |
| R5 | `src/l9_semantic_compiler/engine/receipts.py:10`, `src/l9_semantic_compiler/engine/stages.py:41` | receipts and digests carried by stage state |
| R6 | `src/l9_semantic_compiler/engine/incremental.py:130` `plan_incremental` | incremental recompilation plan |
| R7 | `src/l9_semantic_compiler/passes/projection.py:190,352` | projection with source digest envelope |
| R8 | `src/l9_semantic_compiler/passes/provider_compatibility.py:120` | provider compatibility evaluation, keyed on the binding catalog |
| C1 | `src/l9_semantic_compiler/passes/node_docs.py:222-226,646-647`; golden `tests/golden/l9-state-ec92985/ARCHITECTURE.md:85-86` | generated docs list the **kind's** `required_patterns` only |
| C2 | `.github:semantics/projection_profiles.yaml:2094-2099` | `l9.projection/pr-audit@1` selects six patterns by id |
| C3 | `.github:semantics/strategic_plan_revision_candidate.schema.yaml:14`, `.github:semantics/strategic_planning_context_composition.schema.yaml:2122`, `.github:semantics/strategic_planning_context_projection.schema.yaml:738` | strategic-planning schemas pin `authority-candidate-admission@1` |
| C4 | `.github:semantics/projection_profiles.yaml` sources `architecture_patterns` in `architecture-intelligence@1`, `stage-architecture@1`, `stage-ports@1`, `stage-semantic-resolution@1/@2`, `semantic-compiler-core@1`, `gar-architecture-observer@1`, `architecture@1` | wildcard `$.patterns[*]` / `$.patterns` selection only; no consumer reads the pattern specifically |

## Census

24 patterns at `Quantum-L9/.github@7ed3ac561c24443b4d687511beab8be940ef527f`. Each id appears once.

| # | Pattern (`l9.pattern/…`) | AP line | Selection | Applicability | Composition | Derivation | Realization | Verification | Consumption |
|---|---|---|---|---|---|---|---|---|---|
| 1 | `semantic-core-provider-adapter@1` | 57 | PRESENT K8+SEL (adapter-package only); optional K5, K9 | PARTIAL archetype closure SEL; preconditions `AP:57` not evaluated | PARTIAL CR1, CR2 recommend; CW `AP:57` | PARTIAL DP (3 obligations) | PARTIAL R8 | PARTIAL V1 | PARTIAL C4 |
| 2 | `semantic-core-gate-adapter@1` | 103 | PRESENT K1, K3, SEL | PARTIAL kind and archetype closure SEL (K1, K3); preconditions at `AP:103` not evaluated | PARTIAL CR1, AR1; CW `AP:103` | PARTIAL DP (4 nodes, 3 edges) | PARTIAL R1 | PARTIAL V1 | PRESENT C1 |
| 3 | `dependency-package@1` | 140 | PRESENT K2, K7, SEL; K10 | PARTIAL kind closure; admitted kind exception displaces fields (`authority/admitted/.github/product_kinds.yaml:255-267`, bound at `compiler.py:587`) | PARTIAL CR2, AR2; CW `AP:140` | PARTIAL DP | MISSING | PARTIAL V1, V2 | PARTIAL C1 (renderer is kind-generic, `src/l9_semantic_compiler/product/compiler.py:3545-3567`; no dependency product document observed) |
| 4 | `runnable-node@1` | 175 | PRESENT K1, K3, SEL | PARTIAL kind and archetype closure SEL (K1, K3); 4 preconditions at `AP:175` not evaluated | PARTIAL CR1, AR1; CW `AP:175` | PARTIAL DP (4 obligations) | PARTIAL R1 | PARTIAL V1 | PRESENT C1 |
| 5 | `reference-model-conformance@1` | 211 | PARTIAL K10 declared; optional K5, K9; CR1, CR2 recommend | MISSING | PARTIAL CR1, CR2; CW `AP:211` | PARTIAL DP (5 nodes, 4 edges) | PARTIAL R3 (compiler self) | MISSING | PARTIAL C4 |
| 6 | `fixture-backed-conformance@1` | 249 | PARTIAL optional K5, K9; CR1 recommend | MISSING | PARTIAL CR1 | PARTIAL DP | PARTIAL R2 | MISSING | PARTIAL C4 |
| 7 | `canonical-source-derived-projections@1` | 286 | PARTIAL CR4 requires on properties that no compiler input carries | MISSING | PARTIAL CR4 | PARTIAL DP | PARTIAL R7 | MISSING | PRESENT C2 |
| 8 | `global-plus-domain-layering@1` | 323 | MISSING | MISSING | MISSING | PARTIAL DP | MISSING | MISSING | PRESENT C2 |
| 9 | `control-plane-execution-plane-separation@1` | 343 | MISSING | MISSING | MISSING | PARTIAL DP | MISSING | MISSING | PRESENT C2 |
| 10 | `authority-candidate-admission@1` | 363 | PRESENT K3, SEL; CR1 | PARTIAL archetype closure SEL (K3); no preconditions declared in `AP:363` (X5) | PARTIAL CR1 | PARTIAL DP | MISSING | PARTIAL V1, V3 | PRESENT C2, C3 |
| 11 | `immutable-revisioned-state@1` | 386 | PRESENT K4, SEL; CR3 | PARTIAL archetype closure SEL (K4); no preconditions declared in `AP:386` (X5) | PARTIAL CR3 | PARTIAL DP (4 nodes) | MISSING | PARTIAL V1 | PRESENT C2 |
| 12 | `atomic-state-receipt-journal-outbox@1` | 405 | PARTIAL optional K6; CR3 recommend | MISSING | PARTIAL CR3; CW `AP:405` | PARTIAL DP | MISSING | MISSING | PARTIAL C4 |
| 13 | `provider-neutral-persistence@1` | 426 | PARTIAL optional K5, K6; CR3 recommend | MISSING | PARTIAL CR3; CW (from `AP:405`) | PARTIAL DP (4 nodes) | MISSING | MISSING | PARTIAL C4 |
| 14 | `read-model-non-authority@1` | 444 | MISSING | MISSING | PARTIAL CW (from `AP:461`) | PARTIAL DP | MISSING | MISSING | PRESENT C2 |
| 15 | `federated-authority-graphs@1` | 461 | MISSING | MISSING | PARTIAL CW `AP:461` | PARTIAL DP (5 obligations) | MISSING | MISSING | PARTIAL C4 |
| 16 | `facts-plus-lineage-compiled-views@1` | 526 | PARTIAL CR4 recommend | MISSING | PARTIAL CR4; CW `AP:526` | PARTIAL DP | MISSING | MISSING | PARTIAL C4 |
| 17 | `capability-owner-admission-projection@1` | 539 | MISSING | MISSING | MISSING | PARTIAL DP | MISSING | MISSING | PARTIAL C4 |
| 18 | `session-projection-cache@1` | 560 | PARTIAL CR4 recommend | MISSING | PARTIAL CR4 | PARTIAL DP | MISSING | MISSING | PARTIAL C4 |
| 19 | `stage-scoped-semantic-compilation@1` | 584 | MISSING | MISSING | PARTIAL CW `AP:584` | PARTIAL DP | PARTIAL R4 (compiler self) | MISSING | PARTIAL C4 |
| 20 | `proof-carrying-stage-state@1` | 610 | MISSING | MISSING | PARTIAL CW (from `AP:584`) | PARTIAL DP | PARTIAL R5 (compiler self) | MISSING | PARTIAL C4 |
| 21 | `incremental-semantic-recompilation@1` | 625 | PARTIAL K10 declared | MISSING | PARTIAL CW (from `AP:584`) | PARTIAL DP | PARTIAL R6 (compiler self) | MISSING | PARTIAL C4 |
| 22 | `stage-specific-mechanical-validation@1` | 645 | MISSING | MISSING | MISSING | PARTIAL DP | MISSING (no solver selection symbol in `src/`) | MISSING | PARTIAL C4 |
| 23 | `global-fixture-domain-binding@1` | 668 | MISSING | MISSING | MISSING | PARTIAL DP | MISSING | MISSING | PARTIAL C4 |
| 24 | `harvest-promote-recompile@1` | 686 | MISSING | MISSING | MISSING | PARTIAL DP | MISSING | MISSING | PARTIAL C4 |

Totals. Selection is PRESENT for 6 patterns and PARTIAL for 8. Applicability, composition, derivation and
verification are PRESENT for none. Realization is PARTIAL for 9 patterns, each hand-built. Consumption is PRESENT for 8.

## Cross-cutting missing connections

These sit before every per-pattern gap, so they are listed once.

| Id | Missing connection | Evidence | Class |
|---|---|---|---|
| X1 | The compiler never binds the pattern catalog. `architecture_patterns.yaml` is absent from `semantics.lock.yaml` `current_global_sources` and from `authority/admitted/.github/`. No pattern id is resolved against the catalog, so `ARCH-PATTERN-007` (`pattern_references_must_resolve`, `AP:837+`) is unenforced. | `grep -c architecture_patterns semantics.lock.yaml` → `0`; `ls authority/admitted/.github/` | STRUCTURAL |
| X2 | There is no Stage 9 `architecture` implementation. `.github:semantics/compilation_profiles.yaml:194` (ordinal 9) produces `architecture_ir` and `selected_pattern_refs`, validated by `graph-constraint-validator/v1` (`.github:semantics/solver_catalog.yaml:70`), into `l9.architecture-ir/v1` (`.github:semantics/ir_catalog.yaml:43`). None of these symbols occurs under `src/`. | `grep -rn "architecture_ir\|graph-constraint\|selected_pattern_refs" src` → no match | STRUCTURAL |
| X3 | `l9.derivation/pattern-to-port-obligations@1` (DP) produces `port_obligation_ir`, a semantic class with no IR or schema record in `.github` and no compiler symbol. | `grep -rln port_obligation .github/semantics` → `derivation_profiles.yaml` only; `grep -rn "pattern-to-port\|port_obligation" src` → none | STRUCTURAL in the compiler; NORMATIVE for the missing IR record |
| X4 | `optional_patterns` (K5, K6, K9), `recommend_patterns` (CR1–CR4) and topology `optional_pattern_refs` are read by nothing. The compiler cannot tell "recommended and adopted" from "never considered". | `grep -rn "optional_patterns\|recommend_patterns" src` → none | SELECTION-MEMBERSHIP |
| X5 | 16 of 24 patterns omit a field that the catalog's own validation rules require. `ARCH-PATTERN-004` (preconditions) is unmet by 15, `ARCH-PATTERN-006` (forbidden) by 13. No validator in `.github` implements `ARCH-PATTERN-001…012`: the ids occur only in `AP`. Without declared preconditions, `ARCH-PATTERN-008` applicability cannot be evaluated for those patterns. | reproduction R-X5 below | NORMATIVE |

X5, per pattern. Preconditions are absent for `control-plane-execution-plane-separation`, `authority-candidate-admission`, `immutable-revisioned-state`, `atomic-state-receipt-journal-outbox`, `provider-neutral-persistence`, `read-model-non-authority`, `facts-plus-lineage-compiled-views`, `capability-owner-admission-projection`, `session-projection-cache`, `stage-scoped-semantic-compilation`, `proof-carrying-stage-state`, `incremental-semantic-recompilation`, `stage-specific-mechanical-validation`, `global-fixture-domain-binding` and `harvest-promote-recompile`. Forbidden is absent for `global-plus-domain-layering` plus the same list less `control-plane-execution-plane-separation`, `authority-candidate-admission` and `stage-specific-mechanical-validation`.

## First missing connection per high-value pattern

The first missing connection is the earliest stage, in chain order, that is MISSING or PARTIAL for a reason the
compiler could close without a `.github` change. Where `.github` must change first, the class is NORMATIVE.

| Pattern | First missing connection | Class |
|---|---|---|
| `runnable-node@1` | Applicability: `compiler.py:2476-2478` takes the id from kind and archetype law, but X1 leaves its 4 preconditions (`AP:175`) unread. Next, X2/X3: its 4 `architecture_obligations` (`gate_transport`, `health_readiness`, `capability_manifest`, `receipt_support`) never enter an IR. They are realized directly in `node_birth.py:535,597` from the binding. | STRUCTURAL |
| `semantic-core-gate-adapter@1` | Applicability (X1), then derivation: its structure (4 nodes, 3 edges, `AP:103`) has no `port_obligation_ir` consumer (X3). | STRUCTURAL |
| `dependency-package@1` | Realization: no compiler pass realizes a consumer-bound package artifact. `packaging.py` and `node_distribution.py` are node-only. Selection and the kind-exception displacement are already exact. | STRUCTURAL |
| `semantic-core-provider-adapter@1` | Derivation: its 3 obligations (`contract_versioning`, `provider_binding`, `provider_conformance`) are the closest match to `stage-ports@1` and `provider_compatibility.py`, but there is no `pattern-to-port-obligations` operator (X3). | STRUCTURAL |
| `immutable-revisioned-state@1` | Applicability: the record declares no `preconditions` and no `forbidden` (X5), so `ARCH-PATTERN-008` has nothing to evaluate. | NORMATIVE |
| `authority-candidate-admission@1` | Applicability: no `preconditions` (X5). Its `lifecycle.stages` and `admission_rule` (`AP:363`) are derivable but unread (X1). | NORMATIVE |
| `provider-neutral-persistence@1` | Selection: optional only (K5, K6) and never read (X4). Applicability is then blocked by X5. | SELECTION-MEMBERSHIP |
| `atomic-state-receipt-journal-outbox@1` | Selection: optional only (K6) and never read (X4); blocked by X5 after that. | SELECTION-MEMBERSHIP |
| `reference-model-conformance@1` | Selection: not required by any kind or archetype. The compiler and Cog declare it (K10; Cog `optional_pattern_refs`) and nothing reads that (X4). Its realization exists only as the compiler's private self-check (R3). | SELECTION-MEMBERSHIP |
| `fixture-backed-conformance@1` | Selection: optional only (X4). Realization R2 exists through `law-to-fixture`, but nothing binds it to the pattern. | SELECTION-MEMBERSHIP |
| `incremental-semantic-recompilation@1` | Selection: declared by the compiler's own topology (K10) and read by nothing beyond the `⊆` check. No preconditions (X5). | SELECTION-MEMBERSHIP |
| `canonical-source-derived-projections@1` | Selection: CR4 keys on the properties `canonical_source` and `multiple_derived_views`. ProductTopology carries neither, and the compiler evaluates no `when.properties`. | SELECTION-MEMBERSHIP |

## Suspected blockers: verdicts

### (a) `reference-model-conformance@1` mixed edge-target representation — NOT LIVE

- **`.github` `main`.** All 20 structure edges across the catalog have a scalar `to`. The pattern's former
  list-valued edge `conformance_runner compares [reference_model, candidate_implementation]` is now two edges.
  ADR-028 (`.github:docs/adr/ADR-028-single-kind-architecture-pattern-fields.md:37`) made that change in commit
  `a960d98`, which is an ancestor of the admitted v3.47.0 merge `95015fc` (`git merge-base --is-ancestor a960d98 95015fc` → true).
  The `lifecycle` kind split in the same ADR is resolved too: both `lifecycle` fields are now objects (`expression`
  at `AP:140`, `stages` at `AP:363`).
- **Compiler `main`.** The candidate grammar
  `.github:docs/candidates/schema-grammar-architecture-intelligence/grammars/architecture_patterns.yaml`
  projects the live source through `project_selected_grammar`, with result `PASS`, work 2,367,575.
- **Residual, not this issue.** The compiler-carried specimen
  `tests/specimens/github-semantics-f9993ed1/semantics/architecture_patterns.yaml:230-233` still holds the list
  form. It is immutable evidence of revision `f9993ed`, not a live input.

Reproduce:

```bash
cd ~/.l9/authority/.github
python3 -c "import yaml,collections; d=yaml.safe_load(open('semantics/architecture_patterns.yaml')); \
print(collections.Counter(type(e['to']).__name__ for p in d['patterns'] \
for e in ((p.get('structure') or {}).get('edges') or [])))"   # Counter({'str': 20})
```

### (b) Vocabulary projection resource limit — NOT LIVE

- **History.** The 2026-11-08 run stopped at `vocabulary` with `UNKNOWN_SEMANTIC_OPERATOR work_limit_exceeded`
  (`.github:docs/candidates/schema-grammar-architecture-intelligence/RUN.md`, blocker B2). The per-selector
  reservation was 21,342,120 against `PROJECTION_MAX_WORK = 12,000,000`
  (`reports/end-session/session-handoff/2026-11-08-pr29-17c0d19bde9c.md:39`).
- **Fix.** Compiler commit `d691bc9` ("clear B2/B3 ceilings … without raising limits", on `main`) reserves
  `nodes*(1+steps)` for plain selectors. The limits are unchanged at
  `src/l9_semantic_compiler/engine/schema_grammar_projection.py:58-61`, and the reservation is at `:637-640`.
- **Today.** The `architecture-intelligence@1` vocabulary selection (45 selectors) over `.github@7ed3ac5`
  `semantics/vocabulary.yaml` projects `PASS`, using work 1,911,749 of 12,000,000 and 7,170,010 of 64,000,000
  bytes. At `a960d98`, the ADR-028 revision, it also passes (work 1,691,847). With one budget shared across all
  24 sources, cumulative work reaches 10,056,831, still under the ceiling.
- **Residual, not this issue.** Four candidate grammars now fail with `selected_field_missing_grammar`, because
  their sources gained fields after the grammars' pinned revision `f9db38b`, which is not on `main`. The failing
  paths are `contracts` (`contracts/26/applicability`), `technology_capabilities`
  (`binding_rules/provider_compatibility_tiers`), `repository_registry`
  (`global_rules/organization_hosted_repositories_must_be_registered`) and `semantic_dependency_model`
  (`dependency_rules/implementation_ir`). This is candidate-grammar staleness, which is outside A0. Two
  profile-selected sources (`product_topology`, `product_manifest`) exist only as `*.schema.yaml` and were not
  projected here. Their status is UNKNOWN.

Reproduce (from the compiler checkout; the scripts are inline and read only through `git show`):

```bash
cat > /tmp/repro_b2.py <<'E'
import subprocess, sys, yaml, json
from l9_semantic_compiler.engine.schema_grammar_projection import project_selected_grammar, ProjectionWorkBudget
from l9_semantic_compiler.engine.errors import UnknownSemanticOperator
A, rev = sys.argv[1], sys.argv[2]
show = lambda p: subprocess.check_output(["git", "-C", A, "show", f"{rev}:{p}"])
src = json.loads(json.dumps(yaml.safe_load(show("semantics/vocabulary.yaml"))))
prof = yaml.safe_load(show("semantics/projection_profiles.yaml"))
ps = prof.get("profiles") or prof.get("projection_profiles")
sel = [p for p in ps if p["id"] == "l9.projection/architecture-intelligence@1"][0]["sources"]["vocabulary"]["selectors"]
g = yaml.safe_load(show("docs/candidates/schema-grammar-architecture-intelligence/grammars/vocabulary.yaml"))
b = ProjectionWorkBudget()
try:
    project_selected_grammar(src, sel, json.loads(json.dumps(g["grammar"])), work_budget=b); print("PASS", b.work, b.bytes)
except UnknownSemanticOperator as e:
    print("UNKNOWN", e.diagnostics, b.work, b.bytes)
E
PYTHONPATH=src python3 /tmp/repro_b2.py ~/.l9/authority/.github 7ed3ac5   # PASS 1911749 7170010
```

## Ranking by realization value

Value combines four things: selection reach (how many products mechanically require the pattern), derivable
content (structure, obligations, guarantees), hand-built realization that could be re-anchored on the pattern, and
an available witness.

| Rank | Pattern | Why | Feeds |
|---|---|---|---|
| 1 | `runnable-node@1` | Required by every Node (K1, K3). 4 named obligations. Realization R1 already exists and only needs re-anchoring from binding to pattern. | A3, A5-State |
| 2 | `semantic-core-gate-adapter@1` | Required by every Node. Richest node structure (4 nodes, 3 edges). | A3, A5-State |
| 3 | `dependency-package@1` | Required by every Dependency (K2, K7). The admitted exception path is exact, and realization is fully MISSING. | A3, A5-Cog |
| 4 | `semantic-core-provider-adapter@1` | Required by `adapter-package@1`, optional elsewhere. Obligations map directly to ports and provider bindings (R8). | A3 |
| 5 | `immutable-revisioned-state@1` | Required by `authoritative-state@1` (K4), the State witness archetype. Blocked by X5. | A3, A5-State |
| 6 | `authority-candidate-admission@1` | Required by every Node via K3, with three named consumers (C2, C3). Blocked by X5. | A5-State |
| 7 | `provider-neutral-persistence@1` | Declared by State. Structure with 4 nodes. | A3, A5-State |
| 8 | `atomic-state-receipt-journal-outbox@1` | Declared by State. Guarantees only. | A5-State |
| 9 | `reference-model-conformance@1` | Declared by the compiler (K10) and by Cog. 5 nodes, 4 edges. Private realization R3 exists. | A3, A5-Cog |
| 10 | `fixture-backed-conformance@1` | Realization R2 exists via `law-to-fixture`. 5 nodes, 4 edges. | A3 |
| 11 | `incremental-semantic-recompilation@1` | Compiler self-declared; R6 exists. | — |
| 12 | `canonical-source-derived-projections@1` | R7 exists; the CR4 property selection has no input. | — |
| 13 | `stage-scoped-semantic-compilation@1`, `proof-carrying-stage-state@1` | Compiler-internal; R4 and R5 exist. | — |
| 14 | `federated-authority-graphs@1` | 5 obligations and full preconditions, but no selection path. | — |
| 15–24 | the rest | No selection path, no realization. Consumption is by projection only. | — |

### A3 (`l9.derivation/pattern-to-port-obligations@1`) inputs

The patterns with structure or `architecture_obligations` that a selected product reaches mechanically are
ranks 1–4, 5, 7, 9 and 10. Ranks 1–4 are the minimum discriminating set, because selection is already PRESENT
for them. A3 is blocked first by X1 (no bound catalog) and X3 (no `port_obligation_ir` record).

### A5 (comparative witnesses) inputs

- **State topology** (`Quantum-L9/l9-state`; the compiler carries `tests/specimens/l9-state/product-topology.yaml:239-244`)
  declares `runnable-node`, `semantic-core-gate-adapter`, `authority-candidate-admission`,
  `immutable-revisioned-state`, `provider-neutral-persistence` and `atomic-state-receipt-journal-outbox`. Today
  `architecture_obligations_resolved` proves only that the first four are declared (V1). The last two are not even
  required.
- **Cog dependency topology** (`docs/evidence/cog-rebirth-01/pack-v0.4/semantic-source/product-topology.yaml:130-133`)
  requires `dependency-package@1` and lists `reference-model-conformance@1` as optional. The second is invisible to
  the compiler (X4).

## Questions for the CTO

These cross lanes or need a `.github` successor, so they are questions, not fixes.

1. **X5 (NORMATIVE, `.github`).** `l9.architecture-patterns/global@1` violates its own `ARCH-PATTERN-004` and
   `ARCH-PATTERN-006` for the 16 patterns listed above. That includes the State-witness patterns (ranks 5–8).
   Should the Foundation lane carry a successor candidate that declares preconditions and forbidden for those
   patterns, or one that narrows the rules? Without either, A3 and A5 cannot evaluate applicability for them.
2. **X3 (NORMATIVE, `.github`).** `l9.derivation/pattern-to-port-obligations@1` produces `port_obligation_ir`,
   which has no `ir_catalog.yaml` entry or schema. Does A3 receive one from the Foundation lane, or does A3 target
   `l9.port-ir/v1` (`.github:semantics/ir_catalog.yaml`) as the produced class?
3. **X1 (compiler).** Binding `architecture_patterns.yaml` into `semantics.lock.yaml` is a lock change. Is that
   inside A3's scope or a separate lane?

## Method and limits

- Every figure above comes from the pinned bytes. Compiler symbols were found with `grep -rn` over `src/`.
  `.github` was read only through the authority checkout and `git show`. Nothing was written there. The fetch of
  PR #308 went into `FETCH_HEAD` only.
- "No compiler symbol" means no occurrence under `src/l9_semantic_compiler/` at `08e7f34`. Realization in other
  repositories (`l9-state`, Cog) was not inspected, so it is UNKNOWN.
- No test suite was run. The lane changes no code. Full suite: NOT RUN.
