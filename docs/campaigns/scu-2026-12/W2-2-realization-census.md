# W2-2: realization-hierarchy census for Cog W2

Lane spec: [`W2-2-realization-census.spec.md`](W2-2-realization-census.spec.md). Operator decision D18 = B: Cog W2 is realized compiler-first from its semantic specifications, and the legacy implementation is not ported.

## Result

The census classifies 40 items: 9 RepositorySpec artifacts, 16 `src/` artifacts, the `tests/` suite, and the 14 behavioral obligations.

| Class | Count | Share |
|---|---|---|
| GENERATED | 2 | 5% |
| BOUND | 0 | 0% |
| REUSABLE GAP | 8 | 20% |
| PRODUCT-OWNED RESIDUAL | 18 | 45% |
| UNRESOLVED | 12 | 30% |

- **GENERATED today:** only two compiled repository documents, and both are blocked by decision U-01.
- **BOUND:** nothing. No admitted binding or qualified capability discharges any Cog behavior at the admitted pin.
- **REUSABLE GAPS:** the realization path for the package, its packaging, two repository documents, workflow lowering, the test driver and the result vocabulary. Nine gaps (RG-01 to RG-09) cover them, and every one would also serve other dependency products or every product.
- **PRODUCT-OWNED:** 3 of the 18 are the semantic sources that already exist. The other 15 are the demand-computation behavior that only Cog owns.
- **UNRESOLVED:** 12 items wait on 9 decisions (U-01 to U-09). The most consequential are the missing executable representation of satisfaction predicates (U-05, `.github`) and the missing canonicalization and digest law for product-derived identity (U-07, `.github`).

## Coordinates

| Item | Value |
|---|---|
| Compiler | `Quantum-L9/l9-semantic-compiler-engine` `40a60d0ebfd15b078f171bdb4befd8404aeb7082`, the origin/main base of this lane, package 0.19.0. It ran from this checkout's own venv, as an editable install. |
| Authority | `Quantum-L9/.github` at the admitted pin **`95015fcb19fa5125073d38b1f706088676853598`** (v3.47.0, ADR-044). It was read from a scratch `git clone --no-hardlinks` of the non-shallow authority checkout, with no remote. |
| Inputs | Scratch `cp -p` copies of the three `pack-v0.4/semantic-source/` roots, byte-identical: PT `ad01c86c…531d`, RS `23a408eb…2833`, WS `71b294d6…b5b9`. |
| Donor (comparison only) | `Quantum-L9/l9-cognitive-runtime@50621935a3b745c52313f443fd802212b6a5daa9`, a depth-1 read. Nothing from it is ported. |

Abbreviations:
- **PT** `product-topology.yaml`, **RS** `repository-spec.yaml`, **WS** `workflow-spec.yaml`.
- **PO** product-owned residual.
- **RG-n** a reusable gap (§3); **U-n** an unresolved decision (§4).

## 1. Compiler runs

Run from a scratch product root holding the three roots. `$A` is the scratch authority clone, and `$REV` is `95015fcb19fa5125073d38b1f706088676853598`. Each run was made twice, in fresh directories `r1` and `r2`.

| # | Command | Exit r1/r2 | Result |
|---|---|---|---|
| 1 | `l9-semantic-compiler product-lock --topology product-topology.yaml --repository-spec repository-spec.yaml --workflow-spec workflow-spec.yaml --authority-root $A --authority-revision $REV --output semantics.lock.yaml` | 0 / 0 | `status: generated`. The lock's sha256 `12d632c8…cd59f` is byte-identical to the W2 lock (`docs/evidence/cog-rebirth-01/W2/run1/out/semantics.lock.yaml`). |
| 2 | `l9-semantic-compiler product-build --topology product-topology.yaml --repository-spec repository-spec.yaml --workflow-spec workflow-spec.yaml --authority-lock semantics.lock.yaml --authority-root $A --output-dir build` | 2 / 2 | `resolved: false`. 23 of 25 `resolved_manifest_gate` checks are true. The two that fail are `repository_structure_realized` and `unresolved_hard_semantic_gaps_empty`, alongside the 7 material Unknowns (PT U03/U04, RS U02R/U03/U05, WS U03/U04). This is the same set as W2. The manifest sha256 is `6c8195ce…bc77`. |
| 3 | `l9-semantic-compiler implementation-build … --authority-lock semantics.lock.yaml --authority-root $A --output-dir impl --target-binding l9.binding/python-gate-node@1` | 2 / 2 | `UNSATISFIED_PRECONDITION` "ProductManifest does not satisfy the resolved-manifest gate", `failed: [repository_structure_realized, unknown_unidentified:0…6]`. It refuses before binding admission. The inventory shows that, past the gate, this binding would be refused with `TargetCapabilityInsufficient` ("applies to ProductKind node, not dependency", `passes/implementation.py` `_admit_inputs` 465–535). |
| 4 | `l9-semantic-compiler birth-closure --output-dir <outside the product root> --topology … --repository-spec … --workflow-spec … --authority-lock semantics.lock.yaml --authority-root $A --source-revision 50621935a3b745c52313f443fd802212b6a5daa9` | 2 / 2 | `UNRESOLVED_REFERENCE`: "the pinned binding catalog at revision 95015fcb… declares no target binding for product kind 'dependency'; its binding is pending admission at Quantum-L9/.github#305" (`field: --target-binding`, `pending_admission: Quantum-L9/.github#305`). An output dir inside the product root is refused first with `OUTPUT_PATH_FORBIDDEN`. |
| 5 | `l9-semantic-compiler repo-contracts --output-dir <outside> --topology … --repository-spec … --workflow-spec … --authority-lock semantics.lock.yaml --authority-root $A` | 2 / 2 | `AMBIGUOUS_SEMANTICS`: "RepositorySpec product_binding.product_ref does not name the compiled product" (`bound: l9.product/l9-cognitive-runtime`, `product_ref: l9.cognitive-runtime`). The check is `passes/node_birth.py:792` `_product_ref`. This is decision U-01. |
| 6 (**probe**) | `repo-contracts` (as run 5, without `--authority-root`) in a scratch product root that holds the three pack-v0.4 roots and the W2 lock (`docs/evidence/cog-rebirth-01/W2/run1/out/semantics.lock.yaml`, byte-identical to run 1's) and nothing else, with RS line 13 `product_ref: l9.product/l9-cognitive-runtime` replaced by `l9.cognitive-runtime`. That one line is the only input change. **This is a counterfactual probe, not a Cog input and not a decision.** It is the setup `tests/scu_2026_12_audit/test_audit_133_w2_2_probe_digests.py` rebuilds. | 0 | `status: emitted`. It writes `README.md` (`74c1bb22…`), `AGENTS.md` (`d90453ff…`), `ARCHITECTURE.md` (`16ef3657…`), `llm.txt` (`28767f6e…`), `.l9/ownership.yaml` (`b791b41e…`) and `.l9/repo-contracts.json` (`19412288…`). Two Unknowns are reported: `product.kind` blocks `.l9/architecture.yaml` (RG-04), and `distribution.artifact_forms` blocks the `tooling_profile` in `.l9/repo-contracts.json` (U-03). |
| 6b (probe, lock catalogs present) | The same as run 6, but in the run-1 product root, which also holds the seven lock-derived catalogs `product-lock` writes to `authority/` beside the lock (`authority/product_kinds.yaml`, `dependency_archetypes.yaml`, …; the paths the lock names). This was the run first recorded here as run 6 (audit F133-1). | 0 | `README.md` (`74c1bb22`), `.l9/ownership.yaml` (`b791b41e`) are the same. `AGENTS.md` `debf9213`, `ARCHITECTURE.md` `bcb1f6c7`, `llm.txt` `a5fd1530` and `.l9/repo-contracts.json` `47e750d4` differ from run 6: with the catalogs present they list the dependency kind's requirements, forbidden modes and required pattern (`installable_artifact`, …, `l9.pattern/dependency-package@1`); without them each of those lines reads ``unresolved`: the pinned ProductKind catalog binds no entry for kind 'dependency'``. Same two Unknowns. |

**Determinism.** In runs 1–5, every stdout, the lock and the `build/` tree are byte-identical between `r1` and `r2`. Runs 6 and 6b are each reproducible; they differ only by the presence of the lock-derived `authority/` catalogs. That `repo-contracts` emits (marked `unresolved`) rather than refusing when the lock's catalogs are absent is recorded as an observation, not classified here.

**Not run:**
- `node-build` and `--target-binding l9.binding/python-gate-node@1` for realization: Node is excluded by the settled architecture.
- `compile` with `l9.binding/templated-text@1`: it would need Cog-owned templates, and writing those templates is hand-writing the implementation. §5 records it as the fallback route only.
- `pattern-port-obligations`: §2.4 takes its result from the A4 witness, which ran on the same Cog inputs.

## 2. Census

### 2.1 Artifacts the W2 RepositorySpec declares

| # | Artifact (RS pointer) | Class | Citation |
|---|---|---|---|
| A1 | `product-topology.yaml` (`/source_surfaces/authoritative/product`) | PO | It already exists as an authored source. Clause: RS `/source_surfaces/authoritative/product/0`, `semantic_role: product_contract`. |
| A2 | `workflow-spec.yaml` (`/source_surfaces/authoritative/workflow`) | PO | It already exists. Clause: coordinate `l9.cognitive-runtime.contract/mission-demand@1`, compiled to `target_contract_closure_digest` (W2 row 13). |
| A3 | `repository-spec.yaml` (`/source_surfaces/authoritative/repository`) | PO | It already exists. Clause: `semantic_role: repository_contract`. |
| A4 | `README.md` (`/projection_compilation/outputs/0`, mode `authored_shell_with_compiled_regions`) | REUSABLE GAP **RG-06** | `repo-contracts` writes a *fully compiled* README (run 6). The declared authored-shell-with-regions mode is never consumed (`passes/validate.py:376-385`). |
| A5 | `AGENTS.md` (`/projection_compilation/outputs/1`, `fully_compiled`) | **GENERATED** (blocked by U-01) | `product/compiler.py:3612` `compile_repo_contracts` → `passes/node_birth.py:1008` `repository_contract_documents`; run 6. |
| A6 | `CLAUDE.md` (`/projection_compilation/outputs/2`, `fully_compiled`, `agent-instructions/v1`) | REUSABLE GAP **RG-05** | `repository_contract_documents` emits none. The only emission route is the compiler-local binding `resources/bindings.yaml:74` `l9.binding/repository-agent-claude@1`, driven by `self-host` for the compiler's own repository (`selfhost/reconcile.py:313-320` digests the result into the proof). |
| A7 | `.l9/architecture.yaml` (`/projection_compilation/outputs/3`) | REUSABLE GAP **RG-04** | `passes/node_birth.py:86` `REPOSITORY_ROLE_BY_KIND = {"node": …}`, `:820-830`. Run 6 reports the Unknown `product.kind`. |
| A8 | `.l9/ownership.yaml` (`/projection_compilation/outputs/4`) | **GENERATED** (blocked by U-01) | same pass as A5; run 6, `b791b41e…`. |
| A9 | Python package distribution `pyproject.toml` (`/packaging`: `distribution_name`, `import_package`, `requires_python`, `build_system: unknown`) | REUSABLE GAP **RG-03** (also needs U-02) | The admitted `l9.binding/repository-operations-pyproject@1` (`binding_catalog.yaml@95015fcb`) is lowered only on the node path: `product/compiler.py:3726` `_node_distribution_plan`, `passes/node_distribution.py`. |

`repo-contracts` also emits three files the RS does not declare: `ARCHITECTURE.md`, `llm.txt` and `.l9/repo-contracts.json`. They are recorded here but not counted. The RS roots `src/` and `tests/` are broken down in §2.2 and §2.3. The `.l9/` root is the container of A7 and A8.

### 2.2 `src/`: implementation artifacts W2 requires

| # | Artifact | Class | Citation |
|---|---|---|---|
| C1 | Package and public programmatic surface `mission_demand`: the `semantic_core` and `public_api` roles of `l9.pattern/dependency-package@1` | REUSABLE GAP **RG-02** (after **RG-01**) | PT `/interfaces/public_programmatic_surfaces/0`, `/ports/inbound/0`. No lowering exists for a dependency (run 3; `birth_closure.py` `_lower_without_node` 248–289 writes no files; A0 row 3 MISSING). |
| C2 | Input records: `mission`, `baseline`, `declarations`, `evidence`, optional `budgets` and `prior_demand` | UNRESOLVED **U-04** | WS `/inputs` lists field names and prose rules only, with no field types or schema. |
| C3 | Output records: `derived_report`, `blocked`, `failed` | UNRESOLVED **U-04** | WS `/outputs`: required content is prose; there is no schema. |
| C4 | State machine and pass orchestration: `requested → bound → determined → compared → reported`, with `blocked` and `failed` | REUSABLE GAP **RG-07** | WS `/state_machine`, `/passes`, `/transitions`. These are only wrapped as `l9.workflow-ir/v1` (`product/compiler.py:2861`). |
| C5 | P0 *bind*: bind the exact supplied declarations and keep unresolved coordinates | PO | WS `/passes/0/guarantees/0`, `/authority/cog/may/0`. |
| C6 | P1 *determine*: the declared requirement closure (mandatory baseline, mission-specific, and transitive capability and contract requirements, plus conditional ones under verified conditions) | PO | WS `/context/required/declared_requirement_closure`, `/passes/1/guarantees/0`. It consumes the caller's `resolved_dependency_closure` and must not duplicate canonical dependency resolution. |
| C7 | P2 *compare*: satisfaction through the owner-declared predicate and verification results | UNRESOLVED **U-05** | WS `/inputs/required/evidence/rule`. `requirement_model.yaml@95015fcb` `requirement_entry_contract.required` has an untyped `satisfaction_semantics`. |
| C8 | Residual demand: declared applicable requirements minus those proven satisfied, keeping hardness, provenance and the unmet reason | PO | PT `/boundary/owns/1`; WS `/context/required/residual_demand`. |
| C9 | Merging proven-equivalent requirements without losing provenance, and keeping conflicting predicates apart | UNRESOLVED **U-06** | WS `/context/required/requirements/deduplication`, `/conflicts`; `requirement_model.yaml` `closure_rules[1]` gives no equivalence criterion. |
| C10 | Demand identity: canonicalization and digest over the declared `binds`, excluding the declared `excludes` | UNRESOLVED **U-07** | WS `/context/required/demand_identity/rule`: "Use applicable existing canonicalization and digest law". |
| C11 | Result-algebra vocabulary: `resolved`, `unresolved`, `incompatible`, `unsat`, `ambiguous` | REUSABLE GAP **RG-09** | WS `/context/required/resolution/note`: "Reuse the canonical result algebra". `resolution_model.yaml@95015fcb` `result_domain`. The compiler's only encoding is a private, partial copy: `passes/implementation.py:47` `UNRESOLVED_RESULTS` (the `result_domain` minus `resolved`), read at `:1175` and by `passes/provider_compatibility.py:31` / `:482`, with `RESOLVED` at `provider_compatibility.py:35`. |
| C12 | Outcome determination: resolved only when every hard requirement is satisfied and no material applicability is unresolved; missing evidence is not unsat | PO | WS `/context/required/resolution/outcomes`, `/failure_semantics`. |
| C13 | Budget handling: explicit insufficiency, never silent truncation | UNRESOLVED **U-08** | WS `/inputs/optional/budgets`, `/failure_semantics/hard_budget`. No budget dimension or unit is declared. |
| C14 | Prior-demand comparison and replan | PO | WS `/passes/1/guarantees/1`, `/recovery/rules`. It depends on C10. |
| C15 | Non-authority report: `authorization_granted: false`; the report is not permission, invocation or completion | PO | WS `/outputs/derived_report/authorization_granted`, `/passes/3/guarantees/1`; PT `/requirements/hard_constraints/5`. |
| C16 | Purity: no network, LLM, clock-based selection, persistent store or side effects in the core | PO | PT `/requirements/hard_constraints/3`; WS `/security/requirements`. |

### 2.3 `tests/` and the behavioral obligations W01–W14

| # | Obligation | Class | Citation or dependency |
|---|---|---|---|
| D0 | The `tests/` suite that witnesses W01–W13 | REUSABLE GAP **RG-08** | `passes/fixture_lowering.py` takes product-authored `fixture_cases`. `passes/conformance_ir.py` only checks `witnessed_by` (`_rule_witness_is_case` :125, `_rule_witnessed_by_citing` :238). The `passes/pytest_suite.py` (`pytest/v2`) driver is Gate-invocation shaped. No `core` profile exists for dependency (l9-conformance#13). |
| W01 | Every mandatory requirement has a current, verified witness: residual empty, no new permission | PO | C8, C15. The satisfaction check depends on U-05. |
| W02 | One mandatory witness absent: exactly the affected demand remains, and the result is unresolved | PO | C8, C12 |
| W03 | Stale revision, mismatched subject or invalid witness digest: not satisfied | PO | C7 and C8. Checking digest validity depends on U-07. |
| W04 | A self-declared `satisfied` flag alone satisfies nothing | PO | WS `/inputs/required/evidence/rule`. The trusted verification result shape depends on U-05. |
| W05 | Two proven-equivalent requirements become one obligation with both provenance links; conflicting predicates do not collapse | UNRESOLVED **U-06** | C9 |
| W06 | An unknown activation condition leaves applicability unresolved, and no complete closure is emitted | UNRESOLVED **U-05** | No representation of an activation condition exists (`declared_activation_conditions`). |
| W07 | A missing optional requirement does not block hard closure, and is kept separately | PO | C12; `requirement_model.yaml` `hardness_domain`, `preferences_do_not_satisfy_hard_requirements` |
| W08 | Irrelevant evidence or reordered input leaves the demand identity unchanged | UNRESOLVED **U-07** | C10 |
| W09 | A material change of scope or requirement means the old demand cannot certify the new mission | PO | C14 (identity from U-07) |
| W10 | A new valid witness leaves the identity unchanged, and coverage changes | PO | C14 (identity from U-07) |
| W11 | Memory never overrides authority, and demand never grants invocation | PO | WS `/context/forbidden/0`; C15. No memory input exists in WS `/inputs`. |
| W12 | Incompatible, unsat and ambiguous outcomes stay distinct; missing evidence is not unsat | UNRESOLVED **U-05** | Proving incompatibility or unsat needs an evaluable predicate. Vocabulary is RG-09. |
| W13 | A budget that cannot hold the required closure gives an explicit blocked or partial result | UNRESOLVED **U-08** | C13 |
| W14 | Independent comparison of the host alone against the host with Cog | UNRESOLVED **U-09** | WS `/validation/acceptance/1`; WS `/authority/independent_validation/owns` |

### 2.4 Context, not counted: `l9.pattern/dependency-package@1` obligations

A4 (`A4-obligation-binding-satisfaction.spec.md`, Cog witness) derives 12 obligations for the Cog inputs:
- 1 SATISFIED: `implicit_gate_registration`, declared absent.
- 10 UNSATISFIED: no catalog binding applies to a dependency. This is RG-01 and RG-02.
- 1 UNRESOLVED: `separate_runtime_identity_without_explicit_node_binding`, which nothing declares.

They are realized through C1 and are not counted again here.

## 3. Reusable gaps

| Gap | Exact gap (symbol or record) | Owner | Also benefits | Census items |
|---|---|---|---|---|
| **RG-01** | No admitted `class: target` binding with `applies_to.product_kind: dependency`. `binding_catalog.yaml@95015fcb`: the only entry with `applies_to.product_kind` is `l9.binding/python-gate-node@1` (node). `passes/binding_selection.py` `PENDING_ADMISSION = {"dependency": "Quantum-L9/.github#305"}`. Run 4. | `.github` (#305) | every dependency product, across the four dependency archetypes | C1 (with RG-02) |
| **RG-02** | No lowering that realizes `l9.pattern/dependency-package@1` (`semantic_core`, `public_api`) as package files. `passes/implementation.py` `_admit_inputs` (465–535) admits only node bindings. `product/birth_closure.py` `_lower_without_node` (248–289) writes no files. A0 row 3 MISSING; A4: 10 of 12 UNSATISFIED. | compiler, after RG-01 | every dependency product | C1 |
| **RG-03** | No dependency distribution plan: `product/compiler.py:3726` `_node_distribution_plan` and `passes/node_distribution.py` run only from `compile_node`. The admitted `l9.binding/repository-operations-pyproject@1` and `passes/repository_operations.py` `lower_pyproject` already exist. | compiler | every Python dependency product | A9 |
| **RG-04** | `passes/node_birth.py:86` `REPOSITORY_ROLE_BY_KIND` has no non-node role, so `.l9/architecture.yaml` is withheld with Unknown `product.kind` (`:820-830`; run 6). | compiler; `.github` too if the role token must be canonical | every non-node product repository | A7 |
| **RG-05** | `passes/node_birth.py:1008` `repository_contract_documents` emits no `CLAUDE.md`. The only emission route is the compiler-local binding `resources/bindings.yaml:74` `l9.binding/repository-agent-claude@1`, driven by `self-host` for the compiler's own repository; `selfhost/reconcile.py:313-320` only digests the result. | compiler | every product repository | A6 |
| **RG-06** | RS `/projection_compilation` is never consumed. That covers the `calculus_ref: l9.repository-projection/v1`, the outputs and their modes (README `authored_shell_with_compiled_regions` with compiler-owned regions), and the target bindings (`passes/validate.py:376-385` checks only that the key exists). `repo-contracts` renders node-shaped, fully compiled documents: the README of run 6 cites `binding=l9.binding/node-birth-package@1` for this dependency. | compiler; `.github` for the calculus owner | every product repository | A4 |
| **RG-07** | No lowering of a WorkflowSpec: `state_machine`, `passes` and `transitions` reach only `l9.workflow-ir/v1` (`product/compiler.py:2861`), and no Python module reads `state_machine` (`git grep state_machine -- 'src/*.py'` is empty; it appears only in the schema resource `resources/workflow_spec.schema.yaml:16,54`). Prerequisite: admission of the WorkflowSpec schema and calculus (U03 in `UNKNOWNS.md`). | compiler; `.github` for the schema admission | every product with a WorkflowSpec | C4 |
| **RG-08** | Witnesses are not turned into fixture cases (`passes/conformance_ir.py` `_rule_witness_is_case` :125 and `_rule_witnessed_by_citing` :238 only check them), and there is no local-call (non-Gate) pytest driver (`passes/pytest_suite.py`). The `core` profile for dependency is l9-conformance#13. | compiler, with l9-conformance (#13) | every dependency product | D0 |
| **RG-09** | No binding lowers an admitted `.github` vocabulary into a module a product can import: the `resolution_model.yaml` `result_domain` and the `requirement_model.yaml` classes and hardness. The compiler's only encoding of the result algebra is a private, partial copy: `passes/implementation.py:47` `UNRESOLVED_RESULTS` (`result_domain` minus `resolved`), read at `:1175` and by `passes/provider_compatibility.py:31` / `:482`, with `RESOLVED` at `provider_compatibility.py:35`. The compiler encodes no requirement-model class or hardness anywhere (`git grep` over `src/*.py` finds none), so it has no consumer for them yet. | `.github` (binding), then compiler | every product that reuses the canonical result algebra or requirement model | C11 |

## 4. Unresolved decisions

| Id | Smallest missing decision | Owner | Blocks |
|---|---|---|---|
| **U-01** | Does RS `product_binding.product_ref` name PT `product.id` (`l9.cognitive-runtime`) or the product identity dimension (`l9.product/l9-cognitive-runtime`)? `product-build` accepts the dimension; `UNKNOWNS.md` cites `product_topology.schema.yaml:516` `identity_dimensions_must_not_be_collapsed`. `repo-contracts` requires `product.id` (`passes/node_birth.py:792`; runs 5 and 6). | `.github` (RepositorySpec schema owner, U03); then the compiler aligns, or the Cog owner rebinds | A5, A8 (and A4, A6, A7 once their gaps close) |
| **U-02** | The Python build backend, DECISION-1 in `UNKNOWNS.md`. RS `/packaging/build_system: unknown`; setuptools is recommended there. | Cog semantic owner | A9 (with RG-03) |
| **U-03** | Whether PT declares `distribution.artifact_forms`. PT declares only `deployment.artifact_forms`; `passes/node_birth.py:935` reads `distribution`, and both fields exist in `product_topology.schema.yaml@95015fcb` (`:170`, `:405`). | Cog semantic owner | `.l9/repo-contracts.json` `tooling_profile` (not counted) |
| **U-04** | Typed data schemas for the `mission-demand@1` input and output records. The contract coordinate resolves to WS, which gives field names and prose only. | Cog semantic owner; schema language per U03 (`.github`) | C2, C3 |
| **U-05** | An executable representation for owner-declared satisfaction predicates, activation conditions and verification results. `requirement_model.yaml` `satisfaction_semantics` is untyped; WS U04. | `.github` (requirement model), then the binding owner | C7, W06, W12 |
| **U-06** | The criterion by which two requirement entries are "proven semantically equivalent". `requirement_model.yaml` `closure_rules[1]` permits merging but defines no proof. | `.github` (requirement model) | C9, W05 |
| **U-07** | Which admitted canonicalization and digest law governs a product-derived artifact's identity. `.github@95015fcb` names `canonicalize_payload` only inside the projection and composition engine contracts. The compiler's `engine/canonical.py` (`normalize`, `canonical_json`, `digest`) is internal: the package publishes only the CLI entry point (`pyproject.toml:15-16` `[project.scripts]`) and declares no library API, so a product cannot bind to it as an admitted capability. | `.github` | C10, W08 |
| **U-08** | The budget dimension and unit, and the shape of a partial or blocked result. | Cog semantic owner | C13, W13 |
| **U-09** | The protocol for the W14 comparative experiment: definitions of cost, latency and intervention, the equal-scope rule, and the reviewer. | the independent-validation owner (WS `/authority/independent_validation`) | W14 |

## 5. Baseline: residual manual engineering

**Method.** The donor is a comparative witness only. The WorkflowSpec's own `provenance.source_refs` name its two modules as the nearest analogues of the cognitive-demand core:
- `src/l9_cognitive_runtime/compiler/context_requirements.py`, 433 lines;
- `src/l9_cognitive_runtime/compiler/pipeline.py`, 534 lines.

Together that is 967 lines. For comparison, the donor's whole `src/` is 10,444 Python lines and `tests/` is 10,067. Each class is estimated by scaling that analogue to the share of behaviors the class holds. Lines are Python source lines, at ±50%. Nothing is ported, and the estimate is not a plan.

| Class | Items | Manual engineering in the Cog repository | Basis |
|---|---|---|---|
| GENERATED | 2 | 0 once U-01 is decided | compiler output |
| BOUND | 0 | — | — |
| REUSABLE GAP | 8 | 0 in Cog if RG-01 to RG-09 close in the compiler and `.github`. If they stay open, the only lawful route is Cog-owned pinned templates through `compile` (`l9.binding/templated-text@1`, compiler-local, `passes/templated_text.py`), about 300–600 lines of templates and fixtures. That route hand-writes realization the compiler should own, so it is the fallback, not the plan. | package skeleton, pyproject, two repository documents, orchestration, vocabulary, test driver |
| PRODUCT-OWNED RESIDUAL | 18 (3 already exist) | about 400–700 lines of core (C5, C6, C8, C12, C14, C15, C16), plus about 250–500 lines of tests for the 8 product-owned obligations (W01–W04, W07, W09–W11) | about 40–70% of the 967-line analogue; tests at 30–60 lines per obligation |
| UNRESOLVED | 12 | UNKNOWN until U-01 to U-09 are decided. After that, roughly 200–500 lines more of core and tests if U-05 and U-07 resolve to bindings, and more if they stay local. | not estimable before the decisions |

Total residual in the Cog repository, if the gaps close and the decisions are made: about 0.85k–1.7k lines. That is roughly 8–17% of the donor's `src/` plus `tests/`.

## 6. Observations

- The compile is deterministic, and it matches W2's lock exactly. The manifest digest differs from W2's because the compiler changed between 0.18.0 and 0.19.0. The unresolved set is unchanged.
- U-01 is a contradiction inside the compiler, between `product-build` and `repo-contracts`, about an RS field whose schema has no admitted owner (U03). It is routed to the schema owner first. It is not classified as a compiler defect here, because which value is correct is undecided.
- `implementation-build` refuses at the resolved-manifest gate before it reaches binding admission. A dependency therefore fails for two independent reasons (U03/U05 and RG-01), and either one alone blocks it.
