# NODE-C2A: a generated action refuses a request its contract refuses

Brief-SHA256: 621dc61d2dfe8b7f037c2ffc8760ee9fd5e5bddf5591a2360c4e6f21c3c1e0de

Findings: SCE-1, and the missing annotation of `GENERATED_ADAPTERS`. Decision record: ADR-0039.

| | Criterion | Shown by |
| --- | --- | --- |
| AC-1 | An unknown field, an empty identifier and one that is too long are refused before the behavior runs and without an effect; a valid request succeeds | `test_a_request_its_contract_refuses_reaches_no_port`, `test_every_generated_handler_checks_its_request_first`; on the real Gate SDK `test_the_node_runs_on_the_real_gate_sdk` |
| AC-2 | The regression tests fail on main and pass here, on a synthetic node | the same tests, with `tests/synthetic_behavior_node.py` |
| AC-3 | A contract whose schema cannot be generated is refused, never passed silently | `test_a_request_contract_without_a_schema_refuses_the_node`, `test_an_undeclared_structure_file_is_not_read`, `test_the_lowering_never_writes_a_handler_without_its_schema` |
| AC-4 | The generated `http_service.py` passes the strict type check at the table | `test_the_adapter_table_passes_a_strict_type_check` |
| AC-5 | Every difference from the stored core attempt 3 and service attempt 5 is explained | there is none, see below |
| AC-6 | The repository's checks pass and no assertion is weakened | CI; one expected set of modules gains `request_contracts` |

## What was found

- **SCE-1 reproduces on main** at `4828e6a`. All five wrong requests of the first test are answered there.
- **`GENERATED_ADAPTERS` is already annotated on main**, since `8805bf1` (#272), when the table is empty. A
  filled table has a type mypy infers. Nothing was changed; a test now holds it. Without the annotation mypy
  reports `var-annotated` at that line, which is what was reported.
- **Core attempt 3 and service attempt 5 are byte for byte as stored**: 29 and 53 files, and both reports. Core
  and service have no Gate handler, so this change does not reach them.

- **No existing node is refused.** The code search of 2026-12-31 over the organization's default branches found
  no node with generated behavior outside this repository's fixtures. Branches and pull requests of other
  repositories are not in that search. What such a node has to add is in ADR-0039.

## Decided by the CTO (NODE-C2A-Q1, 2026-12-31)

- This lane makes two edits in `product/compiler.py`: `compile_node` passes the request schemas, and
  `_behavior_catalogs` pins the grammar for a binding that maps `action_request_contract`.
- A generated action whose request contract has no declared structure document is refused, not only reported.

## Not done here

- **`py.typed`.** The marker belongs beside the generated modules, in `passes/python_dependency.py`
  (`emit_python_dependency_package`) for packages and services and in `compile_node` for nodes, together with
  the package data of the generated `pyproject.toml`. It changes the output of every product, so it is
  reported to the CTO for the later part.
- **Bound actions.** Whether product code validates its request is not visible to the compiler.
