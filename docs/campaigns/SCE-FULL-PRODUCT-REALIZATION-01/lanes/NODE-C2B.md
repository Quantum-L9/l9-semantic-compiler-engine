# NODE-C2B: placeholders, missing coverage, typed packages

Brief-SHA256: 8ed40d10ff949b91818c49fb9a07e21018254d03ee7a2c98bf40842a75d19a82

Decision record: the addendum of ADR-0039.

## Dispositions (AC-1)

| Finding | Disposition | Shown by |
| --- | --- | --- |
| SCE-1 | Fixed by #280 for every generated action. Left: an action bound to product code, whose validation the compiler cannot see, and a surface of a package or service, whose binding maps no request validation. The second needs a map in the binding; owner `Quantum-L9/.github` | #280 |
| SCE-4 | Fixed | `test_an_adapter_that_only_raises_leaves_its_action_open`, `test_a_bound_implementation_that_only_raises_is_a_blocker`, `test_only_raises_reads_the_structure_and_nothing_else` |
| CG-8 | A provided capability nothing reaches is classified and reported. The reported case itself stands only in `boundary.owns`, which no admitted rule relates to an operation: blocked, owner `Quantum-L9/.github` | `test_a_provided_capability_nothing_reaches_is_named` |
| `py.typed` | Fixed for nodes, packages and services | `test_an_installed_package_is_typed_for_its_consumer`, `test_built_wheel_contains_exactly_the_planned_packages_and_modules` |

## Criteria

- AC-2: the tests above fail on the base `a9287feb` and pass here, on synthetic input.
- AC-3: accepted as before: the working adapters of every fixture, a port the product declares to have no provider
  (`test_a_port_the_product_declares_unavailable_is_built_as_before`), and an adapter with one operation that raises
  (`test_one_operation_that_raises_does_not_unmake_an_adapter`).
- AC-4: mypy reads the wheel in a real environment without an ignore, and reports the missing marker once it is
  deleted.
- AC-5, as changed by the CTO (SCEF-M50): base against branch on this repository's own synthetic nodes, state
  specimen, package and services. What changes:
  - `src/<package>/py.typed` is new;
  - `pyproject.toml` gains `[tool.setuptools.package-data]`;
  - `evidence/artifact-manifest.yaml` and `evidence/compilation-receipt.yaml` list or digest these two;
  - in the service that consumes a package, the headers of four modules and one docstring name the new digest of that
    package or of the ImplementationIR it is pinned in.

  Nothing else differs.
- The replay of the frozen witnesses is postponed by the operator to a later witness lane and is not claimed as met.
  One local replay had run before that directive was read. It is no evidence here and is not repeated.
- AC-6: no assertion is weakened. Expected file lists gain `py.typed`.

## Found on the base

`test_cli_dependency_refusal_shape_is_frozen` fails on `a9287feb` without this change: since #278 the `detail` of a
realization blocker carries its reason, and that shape is frozen for `l9-repo-template`. Owner: lane CORE.
