# SCE-FULL-PRODUCT-REALIZATION-01: STORES-C5B

Brief-SHA256: b15f9d9759c1fa68fca0b54ce58a54fdca0ffb59de635c27b885e0ec952c9f66

The compiler writes the module a conformance case calls, for every surface whose behavior reads the request only, and checks that
it is current. Finding: CG-7. Decision record: [ADR-0041](../../../adr/0041-generated-local-call-module.md).

## Spec (acceptance)

- AC-1: a synthetic product with at least three request-only surfaces passes the existing local-call path with the written module and
  no handwritten one.
- AC-2: an edited module, an outdated module and a surface that no longer exists are refused with the name; a second run writes the
  same bytes.
- AC-3: a surface with a context or a port is refused with its reason, and the others are still written.
- AC-4: a product that writes its own module keeps working unchanged, and its outputs keep their bytes.
- AC-5: a wrong answer of the behavior still fails its case through the written module.
- AC-6: existing tests pass, no refusal or assertion is weakened, and the decision is recorded in an ADR.

- AC-7 (CTO directive SCEF-M64, after the brief): the function returns `{"outcome": ..., "value": ...}`, not `value` alone. A test has
  two outcomes with the same value. The sentence in SHARED-FORMS-CENSUS.md that called the form determined is corrected.
- AC-8 (audit finding F284-1 and the auditor's notes, SCEF-M78): a malformed behavior contract, a malformed surface entry and a missing
  specification file are refused with exit 2, with and without `--check`.
- AC-9 (SCEF-M109, after #286): the build report does not call the block `local_call_module` unread, because the pass of this command
  interprets it. The test that keeps that list also follows a block name held in a constant. A `package_dir` that does not map names to
  directories is refused.

## Evidence

Run on 2026-12-31 with main `f5bd4e84` merged in (AC-4: before that merge, on `a9287feb`), with the l9-conformance runner at `6b7bd968` and `L9_CONFORMANCE_REQUIRED=1`, so its test was
not skipped. Synthetic products only.

| AC | Shown by |
| --- | --- |
| AC-1 | `test_the_cases_pass_through_the_written_module_alone`: three surfaces, and the handwritten call module of the fixture is deleted first |
| AC-2 | `test_an_edited_module_is_not_current_and_is_written_again` names the file. `test_an_outdated_module_names_what_it_lacks_and_what_is_gone` names both surfaces. `test_one_function_for_each_surface_and_the_same_bytes_again` |
| AC-3 | `test_a_surface_that_is_not_determined_is_named_and_the_others_are_written`: a port, a context, a contract that is not authoritative, and a surface without a contract |
| AC-4 | The closure of the fixture product that writes its own module: 33 files, the same bytes from the base compiler and from this one. `test_the_runner_judges_a_generated_dependency` and its counterpart with a wrong contract pass unchanged. |
| AC-5 | `test_a_wrong_answer_fails_its_case_through_the_written_module`, and the same with the real runner: the case of the one wrong contract fails and the others pass |
| AC-7 | The case `audit_unit.tells_two_outcomes_of_one_value_apart` passes in the table and in the real runner. `test_an_answer_that_hides_its_outcome_fails_where_two_outcomes_have_one_value`: the same case fails when the module always says one outcome. |
| AC-8 | The auditor's `test_a_contract_that_lacks_a_member_is_refused_and_named`, unedited, and `test_a_member_of_another_shape_is_refused_and_named`, `test_a_surface_entry_that_is_none_is_refused`, `test_a_section_of_another_shape_is_refused`, `test_a_specification_that_is_not_there_is_refused` |
| AC-9 | `test_every_block_the_passes_read_is_listed` fails without the new entry in `passes/unrealized.py`; five new cases of `test_a_section_of_another_shape_is_refused` |
| AC-6 | No existing test or refusal was changed. `product/**` is untouched. ADR-0041. |

**What it saves.** For three surfaces the file has 26 lines, of which the product writes none. In its place it writes one field with
two keys in RepositorySpec, whatever the number of surfaces, and the links in `local_call_surfaces` as before.

## Not done here

- `birth-closure` does not run the check, so an edited module is bound and called as it stands. That needs lines in
  `product/dependency_closure.py`, which this lane does not own.
- `port-realize` still ends in a traceback and exit 1 when a specification file is missing. It is left as it is here (SCEF-M78).
- The full suite was not run here.

ADR-0036 now says what counts as the second real product (SCEF-M59).
