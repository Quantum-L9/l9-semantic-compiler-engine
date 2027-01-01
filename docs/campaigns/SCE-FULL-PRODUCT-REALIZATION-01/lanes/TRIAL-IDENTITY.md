# TRIAL-IDENTITY: the compiler names its own source, and a refused build says what it leaves open

Brief-SHA256: e14fe2d0db5be12a300afdee0e13698934be14deb951464d26eea4de3c1dae44

Two findings of the trial run of 2026-12-31. The decision on the first is [ADR-0045](../../../adr/0045-the-source-of-the-compiler.md).
The second completes [ADR-0040](../../../adr/0040-partial-output-and-unrealized-declarations.md), point 5.

## Spec (acceptance)

- AC-1: a table of the places where `package-build`, `implementation-build`, `node-build` and `birth-closure` refuse after the product
  model, each with a test, or with the reason why it reports no declarations. A list nobody computed says so and is never printed empty.
- AC-2: equal source gives an equal digest from another folder, as an installed wheel and from a checkout. One changed byte in code or
  packaged data gives another. Caches and compiled files do not count.
- AC-3: a stage record of a compiler with the same version and other source is refused by name, and nothing is written.
- AC-4: the written files of every command keep their bytes. Frozen printed shapes are extended only by the new key, and each is named.
- AC-5: what the digest costs each command is measured and stated.
- AC-6: each new check fails its test when it is taken out. Existing tests pass, and no assertion is weakened.

## AC-1: where a build refuses

Tests are in `tests/test_refused_declarations.py`. "Three lists" are `unbound_operations`, `open_obligations` and `provider_gaps`: only the
ImplementationIR names them, so before it they say that they were not computed. `unread_sources` always says so in a refusal, because the
command stopped before every pass ran. Without all five lists there is no `total`.

| The command refuses because | Before | Now | Test |
| --- | --- | --- | --- |
| a composition stands beside a refused behavior contract (package, implementation) | nothing | reported, three lists not computed | `test_a_composition_over_a_refused_contract` |
| a composition is refused itself (package, implementation) | nothing | every list not computed: no product model is ever made | `test_a_composition_that_is_refused_itself` |
| a behavior contract is refused, no composition (package) | reported | unchanged | `test_a_refused_contract_without_a_composition` |
| the target binding does not apply (package, implementation, node) | nothing | reported, three lists not computed | `test_a_target_binding_that_does_not_apply` |
| an unknown blocks the stage (package, implementation, node) | nothing | reported, three lists not computed | `test_an_unknown_that_blocks_every_build` |
| an adapter is open (package) | reported | unchanged | `test_a_package_with_an_open_adapter_still_names_what_is_open` |
| a behavior contract or a composition is refused under `--pending-admission-gate` (package, implementation, node) | nothing | unchanged: the contracts are judged under a schema the lock does not bind, so no model is made over them | `test_a_refusal_under_a_pending_gate_says_nothing_of_declarations` |
| an input file is missing (implementation) | nothing | unchanged. The command goes on with an empty, unresolved model and refuses afterwards. No declaration was judged, and `tests/test_sce_gdr_e1_missing_input.py` asserts the whole document | that module |
| anything before the product model, a consumed package that does not fit included | nothing | unchanged: there is nothing to name | `test_a_refusal_before_the_product_model_says_nothing_of_declarations` |
| `node-build --birth-ready` is refused | nothing | unchanged: its own reader judges what it prints | `test_a_refused_claim_of_birth_readiness_prints_what_it_did` |
| `birth-closure` refuses | nothing | unchanged: the refusal has a frozen shape for the birth factory, and the report of a closure that succeeds never had the key | `test_birth_closure_has_no_such_report_sound_or_refused` |

`product-build` is not one of the four. Its report never had the key.

**What stays hidden.** An operation that a declared port realization already shows as unavailable is not named in a refusal from before the
ImplementationIR: `passes/unrealized.py` computes a list whole or not at all. That file is outside the paths of this lane.

## Evidence

2027-01-01, on main `003c6d3a`. Python 3.12.14, four cores. Synthetic products only.

| AC | Shown by |
| --- | --- |
| AC-1 | The table. With the `cli.py` of main nine of the first sixteen tests fail; the other seven hold what is unchanged |
| AC-2 | `tests/test_compiler_source.py`: `test_another_folder_gives_the_same_digest`, `test_an_installed_wheel_gives_the_digest_of_the_checkout` (a wheel is built and both file lists are compared), `test_one_changed_byte_gives_another_digest` for `.py`, `.yaml`, `.json` and `.txt`, `test_a_new_a_missing_and_a_renamed_file_give_another_digest`, `test_caches_and_compiled_files_do_not_count` |
| AC-3 | `test_a_record_of_another_working_copy_is_refused_by_name`: a copy of the compiler with one more comment, run by its own interpreter. `differs_in` holds `compiler_source` alone, no output appears and the store is unchanged. `test_a_record_from_before_the_digest_is_refused_by_name`; `test_a_projection_compile_makes_the_stages_of_another_working_copy_again` |
| AC-4 | `test_only_the_printed_report_names_the_compiler`: five commands by both compilers. And main's compiler against this one in 22 builds, sound and refused, of a dependency, a dependency that composes, a service, a node and a product with a refused contract: 252 files, the same bytes; the same exit codes; the same reports but for `compiler_source` and, in a refusal, `unrealized_declarations` |
| AC-5 | The digest is over 149 files, 3.0 MB. Median 20 ms, at most 30 ms, in 15 fresh processes. Starting the command line takes 367 ms before any work. It is taken once in a process, by the commands that print it or open a stage store, and by no other |
| AC-6 | 21 changes, each taking one check out: every one fails a test. ruff and mypy pass |

**Printed shapes that got the key `compiler_source`:** the report of a build that succeeds or stays unresolved, for `product-build`,
`implementation-build`, `node-build` (without `--birth-ready`), `package-build` and `birth-closure`; and the refusals of the AC-1 table that
have `unrealized_declarations`. l9-repo-template (`5045fec`) reads `status`, `typed_failure`, `message` and `diagnostics` of a refusal and
no other key (`scripts/birth-runner/product_resolution.py`). `test_cli_dependency_refusal_shape_is_frozen` is unchanged. `differs_in` of a stale
predecessor can have the new entry `compiler_source`.

## From the audit of #295

- **F295-1.** `node-build` that stays unresolved printed `unrealized_declarations` without `compiler_source`. It names the compiler now, but not
  under `--birth-ready`.
- **A damaged installation.** A link in the package that leads nowhere ended the digest in a traceback, after the files were written. The
  five commands that name the compiler now take the digest first and refuse with the name of the file. They touch nothing then, so the
  output of an earlier run stays. `--version` says the same and ends with 2. Tests: `tests/test_damaged_installation.py`.

## To know

- **The record of a stage has one more field**, `compiler_source`. The receipt inside it has the shape it had.
- **One existing assertion was extended by the new key.** `test_the_commands_report_the_provider_result_only_under_the_gate` in
  `tests/test_topology_inputs_build.py` lists every key that `product-build` may print without a gate. The list got `compiler_source` and is
  as strict as before. The full suite found it. No other existing assertion was changed: in `tests/test_consumed_relation.py` the damage of a catalog became a function that two tests use.
- **Also here**, by the coordinator's word: the serial comparison in [TEST-PARALLEL](TEST-PARALLEL.md), `pytest-xdist` in
  `docs/DEPENDENCY-LOCK.md`, the exception of `node-build` in [STORES-RELATION](STORES-RELATION.md) with its test, and the row of the relation
  in [ADR-0023](../../../adr/0023-compiled-packages-as-inputs.md).
