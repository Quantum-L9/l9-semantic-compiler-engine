# The prepared move to v3.63.0 (B01)

**Applied on 2026-12-25**, after `.github` #461 merged as `1a98aa83`. The result and its evidence are in
[ADR-0021](../../../adr/0021-authority-pin-v3.63.0-and-admitted-generated-behavior.md) and
[PIN-MOVE.md](../../../evidence/authority-pin-v3.63.0/PIN-MOVE.md). This is the record of the preparation.

| File | What it does |
|---|---|
| [pin_move.py](pin_move.py) | Moves the pins, replay pins, vendored catalogs, self-host lock and the tests' authority objects. Refuses a revision whose `semantics/` tree is not the signed `df4fd546` |
| [admitted_route.patch](admitted_route.patch) | Opens the three candidate mechanisms without a gate, with their tests. The gates stay for revisions the compiler does not pin |

## Apply

```bash
python pin_move.py --repo <checkout> --authority <.github git dir> --revision <merge commit of #461>
ruff format src tests
git apply admitted_route.patch
```

`--3way` does not work here: it wants the files as committed, and the script has just changed them.

## Rehearsed on 2026-12-25

In a scratch clone, against the signed head `de87d88b`. No branch holds the result.

| Check | Result |
|---|---|
| Advertising-Bot `package-build`, no gate | `advance_effect` generated, byte-identical to the gated build, no pending label |
| Two synthetic Nodes and the synthetic Dependency, no gate | generated |
| Advertising-Bot `birth-closure`, no gate, judged by l9-conformance (#38) | the verdict of the gated closure: 15 cases and 4 laws pass, 40 cases of ungenerated surfaces end in error |
| An enforcing schema, `compile --authority-root` | compiled |
| A provider that cannot do what its port requires | now blocks the product |
| Locks at v3.62.0 | 30 builds, 227 files, 0 differ |
| A lock at v3.62.0 whose `effective_revision` names another revision | refused, as at every earlier move. No product lock found in the workspace's checkouts does this |
| `ruff`, `mypy` | clean |
| Test modules, unchanged tests | 183 of 184 run: 6841 tests pass, 111 fail, 27 end in a collection or fixture error. All are in the 34 modules below. `test_scu_p2_computed_closure` was still running |

## What was left to do by hand, and is done

- Rewrite the comments above the pins, and add ADR-0021 and the evidence record, as
  [PIN-MOVE.md](../../../evidence/authority-pin-v3.62.0/PIN-MOVE.md) did.
- Move the v3.62.0 authority objects into the test module about v3.62.0, and add one about v3.63.0.
- Regenerate `CLAUDE.md`, `AGENTS.md` and the content-to-record specimen with their own commands.
- Update the tests that state the old situation. Each failure was read, and none shows a wrong result:

| Why it fails | Modules |
|---|---|
| Names the current pin, the replays or a catalog's bytes | `test_authority_pin_move_v3_47`, `_48`, `_55`, `_62`, `test_product`, `test_python_node`, `test_sce_br01_authority_activation`, `test_sce_gdr_01_baseline`, `test_mi_activation_lane_a`, `test_scu_a3_pattern_port_obligations`, `test_law_ir_solver_oracle` and `test_mi_activation_i1_local_sat` (through `law_ir_authority.py`) |
| A digest that carries the revision | `test_agent_instructions_claude`, `test_content_to_record_specimen`, `test_dependency_realization_seam`, `test_rehearse_product`, `test_scu_impl_ir_v2_candidate`, `test_scu_w2_rg02_dependency_selection`, `test_w2_rg03_distribution_plan` |
| Says that no behavior kind or `@2` binding is admitted | `test_behavior_pilot_c3`, `test_composition_root_consumer_lifecycle`, `test_named_target_binding`, `test_generated_behavior_closure`, `test_generated_behavior_dependency`, `test_generated_behavior_node`, `test_python_node`, `test_python_dependency_package`, `test_scu_a4_obligation_binding_satisfaction` |
| Compares a build without the gate to one with it; they are now equal | `test_topology_inputs_build` |
| Its fixture adds `json-schema-2020-12@2` to a catalog that now holds it | `test_json_schema_2_candidate`, `test_json_schema_2_bounds`, `test_structural_requirements` |
| The container's interpreter has no `pip`; fails on `main` too | `test_node_distribution`, one case of `test_rehearse_product` |
| Fixed in these files since the run | `test_ci_selection_guard`, `test_sce06_authority_convergence` |
