# PHASE-AUDIT — compiler checks against the lifecycle boundary

**Result.** The compiler checks are mostly at the right phase, but six places sit at the wrong
lifecycle boundary: two F1 ("proof gate too early") and four F2 ("declaration as proof").

- **Mostly at the right phase.** Of the 950 mechanically enumerated sites (769 typed refusals, 144
  validators and verifiers, 37 CLI exits) and the 72 hand-reviewed gate and claim rows, almost all
  refuse an unresolved, malformed or unsupported input in phase 1 or 2, or re-verify a recorded
  artifact. Neither failure mode applies to them.
- **The build already keeps post-build stages out of the build.** `final_conformance` and
  `product_admission` are post-build stages (`passes/implementation.py:278`).
- **The realization claims are already honest.** `realized` is emitted as `false` until an external
  conformance receipt exists (`product/compiler.py:3287`, `passes/node_docs.py:379`), and
  `birth_ready` records what it does not discharge (`passes/birth_ready.py:1-35`).

The six findings:

| Id | Mode | Check | Owner |
|---|---|---|---|
| F1-1 | proof gate too early | Stage 8/12 conformance compilation fails the ProductManifest gate, which blocks every build | compiler |
| F1-2 | admission gate at phase 2 | `reference_closure` is refused outside a test-only opt-in, so a candidate-input compile is unreachable | compiler (admission stays Foundation, `.github#312`) |
| F2-1 | declaration as proof | projection receipts label the producer's own same-process re-check `independent_reresolution_from_governing_authority` | compiler |
| F2-2 | declaration as proof | the compile receipt's `semantic_equivalence: PASS` compares the output with a reference the same producer derived, which is circular when an output projection is declared | compiler |
| F2-3 | declaration as proof | A4 `SATISFIED` rests only on declared binding or topology fields | compiler |
| F2-4 | declaration as proof | the no-change compile emits a `validation` receipt with `result: pass` while P12–P15 do not run, and never reads the prior receipt's own `result` | compiler |

No Foundation-owned check is F1 or F2, so nothing is marked for CTO routing as a `.github` candidate.
No code was changed in this lane.

Spec: [`PHASE-AUDIT-lifecycle-boundary.spec.md`](PHASE-AUDIT-lifecycle-boundary.spec.md).

## Pinned coordinates

| Input | Coordinate |
|---|---|
| Compiler | `Quantum-L9/l9-semantic-compiler-engine` `main` @ `064cbf9` (`064cbf9…`, #123) |
| Authority (read-only) | `Quantum-L9/.github` `main` @ `62055483679ba84c9dc94a375a351f70e01a5939` |
| Principle | operator, 2026-12-06: (1) selection, only what must be declared to choose; (2) lawful compilation and realization from admitted or candidate-only inputs; (3) independent verification by someone other than the producer; (4) acceptance, which requires the phase-3 proof |

## Findings

### F1-1 — Stage 8/12 conformance compilation blocks the build

- **Check.** `compile_conformance_stages` (`src/l9_semantic_compiler/passes/conformance.py:110-130`)
  is called from `compile_product`. When the lock pins the fixture-IR and conformance-IR schemas and
  the RepositorySpec declares fixture files, it always returns `refused` with
  `fixture_lowering_unavailable_until_fixture_ir_schema_bytes_are_bound`. It also sets the gate checks
  `fixture_ir_valid: false` and `conformance_ir_valid: false`.
- **Effect.** `compile_product` merges those checks into `resolved_manifest_gate`
  (`product/compiler.py:2696-2700`), so the manifest is not `resolved`. `manifest_gate_failures`
  (`passes/implementation.py:361-407`) then refuses `implementation-build` and `node-build` on any
  failing gate other than the unknowns gate.
- **Phase.** Current: 2, gating the product build. Correct: the fixture and conformance IR is
  phase-3 apparatus. Its failure belongs to `final_conformance`, a post-build stage the compiler
  already names (`passes/implementation.py:278`). It is not a precondition of compiling or realizing
  the product.
- **Witness.** MISSING. Nothing about the product is wrong; the compiler's own conformance lowering
  is unavailable on this path, even though `birth-closure` lowers Stage 8/12 through
  `l9.binding/conformance-closure@1`.
- **Reproduction.**
  `python -m pytest -q -p no:cacheprovider tests/test_conformance_stages.py::test_declared_fixtures_that_cannot_be_lowered_are_refused_and_gate_fails`
  passes on main. It asserts `build.resolved is False` with
  `resolved_manifest_gate:fixture_ir_valid` and `:conformance_ir_valid` in `unresolved`
  (`tests/test_conformance_stages.py:73-86`).
- **Minimal fix (compiler).** Treat `fixture_ir_valid` and `conformance_ir_valid` as post-build gates:
  - Keep recording them in the manifest's `conformance.compilation`.
  - Exclude them from the build refusal in `manifest_gate_failures`, the same way the unknowns gate is
    staged.
  - Keep them blocking at `final_conformance` and admission.

  Leave `resolved` unchanged as the admission rule, as `manifest_gate_failures` already documents
  (`passes/implementation.py:362-367`).

### F1-2 — `reference_closure` is refused outside a test-only opt-in

- **Check.** `_check_closure_opt_in` (`passes/projection.py:1107`) raises
  `UnknownSemanticOperator("the membership-closure selector operation is pending admission")` unless
  the caller is inside `pending_admission_membership_closure()` (`passes/projection.py:362`). Only
  tests and fixtures enter it (`passes/projection.py:323-326`;
  `tests/test_scu_p2_computed_closure.py:262`).
- **Phase.** Current: phase 2, refusing a compile because the operation is not admitted, which is
  phase-4 acceptance evidence. Correct: phase 2 may compile from candidate-only inputs if the output
  carries the candidate label. Admission of `l9.selector-model/global@2` (`Quantum-L9/.github#312`)
  belongs to phase 4.
- **Witness.** MISSING. No path outside tests can compile a candidate profile.
- **Reproduction.**
  `python -m pytest -q -p no:cacheprovider tests/test_scu_p2_computed_closure.py::test_operation_is_refused_outside_the_pending_admission_switch`
  passes on main.
- **Minimal fix (compiler).** Expose the existing opt-in as an explicit, named request field or CLI
  flag, as A3's `--pending-admission-gate` does (`passes/pattern_port_obligations.py:540`). Output
  produced under it keeps `pending_admission: MEMBERSHIP_CLOSURE_PENDING_ADMISSION`
  (`passes/projection.py:1113,1254`) and never claims admitted status. Admission itself stays with the
  Foundation.

### F2-1 — Projection receipts call the producer's own re-check "independent"

- **Check.** `_deliver` (`engine/compiler.py:377-420`) writes the artifact, re-verifies it in the same
  process (`verify(load_artifact_file(path))`), and records
  `"verification_mode": "independent_reresolution_from_governing_authority"`
  (`engine/compiler.py:410`) in the compilation receipt's `verification_basis`.
- **Phase.** Current: a phase-3 independence claim inside a phase-2 receipt. Correct: phase 2,
  producer self-check. The independent path already exists: `verify-projection`
  (`passes/projection.py:1537` `verify_projection_artifact`; `cli.py:1187-1201`) can be run by a
  non-producer.
- **Witness.** The claimed independence is MISSING: the producer, process and run are the same. The
  Foundation receipt family `l9.receipt/compilation@1` defines the receipt as evidence of an
  operation that "does not admit compiler output" (`.github:semantics/receipt_catalog.yaml:152-173`).
  The independence wording is the compiler's own.
- **Reproduction.** Any projection run: `tests/test_scu_p2_computed_closure.py:380-392` reads
  `receipt["verification_basis"]`, and `verification_mode` is set unconditionally at
  `engine/compiler.py:410`.
- **Minimal fix (compiler).** Rename the value to `producer_reresolution_from_governing_authority`,
  and name `verify-projection` as the independent check. This changes receipt bytes, so it goes in a
  separate lane that regenerates the affected receipts and goldens.

### F2-2 — `semantic_equivalence: PASS` compares output with a producer-derived reference

- **Check.**
  - P13 `reference_interpretation` (`engine/compiler.py:1290-1304`) takes as its reference the
    pipeline's own target-IR payloads when an output projection is declared, otherwise
    `reference_interpret(sir)`. Both come from the same compiler.
  - P15 (`engine/compiler.py:1331-1340`, `passes/equivalence.py:109-200`) compares the observed
    output with that reference.
  - The receipt records `semantic_equivalence` with `result: "pass"` (`engine/compiler.py:1342-1365`).
  - A test name calls this "proven end to end"
    (`tests/test_acceptance_l9_state.py:292-301`, asserting `semantic_equivalence.result == "PASS"`).
- **Phase.** Current: a "PASS" equivalence claim with no independent reference. Correct: phase 2,
  producer self-consistency (render and observe agree). Independent semantic verification is phase 3
  (an external conformance receipt).
- **Witness.** MISSING. The reference is derived by the producer, and with an output projection it is
  circular: the expectation is the target IR that was rendered.
- **Reproduction.**
  `python -m pytest -q -p no:cacheprovider tests/test_acceptance_l9_state.py::test_l9_state_consumer_path_is_proven_end_to_end_through_the_cli`
  (a slow module, in `REPO_TEST_SLOW`).
- **Minimal fix (compiler).** In `verification_basis.semantic_equivalence`, record
  `reference_source` (`producer_target_ir` or `producer_reference_interpreter`) and
  `independence: producer_self_check`. Keep `result` as the self-consistency verdict. This changes
  receipt bytes, so it needs a separate lane that regenerates receipts and goldens.

### F2-3 — A4 `SATISFIED` rests only on declarations

- **Check.** `resolve_binding_satisfaction` (`passes/obligation_binding_satisfaction.py:333-341`)
  marks an obligation `SATISFIED` when an applicable binding declares its token
  (`reason: applicable_binding_declares_the_obligation_token`). It marks a `forbidden_surface`
  `SATISFIED` when the topology lists it under a forbidden key
  (`passes/obligation_binding_satisfaction.py:231`).
- **Phase.** Current: a satisfaction claim from phase-1/2 declarations. Correct: phase 2, "declared
  by an applicable binding" or "declared absent". Satisfaction of a realized artifact is phase 3.
- **Witness.** MISSING. Nothing observes a realized artifact. The output is behind the A3
  pending-admission gate, which limits but does not remove the overclaim.
- **Reproduction.**
  `python -m pytest -q -p no:cacheprovider tests/test_scu_a4_obligation_binding_satisfaction.py::test_witness_statuses_match_the_hand_derived_expectations`
  (State `role:gate_sdk` is `SATISFIED` from `python-gate-node@1 target.transport_technology`).
- **Minimal fix (compiler).** Rename the status to `DECLARED` (keeping `UNSATISFIED` and `UNRESOLVED`),
  or add `evidence_class: declaration` and `realization_witness: MISSING` to every record. A phase-3
  consumer then binds an independent receipt before anything is called satisfied.

### F2-4 — The no-change compile reports `validation: pass` without validating

- **Check.** When the prior receipt matches, `_compile_impl` takes the no-change branch
  (`engine/compiler.py:1174-1200`). It emits a P16 receipt with `operation: "validation"`,
  `result="pass"` and `verification: {no_change: "pass", outputs_current: True}`
  (`engine/compiler.py:1182-1197`). P12–P15 do not run on this path.
- **What is witnessed.**
  - `validate_receipt_document` (`engine/receipts.py:66-104`) checks the prior receipt's schema,
    type, subject, self-digest and producer name.
  - `plan_incremental` (`engine/incremental.py:130-193`) checks the input digests and the
    verification fingerprint. It also checks that every output's current bytes equal the freshly
    rendered content (`engine/incremental.py:172-181`).
  - The byte-currency claim, `no_change`, is therefore witnessed.
- **What is not witnessed.** Neither function reads the prior receipt's `result`. The receipt
  digest is an unkeyed content digest (`engine/receipts.py:92-98`), so any caller can rewrite it.
- **Phase.**
  - Current: a validation `pass` inherited from a prior receipt whose own verdict is never read.
  - Correct: phase 2, "outputs current with respect to a prior receipt". The validation verdict can
    at most be the prior receipt's, which for a full compile is itself F2-2's producer
    self-consistency.
- **Witness.** MISSING for the `result`. Present (byte equality) for `no_change`.
- **Reproduction.** Run from the compiler checkout with `tests` on the path. It prints
  `second: no_change validation pass` on main `064cbf9`.

  ```python
  import sys
  import tempfile
  from dataclasses import asdict
  from pathlib import Path

  import yaml

  sys.path.insert(0, "tests")
  from test_compile import _req

  from l9_semantic_compiler.engine.canonical import digest
  from l9_semantic_compiler.engine.compiler import SemanticCompiler
  from l9_semantic_compiler.engine.registry import SemanticRegistry

  tmp = Path(tempfile.mkdtemp())
  compiler = SemanticCompiler()
  first = compiler.compile(_req(tmp), registry=SemanticRegistry())
  prior = asdict(first.receipt)
  prior["result"] = "fail"
  prior["receipt_digest"] = digest(
      {k: v for k, v in prior.items() if k != "receipt_digest"}
  )
  path = tmp / "receipt.yaml"
  path.write_text(yaml.safe_dump(prior, sort_keys=True))
  second = compiler.compile(_req(tmp, str(path)), registry=SemanticRegistry())
  print("second:", second.status, second.receipt.operation, second.receipt.result)
  ```

- **Minimal fix (compiler).** In `plan_incremental`, or before it is called, reuse only when the prior
  receipt records `result: "pass"`. Otherwise fall through to the full compile, reporting the reason
  `prior_receipt_not_pass`.
  - This changes no receipt bytes for any prior receipt that passed.
  - Naming the inherited verdict (`validation_inherited_from: <prior receipt digest>`) would change
    receipt bytes, so it belongs with F2-2's receipt lane.

### Named OK rows with a wording note (not findings)

| Check | Note |
|---|---|
| `repository_structure_realized` (`product/compiler.py:2614`, `_declared_roots_exist`) | A direct filesystem observation that the declared roots exist: a phase-2 input check with its own witness. "realized" here means "present on disk", not product realization. A rename (`repository_structure_present`) would remove the ambiguity, but that changes manifest and receipt bytes. |
| `architecture_obligations_resolved` (`product/compiler.py:2581`) | A membership check that the topology declares every kind- and archetype-required pattern (A0, X1). That is exactly phase 1, "only what must be declared in order to choose"; it claims nothing about realization. |
| `self-host` `fixed_point: PASS` (`cli.py:985-1002`) | A determinism observation (a second reconcile changes nothing), not a conformance claim. |

## Claim and gate table (hand-reviewed)

Each row cites `src/l9_semantic_compiler/` unless prefixed.

| # | Check (file:line, symbol) | Current phase | Correct phase | Witness | Verdict | Owner |
|---|---|---|---|---|---|---|
| G1 | `product/compiler.py:2555` `source_product_topology_valid` | 1 | 1 | the schema validation and exact binding themselves | OK | compiler |
| G2 | `product/compiler.py:2557` `product_topology_schema_valid` | 1 | 1 | the pinned `product_topology.schema.yaml` validation | OK | compiler (schema: Foundation `l9.schema/product-topology@1`) |
| G3 | `product/compiler.py:2558` `product_topology_exact_binding_current` | 1 | 1 | digest binding of the topology bytes | OK | compiler |
| G4 | `product/compiler.py:2559` `self_host_current_root_revisions_resolved` | 2 | 2 | declared root revisions match the inputs | OK | compiler |
| G5 | `product/compiler.py:2564` `product_kind_resolved` | 1 | 1 | the pinned ProductKind catalog | OK | compiler (catalog: Foundation `l9.product-kinds/global@1`) |
| G6 | `product/compiler.py:2567` `product_archetype_resolved` | 1 | 1 | the pinned archetype catalog | OK | compiler (Foundation `l9.node-archetypes/global@1`, `l9.dependency-archetypes/global@1`) |
| G7 | `product/compiler.py:2568` `dependency_identity_dimensions_resolved` | 1 | 1 | declared identity dimensions against kind law | OK | compiler |
| G8 | `product/compiler.py:2571` `governance_profile_separate_from_identity` | 1 | 1 | declaration shape | OK | compiler |
| G9 | `product/compiler.py:2573` `identity_resolution_contract_resolved` | 1 | 1 | declared contract ref | OK | compiler |
| G10 | `product/compiler.py:2576` `identity_topology_resolved` | 1 | 1 | declared dimensions | OK | compiler |
| G11 | `product/compiler.py:2577` `hard_requirements_resolved` | 1 | 1 | declared hard constraints | OK | compiler |
| G12 | `product/compiler.py:2580` `capability_closure_resolved` | 2 | 2 | contract refs resolve through the target's own sources | OK | compiler |
| G13 | `product/compiler.py:2581` `architecture_obligations_resolved` | 1 | 1 | membership of required pattern ids (A0 X1) | OK (note above) | compiler |
| G14 | `product/compiler.py:2583` `required_ports_resolved` | 2 | 2 | declared ports resolve to contracts | OK | compiler |
| G15 | `product/compiler.py:2584` `required_adapters_resolved` | 2 | 2 | declared adapters resolve | OK | compiler |
| G16 | `product/compiler.py:2585` `product_relationships_resolved` | 1 | 1 | declaration shape | OK | compiler |
| G17 | `product/compiler.py:2588` `provider_bindings_admissible` | 1 | 1 | declared provider independence | OK | compiler |
| G18 | `product/compiler.py:2592` `admission_requirements_resolved` | 1 | 1 | declared admission subject, authority and requirements; admission itself is not claimed | OK | compiler (law: Foundation `l9.product-kinds/global@1` `admission_model`) |
| G19 | `product/compiler.py:2603` `admission_authority_resolved` | 1 | 1 | the pinned `authority_model.yaml` names the subject | OK | compiler (Foundation `l9.authority-model/global@1`) |
| G20 | `product/compiler.py:2606` `conformance_requirements_resolved` | 1 | 1 | declared classes ⊇ archetype classes; no result required | OK | compiler |
| G21 | `product/compiler.py:2610` `authority_boundaries_valid` | 1 | 1 | declared boundary against kind requirements | OK | compiler |
| G22 | `product/compiler.py:2614` `repository_structure_realized` | 2 | 2 | filesystem observation of the declared roots | OK (wording note above) | compiler |
| G23 | `product/compiler.py:2615` `repository_source_surfaces_resolved` | 1 | 1 | declared surfaces | OK | compiler |
| G24 | `product/compiler.py:2616` `unresolved_hard_semantic_gaps_empty` | 2 | 2 (build-stageable) | staged unknown records; already staged for builds (`passes/implementation.py:281,343-355`) | OK | compiler |
| G25 | `product/compiler.py:2620` `local_contract_catalog_valid` | 2 | 2 | catalog bytes and declared ids | OK | compiler |
| G26 | `product/compiler.py:2638` `local_composition_boundary_resolved` | 1 | 1 | declared boundary against kind law | OK | compiler |
| G27 | `product/compiler.py:2654,2661` `conformance_profile_coordinate_bound` | 1 | 1 | the lock binds the declared profile; this is an input coordinate, not a result | OK | compiler |
| G28 | `product/compiler.py:2657,2666` `conformance_profile_artifact_current` | 2 | 2 | profile bytes match the owner digest (input integrity) | OK | compiler |
| G29 | `product/compiler.py:2672` `state_boundary_resolved` | 1 | 1 | declared state ref bound by the lock | OK | compiler |
| G30 | `product/compiler.py:2679` `repository_ledger_paths_resolved` | 1 | 1 | lock binds the declared ledgers | OK | compiler |
| G31 | `product/compiler.py:2686` `product_kind_exception_absent_or_exactly_bound_and_admitted` | 1 | 1 | exact binding to an exception already admitted in the pinned catalog (`product/compiler.py:626,639`) | OK | compiler (Foundation `product_kinds.yaml` exception entries) |
| G32 | `product/compiler.py:2692` `derived_authority_lock_verified` | 2 | 2 | re-derivation from the canonical object store | OK | compiler |
| G33 | `passes/conformance.py:129` `fixture_ir_valid` | 2 (blocks build) | post-build (`final_conformance`) | MISSING | **F1-1** | compiler |
| G34 | `passes/conformance.py:129` `conformance_ir_valid` | 2 (blocks build) | post-build (`final_conformance`) | MISSING | **F1-1** | compiler |
| C1 | `passes/implementation.py:361` `manifest_gate_failures` (build refusal) | 2 | 2 | gate set minus the staged unknowns gate; inherits G33 and G34 | OK (carries F1-1) | compiler |
| C2 | `passes/implementation.py:278` `POST_BUILD_STAGES` | 2 to 3/4 handoff | same | `final_conformance` and `product_admission` never block a build | OK | compiler |
| C3 | `product/compiler.py:2968-2972` ImplementationIR receipt `result: pass` | 2 | 2 | IR shape and semantic rules; claims only the rules | OK | compiler |
| C4 | `product/compiler.py:3054-3059` `_verified_implementation` (realization refused on blockers) | 2 | 2 | recorded receipt digest and blockers | OK | compiler |
| C5 | `product/compiler.py:3287` node manifest `realized: False` | 2 | 2 | none needed; it is an explicit non-claim | OK | compiler |
| C6 | `product/compiler.py:3365-3367` node receipt `implementation_ir_rules: pass` | 2 | 2 | IR rules | OK | compiler |
| C7 | `passes/node_docs.py:379` `realized: false (requires a final conformance receipt from l9-conformance)` | 2 | 2 | explicit deferral to phase 3 | OK | compiler |
| C8 | `passes/birth_ready.py:224,321` `verify_birth_ready`, status `birth_ready` | 2 | 2 | repository facts only; `blocked` lists every phase-3/4 obligation with its owner | OK | compiler |
| C9 | `cli.py:778` `node-build --strict` exit 0 on `birth_ready` | 2 | 2 | C8 | OK | compiler |
| C10 | `passes/realization_closure.py:43,154-159` Phase A closure; build, install and image recorded as `not_measured` | 2 | 2 | artifact agreement; execution facts not claimed | OK | compiler |
| C11 | `product/birth_closure.py:336` strict birth refused without a declared conformance closure | 1/2 | 1/2 | requires a declaration, not a result | OK | compiler |
| C12 | `cli.py:224,859` `closure_compiled` | 2 | 2 | the closure documents are compiled; "suite not run" is recorded by design (`product/birth_closure.py:30-33`) | OK | compiler |
| C13 | `product/rehearsal.py:58,586-590` `rehearsal_passed` | 3 (producer-run rehearsal) | 3, not acceptance | outcomes from `tools/run_conformance_suite.py`, run by the producer side; named "rehearsal" and never "realized" (`product/rehearsal.py:1-4`) | OK | compiler |
| C14 | `passes/conformance_ir.py:71-89` `obligation_verdict` | 3 apparatus | 3 | external case outcomes; a missing outcome is `error`, and `unresolved` never passes | OK | compiler |
| C15 | `passes/pytest_suite.py:115-128` outcome recorder | 3 apparatus | 3 | the pytest result of a rendered suite run outside the compiler | OK | compiler |
| C16 | `passes/provider_compatibility.py:224-251` status `qualified` | 3 | 3 | binds the newest qualifying runtime receipt; never self-qualifies (`:18`) | OK | compiler (fact source: Foundation `l9.binding/provider/mongodb@1` `runtime_qualification_obligation`) |
| C17 | `engine/compiler.py:398-410` (`:410`) projection receipt `verification_mode: independent_reresolution_from_governing_authority` | 2 claiming 3 | 2 (producer self-check) | MISSING | **F2-1** | compiler |
| C18 | `engine/compiler.py:1286` P12 `structural_validation: PASS` | 2 | 2 | the declared output schema | OK | compiler |
| C19 | `engine/compiler.py:1290-1365` P13–P16 `semantic_equivalence` `PASS` and receipt `result: pass` | 2 claiming equivalence | 2 (self-consistency) | MISSING (reference is producer-derived) | **F2-2** | compiler |
| C20 | `passes/projection.py:1537` `verify_projection_artifact` / `cli.py:1187-1201` `verify-projection` | 3 | 3 | re-resolution from the governing authority by any caller | OK | compiler |
| C21 | `passes/projection.py:2099-2140` `_verify_receipt_binding` | 3 | 3 | the receipt binds the re-resolved result | OK | compiler |
| C22 | `passes/payload_validation.py:362,404` payload schema `status: pass` | 2 | 2 | the registered schema | OK | compiler |
| C23 | `passes/projection.py:1107` `_check_closure_opt_in` | 2 (admission gate) | 2 (candidate-labelled compile) | MISSING (no non-test opt-in) | **F1-2** | compiler (admission: Foundation `.github#312`, `l9.selector-model/global@2` candidate) |
| C24 | `passes/pattern_port_obligations.py:540` pending-admission gate (A3) | 1 (caller declares candidate intent) | 1 | the reachable CLI flag `--pending-admission-gate` (`cli.py` `pattern-port-obligations`) | OK | compiler |
| C25 | `passes/pattern_port_obligations.py:337` unknown selected pattern refused (`admitted_pattern`) | 1 | 1 | the pinned catalog | OK | compiler (Foundation `l9.architecture-patterns/global@1`) |
| C26 | `passes/obligation_binding_satisfaction.py:333-341` A4 `SATISFIED` (binding declares token) | 2 claiming satisfaction | 2 (`DECLARED`) | MISSING | **F2-3** | compiler |
| C27 | `passes/obligation_binding_satisfaction.py:231` A4 forbidden surface `SATISFIED` (declared absence) | 2 claiming satisfaction | 2 (`DECLARED`) | MISSING | **F2-3** | compiler |
| C28 | `engine/schema_grammar_projection.py:241-297` `selected` block (successor of F117-2 `selection_const`, which has no occurrence in `src/` at `064cbf9`) | 2 | 2 | the selected-value constraint itself | OK | compiler |
| C29 | `cli.py:985-1002` `self-host` `fixed_point: PASS` | 2 | 2 | a second reconcile changes nothing | OK | compiler |
| C30 | `engine/stages.py:404,583` stage receipt `result: pass` and its reuse check | 2 | 2 | digest-bound checkpoint | OK | compiler |
| O1 | `cli.py:662` (exit `:671`) `implementation-build` `status: realizable`, from `ImplementationBuild.realizable` (`product/compiler.py:2882-2885`) | 2 | 2 | no required obligation is unresolved in the ImplementationIR (C3). It claims realizability, never realization | OK | compiler |
| O2 | `engine/compiler.py:1174-1200` no-change P16 receipt `operation: validation`, `result: pass` (`:1192`), `no_change: pass` (`:1194`) | 2 claiming validation | 2 (byte currency against a prior receipt) | byte currency witnessed (`engine/incremental.py:172-181`). The validation verdict is MISSING: the prior receipt's `result` is never read | **F2-4** | compiler |
| O3 | `engine/compiler.py:646-652` `project()` aggregate `pass` over the per-artifact receipts; exit `cli.py:1235` | 2 | 2 | the `_deliver` receipts (C17). The aggregate claims no more than they do | OK (carries F2-1's label) | compiler |
| O4 | `product/birth_closure.py:452-461,510-528` strict `birth_ready` stage: the non-node refusal (`:455`), `requirements["birth_ready"]` (`:514`), and the blocker refusals (`:519`); reported at `cli.py:867` | 2 | 2 | `verify_birth_ready` (C8). A kind with no node artifact is refused as undefined | OK | compiler |
| O5 | `cli.py:180-191` `node-build --strict` report `birth_ready: verdict`, `status: birth_ready` (`:186-187`) | 2 | 2 | `verify_node_build` (`:180`), then C8 | OK | compiler |
| O6 | `passes/fixture_ir.py:229,263,265,267,291` (`evaluate_count_where`, `evaluate_assertion`); `passes/pytest_suite.py:263` in the rendered suite | 3 apparatus | 3 | pure functions of the recorded driver results, run by the rendered suite outside the compiler. An absent target or operand is `error` and never `pass` (`passes/fixture_ir.py:255-290`) | OK | compiler |
| O7 | `cli.py:619` `product-build` `resolved`, copied to the rehearsal record (`product/rehearsal.py:422`) | 2 | 2 | `resolved_manifest_gate` G1–G34 | OK (carries F1-1 through G33 and G34) | compiler |
| O8 | `engine/selectors.py:257-263` selector coverage `status: resolved` | 1/2 | 1/2 | the selector matched in the pinned document, with the records lacking a selection listed. A selector that matches nothing is refused (`:251-255`) | OK | compiler |

## Claim-emitter grep disposition (every hit)

The spec's claim-emitter grep covers all 13 stated literals. At `064cbf9` it returns 99 hits, and
each one maps to a hand-reviewed row or is classified as a consumer or a non-emitter.

- **New rows.** O1–O6 are the auditor's emitters. O7 and O8 are the `"resolved"` status emitters
  that the 13-literal grep adds over the earlier 9-literal grep.
- **Other `"resolved"` hits.** These are consumers or non-emitters:
  - `passes/provider_compatibility.py:35` and `passes/repository_operations.py:55` are constants
    compared against declared input.
  - `passes/conformance_ir.py:157` and `passes/fixture_ir.py:668` are validator rules that read
    the literal.
  - `passes/schema_candidate_synthesis.py:466` is a label.
- **The other added literals.**
  - `SATISFIED` maps to C26 and C27.
  - `rehearsal_passed` maps to C13.
  - `"conformant"` has no occurrence.

| # | hit | enclosing | disposition |
|---|---|---|---|
| 1 | `cli.py:186` | `_strict_birth_ready` | O5 |
| 2 | `cli.py:187` | `_strict_birth_ready` | O5 |
| 3 | `cli.py:224` | `_strict_birth_ready` | C12 |
| 4 | `cli.py:619` | `main` | O7 |
| 5 | `cli.py:662` | `main` | O1 |
| 6 | `cli.py:778` | `main` | C9 |
| 7 | `cli.py:859` | `main` | C12 |
| 8 | `cli.py:867` | `main` | O4 (the `birth-closure` report carries the strict `birth_ready` requirement) |
| 9 | `cli.py:995` | `main` | C29 |
| 10 | `cli.py:1201` | `_projection_command` | C20 |
| 11 | `cli.py:1235` | `_projection_command` | O3 |
| 12 | `engine/compiler.py:401` | `_deliver` | C17 (F2-1) |
| 13 | `engine/compiler.py:408` | `_deliver` | C17 (F2-1) |
| 14 | `engine/compiler.py:649` | `SemanticCompiler.project` | O3 |
| 15 | `engine/compiler.py:1192` | `SemanticCompiler._compile_impl` | O2 (**F2-4**) |
| 16 | `engine/compiler.py:1194` | `SemanticCompiler._compile_impl` | O2 (**F2-4**) |
| 17 | `engine/compiler.py:1286` | `SemanticCompiler._compile_impl` | C18 |
| 18 | `engine/compiler.py:1343` | `SemanticCompiler._compile_impl` | C19 (F2-2) |
| 19 | `engine/compiler.py:1363` | `SemanticCompiler._compile_impl` | C19 (F2-2) |
| 20 | `engine/selectors.py:260` | `select_records` | O8 |
| 21 | `engine/stages.py:404` | `StageCheckpointSession._emit_stage_receipt` | C30 |
| 22 | `engine/stages.py:583` | `StageCheckpointSession._validate_reuse_candidate` | C30 |
| 23 | `passes/birth_ready.py:90` | `<module>` | not an emitter: comment |
| 24 | `passes/birth_ready.py:321` | `verify_birth_ready` | C8 |
| 25 | `passes/conformance_ir.py:20` | `<module>` | not an emitter: the verdict vocabulary |
| 26 | `passes/conformance_ir.py:87` | `obligation_verdict` | C14 |
| 27 | `passes/conformance_ir.py:89` | `obligation_verdict` | C14 |
| 28 | `passes/conformance_ir.py:157` | `_rule_listed` | consumer: mechanical validator `_rule_listed` |
| 29 | `passes/conformance_ir.py:170` | `_rule_never_pass` | consumer: mechanical validator `_rule_never_pass` |
| 30 | `passes/equivalence.py:187` | `compare_observations` | C19 (F2-2): the P15 comparator (`passes/equivalence.py:109-200`) |
| 31 | `passes/equivalence.py:191` | `compare_observations` | C19 (F2-2): the P15 comparator (`passes/equivalence.py:109-200`) |
| 32 | `passes/fixture_ir.py:229` | `evaluate_count_where` | O6 |
| 33 | `passes/fixture_ir.py:263` | `evaluate_assertion` | O6 |
| 34 | `passes/fixture_ir.py:265` | `evaluate_assertion` | O6 |
| 35 | `passes/fixture_ir.py:267` | `evaluate_assertion` | O6 |
| 36 | `passes/fixture_ir.py:291` | `evaluate_assertion` | O6 |
| 37 | `passes/fixture_ir.py:668` | `_rule_unresolved` | consumer: mechanical validator `_rule_unresolved` |
| 38 | `passes/node_docs.py:354` | `_node_facts` | C7 (non-claim: `realized` carries the unresolved reason) |
| 39 | `passes/node_docs.py:379` | `_node_facts` | C7 |
| 40 | `passes/obligation_binding_satisfaction.py:7` | `<module>` | not an emitter: module docstring |
| 41 | `passes/obligation_binding_satisfaction.py:28` | `<module>` | not an emitter: module docstring |
| 42 | `passes/obligation_binding_satisfaction.py:31` | `<module>` | not an emitter: module docstring |
| 43 | `passes/obligation_binding_satisfaction.py:60` | `<module>` | not an emitter: the status constant |
| 44 | `passes/obligation_binding_satisfaction.py:231` | `_forbidden_status` | C27 (F2-3) |
| 45 | `passes/obligation_binding_satisfaction.py:333` | `resolve_binding_satisfaction` | C26 (F2-3) |
| 46 | `passes/obligation_binding_satisfaction.py:348` | `resolve_binding_satisfaction` | consumer: status counter |
| 47 | `passes/payload_validation.py:362` | `validate_projection_payload` | C22 |
| 48 | `passes/payload_validation.py:404` | `validate_composition_payload` | C22 |
| 49 | `passes/projection.py:455` | `_require_pipeline` | not an emitter: diagnostics key of a refusal (mechanical refusal in `_require_pipeline`) |
| 50 | `passes/projection.py:565` | `_forbidden_criterion` | criterion of the projection verifier: C17 (F2-1) when the producer runs it inside `_deliver`; C20 when `verify-projection` runs it |
| 51 | `passes/projection.py:611` | `_forbidden_criterion` | criterion of the projection verifier: C17 (F2-1) when the producer runs it inside `_deliver`; C20 when `verify-projection` runs it |
| 52 | `passes/projection.py:725` | `_provenance_criterion` | criterion of the projection verifier: C17 (F2-1) when the producer runs it inside `_deliver`; C20 when `verify-projection` runs it |
| 53 | `passes/projection.py:735` | `_provenance_criterion` | criterion of the projection verifier: C17 (F2-1) when the producer runs it inside `_deliver`; C20 when `verify-projection` runs it |
| 54 | `passes/projection.py:764` | `_provenance_criterion` | criterion of the projection verifier: C17 (F2-1) when the producer runs it inside `_deliver`; C20 when `verify-projection` runs it |
| 55 | `passes/projection.py:808` | `_provenance_criterion` | criterion of the projection verifier: C17 (F2-1) when the producer runs it inside `_deliver`; C20 when `verify-projection` runs it |
| 56 | `passes/projection.py:999` | `_succession_criterion` | criterion of the projection verifier: C17 (F2-1) when the producer runs it inside `_deliver`; C20 when `verify-projection` runs it |
| 57 | `passes/projection.py:1031` | `_payload_schema_criterion` | criterion of the projection verifier: C17 (F2-1) when the producer runs it inside `_deliver`; C20 when `verify-projection` runs it |
| 58 | `passes/projection.py:1555` | `verify_projection_artifact` | criterion of the projection verifier: C17 (F2-1) when the producer runs it inside `_deliver`; C20 when `verify-projection` runs it |
| 59 | `passes/projection.py:1567` | `verify_projection_artifact` | criterion of the projection verifier: C17 (F2-1) when the producer runs it inside `_deliver`; C20 when `verify-projection` runs it |
| 60 | `passes/projection.py:1580` | `verify_projection_artifact` | criterion of the projection verifier: C17 (F2-1) when the producer runs it inside `_deliver`; C20 when `verify-projection` runs it |
| 61 | `passes/projection.py:1618` | `verify_projection_artifact` | criterion of the projection verifier: C17 (F2-1) when the producer runs it inside `_deliver`; C20 when `verify-projection` runs it |
| 62 | `passes/projection.py:1630` | `verify_projection_artifact` | criterion of the projection verifier: C17 (F2-1) when the producer runs it inside `_deliver`; C20 when `verify-projection` runs it |
| 63 | `passes/projection.py:1649` | `verify_projection_artifact` | criterion of the projection verifier: C17 (F2-1) when the producer runs it inside `_deliver`; C20 when `verify-projection` runs it |
| 64 | `passes/projection.py:1654` | `verify_projection_artifact` | criterion of the projection verifier: C17 (F2-1) when the producer runs it inside `_deliver`; C20 when `verify-projection` runs it |
| 65 | `passes/projection.py:1702` | `result_from_criteria` | criterion of the projection verifier: C17 (F2-1) when the producer runs it inside `_deliver`; C20 when `verify-projection` runs it |
| 66 | `passes/projection.py:1704` | `result_from_criteria` | criterion of the projection verifier: C17 (F2-1) when the producer runs it inside `_deliver`; C20 when `verify-projection` runs it |
| 67 | `passes/projection.py:2063` | `verify_composed_projection` | criterion of the projection verifier: C17 (F2-1) when the producer runs it inside `_deliver`; C20 when `verify-projection` runs it |
| 68 | `passes/projection.py:2064` | `verify_composed_projection` | criterion of the projection verifier: C17 (F2-1) when the producer runs it inside `_deliver`; C20 when `verify-projection` runs it |
| 69 | `passes/projection.py:2066` | `verify_composed_projection` | criterion of the projection verifier: C17 (F2-1) when the producer runs it inside `_deliver`; C20 when `verify-projection` runs it |
| 70 | `passes/projection.py:2069` | `verify_composed_projection` | criterion of the projection verifier: C17 (F2-1) when the producer runs it inside `_deliver`; C20 when `verify-projection` runs it |
| 71 | `passes/projection.py:2071` | `verify_composed_projection` | criterion of the projection verifier: C17 (F2-1) when the producer runs it inside `_deliver`; C20 when `verify-projection` runs it |
| 72 | `passes/projection.py:2072` | `verify_composed_projection` | criterion of the projection verifier: C17 (F2-1) when the producer runs it inside `_deliver`; C20 when `verify-projection` runs it |
| 73 | `passes/projection.py:2091` | `verify_composed_projection` | criterion of the projection verifier: C17 (F2-1) when the producer runs it inside `_deliver`; C20 when `verify-projection` runs it |
| 74 | `passes/projection.py:2140` | `_verify_receipt_binding` | C21 |
| 75 | `passes/provider_compatibility.py:34` | `<module>` | consumer: admission constant compared at `:347`, `:356` |
| 76 | `passes/provider_compatibility.py:35` | `<module>` | consumer: resolution-algebra constant checked at `:482` |
| 77 | `passes/provider_compatibility.py:250` | `_Context.runtime_evidence` | C16 |
| 78 | `passes/provider_compatibility.py:424` | `_rule_08` | consumer: mechanical validator `_rule_08` reads a recorded verdict |
| 79 | `passes/pytest_suite.py:124` | `<module>` | C15 |
| 80 | `passes/pytest_suite.py:263` | `<module>` | O6 |
| 81 | `passes/pytest_suite.py:270` | `<module>` | C15 (the rendered suite raises unless every outcome is `pass`) |
| 82 | `passes/repository_operations.py:55` | `<module>` | consumer: declared operation status compared at `:338` |
| 83 | `passes/repository_operations.py:319` | `lower_makefile` | not an emitter: docstring |
| 84 | `passes/schema_candidate_synthesis.py:466` | `_synthesize_candidate_pair` | not an emitter: argument label of a type check |
| 85 | `product/birth_closure.py:455` | `compile_birth_closure` | O4 |
| 86 | `product/birth_closure.py:514` | `compile_birth_closure` | O4 |
| 87 | `product/birth_closure.py:519` | `compile_birth_closure` | O4 |
| 88 | `product/compiler.py:626` | `_bind_kind_exception` | consumer: reads the catalog's `admitted` status |
| 89 | `product/compiler.py:639` | `_bind_kind_exception` | consumer: reads the catalog's `admitted` status |
| 90 | `product/compiler.py:2968` | `compile_implementation` | C3 |
| 91 | `product/compiler.py:2970` | `compile_implementation` | C3 |
| 92 | `product/compiler.py:2972` | `compile_implementation` | C3 |
| 93 | `product/compiler.py:3058` | `_verified_implementation` | C4 |
| 94 | `product/compiler.py:3287` | `compile_node` | C5 |
| 95 | `product/compiler.py:3365` | `compile_node` | C6 |
| 96 | `product/compiler.py:3367` | `compile_node` | C6 |
| 97 | `product/rehearsal.py:58` | `<module>` | C13 |
| 98 | `product/rehearsal.py:422` | `rehearse` | O7 |
| 99 | `product/rehearsal.py:589` | `apply_outcomes` | C13 |

## Mechanical inventory (every refusal, validator and CLI exit)

Generated by the enumeration in the spec. One row per site, in file and line order, at `064cbf9`.
Paths are relative to `src/l9_semantic_compiler/`.

Classification rules:
- **Refusals** refuse an unresolved, malformed or unsupported input and claim nothing. They are
  phase 2, or phase 1 for selection validation.
- **Modules that compile phase-3 apparatus** (conformance, fixtures, harness, pytest suite, rehearsal,
  birth closure) compile in phase 2.
- **`verify*` functions** re-verify a recorded artifact and can be run by a non-producer.
- **Overrides.** Any site that is also a finding carries the finding id. The hand-reviewed table
  above holds every gate key and claim emitter.

| # | kind | check (file:line) | symbol | detail | current | correct | witness | verdict | owner |
|---|---|---|---|---|---|---|---|---|---|
| 1 | refusal | `candidate_synthesis_cli.py:37` | `_CandidateRequestLoader.compose_node` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 2 | refusal | `candidate_synthesis_cli.py:42` | `_CandidateRequestLoader.construct_mapping` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 3 | refusal | `candidate_synthesis_cli.py:46` | `_CandidateRequestLoader.construct_mapping` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 4 | refusal | `candidate_synthesis_cli.py:49` | `_CandidateRequestLoader.construct_mapping` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 5 | refusal | `candidate_synthesis_cli.py:51` | `_CandidateRequestLoader.construct_mapping` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 6 | refusal | `candidate_synthesis_cli.py:59` | `_construct_finite_yaml_float` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 7 | refusal | `candidate_synthesis_cli.py:72` | `_json_pairs` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 8 | refusal | `candidate_synthesis_cli.py:78` | `_reject_json_constant` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 9 | refusal | `candidate_synthesis_cli.py:84` | `_finite_json_float` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 10 | refusal | `candidate_synthesis_cli.py:93` | `_load_request` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 11 | refusal | `candidate_synthesis_cli.py:95` | `_load_request` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 12 | refusal | `candidate_synthesis_cli.py:125` | `_load_request` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 13 | refusal | `candidate_synthesis_cli.py:127` | `_load_request` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 14 | cli_exit | `candidate_synthesis_cli.py:170` | `_emit_error` | `return 3 if unknown else 2` | 2 | 2 | n/a (exit code of the command's own result; see the claim table for claims) | OK | compiler |
| 15 | refusal | `candidate_synthesis_cli.py:200` | `schema_synthesize_command` | `UnknownSemanticOperator` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 16 | cli_exit | `candidate_synthesis_cli.py:213` | `schema_synthesize_command` | `return 0` | 2 | 2 | n/a (exit code of the command's own result; see the claim table for claims) | OK | compiler |
| 17 | cli_exit | `candidate_synthesis_cli.py:234` | `schema_candidate_check_command` | `return 0` | 2 | 2 | n/a (exit code of the command's own result; see the claim table for claims) | OK | compiler |
| 18 | refusal | `cli.py:100` | `_node_inputs` | `InvalidSpec` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 19 | refusal | `cli.py:128` | `_require_node_inputs` | `UnsatisfiedPrecondition` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 20 | refusal | `cli.py:218` | `_strict_birth_ready` | `RevisionMismatch` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 21 | cli_exit | `cli.py:541` | `main` | `return 0` | 2 | 2 | n/a (exit code of the command's own result; see the claim table for claims) | OK | compiler |
| 22 | cli_exit | `cli.py:563` | `main` | `return 2` | 2 | 2 | n/a (exit code of the command's own result; see the claim table for claims) | OK | compiler |
| 23 | cli_exit | `cli.py:585` | `main` | `return 2` | 2 | 2 | n/a (exit code of the command's own result; see the claim table for claims) | OK | compiler |
| 24 | cli_exit | `cli.py:590` | `main` | `return 2` | 2 | 2 | n/a (exit code of the command's own result; see the claim table for claims) | OK | compiler |
| 25 | cli_exit | `cli.py:601` | `main` | `return 0` | 2 | 2 | n/a (exit code of the command's own result; see the claim table for claims) | OK | compiler |
| 26 | cli_exit | `cli.py:615` | `main` | `return 2` | 2 | 2 | n/a (exit code of the command's own result; see the claim table for claims) | OK | compiler |
| 27 | cli_exit | `cli.py:626` | `main` | `return 0 if b.resolved else 2` | 2 | 2 | n/a (exit code of the command's own result; see the claim table for claims) | OK | compiler |
| 28 | cli_exit | `cli.py:658` | `main` | `return 2` | 2 | 2 | n/a (exit code of the command's own result; see the claim table for claims) | OK | compiler |
| 29 | cli_exit | `cli.py:671` | `main` | `return 0 if built.realizable else 2` | 2 | 2 | n/a (exit code of the command's own result; see the claim table for claims) | OK | compiler |
| 30 | cli_exit | `cli.py:678` | `main` | `return 2` | 2 | 2 | n/a (exit code of the command's own result; see the claim table for claims) | OK | compiler |
| 31 | cli_exit | `cli.py:692` | `main` | `return 2` | 2 | 2 | n/a (exit code of the command's own result; see the claim table for claims) | OK | compiler |
| 32 | cli_exit | `cli.py:701` | `main` | `return 2` | 2 | 2 | n/a (exit code of the command's own result; see the claim table for claims) | OK | compiler |
| 33 | cli_exit | `cli.py:740` | `main` | `return 2` | 2 | 2 | n/a (exit code of the command's own result; see the claim table for claims) | OK | compiler |
| 34 | cli_exit | `cli.py:775` | `main` | `return 2` | 2 | 2 | n/a (exit code of the command's own result; see the claim table for claims) | OK | compiler |
| 35 | cli_exit | `cli.py:778` | `main` | `return 0 if report.get('status') == 'birth_ready' else 2` | 2 | 2 | n/a (exit code of the command's own result; see the claim table for claims) | OK | compiler |
| 36 | cli_exit | `cli.py:807` | `main` | `return 0` | 2 | 2 | n/a (exit code of the command's own result; see the claim table for claims) | OK | compiler |
| 37 | cli_exit | `cli.py:814` | `main` | `return 2` | 2 | 2 | n/a (exit code of the command's own result; see the claim table for claims) | OK | compiler |
| 38 | refusal | `cli.py:818` | `main` | `OutputPathForbidden` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 39 | cli_exit | `cli.py:854` | `main` | `return 2` | 2 | 2 | n/a (exit code of the command's own result; see the claim table for claims) | OK | compiler |
| 40 | cli_exit | `cli.py:873` | `main` | `return 0` | 2 | 2 | n/a (exit code of the command's own result; see the claim table for claims) | OK | compiler |
| 41 | refusal | `cli.py:879` | `main` | `OutputPathForbidden` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 42 | refusal | `cli.py:885` | `main` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 43 | cli_exit | `cli.py:922` | `main` | `return 2` | 2 | 2 | n/a (exit code of the command's own result; see the claim table for claims) | OK | compiler |
| 44 | cli_exit | `cli.py:936` | `main` | `return 1 if drift else 0` | 2 | 2 | n/a (exit code of the command's own result; see the claim table for claims) | OK | compiler |
| 45 | cli_exit | `cli.py:952` | `main` | `return 0` | 2 | 2 | n/a (exit code of the command's own result; see the claim table for claims) | OK | compiler |
| 46 | cli_exit | `cli.py:977` | `main` | `return 2` | 2 | 2 | n/a (exit code of the command's own result; see the claim table for claims) | OK | compiler |
| 47 | cli_exit | `cli.py:984` | `main` | `return 0` | 2 | 2 | n/a (exit code of the command's own result; see the claim table for claims) | OK | compiler |
| 48 | cli_exit | `cli.py:990` | `main` | `return 2` | 2 | 2 | n/a (exit code of the command's own result; see the claim table for claims) | OK | compiler |
| 49 | cli_exit | `cli.py:1001` | `main` | `return 0` | 2 | 2 | n/a (exit code of the command's own result; see the claim table for claims) | OK | compiler |
| 50 | cli_exit | `cli.py:1002` | `main` | `return 1` | 2 | 2 | n/a (exit code of the command's own result; see the claim table for claims) | OK | compiler |
| 51 | cli_exit | `cli.py:1028` | `_emit_failure` | `return 2` | 2 | 2 | n/a (exit code of the command's own result; see the claim table for claims) | OK | compiler |
| 52 | cli_exit | `cli.py:1080` | `_pattern_port_obligations_command` | `return 0` | 2 | 2 | n/a (exit code of the command's own result; see the claim table for claims) | OK | compiler |
| 53 | refusal | `cli.py:1087` | `_schema_synthesis_diagnose_command` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 54 | refusal | `cli.py:1110` | `_schema_synthesis_diagnose_command` | `SemanticCompilerError` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 55 | cli_exit | `cli.py:1116` | `_schema_synthesis_diagnose_command` | `return 3` | 2 | 2 | n/a (exit code of the command's own result; see the claim table for claims) | OK | compiler |
| 56 | refusal | `cli.py:1141` | `_schema_derive_command` | `OutputPathForbidden` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 57 | refusal | `cli.py:1146` | `_schema_derive_command` | `OutputPathForbidden` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 58 | cli_exit | `cli.py:1166` | `_schema_derive_command` | `return 3` | 2 | 2 | n/a (exit code of the command's own result; see the claim table for claims) | OK | compiler |
| 59 | cli_exit | `cli.py:1186` | `_projection_command` | `return 0` | 2 | 2 | n/a (exit code of the command's own result; see the claim table for claims) | OK | compiler |
| 60 | cli_exit | `cli.py:1201` | `_projection_command` | `return 0 if result == 'pass' else 3` | 2 | 2 | n/a (exit code of the command's own result; see the claim table for claims) | OK | compiler |
| 61 | cli_exit | `cli.py:1235` | `_projection_command` | `return 0 if outcome.result == 'pass' else 3` | 2 | 2 | n/a (exit code of the command's own result; see the claim table for claims) | OK | compiler |
| 62 | refusal | `engine/candidate_authority.py:66` | `_invalid_path` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 63 | refusal | `engine/candidate_authority.py:107` | `safe_candidate_blob_at` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 64 | refusal | `engine/candidate_authority.py:116` | `safe_candidate_blob_at` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 65 | refusal | `engine/candidate_authority.py:121` | `safe_candidate_blob_at` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 66 | refusal | `engine/candidate_authority.py:133` | `safe_candidate_blob_at` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 67 | refusal | `engine/candidate_authority.py:143` | `safe_candidate_blob_at` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 68 | refusal | `engine/candidate_authority.py:152` | `safe_candidate_blob_at` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 69 | refusal | `engine/candidate_authority.py:159` | `safe_candidate_blob_at` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 70 | refusal | `engine/candidate_authority.py:164` | `safe_candidate_blob_at` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 71 | refusal | `engine/candidate_authority.py:170` | `safe_candidate_blob_at` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 72 | refusal | `engine/candidate_authority.py:188` | `safe_candidate_blob_at` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 73 | refusal | `engine/candidate_authority.py:195` | `_bad` | `InvalidSpec` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 74 | refusal | `engine/candidate_authority.py:369` | `strict_candidate_preflight` | `InvalidSpec` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 75 | refusal | `engine/candidate_authority.py:415` | `_inspect_declared_paths` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 76 | refusal | `engine/candidate_authority.py:424` | `_inspect_declared_paths` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 77 | refusal | `engine/candidate_authority.py:427` | `_inspect_declared_paths` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 78 | refusal | `engine/candidate_authority.py:436` | `_inspect_declared_paths` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 79 | refusal | `engine/candidate_authority.py:444` | `_inspect_declared_paths` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 80 | refusal | `engine/candidate_authority.py:493` | `CandidateCanonicalAuthority.__init__` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 81 | refusal | `engine/candidate_authority.py:513` | `CandidateCanonicalAuthority.load` | `RevisionMismatch` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 82 | refusal | `engine/candidate_authority.py:529` | `CandidateCanonicalAuthority.load` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 83 | refusal | `engine/candidate_authority.py:537` | `CandidateCanonicalAuthority.load` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 84 | refusal | `engine/candidate_authority.py:551` | `CandidateCanonicalAuthority.resolve_source` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 85 | refusal | `engine/candidate_authority.py:556` | `CandidateCanonicalAuthority.resolve_source` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 86 | refusal | `engine/compiler.py:120` | `CompilationRequest.from_dict` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 87 | refusal | `engine/compiler.py:122` | `CompilationRequest.from_dict` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 88 | refusal | `engine/compiler.py:125` | `CompilationRequest.from_dict` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 89 | refusal | `engine/compiler.py:128` | `CompilationRequest.from_dict` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 90 | refusal | `engine/compiler.py:131` | `CompilationRequest.from_dict` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 91 | refusal | `engine/compiler.py:134` | `CompilationRequest.from_dict` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 92 | refusal | `engine/compiler.py:136` | `CompilationRequest.from_dict` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 93 | refusal | `engine/compiler.py:141` | `CompilationRequest.from_dict` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 94 | refusal | `engine/compiler.py:144` | `CompilationRequest.from_dict` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 95 | refusal | `engine/compiler.py:146` | `CompilationRequest.from_dict` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 96 | refusal | `engine/compiler.py:150` | `CompilationRequest.from_dict` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 97 | refusal | `engine/compiler.py:153` | `CompilationRequest.from_dict` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 98 | refusal | `engine/compiler.py:160` | `CompilationRequest.from_dict` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 99 | refusal | `engine/compiler.py:168` | `CompilationRequest.from_dict` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 100 | refusal | `engine/compiler.py:198` | `_authority_from_request` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 101 | refusal | `engine/compiler.py:201` | `_authority_from_request` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 102 | refusal | `engine/compiler.py:212` | `_pinned` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 103 | refusal | `engine/compiler.py:226` | `_source_classes_from_request` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 104 | refusal | `engine/compiler.py:255` | `ProjectionRequest.from_dict` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 105 | refusal | `engine/compiler.py:258` | `ProjectionRequest.from_dict` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 106 | refusal | `engine/compiler.py:261` | `ProjectionRequest.from_dict` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 107 | refusal | `engine/compiler.py:286` | `CompositionRequest.from_dict` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 108 | refusal | `engine/compiler.py:293` | `CompositionRequest.from_dict` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 109 | refusal | `engine/compiler.py:349` | `load_artifact_file` | `InvalidSpec` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 110 | refusal | `engine/compiler.py:394` | `_deliver` | `RenderFailed` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 111 | refusal | `engine/compiler.py:426` | `_deliver` | `StructuralValidationFailed` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 112 | refusal | `engine/compiler.py:466` | `_render_transactionally` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 113 | refusal | `engine/compiler.py:528` | `_render_transactionally` | `RenderFailed` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 114 | refusal | `engine/compiler.py:545` | `_render_transactionally` | `RenderFailed` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 115 | refusal | `engine/compiler.py:571` | `SemanticCompiler._at` | `bind_pass` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 116 | refusal | `engine/compiler.py:573` | `SemanticCompiler._at` | `InternalFailure` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 117 | refusal | `engine/compiler.py:772` | `SemanticCompiler._compile_impl.run_reusable_stage` | `InternalFailure` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 118 | refusal | `engine/compiler.py:817` | `SemanticCompiler._compile_impl.decode_artifact_plan` | `InternalFailure` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 119 | refusal | `engine/compiler.py:836` | `SemanticCompiler._compile_impl.p0` | `RevisionMismatch` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 120 | refusal | `engine/compiler.py:862` | `SemanticCompiler._compile_impl` | `bind_pass` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 121 | refusal | `engine/compiler.py:867` | `SemanticCompiler._compile_impl` | `bind_pass` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 122 | refusal | `engine/compiler.py:922` | `SemanticCompiler._compile_impl` | `bind_pass` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 123 | refusal | `engine/compiler.py:944` | `SemanticCompiler._compile_impl` | `bind_pass` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 124 | refusal | `engine/compiler.py:1001` | `SemanticCompiler._compile_impl.compose_authorized_bindings` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 125 | refusal | `engine/loader.py:35` | `load_document_bytes` | `InvalidSpec` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 126 | refusal | `engine/loader.py:37` | `load_document_bytes` | `InvalidSpec` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 127 | validator | `engine/receipts.py:66` | `validate_receipt_document` | `` | 2 | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 128 | refusal | `engine/receipts.py:70` | `validate_receipt_document` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 129 | refusal | `engine/receipts.py:72` | `validate_receipt_document` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 130 | refusal | `engine/receipts.py:77` | `validate_receipt_document` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 131 | refusal | `engine/receipts.py:85` | `validate_receipt_document` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 132 | refusal | `engine/receipts.py:95` | `validate_receipt_document` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 133 | refusal | `engine/receipts.py:101` | `validate_receipt_document` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 134 | refusal | `engine/registry.py:75` | `SemanticRegistry.add` | `RevisionMismatch` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 135 | refusal | `engine/registry.py:82` | `SemanticRegistry.add` | `RevisionMismatch` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 136 | refusal | `engine/registry.py:94` | `SemanticRegistry.add` | `RevisionMismatch` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 137 | refusal | `engine/registry.py:96` | `SemanticRegistry.add` | `RevisionMismatch` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 138 | refusal | `engine/registry.py:98` | `SemanticRegistry.add` | `RevisionMismatch` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 139 | refusal | `engine/registry.py:112` | `SemanticRegistry.add` | `AmbiguousSemantics` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 140 | refusal | `engine/registry.py:139` | `SemanticRegistry.add_document` | `RevisionMismatch` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 141 | refusal | `engine/registry.py:151` | `SemanticRegistry.add_document` | `RevisionMismatch` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 142 | refusal | `engine/registry.py:153` | `SemanticRegistry.add_document` | `RevisionMismatch` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 143 | refusal | `engine/registry.py:155` | `SemanticRegistry.add_document` | `RevisionMismatch` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 144 | refusal | `engine/registry.py:174` | `SemanticRegistry.add_document` | `AmbiguousSemantics` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 145 | refusal | `engine/registry.py:183` | `SemanticRegistry.resolve` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 146 | refusal | `engine/registry.py:264` | `AuthorityIdentity.declared` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 147 | refusal | `engine/registry.py:273` | `AuthorityIdentity.declared` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 148 | refusal | `engine/registry.py:278` | `AuthorityIdentity.declared` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 149 | refusal | `engine/registry.py:283` | `AuthorityIdentity.declared` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 150 | refusal | `engine/registry.py:288` | `AuthorityIdentity.declared` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 151 | refusal | `engine/registry.py:295` | `AuthorityIdentity.declared` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 152 | refusal | `engine/registry.py:303` | `AuthorityIdentity.declared` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 153 | refusal | `engine/registry.py:342` | `_sibling` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 154 | refusal | `engine/registry.py:364` | `_GitObjectStore.__init__` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 155 | refusal | `engine/registry.py:374` | `_GitObjectStore.__init__` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 156 | refusal | `engine/registry.py:399` | `_GitObjectStore._load_packs` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 157 | refusal | `engine/registry.py:436` | `_GitObjectStore._inflate` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 158 | refusal | `engine/registry.py:454` | `_GitObjectStore._apply_delta` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 159 | refusal | `engine/registry.py:474` | `_GitObjectStore._apply_delta` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 160 | refusal | `engine/registry.py:476` | `_GitObjectStore._apply_delta` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 161 | refusal | `engine/registry.py:501` | `_GitObjectStore._pack_object` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 162 | refusal | `engine/registry.py:522` | `_GitObjectStore.read` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 163 | refusal | `engine/registry.py:536` | `_GitObjectStore.read` | `RevisionMismatch` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 164 | refusal | `engine/registry.py:545` | `_GitObjectStore.commit_tree` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 165 | refusal | `engine/registry.py:551` | `_GitObjectStore.commit_tree` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 166 | refusal | `engine/registry.py:596` | `CanonicalAuthority.__init__` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 167 | refusal | `engine/registry.py:601` | `CanonicalAuthority.__init__` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 168 | refusal | `engine/registry.py:603` | `CanonicalAuthority.__init__` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 169 | refusal | `engine/registry.py:620` | `CanonicalAuthority.__init__` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 170 | refusal | `engine/registry.py:646` | `CanonicalAuthority.__init__` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 171 | validator | `engine/registry.py:661` | `CanonicalAuthority._verify_expected_identity` | `` | 2/3 (re-verification of a recorded artifact) | 2/3 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 172 | refusal | `engine/registry.py:667` | `CanonicalAuthority._verify_expected_identity` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 173 | refusal | `engine/registry.py:677` | `CanonicalAuthority._verify_expected_identity` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 174 | refusal | `engine/registry.py:687` | `CanonicalAuthority._verify_expected_identity` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 175 | refusal | `engine/registry.py:698` | `CanonicalAuthority._verify_expected_identity` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 176 | refusal | `engine/registry.py:707` | `CanonicalAuthority._verify_expected_identity` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 177 | refusal | `engine/registry.py:713` | `CanonicalAuthority._verify_expected_identity` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 178 | refusal | `engine/registry.py:726` | `CanonicalAuthority._names` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 179 | refusal | `engine/registry.py:737` | `CanonicalAuthority._index` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 180 | refusal | `engine/registry.py:743` | `CanonicalAuthority._index` | `AmbiguousSemantics` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 181 | validator | `engine/registry.py:753` | `CanonicalAuthority._verify_owner` | `` | 2/3 (re-verification of a recorded artifact) | 2/3 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 182 | refusal | `engine/registry.py:760` | `CanonicalAuthority._verify_owner` | `RevisionMismatch` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 183 | refusal | `engine/registry.py:774` | `CanonicalAuthority.load` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 184 | refusal | `engine/registry.py:790` | `CanonicalAuthority.load` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 185 | refusal | `engine/registry.py:798` | `CanonicalAuthority.load` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 186 | refusal | `engine/registry.py:806` | `CanonicalAuthority.contract` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 187 | refusal | `engine/registry.py:815` | `CanonicalAuthority.artifact_schema` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 188 | refusal | `engine/registry.py:824` | `CanonicalAuthority.compiler_catalog` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 189 | refusal | `engine/registry.py:839` | `CanonicalAuthority.schema_defining` | `AmbiguousSemantics` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 190 | refusal | `engine/registry.py:859` | `CanonicalAuthority.registered_schema` | `AmbiguousSemantics` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 191 | refusal | `engine/registry.py:870` | `CanonicalAuthority.resolve_profile` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 192 | refusal | `engine/registry.py:883` | `CanonicalAuthority.resolve_profile` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 193 | refusal | `engine/registry.py:888` | `CanonicalAuthority.resolve_profile` | `AmbiguousSemantics` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 194 | refusal | `engine/registry.py:899` | `CanonicalAuthority.resolve_source` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 195 | refusal | `engine/registry.py:905` | `CanonicalAuthority.resolve_source` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 196 | refusal | `engine/registry.py:919` | `CanonicalAuthority.resolve_source` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 197 | refusal | `engine/registry.py:924` | `CanonicalAuthority.resolve_source` | `AmbiguousSemantics` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 198 | refusal | `engine/registry.py:930` | `CanonicalAuthority.resolve_source` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 199 | refusal | `engine/registry.py:934` | `CanonicalAuthority.resolve_source` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 200 | refusal | `engine/schema_grammar_projection.py:67` | `_unknown` | `UnknownSemanticOperator` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 201 | validator | `engine/schema_grammar_projection.py:273` | `_validate_selected` | `` | 2 | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 202 | validator | `engine/schema_grammar_projection.py:300` | `_validate_grammar` | `` | 2 | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 203 | validator | `engine/schema_grammar_projection.py:404` | `_validate_source` | `` | 2 | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 204 | refusal | `engine/schema_grammar_projection.py:649` | `_strict_selector_steps` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 205 | refusal | `engine/schema_grammar_projection.py:654` | `_strict_selector_steps` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 206 | refusal | `engine/schema_grammar_projection.py:694` | `project_selected_grammar` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 207 | refusal | `engine/schema_grammar_projection.py:759` | `project_selected_grammar` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 208 | refusal | `engine/selectors.py:22` | `select` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 209 | refusal | `engine/selectors.py:39` | `select` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 210 | refusal | `engine/selectors.py:46` | `select` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 211 | refusal | `engine/selectors.py:50` | `select` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 212 | refusal | `engine/selectors.py:85` | `_parse` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 213 | refusal | `engine/selectors.py:94` | `_parse` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 214 | refusal | `engine/selectors.py:101` | `_parse` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 215 | refusal | `engine/selectors.py:143` | `_mask` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 216 | refusal | `engine/selectors.py:244` | `select_records` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 217 | refusal | `engine/selectors.py:252` | `select_records` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 218 | refusal | `engine/stages.py:98` | `StageCheckpointStore.write` | `InternalFailure` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 219 | refusal | `engine/stages.py:126` | `StageCheckpointStore.load_all` | `InternalFailure` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 220 | refusal | `engine/stages.py:135` | `StageCheckpointStore.load_all` | `InternalFailure` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 221 | refusal | `engine/stages.py:148` | `StageCheckpointStore.load_all` | `InternalFailure` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 222 | validator | `engine/stages.py:159` | `StageCheckpointStore._validate_receipt_integrity` | `` | 2 | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 223 | refusal | `engine/stages.py:166` | `StageCheckpointStore._validate_receipt_integrity` | `InternalFailure` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 224 | refusal | `engine/stages.py:179` | `StageCheckpointStore._validate_receipt_integrity` | `InternalFailure` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 225 | refusal | `engine/stages.py:213` | `StageCheckpointStore.link_attempt` | `InternalFailure` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 226 | refusal | `engine/stages.py:234` | `StageCheckpointStore.attempt_chain` | `InternalFailure` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 227 | refusal | `engine/stages.py:238` | `StageCheckpointStore.attempt_chain` | `InternalFailure` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 228 | refusal | `engine/stages.py:242` | `StageCheckpointStore.attempt_chain` | `InternalFailure` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 229 | refusal | `engine/stages.py:253` | `StageCheckpointStore.attempt_chain` | `InternalFailure` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 230 | refusal | `engine/stages.py:264` | `StageCheckpointStore.attempt_chain` | `InternalFailure` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 231 | refusal | `engine/stages.py:269` | `StageCheckpointStore.attempt_chain` | `InternalFailure` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 232 | refusal | `engine/stages.py:273` | `StageCheckpointStore.attempt_chain` | `InternalFailure` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 233 | refusal | `engine/stages.py:346` | `StageCheckpointSession.__init__` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 234 | refusal | `engine/stages.py:439` | `StageCheckpointSession.record` | `InternalFailure` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 235 | validator | `engine/stages.py:543` | `StageCheckpointSession._validate_reuse_candidate` | `` | 2 | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 236 | refusal | `ir/dependency.py:33` | `DependencyGraph.topological` | `DependencyCycle` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 237 | refusal | `passes/bind.py:28` | `BindingRegistry.__init__` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 238 | refusal | `passes/bind.py:33` | `BindingRegistry.__init__` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 239 | refusal | `passes/bind.py:37` | `BindingRegistry.__init__` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 240 | refusal | `passes/bind.py:43` | `BindingRegistry.__init__` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 241 | refusal | `passes/bind.py:51` | `BindingRegistry.__init__` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 242 | refusal | `passes/bind.py:61` | `BindingRegistry.__init__` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 243 | refusal | `passes/bind.py:71` | `BindingRegistry.__init__` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 244 | refusal | `passes/bind.py:80` | `BindingRegistry.__init__` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 245 | refusal | `passes/bind.py:97` | `BindingRegistry.definition_digest_for_outputs` | `TargetBindingMissing` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 246 | refusal | `passes/bind.py:103` | `BindingRegistry.compose` | `TargetBindingMissing` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 247 | refusal | `passes/bind.py:107` | `BindingRegistry.compose` | `TargetBindingMissing` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 248 | refusal | `passes/bind.py:111` | `BindingRegistry.compose` | `TargetCapabilityInsufficient` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 249 | refusal | `passes/binding_selection.py:84` | `select_target_binding` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 250 | refusal | `passes/binding_selection.py:86` | `select_target_binding` | `AmbiguousSemantics` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 251 | validator | `passes/birth_ready.py:224` | `verify_birth_ready` | `` | 2 (compiles phase-3 apparatus) | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 252 | refusal | `passes/birth_requirements.py:46` | `_strings` | `InvalidSpec` | 2 (compiles phase-3 apparatus) | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 253 | refusal | `passes/birth_requirements.py:57` | `conformance_requirement` | `InvalidSpec` | 2 (compiles phase-3 apparatus) | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 254 | refusal | `passes/birth_requirements.py:87` | `_decided_profiles` | `InvalidSpec` | 2 (compiles phase-3 apparatus) | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 255 | refusal | `passes/birth_requirements.py:94` | `_decided_profiles` | `InvalidSpec` | 2 (compiles phase-3 apparatus) | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 256 | refusal | `passes/birth_requirements.py:143` | `birth_class` | `InvalidSpec` | 2 (compiles phase-3 apparatus) | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 257 | validator | `passes/conformance_ir.py:92` | `_rule_profile_absent` | `` | 2 (compiles phase-3 apparatus) | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 258 | validator | `passes/conformance_ir.py:103` | `_rule_profile_declared` | `` | 2 (compiles phase-3 apparatus) | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 259 | validator | `passes/conformance_ir.py:111` | `_rule_executable_regardless_of_profile` | `` | 2 (compiles phase-3 apparatus) | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 260 | validator | `passes/conformance_ir.py:125` | `_rule_witness_is_case` | `` | 2 (compiles phase-3 apparatus) | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 261 | validator | `passes/conformance_ir.py:133` | `_rule_traces` | `` | 2 (compiles phase-3 apparatus) | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 262 | validator | `passes/conformance_ir.py:143` | `_rule_unresolved_disposition` | `` | 2 (compiles phase-3 apparatus) | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 263 | validator | `passes/conformance_ir.py:151` | `_rule_listed` | `` | 2 (compiles phase-3 apparatus) | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 264 | validator | `passes/conformance_ir.py:166` | `_rule_never_pass` | `` | 2 (compiles phase-3 apparatus) | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 265 | validator | `passes/conformance_ir.py:174` | `_rule_plan_cases` | `` | 2 (compiles phase-3 apparatus) | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 266 | validator | `passes/conformance_ir.py:192` | `_rule_plan_neutral` | `` | 2 (compiles phase-3 apparatus) | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 267 | validator | `passes/conformance_ir.py:202` | `_rule_ids` | `` | 2 (compiles phase-3 apparatus) | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 268 | validator | `passes/conformance_ir.py:210` | `_rule_fixture_digest` | `` | 2 (compiles phase-3 apparatus) | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 269 | validator | `passes/conformance_ir.py:217` | `_rule_closure_digest` | `` | 2 (compiles phase-3 apparatus) | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 270 | validator | `passes/conformance_ir.py:224` | `_rule_one_per_law` | `` | 2 (compiles phase-3 apparatus) | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 271 | validator | `passes/conformance_ir.py:238` | `_rule_witnessed_by_citing` | `` | 2 (compiles phase-3 apparatus) | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 272 | validator | `passes/conformance_ir.py:247` | `_rule_derived_fields` | `` | 2 (compiles phase-3 apparatus) | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 273 | validator | `passes/conformance_ir.py:263` | `_rule_non_replay_unresolved` | `` | 2 (compiles phase-3 apparatus) | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 274 | validator | `passes/conformance_ir.py:271` | `_rule_no_sut_result` | `` | 2 (compiles phase-3 apparatus) | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 275 | validator | `passes/conformance_ir.py:295` | `_rule_no_law` | `` | 2 (compiles phase-3 apparatus) | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 276 | refusal | `passes/declared_sources.py:59` | `_entries` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 277 | refusal | `passes/declared_sources.py:69` | `_entry_file` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 278 | refusal | `passes/declared_sources.py:79` | `_entry_file` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 279 | refusal | `passes/declared_sources.py:89` | `_entry_file` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 280 | refusal | `passes/declared_sources.py:94` | `_entry_file` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 281 | refusal | `passes/declared_sources.py:111` | `resolve_declared_source` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 282 | refusal | `passes/declared_sources.py:121` | `resolve_declared_source` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 283 | refusal | `passes/declared_sources.py:126` | `resolve_declared_source` | `AmbiguousSemantics` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 284 | refusal | `passes/declared_sources.py:140` | `resolve_declared_source` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 285 | refusal | `passes/declared_sources.py:144` | `resolve_declared_source` | `RevisionMismatch` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 286 | refusal | `passes/declared_sources.py:219` | `coordinate_contract_index` | `AmbiguousSemantics` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 287 | refusal | `passes/declared_sources.py:226` | `coordinate_contract_index` | `RevisionMismatch` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 288 | refusal | `passes/equivalence.py:117` | `compare_observations` | `SemanticDivergence` | 2 (producer self-check) | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 289 | refusal | `passes/equivalence.py:146` | `compare_observations` | `SemanticDivergence` | 2 (producer self-check) | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 290 | refusal | `passes/equivalence.py:166` | `compare_observations` | `SemanticDivergence` | 2 (producer self-check) | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 291 | refusal | `passes/expand.py:46` | `expand_calculi` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 292 | refusal | `passes/expand.py:50` | `expand_calculi` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 293 | refusal | `passes/expand.py:57` | `expand_calculi` | `UnknownSemanticOperator` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 294 | refusal | `passes/expand.py:60` | `expand_calculi` | `UnknownSemanticOperator` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 295 | refusal | `passes/expand.py:72` | `expand_calculi` | `UnknownSemanticOperator` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 296 | refusal | `passes/expand.py:82` | `expand_calculi` | `UnknownSemanticOperator` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 297 | validator | `passes/fixture_ir.py:299` | `_rule_law_resolves` | `` | 2 (compiles phase-3 apparatus) | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 298 | validator | `passes/fixture_ir.py:307` | `_rule_law_unique` | `` | 2 (compiles phase-3 apparatus) | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 299 | validator | `passes/fixture_ir.py:313` | `_rule_law_digest` | `` | 2 (compiles phase-3 apparatus) | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 300 | validator | `passes/fixture_ir.py:318` | `_rule_case_law` | `` | 2 (compiles phase-3 apparatus) | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 301 | validator | `passes/fixture_ir.py:326` | `_rule_single` | `` | 2 (compiles phase-3 apparatus) | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 302 | validator | `passes/fixture_ir.py:335` | `_rule_group` | `` | 2 (compiles phase-3 apparatus) | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 303 | validator | `passes/fixture_ir.py:349` | `_rule_when_and_setup_actions` | `` | 2 (compiles phase-3 apparatus) | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 304 | validator | `passes/fixture_ir.py:359` | `_rule_port_fixture` | `` | 2 (compiles phase-3 apparatus) | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 305 | validator | `passes/fixture_ir.py:366` | `_rule_read_observation` | `` | 2 (compiles phase-3 apparatus) | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 306 | validator | `passes/fixture_ir.py:376` | `_rule_harness_observation` | `` | 2 (compiles phase-3 apparatus) | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 307 | validator | `passes/fixture_ir.py:386` | `_rule_harness_control` | `` | 2 (compiles phase-3 apparatus) | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 308 | validator | `passes/fixture_ir.py:393` | `_rule_fault` | `` | 2 (compiles phase-3 apparatus) | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 309 | validator | `passes/fixture_ir.py:416` | `_rule_harness_not_action` | `` | 2 (compiles phase-3 apparatus) | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 310 | validator | `passes/fixture_ir.py:421` | `_rule_port_controls` | `` | 2 (compiles phase-3 apparatus) | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 311 | validator | `passes/fixture_ir.py:430` | `_rule_context` | `` | 2 (compiles phase-3 apparatus) | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 312 | validator | `passes/fixture_ir.py:463` | `_rule_forbidden` | `` | 2 (compiles phase-3 apparatus) | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 313 | validator | `passes/fixture_ir.py:477` | `_rule_targets` | `` | 2 (compiles phase-3 apparatus) | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 314 | validator | `passes/fixture_ir.py:494` | `_rule_group_predicates` | `` | 2 (compiles phase-3 apparatus) | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 315 | validator | `passes/fixture_ir.py:502` | `_rule_count_where_operand` | `` | 2 (compiles phase-3 apparatus) | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 316 | validator | `passes/fixture_ir.py:512` | `_rule_precondition_shape` | `` | 2 (compiles phase-3 apparatus) | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 317 | validator | `passes/fixture_ir.py:528` | `_rule_result_contract` | `` | 2 (compiles phase-3 apparatus) | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 318 | validator | `passes/fixture_ir.py:555` | `_rule_no_sut_expectation` | `` | 2 (compiles phase-3 apparatus) | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 319 | validator | `passes/fixture_ir.py:565` | `_rule_observed` | `` | 2 (compiles phase-3 apparatus) | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 320 | validator | `passes/fixture_ir.py:594` | `_rule_from_order` | `` | 2 (compiles phase-3 apparatus) | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 321 | validator | `passes/fixture_ir.py:619` | `_rule_from_controls` | `` | 2 (compiles phase-3 apparatus) | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 322 | validator | `passes/fixture_ir.py:643` | `_rule_ids` | `` | 2 (compiles phase-3 apparatus) | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 323 | validator | `passes/fixture_ir.py:661` | `_rule_unresolved` | `` | 2 (compiles phase-3 apparatus) | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 324 | validator | `passes/fixture_ir.py:675` | `_rule_executable` | `` | 2 (compiles phase-3 apparatus) | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 325 | validator | `passes/fixture_ir.py:684` | `_rule_closure_digest_equal` | `` | 2 (compiles phase-3 apparatus) | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 326 | validator | `passes/fixture_ir.py:689` | `_rule_runtime` | `` | 2 (compiles phase-3 apparatus) | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 327 | validator | `passes/fixture_ir.py:705` | `_rule_law_closure` | `` | 2 (compiles phase-3 apparatus) | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 328 | validator | `passes/fixture_ir.py:728` | `_rule_surface_lowered` | `` | 2 (compiles phase-3 apparatus) | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 329 | validator | `passes/fixture_ir.py:738` | `_rule_closure` | `` | 2 (compiles phase-3 apparatus) | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 330 | validator | `passes/fixture_ir.py:755` | `_rule_harness_surface` | `` | 2 (compiles phase-3 apparatus) | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 331 | validator | `passes/fixture_ir.py:785` | `_rule_no_law` | `` | 2 (compiles phase-3 apparatus) | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 332 | validator | `passes/fixture_lowering.py:216` | `_verify_law` | `` | 2 (compiles phase-3 apparatus) | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 333 | refusal | `passes/harness_roots.py:39` | `_path` | `InvalidSpec` | 2 (compiles phase-3 apparatus) | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 334 | refusal | `passes/harness_roots.py:45` | `_path` | `InvalidSpec` | 2 (compiles phase-3 apparatus) | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 335 | refusal | `passes/harness_roots.py:68` | `declared_harness_roots` | `InvalidSpec` | 2 (compiles phase-3 apparatus) | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 336 | refusal | `passes/harness_roots.py:76` | `declared_harness_roots` | `InvalidSpec` | 2 (compiles phase-3 apparatus) | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 337 | refusal | `passes/harness_roots.py:91` | `_provider_paths` | `InvalidSpec` | 2 (compiles phase-3 apparatus) | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 338 | validator | `passes/harness_roots.py:105` | `check_disjoint` | `` | 2 (compiles phase-3 apparatus) | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 339 | refusal | `passes/harness_roots.py:113` | `check_disjoint` | `InvalidSpec` | 2 (compiles phase-3 apparatus) | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 340 | refusal | `passes/harness_roots.py:123` | `check_disjoint` | `InvalidSpec` | 2 (compiles phase-3 apparatus) | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 341 | refusal | `passes/harness_roots.py:133` | `check_disjoint` | `InvalidSpec` | 2 (compiles phase-3 apparatus) | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 342 | refusal | `passes/harness_roots.py:162` | `require_declared_for_surface` | `InvalidSpec` | 2 (compiles phase-3 apparatus) | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 343 | validator | `passes/harness_roots.py:171` | `check_packaged_paths` | `` | 2 (compiles phase-3 apparatus) | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 344 | refusal | `passes/harness_roots.py:182` | `check_packaged_paths` | `OutputPathForbidden` | 2 (compiles phase-3 apparatus) | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 345 | validator | `passes/harness_roots.py:188` | `check_implementation_refs` | `` | 2 (compiles phase-3 apparatus) | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 346 | refusal | `passes/harness_roots.py:200` | `check_implementation_refs` | `UnresolvedReference` | 2 (compiles phase-3 apparatus) | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 347 | refusal | `passes/harness_roots.py:208` | `check_implementation_refs` | `UnresolvedReference` | 2 (compiles phase-3 apparatus) | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 348 | validator | `passes/harness_surface.py:82` | `_rule_unique` | `` | 2 (compiles phase-3 apparatus) | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 349 | validator | `passes/harness_surface.py:90` | `_rule_target_port` | `` | 2 (compiles phase-3 apparatus) | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 350 | validator | `passes/harness_surface.py:99` | `_rule_ref_form` | `` | 2 (compiles phase-3 apparatus) | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 351 | validator | `passes/harness_surface.py:106` | `_rule_code_exists` | `` | 2 (compiles phase-3 apparatus) | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 352 | validator | `passes/harness_surface.py:139` | `_rule_not_gate_action` | `` | 2 (compiles phase-3 apparatus) | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 353 | validator | `passes/harness_surface.py:165` | `_rule_no_law` | `` | 2 (compiles phase-3 apparatus) | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 354 | validator | `passes/implementation.py:97` | `verify_source_coordinate` | `` | 2/3 (re-verification of a recorded artifact) | 2/3 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 355 | refusal | `passes/implementation.py:425` | `_admit_inputs` | `UnsatisfiedPrecondition` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 356 | refusal | `passes/implementation.py:431` | `_admit_inputs` | `RevisionMismatch` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 357 | refusal | `passes/implementation.py:447` | `_admit_inputs` | `RevisionMismatch` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 358 | refusal | `passes/implementation.py:456` | `_admit_inputs` | `RevisionMismatch` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 359 | refusal | `passes/implementation.py:462` | `_admit_inputs` | `TargetBindingMissing` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 360 | refusal | `passes/implementation.py:473` | `_admit_inputs` | `InvalidTargetBinding` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 361 | refusal | `passes/implementation.py:480` | `_admit_inputs` | `TargetCapabilityInsufficient` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 362 | refusal | `passes/implementation.py:492` | `_admit_inputs` | `TargetCapabilityInsufficient` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 363 | refusal | `passes/implementation.py:525` | `_admit_interfaces` | `InvalidSpec` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 364 | refusal | `passes/implementation.py:531` | `_admit_interfaces` | `AmbiguousSemantics` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 365 | refusal | `passes/implementation.py:547` | `_admit_interfaces` | `AmbiguousSemantics` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 366 | refusal | `passes/implementation.py:820` | `lower_implementation_ir` | `StructuralValidationFailed` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 367 | validator | `passes/implementation.py:894` | `_rule_manifest_gate` | `` | 2 | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 368 | validator | `passes/implementation.py:900` | `_rule_manifest_digest` | `` | 2 | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 369 | validator | `passes/implementation.py:910` | `_rule_subject` | `` | 2 | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 370 | validator | `passes/implementation.py:921` | `_rule_target` | `` | 2 | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 371 | validator | `passes/implementation.py:951` | `_rule_actions_exact` | `` | 2 | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 372 | validator | `passes/implementation.py:973` | `_rule_consequential` | `` | 2 | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 373 | validator | `passes/implementation.py:982` | `_rule_forbidden` | `` | 2 | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 374 | validator | `passes/implementation.py:990` | `_rule_ports_adapters_exact` | `` | 2 | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 375 | validator | `passes/implementation.py:1018` | `_rule_port_required` | `` | 2 | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 376 | validator | `passes/implementation.py:1025` | `_rule_bound` | `` | 2 | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 377 | validator | `passes/implementation.py:1050` | `_rule_generable` | `` | 2 | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 378 | validator | `passes/implementation.py:1073` | `_rule_behavior_contract_admitted` | `` | 2 | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 379 | validator | `passes/implementation.py:1090` | `_rule_behavior_contract_digest` | `` | 2 | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 380 | validator | `passes/implementation.py:1099` | `_rule_unresolved_listed` | `` | 2 | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 381 | validator | `passes/implementation.py:1120` | `_rule_unresolved_typed` | `` | 2 | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 382 | validator | `passes/implementation.py:1134` | `_rule_no_invention` | `` | 2 | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 383 | validator | `passes/implementation.py:1168` | `_rule_dispositions` | `` | 2 | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 384 | validator | `passes/implementation.py:1188` | `_rule_provenance` | `` | 2 | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 385 | validator | `passes/implementation.py:1202` | `_rule_no_product_meaning` | `` | 2 | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 386 | refusal | `passes/lower.py:30` | `lower_to_target_ir` | `TargetCapabilityInsufficient` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 387 | refusal | `passes/lower.py:40` | `lower_to_target_ir` | `LoweringUnavailable` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 388 | refusal | `passes/lower.py:45` | `lower_to_target_ir` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 389 | refusal | `passes/node_birth.py:127` | `_value` | `_refuse` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 390 | refusal | `passes/node_birth.py:130` | `_value` | `_refuse` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 391 | refusal | `passes/node_birth.py:139` | `_value` | `_refuse` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 392 | refusal | `passes/node_birth.py:144` | `_value` | `_refuse` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 393 | refusal | `passes/node_birth.py:150` | `_value` | `_refuse` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 394 | refusal | `passes/node_birth.py:182` | `_callable` | `_refuse` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 395 | refusal | `passes/node_birth.py:186` | `_callable` | `_refuse` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 396 | refusal | `passes/node_birth.py:189` | `_callable` | `_refuse` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 397 | refusal | `passes/node_birth.py:202` | `_callable` | `_refuse` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 398 | refusal | `passes/node_birth.py:207` | `_callable` | `_refuse` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 399 | refusal | `passes/node_birth.py:231` | `resolve_node_runtime` | `_refuse` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 400 | refusal | `passes/node_birth.py:237` | `resolve_node_runtime` | `_refuse` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 401 | refusal | `passes/node_birth.py:250` | `resolve_node_runtime` | `_refuse` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 402 | refusal | `passes/node_birth.py:253` | `resolve_node_runtime` | `_refuse` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 403 | refusal | `passes/node_birth.py:264` | `resolve_node_runtime` | `_refuse` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 404 | refusal | `passes/node_birth.py:271` | `resolve_node_runtime` | `_refuse` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 405 | refusal | `passes/node_birth.py:285` | `resolve_node_runtime` | `_refuse` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 406 | refusal | `passes/node_birth.py:295` | `resolve_node_runtime` | `_refuse` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 407 | refusal | `passes/node_birth.py:297` | `resolve_node_runtime` | `_refuse` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 408 | refusal | `passes/node_birth.py:319` | `resolve_node_runtime` | `_refuse` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 409 | refusal | `passes/node_birth.py:328` | `resolve_node_runtime` | `_refuse` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 410 | refusal | `passes/node_birth.py:337` | `resolve_node_runtime` | `_refuse` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 411 | refusal | `passes/node_birth.py:353` | `resolve_node_runtime` | `_refuse` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 412 | refusal | `passes/node_birth.py:359` | `resolve_node_runtime` | `_refuse` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 413 | refusal | `passes/node_birth.py:378` | `resolve_node_runtime` | `_refuse` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 414 | refusal | `passes/node_birth.py:404` | `resolve_node_runtime` | `_refuse` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 415 | refusal | `passes/node_birth.py:466` | `repo_mk` | `_refuse` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 416 | refusal | `passes/node_birth.py:521` | `ci_consumer` | `_refuse` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 417 | refusal | `passes/node_birth.py:599` | `gate_registration` | `_refuse` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 418 | refusal | `passes/node_birth.py:646` | `render_repo_mk` | `_refuse` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 419 | refusal | `passes/node_birth.py:676` | `repository_coordinate` | `_refuse` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 420 | refusal | `passes/node_birth.py:686` | `repository_coordinate` | `AmbiguousSemantics` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 421 | refusal | `passes/node_birth.py:744` | `_declared_ownership` | `_refuse` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 422 | refusal | `passes/node_birth.py:768` | `_declared_ownership` | `_refuse` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 423 | refusal | `passes/node_birth.py:773` | `_declared_ownership` | `_refuse` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 424 | refusal | `passes/node_birth.py:777` | `_declared_ownership` | `AmbiguousSemantics` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 425 | refusal | `passes/node_birth.py:796` | `_product_ref` | `AmbiguousSemantics` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 426 | refusal | `passes/node_birth.py:905` | `ownership_spec` | `_refuse` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 427 | validator | `passes/node_deploy.py:85` | `verify_schema_bytes` | `` | 2/3 (re-verification of a recorded artifact) | 2/3 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 428 | refusal | `passes/node_deploy.py:89` | `verify_schema_bytes` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 429 | refusal | `passes/node_deploy.py:98` | `verify_schema_bytes` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 430 | refusal | `passes/node_deploy.py:111` | `verify_schema_bytes` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 431 | refusal | `passes/node_deploy.py:294` | `declared_deployment` | `_refuse` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 432 | refusal | `passes/node_deploy.py:300` | `declared_deployment` | `_refuse` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 433 | refusal | `passes/node_deploy.py:304` | `declared_deployment` | `_refuse` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 434 | refusal | `passes/node_deploy.py:312` | `declared_deployment` | `_refuse` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 435 | refusal | `passes/node_deploy.py:424` | `deployment_profile` | `_refuse` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 436 | refusal | `passes/node_deploy.py:435` | `deployment_profile` | `_refuse` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 437 | refusal | `passes/node_deploy.py:485` | `deployment_profile` | `RenderFailed` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 438 | refusal | `passes/node_deploy.py:616` | `render_dockerfile` | `RenderFailed` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 439 | refusal | `passes/node_deploy.py:626` | `render_dockerfile` | `RenderFailed` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 440 | refusal | `passes/node_distribution.py:52` | `requirement_module` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 441 | refusal | `passes/node_distribution.py:75` | `dependency_identity` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 442 | refusal | `passes/node_distribution.py:129` | `import_coverage` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 443 | refusal | `passes/node_distribution.py:153` | `package_layout` | `LoweringUnavailable` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 444 | refusal | `passes/node_distribution.py:163` | `package_layout` | `LoweringUnavailable` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 445 | refusal | `passes/node_distribution.py:171` | `package_layout` | `LoweringUnavailable` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 446 | refusal | `passes/node_distribution.py:188` | `_field` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 447 | refusal | `passes/node_distribution.py:205` | `node_distribution` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 448 | refusal | `passes/node_distribution.py:211` | `node_distribution` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 449 | refusal | `passes/node_distribution.py:219` | `node_distribution` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 450 | refusal | `passes/node_distribution.py:228` | `node_distribution` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 451 | refusal | `passes/node_distribution.py:247` | `node_distribution` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 452 | refusal | `passes/node_distribution.py:254` | `node_distribution` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 453 | refusal | `passes/node_distribution.py:266` | `node_distribution` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 454 | refusal | `passes/node_docs.py:128` | `declared_prose` | `_refuse` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 455 | refusal | `passes/node_docs.py:143` | `declared_prose` | `_refuse` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 456 | refusal | `passes/node_docs.py:154` | `declared_prose` | `_refuse` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 457 | refusal | `passes/node_docs.py:164` | `declared_prose` | `_refuse` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 458 | refusal | `passes/node_docs.py:166` | `declared_prose` | `_refuse` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 459 | refusal | `passes/node_docs.py:174` | `declared_prose` | `_refuse` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 460 | refusal | `passes/node_docs.py:181` | `declared_prose` | `AmbiguousSemantics` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 461 | refusal | `passes/node_docs.py:191` | `declared_prose` | `_refuse` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 462 | refusal | `passes/node_docs.py:196` | `declared_prose` | `_refuse` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 463 | refusal | `passes/node_docs.py:198` | `declared_prose` | `_refuse` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 464 | refusal | `passes/obligation_binding_satisfaction.py:251` | `resolve_binding_satisfaction` | `UnsatisfiedPrecondition` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 465 | refusal | `passes/obligation_binding_satisfaction.py:259` | `resolve_binding_satisfaction` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 466 | refusal | `passes/obligation_binding_satisfaction.py:264` | `resolve_binding_satisfaction` | `UnsatisfiedPrecondition` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 467 | refusal | `passes/obligation_binding_satisfaction.py:271` | `resolve_binding_satisfaction` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 468 | refusal | `passes/obligation_binding_satisfaction.py:280` | `resolve_binding_satisfaction` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 469 | refusal | `passes/obligation_binding_satisfaction.py:386` | `resolve_from_lock` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 470 | validator | `passes/observe.py:24` | `validate_observation_profile` | `` | 2 (producer self-check) | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 471 | refusal | `passes/observe.py:27` | `validate_observation_profile` | `InvalidProfile` | 2 (producer self-check) | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 472 | refusal | `passes/observe.py:33` | `validate_observation_profile` | `InvalidProfile` | 2 (producer self-check) | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 473 | refusal | `passes/observe.py:42` | `validate_observation_profile` | `TargetObservationFailed` | 2 (producer self-check) | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 474 | refusal | `passes/observe.py:70` | `_semantic_projection` | `TargetObservationFailed` | 2 (producer self-check) | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 475 | refusal | `passes/observe.py:126` | `observe_filesystem` | `TargetObservationFailed` | 2 (producer self-check) | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 476 | refusal | `passes/observe.py:134` | `observe_filesystem` | `TargetObservationFailed` | 2 (producer self-check) | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 477 | refusal | `passes/observe.py:153` | `observe_filesystem` | `TargetObservationFailed` | 2 (producer self-check) | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 478 | refusal | `passes/observe.py:171` | `observe_filesystem` | `TargetObservationFailed` | 2 (producer self-check) | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 479 | refusal | `passes/operator_source.py:31` | `_load` | `OperatorSourceError` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 480 | refusal | `passes/operator_source.py:39` | `_registered_canonical` | `OperatorSourceError` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 481 | refusal | `passes/operator_source.py:52` | `emit_operator_receipt` | `OperatorSourceError` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 482 | refusal | `passes/operator_source.py:54` | `emit_operator_receipt` | `OperatorSourceError` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 483 | refusal | `passes/operator_source.py:56` | `emit_operator_receipt` | `OperatorSourceError` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 484 | refusal | `passes/operator_source.py:60` | `emit_operator_receipt` | `OperatorSourceError` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 485 | refusal | `passes/operator_source.py:62` | `emit_operator_receipt` | `OperatorSourceError` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 486 | refusal | `passes/operator_source.py:65` | `emit_operator_receipt` | `OperatorSourceError` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 487 | refusal | `passes/operator_source.py:67` | `emit_operator_receipt` | `OperatorSourceError` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 488 | refusal | `passes/operator_source.py:70` | `emit_operator_receipt` | `OperatorSourceError` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 489 | refusal | `passes/packaging.py:46` | `require_packaging_mode` | `UnsatisfiedPrecondition` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 490 | refusal | `passes/packaging.py:51` | `require_packaging_mode` | `LoweringUnavailable` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 491 | refusal | `passes/packaging.py:60` | `_relative` | `OutputPathForbidden` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 492 | refusal | `passes/packaging.py:68` | `_relative` | `OutputPathForbidden` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 493 | refusal | `passes/packaging.py:96` | `collect_bound_sources` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 494 | refusal | `passes/packaging.py:100` | `collect_bound_sources` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 495 | refusal | `passes/packaging.py:108` | `collect_bound_sources` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 496 | refusal | `passes/packaging.py:113` | `collect_bound_sources` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 497 | refusal | `passes/packaging.py:120` | `collect_bound_sources` | `RevisionMismatch` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 498 | validator | `passes/packaging.py:154` | `verify_included_sources` | `` | 2/3 (re-verification of a recorded artifact) | 2/3 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 499 | refusal | `passes/packaging.py:163` | `verify_included_sources` | `RevisionMismatch` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 500 | refusal | `passes/packaging.py:187` | `_module_file` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 501 | refusal | `passes/packaging.py:199` | `_module_name` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 502 | refusal | `passes/packaging.py:209` | `_module_name` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 503 | refusal | `passes/packaging.py:248` | `_imports` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 504 | refusal | `passes/packaging.py:276` | `_imports` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 505 | refusal | `passes/packaging.py:284` | `_imports` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 506 | refusal | `passes/packaging.py:320` | `bound_import_closure` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 507 | refusal | `passes/packaging.py:345` | `bound_import_closure.admit` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 508 | refusal | `passes/packaging.py:366` | `bound_import_closure.add_module` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 509 | refusal | `passes/packaging.py:376` | `bound_import_closure.add_module` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 510 | refusal | `passes/packaging.py:386` | `bound_import_closure` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 511 | refusal | `passes/packaging.py:394` | `bound_import_closure` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 512 | refusal | `passes/packaging.py:399` | `bound_import_closure` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 513 | refusal | `passes/packaging.py:413` | `bound_import_closure` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 514 | refusal | `passes/packaging.py:422` | `bound_import_closure` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 515 | refusal | `passes/parse.py:10` | `parse_semantic_spec` | `InvalidSpec` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 516 | refusal | `passes/parse.py:13` | `parse_semantic_spec` | `InvalidSpec` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 517 | refusal | `passes/pattern_port_obligations.py:156` | `load_pinned_inputs` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 518 | refusal | `passes/pattern_port_obligations.py:203` | `load_pinned_inputs` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 519 | refusal | `passes/pattern_port_obligations.py:233` | `_profile` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 520 | refusal | `passes/pattern_port_obligations.py:243` | `_profile` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 521 | refusal | `passes/pattern_port_obligations.py:253` | `_profile` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 522 | refusal | `passes/pattern_port_obligations.py:259` | `_profile` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 523 | refusal | `passes/pattern_port_obligations.py:265` | `_profile` | `UnknownSemanticOperator` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 524 | refusal | `passes/pattern_port_obligations.py:275` | `_profile` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 525 | refusal | `passes/pattern_port_obligations.py:287` | `_catalog_index` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 526 | refusal | `passes/pattern_port_obligations.py:293` | `_catalog_index` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 527 | refusal | `passes/pattern_port_obligations.py:301` | `_catalog_index` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 528 | refusal | `passes/pattern_port_obligations.py:306` | `_catalog_index` | `AmbiguousSemantics` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 529 | validator | `passes/pattern_port_obligations.py:314` | `_validated_selection` | `` | 1 | 1 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 530 | refusal | `passes/pattern_port_obligations.py:318` | `_validated_selection` | `UnsatisfiedPrecondition` | 1 | 1 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 531 | refusal | `passes/pattern_port_obligations.py:326` | `_validated_selection` | `InvalidRequest` | 1 | 1 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 532 | refusal | `passes/pattern_port_obligations.py:331` | `_validated_selection` | `InvalidRequest` | 1 | 1 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 533 | refusal | `passes/pattern_port_obligations.py:337` | `_validated_selection` | `UnresolvedReference` | 1 | 1 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 534 | refusal | `passes/pattern_port_obligations.py:540` | `derive_port_obligations` | `UnsatisfiedPrecondition` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 535 | refusal | `passes/pattern_port_obligations.py:618` | `_assert_no_admitted_ir_claim` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 536 | refusal | `passes/payload_validation.py:114` | `declared_protocol` | `_unknown` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 537 | refusal | `passes/payload_validation.py:123` | `declared_protocol` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 538 | refusal | `passes/payload_validation.py:148` | `RegisteredSchema.for_source_class` | `StructuralValidationFailed` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 539 | refusal | `passes/payload_validation.py:166` | `_parse_registered` | `_unknown` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 540 | refusal | `passes/payload_validation.py:174` | `_parse_registered` | `_unknown` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 541 | refusal | `passes/payload_validation.py:183` | `_parse_registered` | `_unknown` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 542 | refusal | `passes/payload_validation.py:191` | `_parse_registered` | `_unknown` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 543 | refusal | `passes/payload_validation.py:198` | `_parse_registered` | `_unknown` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 544 | refusal | `passes/payload_validation.py:204` | `_parse_registered` | `_unknown` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 545 | refusal | `passes/payload_validation.py:211` | `_parse_registered` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 546 | refusal | `passes/payload_validation.py:228` | `_parse_registered` | `_unknown` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 547 | refusal | `passes/payload_validation.py:235` | `_parse_registered` | `_unknown` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 548 | refusal | `passes/payload_validation.py:249` | `_parse_registered` | `_unknown` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 549 | refusal | `passes/payload_validation.py:256` | `_parse_registered` | `_unknown` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 550 | refusal | `passes/payload_validation.py:289` | `resolve_registered_schema` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 551 | refusal | `passes/payload_validation.py:301` | `resolve_registered_schema` | `RevisionMismatch` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 552 | refusal | `passes/payload_validation.py:311` | `resolve_registered_schema` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 553 | validator | `passes/payload_validation.py:324` | `verify_profile_source_membership` | `` | 2/3 (re-verification of a recorded artifact) | 2/3 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 554 | refusal | `passes/payload_validation.py:329` | `verify_profile_source_membership` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 555 | validator | `passes/payload_validation.py:341` | `validate_projection_payload` | `` | 2 | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 556 | refusal | `passes/payload_validation.py:354` | `validate_projection_payload` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 557 | validator | `passes/payload_validation.py:372` | `validate_composition_payload` | `` | 2 | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 558 | refusal | `passes/payload_validation.py:384` | `validate_composition_payload` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 559 | refusal | `passes/payload_validation.py:390` | `validate_composition_payload` | `StructuralValidationFailed` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 560 | refusal | `passes/plan.py:21` | `construct_artifact_plan` | `OutputPathForbidden` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 561 | refusal | `passes/plan.py:24` | `construct_artifact_plan` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 562 | refusal | `passes/plan.py:28` | `construct_artifact_plan` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 563 | refusal | `passes/projection.py:59` | `_eval_shape` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 564 | refusal | `passes/projection.py:62` | `_eval_shape` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 565 | refusal | `passes/projection.py:105` | `_require_applicable_subject` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 566 | refusal | `passes/projection.py:109` | `_require_applicable_subject` | `TargetCapabilityInsufficient` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 567 | refusal | `passes/projection.py:122` | `_require_applicable_subject` | `TargetCapabilityInsufficient` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 568 | refusal | `passes/projection.py:141` | `_require_applicable_subject` | `RevisionMismatch` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 569 | refusal | `passes/projection.py:151` | `_require_applicable_subject` | `RevisionMismatch` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 570 | refusal | `passes/projection.py:183` | `_require_applicable_subject` | `RevisionMismatch` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 571 | refusal | `passes/projection.py:206` | `project_for_binding` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 572 | refusal | `passes/projection.py:216` | `project_for_binding` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 573 | refusal | `passes/projection.py:234` | `project_for_binding` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 574 | refusal | `passes/projection.py:441` | `_require_pipeline` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 575 | refusal | `passes/projection.py:446` | `_require_pipeline` | `UnknownSemanticOperator` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 576 | refusal | `passes/projection.py:465` | `_require_selector_language` | `UnknownSemanticOperator` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 577 | refusal | `passes/projection.py:505` | `_forbidden_definitions` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 578 | refusal | `passes/projection.py:510` | `_forbidden_definitions` | `UnknownSemanticOperator` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 579 | refusal | `passes/projection.py:518` | `_forbidden_definitions` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 580 | refusal | `passes/projection.py:545` | `_forbidden_criterion` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 581 | refusal | `passes/projection.py:551` | `_forbidden_criterion` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 582 | refusal | `passes/projection.py:556` | `_forbidden_criterion` | `StructuralValidationFailed` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 583 | refusal | `passes/projection.py:567` | `_forbidden_criterion` | `UnknownSemanticOperator` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 584 | refusal | `passes/projection.py:577` | `_forbidden_criterion` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 585 | refusal | `passes/projection.py:585` | `_forbidden_criterion` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 586 | refusal | `passes/projection.py:590` | `_forbidden_criterion` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 587 | refusal | `passes/projection.py:603` | `_forbidden_criterion` | `StructuralValidationFailed` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 588 | refusal | `passes/projection.py:667` | `_provenance_definitions` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 589 | refusal | `passes/projection.py:672` | `_provenance_definitions` | `UnknownSemanticOperator` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 590 | refusal | `passes/projection.py:681` | `_provenance_definitions` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 591 | refusal | `passes/projection.py:691` | `_provenance_definitions` | `UnknownSemanticOperator` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 592 | refusal | `passes/projection.py:721` | `_provenance_criterion` | `_provenance_failure` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 593 | refusal | `passes/projection.py:730` | `_provenance_criterion` | `_provenance_failure` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 594 | refusal | `passes/projection.py:760` | `_provenance_criterion` | `_provenance_failure` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 595 | refusal | `passes/projection.py:803` | `_provenance_criterion` | `_provenance_failure` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 596 | refusal | `passes/projection.py:862` | `_succession_criterion` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 597 | refusal | `passes/projection.py:873` | `_succession_criterion` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 598 | refusal | `passes/projection.py:885` | `_succession_criterion` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 599 | refusal | `passes/projection.py:933` | `_succession_criterion` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 600 | refusal | `passes/projection.py:946` | `_succession_criterion` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 601 | refusal | `passes/projection.py:962` | `_succession_criterion` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 602 | refusal | `passes/projection.py:969` | `_succession_criterion` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 603 | refusal | `passes/projection.py:982` | `_succession_criterion` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 604 | refusal | `passes/projection.py:987` | `_succession_criterion` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 605 | refusal | `passes/projection.py:994` | `_succession_criterion` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 606 | refusal | `passes/projection.py:1023` | `_payload_schema_criterion` | `StructuralValidationFailed` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 607 | validator | `passes/projection.py:1082` | `_check_profile_fields` | `` | 2 | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 608 | refusal | `passes/projection.py:1087` | `_check_profile_fields` | `UnknownSemanticOperator` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 609 | validator | `passes/projection.py:1104` | `_check_closure_opt_in` | `` | 2 | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 610 | refusal | `passes/projection.py:1107` | `_check_closure_opt_in` | `UnknownSemanticOperator` | 2 | 2 (candidate-only, labelled) | MISSING (no non-test opt-in) | F1-2 | compiler |
| 611 | refusal | `passes/projection.py:1125` | `_check_closure_opt_in` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 612 | refusal | `passes/projection.py:1130` | `_check_closure_opt_in` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 613 | refusal | `passes/projection.py:1140` | `_closure_reference` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 614 | refusal | `passes/projection.py:1150` | `_record_ids` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 615 | refusal | `passes/projection.py:1158` | `_record_ids` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 616 | refusal | `passes/projection.py:1198` | `close_membership` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 617 | refusal | `passes/projection.py:1209` | `close_membership` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 618 | refusal | `passes/projection.py:1290` | `closure_execution_selectors` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 619 | refusal | `passes/projection.py:1344` | `resolve_projection_profile` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 620 | refusal | `passes/projection.py:1354` | `resolve_projection_profile` | `UnknownSemanticOperator` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 621 | refusal | `passes/projection.py:1361` | `resolve_projection_profile` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 622 | refusal | `passes/projection.py:1380` | `requested_source_classes` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 623 | refusal | `passes/projection.py:1390` | `requested_source_classes` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 624 | refusal | `passes/projection.py:1396` | `requested_source_classes` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 625 | validator | `passes/projection.py:1434` | `_verify_pin` | `` | 2/3 (re-verification of a recorded artifact) | 2/3 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 626 | refusal | `passes/projection.py:1436` | `_verify_pin` | `RevisionMismatch` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 627 | refusal | `passes/projection.py:1470` | `project_profile` | `AmbiguousSemantics` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 628 | refusal | `passes/projection.py:1475` | `project_profile` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 629 | refusal | `passes/projection.py:1493` | `project_profile` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 630 | validator | `passes/projection.py:1537` | `verify_projection_artifact` | `` | 2/3 (re-verification of a recorded artifact) | 2/3 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 631 | refusal | `passes/projection.py:1550` | `verify_projection_artifact` | `StructuralValidationFailed` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 632 | refusal | `passes/projection.py:1559` | `verify_projection_artifact` | `RevisionMismatch` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 633 | refusal | `passes/projection.py:1570` | `verify_projection_artifact` | `RevisionMismatch` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 634 | refusal | `passes/projection.py:1601` | `verify_projection_artifact` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 635 | refusal | `passes/projection.py:1620` | `verify_projection_artifact` | `RevisionMismatch` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 636 | refusal | `passes/projection.py:1639` | `verify_projection_artifact` | `SemanticDivergence` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 637 | refusal | `passes/projection.py:1750` | `_merge` | `_Conflict` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 638 | refusal | `passes/projection.py:1758` | `_merge` | `_Conflict` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 639 | refusal | `passes/projection.py:1772` | `resolve_composition_profile` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 640 | refusal | `passes/projection.py:1783` | `resolve_composition_profile` | `UnknownSemanticOperator` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 641 | refusal | `passes/projection.py:1799` | `resolve_composition_profile` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 642 | refusal | `passes/projection.py:1805` | `resolve_composition_profile` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 643 | refusal | `passes/projection.py:1815` | `resolve_composition_profile` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 644 | refusal | `passes/projection.py:1862` | `_namespace_components` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 645 | refusal | `passes/projection.py:1874` | `_namespace_components` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 646 | refusal | `passes/projection.py:1888` | `_namespace_components` | `AmbiguousSemantics` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 647 | refusal | `passes/projection.py:1928` | `compose_projections` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 648 | refusal | `passes/projection.py:1939` | `compose_projections` | `AmbiguousSemantics` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 649 | refusal | `passes/projection.py:1961` | `compose_projections` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 650 | refusal | `passes/projection.py:1971` | `compose_projections` | `AmbiguousSemantics` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 651 | refusal | `passes/projection.py:1985` | `compose_projections` | `AmbiguousSemantics` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 652 | validator | `passes/projection.py:2028` | `verify_composed_projection` | `` | 2/3 (re-verification of a recorded artifact) | 2/3 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 653 | refusal | `passes/projection.py:2035` | `verify_composed_projection` | `StructuralValidationFailed` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 654 | refusal | `passes/projection.py:2041` | `verify_composed_projection` | `RevisionMismatch` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 655 | refusal | `passes/projection.py:2056` | `verify_composed_projection` | `SemanticDivergence` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 656 | validator | `passes/projection.py:2099` | `_verify_receipt_binding` | `` | 2/3 (re-verification of a recorded artifact) | 2/3 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 657 | refusal | `passes/projection.py:2132` | `_verify_receipt_binding` | `RevisionMismatch` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 658 | validator | `passes/projection.py:2143` | `verify_projection_receipt` | `` | 2/3 (re-verification of a recorded artifact) | 2/3 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 659 | validator | `passes/projection.py:2166` | `verify_composed_receipt` | `` | 2/3 (re-verification of a recorded artifact) | 2/3 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 660 | refusal | `passes/provider_compatibility.py:82` | `admitted_semantics` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 661 | refusal | `passes/provider_compatibility.py:217` | `_Context.decide` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 662 | validator | `passes/provider_compatibility.py:345` | `_rule_01` | `` | 2 | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 663 | validator | `passes/provider_compatibility.py:352` | `_rule_02` | `` | 2 | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 664 | validator | `passes/provider_compatibility.py:363` | `_rule_03` | `` | 2 | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 665 | validator | `passes/provider_compatibility.py:370` | `_rule_06` | `` | 2 | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 666 | validator | `passes/provider_compatibility.py:381` | `_rule_10` | `` | 2 | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 667 | validator | `passes/provider_compatibility.py:396` | `_rule_04` | `` | 2 | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 668 | validator | `passes/provider_compatibility.py:403` | `_rule_05` | `` | 2 | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 669 | validator | `passes/provider_compatibility.py:411` | `_rule_08` | `` | 2 | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 670 | validator | `passes/provider_compatibility.py:429` | `_rule_07` | `` | 2 | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 671 | refusal | `passes/provider_compatibility.py:465` | `_aggregate` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 672 | refusal | `passes/provider_compatibility.py:472` | `_checked` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 673 | refusal | `passes/provider_compatibility.py:477` | `_checked` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 674 | refusal | `passes/provider_compatibility.py:479` | `_checked` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 675 | refusal | `passes/provider_compatibility.py:488` | `_checked` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 676 | refusal | `passes/provider_compatibility.py:493` | `_checked` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 677 | refusal | `passes/provider_compatibility.py:499` | `_checked` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 678 | refusal | `passes/provider_compatibility.py:504` | `_checked` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 679 | refusal | `passes/provider_compatibility.py:525` | `_newest.instant` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 680 | refusal | `passes/python_node.py:82` | `module_for_source` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 681 | refusal | `passes/python_node.py:103` | `module_for_source` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 682 | refusal | `passes/python_node.py:111` | `module_for_source` | `AmbiguousSemantics` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 683 | refusal | `passes/python_node.py:122` | `_parse` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 684 | validator | `passes/python_node.py:137` | `verify_bound_class` | `` | 2/3 (re-verification of a recorded artifact) | 2/3 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 685 | refusal | `passes/python_node.py:141` | `verify_bound_class` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 686 | refusal | `passes/python_node.py:151` | `verify_bound_class` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 687 | validator | `passes/python_node.py:189` | `verify_registration_callable` | `` | 2/3 (re-verification of a recorded artifact) | 2/3 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 688 | refusal | `passes/python_node.py:214` | `verify_registration_callable` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 689 | refusal | `passes/python_node.py:246` | `verify_registration_callable` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 690 | refusal | `passes/python_node.py:259` | `verify_registration_callable` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 691 | refusal | `passes/python_node.py:264` | `verify_registration_callable` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 692 | refusal | `passes/python_node.py:271` | `verify_registration_callable` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 693 | refusal | `passes/python_node.py:290` | `verify_registration_callable` | `UnsatisfiedPrecondition` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 694 | refusal | `passes/python_node.py:310` | `package_name` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 695 | refusal | `passes/python_node.py:378` | `_refuse_undetermined_behavior` | `LoweringUnavailable` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 696 | refusal | `passes/python_node.py:413` | `lower_python_node` | `LoweringUnavailable` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 697 | refusal | `passes/python_node.py:423` | `lower_python_node` | `LoweringUnavailable` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 698 | refusal | `passes/python_node.py:432` | `lower_python_node` | `UnsatisfiedPrecondition` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 699 | refusal | `passes/python_node.py:444` | `lower_python_node` | `UnsatisfiedPrecondition` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 700 | refusal | `passes/python_node.py:454` | `lower_python_node` | `UnsatisfiedPrecondition` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 701 | refusal | `passes/python_node.py:464` | `lower_python_node` | `AmbiguousSemantics` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 702 | refusal | `passes/python_node.py:501` | `lower_python_node` | `UnsatisfiedPrecondition` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 703 | refusal | `passes/python_node.py:515` | `lower_python_node` | `AmbiguousSemantics` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 704 | refusal | `passes/python_node.py:543` | `_dotted` | `RenderFailed` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 705 | refusal | `passes/python_node.py:552` | `_name` | `RenderFailed` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 706 | refusal | `passes/python_node.py:563` | `_const` | `RenderFailed` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 707 | refusal | `passes/python_node.py:1041` | `render_python` | `RenderFailed` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 708 | refusal | `passes/python_node.py:1047` | `render_python` | `RenderFailed` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 709 | refusal | `passes/realization_closure.py:64` | `_raise` | `RealizationClosureRefused` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 710 | refusal | `passes/render.py:78` | `render_target_ir` | `LoweringUnavailable` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 711 | refusal | `passes/repository_operations.py:68` | `_require_binding` | `InvalidTargetBinding` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 712 | refusal | `passes/repository_operations.py:97` | `lower_pyproject` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 713 | refusal | `passes/repository_operations.py:106` | `lower_pyproject` | `InvalidTargetBinding` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 714 | refusal | `passes/repository_operations.py:115` | `lower_pyproject` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 715 | refusal | `passes/repository_operations.py:126` | `lower_pyproject` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 716 | refusal | `passes/repository_operations.py:135` | `lower_pyproject` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 717 | refusal | `passes/repository_operations.py:141` | `lower_pyproject` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 718 | refusal | `passes/repository_operations.py:152` | `lower_pyproject` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 719 | refusal | `passes/repository_operations.py:176` | `lower_pyproject` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 720 | refusal | `passes/repository_operations.py:181` | `lower_pyproject` | `LoweringUnavailable` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 721 | refusal | `passes/repository_operations.py:195` | `lower_pyproject` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 722 | refusal | `passes/repository_operations.py:208` | `lower_pyproject` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 723 | refusal | `passes/repository_operations.py:222` | `lower_pyproject` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 724 | refusal | `passes/repository_operations.py:255` | `_toml_string` | `RenderFailed` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 725 | refusal | `passes/repository_operations.py:267` | `_toml_value` | `RenderFailed` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 726 | refusal | `passes/repository_operations.py:301` | `render_pyproject` | `RenderFailed` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 727 | refusal | `passes/repository_operations.py:303` | `render_pyproject` | `RenderFailed` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 728 | refusal | `passes/repository_operations.py:325` | `lower_makefile` | `InvalidTargetBinding` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 729 | refusal | `passes/repository_operations.py:344` | `lower_makefile` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 730 | refusal | `passes/repository_operations.py:349` | `lower_makefile` | `RenderFailed` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 731 | refusal | `passes/repository_operations.py:353` | `lower_makefile` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 732 | refusal | `passes/repository_operations.py:362` | `lower_makefile` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 733 | refusal | `passes/repository_operations.py:372` | `argv_from_command` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 734 | refusal | `passes/repository_operations.py:377` | `argv_from_command` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 735 | refusal | `passes/resolve.py:110` | `_owner_bound` | `RevisionMismatch` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 736 | refusal | `passes/resolve.py:119` | `_owner_bound` | `RevisionMismatch` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 737 | validator | `passes/resolve.py:131` | `verify_reference_integrity` | `` | 2/3 (re-verification of a recorded artifact) | 2/3 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 738 | refusal | `passes/resolve.py:177` | `verify_reference_integrity` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 739 | refusal | `passes/resolve.py:190` | `verify_reference_integrity` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 740 | refusal | `passes/resolve.py:206` | `verify_reference_integrity` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 741 | refusal | `passes/resolve.py:211` | `verify_reference_integrity` | `AmbiguousSemantics` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 742 | refusal | `passes/resolve.py:223` | `verify_reference_integrity` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 743 | refusal | `passes/resolve.py:228` | `verify_reference_integrity` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 744 | refusal | `passes/resolve.py:243` | `verify_reference_integrity` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 745 | refusal | `passes/resolve.py:252` | `verify_reference_integrity` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 746 | refusal | `passes/resolve.py:266` | `verify_reference_integrity` | `ForbiddenDependency` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 747 | refusal | `passes/resolve.py:288` | `_semantic_inputs` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 748 | refusal | `passes/resolve.py:305` | `resolve_dependency_set.visit` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 749 | refusal | `passes/resolve.py:308` | `resolve_dependency_set.visit` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 750 | refusal | `passes/resolve.py:312` | `resolve_dependency_set.visit` | `DependencyCycle` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 751 | refusal | `passes/resolve.py:316` | `resolve_dependency_set.visit` | `RevisionMismatch` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 752 | refusal | `passes/resolve.py:319` | `resolve_dependency_set.visit` | `RevisionMismatch` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 753 | refusal | `passes/resolve.py:322` | `resolve_dependency_set.visit` | `RevisionMismatch` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 754 | refusal | `passes/resolve.py:328` | `resolve_dependency_set.visit` | `RevisionMismatch` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 755 | refusal | `passes/schema_candidate_dispatch.py:68` | `_unknown` | `UnknownSemanticOperator` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 756 | refusal | `passes/schema_candidate_dispatch.py:75` | `_mismatch` | `RevisionMismatch` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 757 | validator | `passes/schema_candidate_dispatch.py:148` | `validate_projection_artifact` | `` | 2 | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 758 | validator | `passes/schema_candidate_dispatch.py:183` | `validate_composed_artifact` | `` | 2 | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 759 | refusal | `passes/schema_candidate_dispatch.py:215` | `validate_composed_artifact` | `StructuralValidationFailed` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 760 | refusal | `passes/schema_candidate_dispatch.py:220` | `validate_composed_artifact` | `StructuralValidationFailed` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 761 | refusal | `passes/schema_candidate_synthesis.py:64` | `_unknown` | `UnknownSemanticOperator` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 762 | refusal | `passes/schema_candidate_synthesis.py:168` | `_selector_model` | `RevisionMismatch` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 763 | refusal | `passes/schema_candidate_synthesis.py:203` | `_profile` | `RevisionMismatch` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 764 | validator | `passes/schema_candidate_synthesis.py:371` | `verify_candidate_pair` | `` | 2/3 (re-verification of a recorded artifact) | 2/3 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 765 | refusal | `passes/schema_candidate_synthesis.py:415` | `verify_candidate_pair` | `RevisionMismatch` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 766 | refusal | `passes/schema_candidate_synthesis.py:436` | `verify_candidate_pair` | `StructuralValidationFailed` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 767 | refusal | `passes/schema_candidate_synthesis.py:496` | `_synthesize_candidate_pair` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 768 | refusal | `passes/schema_candidate_synthesis.py:522` | `_synthesize_candidate_pair` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 769 | refusal | `passes/schema_candidate_synthesis.py:551` | `_synthesize_candidate_pair` | `RevisionMismatch` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 770 | refusal | `passes/schema_candidate_synthesis.py:578` | `_synthesize_candidate_pair` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 771 | refusal | `passes/schema_candidate_synthesis.py:582` | `_synthesize_candidate_pair` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 772 | refusal | `passes/schema_candidate_synthesis.py:607` | `_synthesize_candidate_pair` | `AmbiguousSemantics` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 773 | refusal | `passes/schema_candidate_synthesis.py:618` | `_synthesize_candidate_pair` | `RevisionMismatch` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 774 | refusal | `passes/schema_candidate_v2.py:72` | `_unknown` | `UnknownSemanticOperator` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 775 | refusal | `passes/schema_candidate_v2.py:79` | `_mismatch` | `StructuralValidationFailed` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 776 | validator | `passes/schema_candidate_v2.py:135` | `_check_json` | `` | 2 | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 777 | validator | `passes/schema_candidate_v2.py:313` | `validate_candidate_descriptor` | `` | 2 | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 778 | validator | `passes/schema_candidate_v2.py:325` | `validate_descriptor_payload` | `` | 2 | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 779 | validator | `passes/schema_candidate_v2.py:453` | `_validate` | `` | 2 | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 780 | validator | `passes/schema_candidate_v2.py:497` | `validate_candidate_projection` | `` | 2 | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 781 | validator | `passes/schema_candidate_v2.py:524` | `validate_candidate_composition` | `` | 2 | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 782 | refusal | `passes/schema_derivation.py:44` | `_Budget.charge` | `UnknownSemanticOperator` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 783 | refusal | `passes/schema_derivation.py:65` | `_kind` | `UnknownSemanticOperator` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 784 | refusal | `passes/schema_derivation.py:87` | `_Observer.visit` | `UnknownSemanticOperator` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 785 | refusal | `passes/schema_derivation.py:101` | `_Observer.visit` | `UnknownSemanticOperator` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 786 | refusal | `passes/schema_derivation.py:136` | `_output_schema` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 787 | refusal | `passes/schema_derivation.py:154` | `observe_profile_pair` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 788 | refusal | `passes/schema_derivation.py:160` | `observe_profile_pair` | `UnknownSemanticOperator` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 789 | refusal | `passes/schema_synthesis.py:42` | `_require_json_value.fail` | `UnknownSemanticOperator` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 790 | refusal | `passes/schema_synthesis.py:98` | `_json_digest` | `UnknownSemanticOperator` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 791 | validator | `passes/schema_synthesis.py:104` | `_validate_profile_records_before_resolution` | `` | 2 | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 792 | refusal | `passes/schema_synthesis.py:141` | `_registered_schema` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 793 | refusal | `passes/schema_synthesis.py:149` | `_registered_schema` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 794 | refusal | `passes/schema_synthesis.py:168` | `_instance_check` | `UnknownSemanticOperator` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 795 | refusal | `passes/schema_synthesis.py:222` | `inspect_synthesis` | `UnknownSemanticOperator` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 796 | refusal | `passes/schema_synthesis.py:230` | `inspect_synthesis` | `UnknownSemanticOperator` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 797 | refusal | `passes/schema_synthesis.py:236` | `inspect_synthesis` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 798 | refusal | `passes/schema_synthesis.py:248` | `inspect_synthesis` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 799 | refusal | `passes/schema_synthesis.py:255` | `inspect_synthesis` | `AmbiguousSemantics` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 800 | refusal | `passes/schema_synthesis.py:269` | `inspect_synthesis` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 801 | refusal | `passes/schema_synthesis.py:279` | `inspect_synthesis` | `AmbiguousSemantics` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 802 | refusal | `passes/schema_synthesis.py:308` | `inspect_synthesis` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 803 | refusal | `passes/schema_synthesis.py:315` | `inspect_synthesis` | `UnknownSemanticOperator` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 804 | refusal | `passes/schema_synthesis_binding.py:115` | `_fail` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 805 | refusal | `passes/schema_synthesis_binding.py:177` | `_selectors` | `UnknownSemanticOperator` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 806 | refusal | `passes/schema_synthesis_binding.py:188` | `_selectors` | `AmbiguousSemantics` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 807 | refusal | `passes/schema_synthesis_binding.py:198` | `_unique` | `AmbiguousSemantics` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 808 | refusal | `passes/schema_synthesis_binding.py:213` | `_unshare_source.visit` | `UnknownSemanticOperator` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 809 | refusal | `passes/schema_synthesis_binding.py:227` | `_unshare_source.visit` | `UnknownSemanticOperator` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 810 | refusal | `passes/schema_synthesis_binding.py:230` | `_unshare_source.visit` | `UnknownSemanticOperator` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 811 | refusal | `passes/schema_synthesis_binding.py:233` | `_unshare_source.visit` | `UnknownSemanticOperator` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 812 | refusal | `passes/schema_synthesis_binding.py:241` | `_unshare_source.visit` | `UnknownSemanticOperator` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 813 | refusal | `passes/schema_synthesis_binding.py:301` | `_parse_candidate` | `UnknownSemanticOperator` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 814 | refusal | `passes/schema_synthesis_binding.py:306` | `_parse_candidate` | `UnknownSemanticOperator` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 815 | refusal | `passes/schema_synthesis_binding.py:362` | `_bound_source_count` | `UnknownSemanticOperator` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 816 | refusal | `passes/schema_synthesis_binding.py:380` | `_source_order_request` | `AmbiguousSemantics` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 817 | validator | `passes/schema_synthesis_binding.py:384` | `_verify` | `` | 2/3 (re-verification of a recorded artifact) | 2/3 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 818 | refusal | `passes/schema_synthesis_binding.py:386` | `_verify` | `RevisionMismatch` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 819 | refusal | `passes/schema_synthesis_binding.py:412` | `_candidate_keys` | `UnknownSemanticOperator` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 820 | refusal | `passes/schema_synthesis_binding.py:421` | `_candidate_keys` | `RevisionMismatch` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 821 | refusal | `passes/schema_synthesis_binding.py:426` | `_candidate_keys` | `RevisionMismatch` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 822 | refusal | `passes/schema_synthesis_binding.py:434` | `_binding` | `UnknownSemanticOperator` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 823 | refusal | `passes/schema_synthesis_binding.py:497` | `resolve_candidate_inputs` | `UnknownSemanticOperator` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 824 | refusal | `passes/schema_synthesis_binding.py:520` | `_resolve_candidate_inputs` | `UnknownSemanticOperator` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 825 | refusal | `passes/schema_synthesis_binding.py:537` | `_resolve_candidate_inputs` | `AmbiguousSemantics` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 826 | refusal | `passes/schema_synthesis_binding.py:593` | `_resolve_candidate_inputs` | `UnknownSemanticOperator` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 827 | refusal | `passes/schema_synthesis_binding.py:607` | `_resolve_candidate_inputs` | `UnknownSemanticOperator` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 828 | refusal | `passes/schema_synthesis_binding.py:611` | `_resolve_candidate_inputs` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 829 | refusal | `passes/schema_synthesis_binding.py:626` | `_resolve_candidate_inputs` | `UnknownSemanticOperator` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 830 | refusal | `passes/schema_synthesis_binding.py:639` | `_resolve_candidate_inputs` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 831 | refusal | `passes/schema_synthesis_binding.py:643` | `_resolve_candidate_inputs` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 832 | refusal | `passes/schema_synthesis_binding.py:648` | `_resolve_candidate_inputs` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 833 | refusal | `passes/schema_synthesis_binding.py:662` | `_resolve_candidate_inputs` | `AmbiguousSemantics` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 834 | refusal | `passes/schema_synthesis_binding.py:702` | `_resolve_candidate_inputs` | `UnknownSemanticOperator` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 835 | refusal | `passes/schema_synthesis_binding.py:704` | `_resolve_candidate_inputs` | `UnknownSemanticOperator` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 836 | refusal | `passes/schema_synthesis_binding.py:712` | `_resolve_candidate_inputs` | `UnknownSemanticOperator` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 837 | refusal | `passes/schema_synthesis_binding.py:717` | `_resolve_candidate_inputs` | `UnknownSemanticOperator` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 838 | refusal | `passes/schema_synthesis_binding.py:730` | `_resolve_candidate_inputs` | `AmbiguousSemantics` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 839 | refusal | `passes/schema_synthesis_binding.py:751` | `_resolve_candidate_inputs` | `UnknownSemanticOperator` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 840 | refusal | `passes/schema_synthesis_binding.py:756` | `_resolve_candidate_inputs` | `AmbiguousSemantics` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 841 | refusal | `passes/schema_synthesis_binding.py:763` | `_resolve_candidate_inputs` | `UnknownSemanticOperator` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 842 | refusal | `passes/schema_synthesis_binding.py:772` | `_resolve_candidate_inputs` | `AmbiguousSemantics` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 843 | refusal | `passes/schema_synthesis_binding.py:790` | `_resolve_candidate_inputs` | `UnknownSemanticOperator` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 844 | refusal | `passes/schema_synthesis_binding.py:810` | `_resolve_candidate_inputs` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 845 | refusal | `passes/structural.py:38` | `structurally_validate` | `StructuralValidationFailed` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 846 | refusal | `passes/templated_text.py:63` | `_pin` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 847 | refusal | `passes/templated_text.py:76` | `read_pinned` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 848 | refusal | `passes/templated_text.py:87` | `read_pinned` | `RevisionMismatch` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 849 | refusal | `passes/templated_text.py:110` | `placeholders` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 850 | refusal | `passes/templated_text.py:166` | `fill` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 851 | refusal | `passes/templated_text.py:172` | `fill` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 852 | refusal | `passes/templated_text.py:180` | `fill` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 853 | refusal | `passes/templated_text.py:213` | `lower_pinned_output` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 854 | refusal | `passes/templated_text.py:219` | `lower_pinned_output` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 855 | refusal | `passes/templated_text.py:236` | `lower_pinned_output` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 856 | refusal | `passes/templated_text.py:245` | `render_pinned_output` | `RenderFailed` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 857 | refusal | `passes/templated_text.py:254` | `render_pinned_output` | `RenderFailed` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 858 | refusal | `passes/templated_text.py:259` | `render_pinned_output` | `RenderFailed` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 859 | refusal | `passes/typecheck.py:9` | `type_and_dimension_check` | `TypeMismatch` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 860 | refusal | `passes/typecheck.py:12` | `type_and_dimension_check` | `DimensionMismatch` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 861 | validator | `passes/validate.py:51` | `_validate_product_manifest_subject` | `` | 2 | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 862 | refusal | `passes/validate.py:62` | `_validate_product_manifest_subject` | `InvalidSpec` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 863 | refusal | `passes/validate.py:68` | `_validate_product_manifest_subject` | `InvalidSpec` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 864 | refusal | `passes/validate.py:76` | `_validate_product_manifest_subject` | `InvalidSpec` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 865 | refusal | `passes/validate.py:82` | `_validate_product_manifest_subject` | `RevisionMismatch` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 866 | refusal | `passes/validate.py:93` | `_validate_product_manifest_subject` | `RevisionMismatch` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 867 | refusal | `passes/validate.py:112` | `_validate_product_manifest_subject` | `InvalidSpec` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 868 | refusal | `passes/validate.py:117` | `_validate_product_manifest_subject` | `UnsatisfiedPrecondition` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 869 | validator | `passes/validate.py:251` | `validate_schema_node` | `` | 2 | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 870 | refusal | `passes/validate.py:276` | `workflow_spec_schema` | `InvalidSpec` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 871 | refusal | `passes/validate.py:282` | `workflow_spec_schema` | `InvalidSpec` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 872 | validator | `passes/validate.py:321` | `_validate_workflow_spec` | `` | 2 | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 873 | refusal | `passes/validate.py:331` | `_validate_workflow_spec` | `InvalidSpec` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 874 | validator | `passes/validate.py:348` | `validate_seed` | `` | 2 | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 875 | refusal | `passes/validate.py:370` | `validate_seed` | `InvalidSpec` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 876 | refusal | `passes/validate.py:372` | `validate_seed` | `InvalidSpec` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 877 | refusal | `passes/validate.py:374` | `validate_seed` | `InvalidSpec` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 878 | refusal | `passes/validate.py:385` | `validate_seed` | `InvalidSpec` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 879 | refusal | `passes/validate.py:390` | `validate_seed` | `InvalidSpec` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 880 | refusal | `passes/validate.py:393` | `validate_seed` | `InvalidSpec` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 881 | refusal | `passes/validate.py:395` | `validate_seed` | `InvalidSpec` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 882 | refusal | `passes/validate.py:399` | `validate_seed` | `InvalidSpec` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 883 | validator | `passes/validate.py:402` | `validate_profile` | `` | 2 | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 884 | refusal | `passes/validate.py:405` | `validate_profile` | `InvalidProfile` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 885 | validator | `passes/validate.py:408` | `check_preconditions` | `` | 2 | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 886 | refusal | `passes/validate.py:410` | `check_preconditions` | `UnsatisfiedPrecondition` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 887 | refusal | `passes/validate.py:412` | `check_preconditions` | `UnsatisfiedPrecondition` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 888 | refusal | `passes/validate.py:415` | `check_preconditions` | `UnsatisfiedPrecondition` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 889 | refusal | `passes/validate.py:417` | `check_preconditions` | `UnsatisfiedPrecondition` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 890 | refusal | `passes/validate.py:419` | `check_preconditions` | `UnsatisfiedPrecondition` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 891 | refusal | `passes/validate.py:423` | `check_preconditions` | `UnsatisfiedPrecondition` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 892 | refusal | `product/birth_closure.py:137` | `bound_schemas` | `UnsatisfiedPrecondition` | 2 (compiles phase-3 apparatus) | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 893 | validator | `product/birth_closure.py:203` | `check_target_binding` | `` | 2 (compiles phase-3 apparatus) | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 894 | refusal | `product/birth_closure.py:235` | `check_target_binding` | `TargetBindingMissing` | 2 (compiles phase-3 apparatus) | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 895 | refusal | `product/birth_closure.py:241` | `check_target_binding` | `TargetCapabilityInsufficient` | 2 (compiles phase-3 apparatus) | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 896 | refusal | `product/birth_closure.py:336` | `compile_birth_closure` | `BirthClosureRefused` | 2 (compiles phase-3 apparatus) | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 897 | refusal | `product/birth_closure.py:463` | `compile_birth_closure` | `_refused` | 2 (compiles phase-3 apparatus) | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 898 | refusal | `product/birth_closure.py:509` | `compile_birth_closure` | `_refused` | 2 (compiles phase-3 apparatus) | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 899 | refusal | `product/birth_closure.py:516` | `compile_birth_closure` | `_refused` | 2 (compiles phase-3 apparatus) | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 900 | refusal | `product/birth_closure.py:615` | `_fixture_ir_from` | `UnsatisfiedPrecondition` | 2 (compiles phase-3 apparatus) | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 901 | refusal | `product/birth_closure.py:635` | `write_birth_closure` | `OutputPathForbidden` | 2 (compiles phase-3 apparatus) | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 902 | refusal | `product/compiler.py:1232` | `_require_declaration_input` | `_missing_declaration_input` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 903 | refusal | `product/compiler.py:1241` | `_normalized` | `_missing_declaration_input` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 904 | refusal | `product/compiler.py:1723` | `_resolve_conformance_profiles` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 905 | refusal | `product/compiler.py:1728` | `_resolve_conformance_profiles` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 906 | refusal | `product/compiler.py:1739` | `_resolve_conformance_profiles` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 907 | refusal | `product/compiler.py:1744` | `_resolve_conformance_profiles` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 908 | refusal | `product/compiler.py:1759` | `_resolve_conformance_profiles` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 909 | refusal | `product/compiler.py:1772` | `_resolve_conformance_profiles` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 910 | refusal | `product/compiler.py:1781` | `_resolve_conformance_profiles` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 911 | refusal | `product/compiler.py:1786` | `_resolve_conformance_profiles` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 912 | refusal | `product/compiler.py:1798` | `_resolve_conformance_profiles` | `RevisionMismatch` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 913 | refusal | `product/compiler.py:1812` | `_resolve_conformance_profiles` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 914 | refusal | `product/compiler.py:1830` | `_resolve_conformance_profiles` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 915 | validator | `product/compiler.py:1837` | `_verify_canonical_catalog` | `` | 2/3 (re-verification of a recorded artifact) | 2/3 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 916 | refusal | `product/compiler.py:1841` | `_verify_canonical_catalog` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 917 | refusal | `product/compiler.py:1866` | `_verify_canonical_catalog` | `RevisionMismatch` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 918 | refusal | `product/compiler.py:1891` | `_applicable_catalogs` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 919 | refusal | `product/compiler.py:1919` | `_canonical_tree` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 920 | refusal | `product/compiler.py:1932` | `_canonical_blob` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 921 | refusal | `product/compiler.py:1970` | `generate_product_lock` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 922 | refusal | `product/compiler.py:1988` | `generate_product_lock` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 923 | refusal | `product/compiler.py:2003` | `generate_product_lock` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 924 | refusal | `product/compiler.py:2008` | `generate_product_lock` | `RevisionMismatch` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 925 | refusal | `product/compiler.py:2020` | `generate_product_lock.canonical_bytes` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 926 | refusal | `product/compiler.py:2039` | `generate_product_lock` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 927 | validator | `product/compiler.py:2084` | `verify_product_lock` | `` | 2/3 (re-verification of a recorded artifact) | 2/3 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 928 | refusal | `product/compiler.py:2900` | `implementation_authority` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 929 | validator | `product/compiler.py:3007` | `verify_implementation_build` | `` | 2/3 (re-verification of a recorded artifact) | 2/3 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 930 | refusal | `product/compiler.py:3017` | `verify_implementation_build` | `RevisionMismatch` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 931 | refusal | `product/compiler.py:3054` | `_verified_implementation` | `RevisionMismatch` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 932 | refusal | `product/compiler.py:3059` | `_verified_implementation` | `UnsatisfiedPrecondition` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 933 | refusal | `product/compiler.py:3073` | `_verified_implementation` | `StructuralValidationFailed` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 934 | refusal | `product/compiler.py:3112` | `_conformance_driver_seeds` | `UnresolvedReference` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 935 | refusal | `product/compiler.py:3398` | `compile_node` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 936 | validator | `product/compiler.py:3697` | `check_repo_contracts` | `` | 2 | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 937 | refusal | `product/compiler.py:3743` | `_node_distribution_plan` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 938 | refusal | `product/compiler.py:3746` | `_node_distribution_plan` | `InvalidRequest` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 939 | refusal | `product/compiler.py:3826` | `write_node_build` | `OutputPathForbidden` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 940 | validator | `product/compiler.py:3839` | `verify_node_build` | `` | 2/3 (re-verification of a recorded artifact) | 2/3 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 941 | refusal | `product/compiler.py:3848` | `verify_node_build` | `RevisionMismatch` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 942 | refusal | `product/compiler.py:3856` | `verify_node_build` | `RevisionMismatch` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 943 | refusal | `product/compiler.py:3863` | `verify_node_build` | `RevisionMismatch` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 944 | refusal | `product/compiler.py:3879` | `verify_node_build` | `RevisionMismatch` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 945 | refusal | `product/compiler.py:3887` | `verify_node_build` | `RevisionMismatch` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 946 | refusal | `product/compiler.py:3904` | `verify_node_build` | `RevisionMismatch` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 947 | refusal | `product/compiler.py:3911` | `verify_node_build` | `RevisionMismatch` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 948 | validator | `repo_contracts.py:157` | `check_compiled_documents` | `` | 2 | 2 | n/a (structural rule over a compiled or supplied document; emits no acceptance claim) | OK | compiler |
| 949 | refusal | `selfhost/reconcile.py:150` | `_resolved_product_build` | `UnsatisfiedPrecondition` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
| 950 | refusal | `selfhost/reconcile.py:176` | `_manifest_input` | `RevisionMismatch` | 2 | 2 | n/a (refusal of an unresolved, malformed or unsupported input; makes no claim) | OK | compiler |
