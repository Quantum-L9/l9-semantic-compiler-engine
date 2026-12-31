# CORE-C3: what a build leaves open, and what a refused one still says

Brief-SHA256: 7f1ceb8f366d4c07a9bdcea3792c3c81af09cb9e0635ca6ce900f442d714a10e

Work package C3 of the semantic expression and compiler pack (Cursor-Governance#2477). Base: `f5bd4e8`.
The two new documents are decided in [ADR-0040](../../../adr/0040-partial-output-and-unrealized-declarations.md).

## Dispositions (AC-1)

| Finding | On the base | Now |
|---|---|---|
| RC-2 | The composition check refuses first and needs every contract: no product model, no list of the sound operations | **Fixed.** Still refused, exit 2. `partial/` holds the product model and every accepted operation, marked partial |
| SCE-2 | The code of a complete behavior is written only when the whole node is | **Fixed.** Each accepted behavior is in `partial/behavior/`, with what it waits for |
| CG-3 | `residual_obligations: total 0` beside unbound operations, unread sources and sections nobody interprets | **Fixed.** `unrealized_declarations`: five lists with coordinates, and a total only when each was computed |
| SCE-3 | An unknown that blocks `node_build` also blocks `implementation_build` | **Fixed.** `implementation-build` asks only for its own stage and names what a later one refuses. `node-build` and `package-build` refuse as before (change in `passes/implementation.py` allowed by SCEF-M63) |

## Two regressions of #278, repaired here

Both were on main and in slow modules that lane CORE-C4 did not run.

1. `birth-closure` had the reason of a blocker in the `detail` of its refusal, and another order of the refusals. The birth
   factory keys on both, and `test_cli_dependency_refusal_shape_is_frozen` fixes them. They are what they were. The reasons
   go to standard error, what to correct first.
2. `node-build` of a product of another kind refused before it read the target catalogs, and
   `test_product_build_reads_exactly_the_recorded_closure` records those reads. The kind is now judged after them, with the
   same message.

## Acceptance

- **AC-2** With the new modules but without their wiring, 20 of the 45 new tests fail on the base and 14 end in an
  error, because the base writes no partial output they could refuse. The 11 others test the new modules alone.
  For SCE-3, `test_an_unknown_of_node_build_leaves_the_analysis_available` is refused on the base.
- **AC-3** `test_one_refused_contract_leaves_the_model_and_the_accepted_operations`, for `product-build` and
  `package-build`, and `test_a_core_with_one_refused_contract_leaves_the_others`.
- **AC-4** Tests give a partial output to `product-build`, `package-build` and `birth-closure` as a consumed package, in
  three ways, and to the readers of a finished package, node and ImplementationIR. Each refuses with
  `build_is_partial`. The partial product model is not lowered. A reader outside this compiler, such as l9-conformance
  or the birth factory, finds no file with a name or schema it reads; that was tested on names and schemas, not by
  running those readers.
- **AC-5** Changed by the CTO (SCEF-M49). Eight products were built on the base and on the branch: this repository's own
  and seven synthetic ones (services, one with a composition and one with an unbound port, dependencies, nodes), 30
  command runs. Exit code, status, every file and the rest of the report are the same; `unrealized_declarations` is
  the one new key. The replay of Engagement-Bot core attempt 3 and service attempt 5 is **postponed by the operator,
  NOT RUN**.
- **AC-6** No existing test was changed. ruff and mypy pass. All 204 of 221 test modules that read refusals, reports,
  receipts or the command line pass, the slow ones included: 7,682 passed, 32 skipped, 1 expected failure. Not in that
  run, 17 modules:
  - `tests/audit/test_audit_126_candidate_basis.py`
  - `tests/audit/test_audit_92_runtime_shape.py`
  - `tests/scu_2026_12_audit/test_audit_112_a0_census_citations.py`
  - `tests/scu_2026_12_audit/test_audit_120_a4_contrary_identifier_values.py`
  - `tests/scu_2026_12_audit/test_audit_120_a4_unknown_declaration.py`
  - `tests/scu_2026_12_audit/test_audit_135_self_projection_digest.py`
  - `tests/test_authority_pin_move_v3_67.py`
  - `tests/test_conformance_ir.py`
  - `tests/test_core.py`
  - `tests/test_guards.py`
  - `tests/test_mic_d_enf_stage_enforcement.py`
  - `tests/test_port_obligation_ir_conformance.py`
  - `tests/test_python_dependency_package_install.py`
  - `tests/test_python_node_lint.py`
  - `tests/test_repo_test_fast_insertion_only.py`
  - `tests/test_schema_coordinate_mutations.py`
  - `tests/test_schema_selection_soundness.py`

## Audit of `2a69b09`

| Finding | Correction |
|---|---|
| F286-1: `deployment` of the RepositorySpec was reported as unread | It is listed. `test_every_block_the_passes_read_is_listed` compares both lists with the blocks the source of the passes reads, so the next missing one fails there |
| F286-2: what stands in the place of a partial output replaced the answer of the build | The build's answer comes first, for a sound and a refused build. The obstacle is left as it is and named under `partial_obstacle`; no link is followed. A listing that is not this compiler's is no longer deleted |

The sentence of ADR-0040 on `implementation-build` with an open obligation is corrected. The run of 204 modules above was
at `84e09e0`. After this correction the modules that own the changed code were run again; the pull request names them.

## Decisions

1. **The whole lists stand in the report**, not in a new file, so no output directory of a sound product changes.
2. **`product-build` has no `unrealized_declarations`.** It runs no later pass, so most sources would be unread there.
3. **A partial output is not an ImplementationIR.** `implementation-build` already writes an unresolved one, and that stays.
