# W2-RESOLVE: lawful resolution of the Cog W2 witness preconditions

Campaign scu-2026-12, lane W2-RESOLVE (CTO ASSIGN, 2026-12-07). The witness is `docs/evidence/cog-rebirth-01/W2/`.

Starting record: the IMPL-IR-V2 stand-down note (`claude/impl-ir-v2` @ 7ebc98b, `docs/campaigns/scu-2026-12/IMPL-IR-V2.spec.md`). It is reused here, and the prior W4-COG decomposition `docs/evidence/cog-rebirth-01/UNKNOWNS.md` is also reused.

Operator correction (2026-12-07): l9-cognitive-runtime-next is owned by this repository.

Status: **IN PROGRESS. No W2 input has been edited.** Every unknown below keeps a remainder that no admitted source or owned evidence determines. Those remainders are raised as CTO-QUESTIONs, not cleared.

## Rules this lane holds

- A resolution cites an admitted source at `Quantum-L9/.github@95015fcb19fa5125073d38b1f706088676853598`, the W2 inputs, owned l9-cognitive-runtime-next material, or the W2 run records.
- Nothing is resolved by declaration. No value is invented to clear a gate.
- Option (c), emitting the IR straight from product-topology, stays rejected.
- `repository_structure_realized` is cleared only by real realized files. The spec is never edited down to clear it.

## Observed facts (re-verified 2026-12-07)

| Fact | Evidence |
|---|---|
| The gate state is unchanged at compiler main 09d1c37 (after #128). | `implementation-build` on W2 at 95015fcb gives `UNSATISFIED_PRECONDITION`. Failed: `repository_structure_realized`, plus `unresolved_hard_semantic_gaps_empty` (`unknown_unidentified:0`..`6`). `fixture_ir_valid` and `conformance_ir_valid` are not among them. |
| `repository_structure_realized` is defined as the existence of every declared semantic, implementation and validation root. | `src/l9_semantic_compiler/product/compiler.py` `_declared_roots_exist`. W2 RS `/repository_structure` declares `implementation_roots: [src/]` and `validation_roots: [tests/]`. |
| `unresolved_hard_semantic_gaps_empty` clears only when no material unknown remains. | `.github@95015fcb semantics/product_topology.schema.yaml` rule `material_unknown_blocks_resolved_product_manifest` (L511). |
| No RepositorySpec schema and no WorkflowSpec or workflow-calculus schema exist at the admitted pin, at `.github` main aa10386, or at #316 6567e7a9. | `git ls-tree semantics/` at each of the three. `product_topology.schema.yaml` L546-548: "The RepositorySpec schema is not owned here". |
| No admitted target binding applies to `product_kind: dependency` at 95015fcb. | `binding_catalog.yaml` has one `applies_to.product_kind`, `node`, at L163. The compiler names it pending: `passes/binding_selection.py:30` `PENDING_ADMISSION = {"dependency": "Quantum-L9/.github#305"}`. #316 carries the candidate `l9.binding/python-dependency-package@1`, which is not admitted. |
| No l9-cognitive-runtime-next source material exists to realize `src/` or `tests/`. | The repository `Quantum-L9/l9-cognitive-runtime-next` does not exist (`list_repos`). This repository holds only the pack (`pack-v0.4/`, semantic sources and evidence, no implementation), the W2–W3 run records and `UNKNOWNS/`. The donor `Quantum-L9/l9-cognitive-runtime@50621935` is a separate repository, outside this lane's repository set. W2 RS `/forbidden` includes `legacy_kernel_migration`. |

## The seven unknowns

Citations marked † are carried from `UNKNOWNS.md` (W4-COG, engine 61236699) and were not re-read in this lane. The others were re-verified above.

| # | Unknown (verbatim head) | Part settled by evidence | Remainder: why it stays UNKNOWN | What would determine it |
|---|---|---|---|---|
| 0 | PT U03: "Exact native WorkflowSpec/RepositorySpec owner authority and workflow contract coordinate support at the selected engine and factory pin" | Workflow contract coordinate support at the engine: W2 run1 `repository-spec.ir.yaml:166-170` binds `l9.cognitive-runtime.contract/mission-demand@1` to `workflow-spec.yaml`, and `repository_source_surfaces_resolved: true` (†) | The RepositorySpec and WorkflowSpec schema owner authority: no such schema exists at the admitted pin. Factory-pin compatibility: l9-repo-template#82 (†) | Admission of the RepositorySpec and WorkflowSpec schemas by the `.github` semantic owner; the factory pin fix (#82) |
| 1 | PT U04: "Cog-local capability/effect-class ownership and independent conformance profile and native target-binding closure" | Capability/effect-class ownership: `.github@95015fcb semantics/capabilities.yaml:27-37,57-58`, `capability_resolution.yaml:36` (†); PT declares `semantic_owner`, `semantic_scope` and `effect_classes` explicitly; `capability_closure_resolved: true` | The independent conformance profile: no `core` profile for `dependency` (l9-conformance#13 †). The native target-binding closure: no admitted dependency binding (`.github#305`, candidate in #316) | An admitted `core` conformance profile for `dependency`; admission of the #316 dependency binding |
| 2 | RS U02R: "Candidate successor name accepted. Verify remote name availability, canonical repository/identity continuity and applicable authority before any future publication; no create permission is claimed." | Identity continuity: `product_topology.schema.yaml:516` `identity_dimensions_must_not_be_collapsed`; RS `product_ref` equals PT `/identity/dimensions/product/identity_ref`; all three identity gates are true (†) | Remote name availability and create permission are publication facts this session cannot observe. The repository does not exist today, so availability is plausible but not established. Applicable authority to create it is not established. | The factory preflight at birth, or an authority that names the publication authority. A reclassification to `non_material` (candidate-0.3) is a semantic-owner decision, see Q2. |
| 3 | RS U03: "Scope and native validation of RepositorySpec, workflow contract coordinate and exact compiler/factory compatibility" | Workflow contract coordinate (as #0). Exact compiler compatibility: W2 lock exit 0, replay byte-identical (†); it holds at 09d1c37 as well (lock exit 0). | Native validation of the RepositorySpec: no admitted schema. Factory compatibility: l9-repo-template#82 (†) | As #0 |
| 4 | RS U05: "Packaging build system, source roots, realized payload and factory regular-product activation compatibility" | Source roots are declared (RS `/repository_structure`) (†) | The build system: RS `/packaging/build_system: unknown`; admitted law gives no default (`binding_catalog.yaml:103-131`, `build_backend_and_build_requirements_must_be_authoritatively_resolved` †). This is DECISION-1, see Q3. The realized payload: no owned source material, see Q1. Factory activation: l9-repo-template#83 (†) | A DECISION-1 ruling; a ruling on the source of the payload; the factory fix (#83) |
| 5 | WS U03: "WorkflowSpec and calculus owner scope must be verified; the observed compiler bundle is assumed-admitted for its own build." | None | No admitted WorkflowSpec schema or workflow calculus. The compiler's own lock is `mode: assumed_admitted_bundle` (`semantics.lock.yaml:6-7`). | Admission of `l9.schema/workflow-spec@1` and `l9.workflow-calculus/global@1` by the `.github` semantic owner |
| 6 | WS U04: "Exact executable predicate and realization bindings, native contract identity resolution, independent conformance profile" | Native contract identity resolution (as #0, †) | No admitted binding lowers WorkflowSpec predicates for a dependency. No `core` profile for `dependency`. | As #1 and #5 |

**Result for (1):** none of the 7 is fully resolved, and none is invented. Every remainder is owned outside this repository (`.github` schema or binding admission, l9-repo-template, l9-conformance, publication), or is a decision listed in the questions below.

## Realization, part (2)

`repository_structure_realized` needs `src/` and `tests/` under the W2 product root. No owned material exists to realize them from (facts table). Creating empty or placeholder roots would satisfy the predicate without realizing anything, so it is not done. See Q1.

## Proof, part (3), and CAND-B2, part (4)

Not reachable until (1) and (2) are resolved. W2 does not pass the resolved-manifest gate at 95015fcb, so no v1 or v2 IR exists for W2, and the CAND-B2 receipt cannot be produced. Neither is forced.

## Open questions (raised to the CTO)

- **Q1: payload source.** What owned material realizes `src/` and `tests/` for l9-cognitive-runtime-next? The options are the donor `Quantum-L9/l9-cognitive-runtime@50621935`, or new code authored under a behavior contract. The donor is outside this lane's repository set, and RS forbids `legacy_kernel_migration`. New code would need a contract; none is admitted (`behavior_contracts` is empty).
- **Q2: U02R reclassification.** As semantic owner, may the publication-only remainder of U02R move to `unknowns.non_material`, as proposed in candidate-0.3 (`UNKNOWNS/candidate-0.3.diff`)? The grounds are schema L511 and pack G05. This is an owner decision, not evidence.
- **Q3: DECISION-1.** Which build backend goes in RS `/packaging/build_system`? `UNKNOWNS.md` recommends A, `setuptools.build_meta`, cited from the factory birth fixtures. Even with that ruling, the accepted value spelling is governed by the RepositorySpec schema, which is unadmitted (#0).
- **Q4: external remainders.** Remainders #0, #1, #3, #5 and #6 depend on `.github` admissions (the RepositorySpec and WorkflowSpec schemas, the workflow calculus, the #305/#316 dependency binding), on l9-repo-template#82 and #83, and on l9-conformance#13. None is resolvable in this repository. Should W2-RESOLVE publish this record alone, or hold for those admissions?
