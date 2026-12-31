# SCE-FULL-PRODUCT-REALIZATION-01: STORES-C7B1

Brief-SHA256: f3c75ba4a393fbf1b07e754bbf1f503a04c9cc2ee3beaf17e24f4eef80c6d384

A build that consumes other products refuses the three wrong compositions of COMPOSITION-CENSUS.md, section 5, at the first stage that is
given the packages. Decision record: [ADR-0042](../../../adr/0042-products-that-do-not-compose-together.md).

## Spec (acceptance)

- AC-1: for each of the three defects, a test that fails on main and passes on the branch, with the names in the message.
- AC-1b (SCEF-M78): two consumed products under one distribution name are refused in the same way, and ADR-0042 holds the request to
  Quantum-L9/.github for a field that says which provider a dependency means.
- AC-1c (audit findings F287-1 and F287-2, SCEF-M96): a composition of any surface of a contract names its product; a malformed list is
  refused and no crash; all entries that require one capability are judged together. The `consumed_packages` record keeps its bytes.
- AC-1d (audit finding F287-3, SCEF-M100): the report made from the records of an accepted build is the same in every process,
  and what those records leave open is refused. Records that no build accepted are not judged by it.
- AC-1e (SCEF-M113, after #286): every report of a build that asks for the providers gets the package directories, so a sound build is not
  refused in its own report.
- AC-2: the order in which packages are given changes neither the verdict nor the bytes of any output. Tested for each defect.
- AC-3: controls stay accepted, with unchanged bytes: chains of three and six, a shared dependency at one version, two products that
  provide different contracts.
- AC-4: ADR-0025 point 3 holds: a missing direct package is still reported and not refused.
- AC-5: the census rows and the observation script say what is true after the change.
- AC-6: existing tests pass, slow modules that this change touches included, and no refusal or assertion is weakened. Frozen shapes of
  command output keep their form.

## Evidence

Run on 2026-12-31 on base `f5bd4e84`. Tests are in `tests/test_recursive_composition.py`. Synthetic products only.

| AC | Shown by |
| --- | --- |
| AC-1 | `test_two_products_that_provide_one_contract_are_refused`, `test_two_packages_with_one_import_name_are_refused`, `test_two_builds_of_a_shared_package_are_refused` (four cases). With the compiler of main all six fail |
| AC-1b | `test_two_packages_with_one_distribution_name_are_refused`: accepted by the compiler of main, refused here |
| AC-1c | The auditor's `test_a_composition_of_either_surface_of_a_contract_says_which_is_meant` and `test_a_malformed_contract_list_is_refused_and_not_a_crash`, unedited. `test_a_composition_of_one_contract_leaves_the_other_one_open`: with two entries the product was accepted before |
| AC-1d | The auditor's `test_the_report_made_from_records_is_the_same_in_another_process`, unedited, and `test_what_records_leave_open_the_packages_decide_and_nothing_guesses` in `tests/test_consumed_packages.py` |
| AC-1e | `test_every_report_of_an_accepted_build_reads_what_the_packages_offer`: a whole `package-build` with `unrealized_declarations`. On the merge of `faf6f01b` it is refused without the changed call |
| AC-2 | Each of them runs `product-build`, `package-build` and `birth-closure` with every order of the packages and compares the whole reports. Accepted builds: `test_the_order_of_the_packages_changes_no_byte`, `test_a_composition_says_which_of_two_providers_is_meant` |
| AC-3 | Packages and closures of the chain of three, the chain of six and the shared dependency: 126 files, the same bytes from the compiler of main and from this one; again after main `6d608715` was merged in, and after `faf6f01b`: 145 files each time. The branches of the shared dependency provide different contracts |
| AC-4 | `test_a_missing_direct_package_is_reported_and_not_assumed` is unchanged and passes |
| AC-5 | COMPOSITION-CENSUS.md, sections 4 and 5 (the others belong to lane NODE-C7B2, SCEF-M74). `composition_observations.py` prints OBS-4 to OBS-6; the defects are tests now |
| AC-6 | The modules `test_recursive_composition`, `test_composed_closure`, `test_consumed_packages`, `test_composed_service`, `test_service_closure`, `test_decided_guard_packages`, `test_adapter_composition`, `test_dependency_closure` and the composed cases of `test_dependency_closure_runner` with l9-conformance `6b7bd968` pass. The full suite was not run here |

## To know

- **One existing fixture changed.** The accepted half of `test_what_a_consumed_package_needs_must_be_consumed_too`
  (`tests/test_composed_closure.py`) consumed two products that provide one contract, which is defect 1. The middle product now offers it
  under a capability of its own. Every assertion is as it was.
- **`birth-closure` says it earlier.** Two builds of a shared package were refused by the closure and are now refused by the product build
  inside it. The report keeps the refusals of the closure in their form and adds `problem`, `product_ref` and `builds`.
- **Lines in `cli.py`** (allowed by SCEF-M100): `_composition` takes the given package directories and hands them to
  `required_capabilities`; its three callers pass `args.consumed_package`. The call in `_unrealized` passes it too (SCEF-M113), and nothing
  for a command without the argument. These are the only two calls of the function in `src/`.
- **Decided by the closure alone:** a disagreement below a package that is not given.
- **The row of ADR-0042 in `docs/adr/README.md` stands between 0036 and 0037**, where no open pull request inserts. It is to be sorted
  after those have merged.
