# CORE-C3: what a build leaves open, and what a refused one still says

Brief-SHA256: 7f1ceb8f366d4c07a9bdcea3792c3c81af09cb9e0635ca6ce900f442d714a10e

Work package C3 of the semantic expression and compiler pack (Cursor-Governance#2477). Base: `a9287fe`.
The two new documents are decided in [ADR-0040](../../../adr/0040-partial-output-and-unrealized-declarations.md).

## Dispositions (AC-1)

| Finding | On the base | Now |
|---|---|---|
| RC-2 | The composition check refuses first and needs every contract: no product model, no list of the sound operations | **Fixed.** Still refused, exit 2. `partial/` holds the product model and every accepted operation, marked partial |
| SCE-2 | The code of a complete behavior is written only when the whole node is | **Fixed.** Each accepted behavior is in `partial/behavior/`, with what it waits for |
| CG-3 | `residual_obligations: total 0` beside unbound operations, unread sources and sections nobody interprets | **Fixed.** `unrealized_declarations`: five lists with coordinates, and a total only when each was computed |
| SCE-3 | An unknown that blocks `node_build` also blocks `implementation_build` | **Blocked.** The cause is `BUILD_STAGES` in `passes/implementation.py`, which belongs to NODE for now. Owner: the CTO (question of 2026-12-31) |

## Acceptance

- **AC-2** With the new modules but without their wiring, 20 of the 45 new tests fail on the base and 14 end in an
  error, because the base writes no partial output they could refuse. The 11 others test the new modules alone.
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
- **AC-6** ruff, mypy and the test modules that own the change pass. No existing test was changed.

## Decisions

1. **The whole lists stand in the report**, not in a new file, so no output directory of a sound product changes.
2. **`product-build` has no `unrealized_declarations`.** It runs no later pass, so most sources would be unread there.
3. **A partial output is not an ImplementationIR.** `implementation-build` already writes an unresolved one, and that stays.
