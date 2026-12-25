# The prepared move to v3.63.0 (B01)

**Nothing here is active.** It is applied only after `.github` #461 is merged and its admission evidence is
recorded. Until then the compiler's pin stays on v3.62.0.

| File | What it does |
|---|---|
| [pin_move.py](pin_move.py) | Moves the pins, replay pins, vendored catalogs, self-host lock and the tests' authority objects. Refuses a revision whose `semantics/` tree is not the signed `df4fd546` |
| [admitted_route.patch](admitted_route.patch) | Opens the three candidate mechanisms without a gate, with their tests. The gates stay for revisions the compiler does not pin |

## Apply

```bash
python pin_move.py --repo <checkout> --authority <.github git dir> --revision <merge commit of #461>
ruff format src tests
git apply --3way admitted_route.patch
```

## Rehearsed on 2026-12-25

In a scratch clone, against the signed head `de87d88b`. No branch holds the result.

| Check | Result |
|---|---|
| Advertising-Bot `package-build`, no gate | `advance_effect` generated, byte-identical to the gated build, no pending label |
| Two synthetic Nodes and the synthetic Dependency, no gate | generated |
| An enforcing schema, `compile --authority-root` | compiled |
| A provider that cannot do what its port requires | now blocks the product |
| Locks at v3.62.0 | 30 builds, 227 files, 0 differ |
| A lock at v3.62.0 whose `effective_revision` names another revision | refused, as at every earlier move. No product lock found in the workspace's checkouts does this |
| `ruff`, `mypy` | clean |
| All test modules | the run was not finished when this was written |

## Still to do by hand

- Rewrite the comments above the pins, and add ADR-0021 and the evidence record, as
  [PIN-MOVE.md](../../../evidence/authority-pin-v3.62.0/PIN-MOVE.md) did.
- Move the v3.62.0 authority objects into the test module about v3.62.0, and add one about v3.63.0.
- Regenerate `CLAUDE.md`, `AGENTS.md` and the content-to-record specimen with their own commands.
- Update the tests that state the old situation. Found so far, none of them a defect:
  - the current pin or the list of replays: `test_authority_pin_move_v3_47`, `_48`, `_55`, `_62`;
  - digests that carry the revision: `test_agent_instructions_claude`, `test_content_to_record_specimen`,
    `test_dependency_realization_seam`;
  - that no behavior kind is admitted, or that `@2` needs a gate: `test_behavior_pilot_c3`,
    `test_composition_root_consumer_lifecycle`, `test_named_target_binding`, `test_generated_behavior_closure`,
    `test_generated_behavior_dependency`.
