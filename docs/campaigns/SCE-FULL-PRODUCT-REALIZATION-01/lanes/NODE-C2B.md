# NODE-C2B: placeholders, missing coverage, typed packages

Brief-SHA256: 8ed40d10ff949b91818c49fb9a07e21018254d03ee7a2c98bf40842a75d19a82

Decision record: the addendum of ADR-0039.

## Dispositions (AC-1)

| Finding | Disposition | Shown by |
| --- | --- | --- |
| SCE-1 | Fixed by #280 for every generated action. Left: an action bound to product code, whose validation the compiler cannot see, and a surface of a package or service, whose binding maps no request validation. The second needs a map in the binding; owner `Quantum-L9/.github` | #280 |
| SCE-4 | Fixed | `test_an_adapter_that_only_raises_leaves_its_action_open`, `test_a_bound_implementation_that_only_raises_is_a_blocker`, `test_only_raises_reads_the_structure_and_nothing_else`, `tests/test_realized_source.py` |
| CG-8 | A provided capability nothing reaches is classified and reported. The reported case itself stands only in `boundary.owns`, which no admitted rule relates to an operation: blocked, owner `Quantum-L9/.github` | `test_a_provided_capability_nothing_reaches_is_named`, `test_the_kinds_left_out_are_those_whose_binding_asks_for_no_interface_entry` |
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
- AC-6: no assertion is weakened. Expected file lists gain `py.typed`. The pinned state node closure moves in two
  values, `closure.json` and the node manifest; both trees were compared field by field, and only the marker entry
  and the digests of `pyproject.toml` and of the manifest differ.

## Audit of #285 (SCEF-M89)

- **F285-1, corrected.** The check refused code that can answer. It now refuses only what is certain, and
  `tests/test_realized_source.py` lists every way to supply an operation that keeps code accepted. The cost, on
  purpose: a stub that keeps a public attribute from its constructor is accepted when the operations of the port are
  not known.
- **F285-2, corrected.** A site has no interface entry and its bindings ask for none, so nothing is reported of it. The
  synthetic site was built with the source of the base `a9287feb` and of this branch: the report and every file are the
  same bytes. Sites get no `py.typed` either; nothing of this lane changes a site.

## Edits in product/compiler.py

Exactly four, assigned to this lane by the CTO (NODE-C2B-Q1, 2026-12-31):

1. `_node_distribution_plan` passes the lowered document through `declared.complete(...)`.
2. `implementation_residuals` adds `capabilities_without_operation` when there are any.
3. `residuals_summary` names them.
4. The node receipt's `python_compiled` counts `.py` files only.

## Request to Quantum-L9/.github

`boundary.owns` of the ProductTopology is `semantic_or_string_list`, and no rule relates an entry of it to an
operation. So a product can own something it never offers, and no compiler can say so without interpreting prose. The
request is for one relation that can be checked: either an entry of `boundary.owns` that is executable names a provided
`capability_ref`, or the schema says which entries are not executable. With it, a rule that each provided capability
is reached by an interface entry, or is stated as a gap, would let this compiler refuse what it only reports today.
A second request, from SCE-1: a map for the validation of a request in the bindings of packages and services, as
`action_request_contract` is one in the binding of a node.

## Found on the base

`test_cli_dependency_refusal_shape_is_frozen` fails on `a9287feb` without this change: since #278 the `detail` of a
realization blocker carries its reason, and that shape is frozen for `l9-repo-template`. Owner: lane CORE.
