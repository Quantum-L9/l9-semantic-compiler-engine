# C-W3 — STATE-WITNESS lane report (CTO-COMPILER)

## Lane spec

Lane C-W3, campaign STATE-WITNESS, owner CTO-COMPILER. The following are reproduced
verbatim from the program lock.

Program objective:

> In passes/repository_projection.py, treat a projection_compilation mapping that declares no outputs and no target_bindings (for example State's status not_declared_in_this_slice) as a declared-absent projection with plan status not_declared and empty outputs and target_bindings, instead of raising the malformed refusal; keep every other malformed shape refused; add a witness test over the pinned specimen tests/specimens/l9-state-354a177/repository-spec.yaml.

Problem statement:

> Running repo-contracts over l9-state 354a177 (with the one-line calculus_ref overlay the compiler's tests use) exits 0 but reports projection status refused, "RepositorySpec projection_compilation outputs is not a list" (passes/repository_projection.py _outputs lines ~85-88, called from projection_plan ~155-158). State declares projection_compilation: {status: not_declared_in_this_slice} (repository-spec.yaml lines 363-364). No admitted RepositorySpec schema exists at Quantum-L9/.github 95015fcb (templates/semantic-authoring/repository-spec.yaml is a candidate scaffold), so nothing admitted requires an outputs list; the compiler mislabels a declared-absent projection as malformed.

TASK-001 objective:

> Read src/l9_semantic_compiler/passes/repository_projection.py, every caller of projection_plan, and tests/test_scu_w2_rg06_repository_projection.py first. In projection_plan, when the projection_compilation mapping has neither an outputs key nor a target_bindings key, return a plan with the same schema, calculus_ref as declared (or null), status not_declared, the declared status string under declared_status when present, and empty outputs and target_bindings; do not consult the gate for it. Keep raising the existing malformed refusal when outputs or target_bindings is present but of the wrong type, and when projection_compilation is not a mapping. Make the repo-contracts output report this plan unchanged. Create tests/test_witness_state_projection_not_declared.py: load tests/specimens/l9-state-354a177/repository-spec.yaml and assert projection_plan returns status not_declared with empty outputs and target_bindings and declared_status not_declared_in_this_slice; assert outputs: "x" (a string) still raises; assert a mapping with outputs: [] and target_bindings: [] behaves exactly as before. No change to existing tests, no skip, no xfail.

TASK-001 acceptance:

> The witness test passes, the existing projection tests pass unchanged, malformed shapes stay refused, and ruff and mypy are clean on the changed files.

## Result

Change:

- `src/l9_semantic_compiler/passes/repository_projection.py` — `projection_plan` now takes an
  early branch (lines 153-169): when `projection_compilation` is a mapping with neither an
  `outputs` key nor a `target_bindings` key, it returns a `not_declared` plan
  (`schema` `l9.semantic-compiler.repository-projection-plan/v1`, `calculus_ref` as declared or
  null, `status` `not_declared`, the declared status string under `declared_status` when present,
  and empty `outputs` and `target_bindings`) without consulting the pending-admission gate. A
  mapping with an `outputs` or `target_bindings` of the wrong type, and a non-mapping
  `projection_compilation`, still raise the existing malformed refusal.
- `tests/test_witness_state_projection_not_declared.py` — new witness test (4 tests) over the
  pinned specimen `tests/specimens/l9-state-354a177/repository-spec.yaml`.

Tests:

- `tests/test_witness_state_projection_not_declared.py` — new, 4 tests: a slice without
  `outputs`/`target_bindings` is `not_declared`; a not-declared slice does not consult the gate;
  `outputs: "x"` (a string) is still refused; an explicitly empty block behaves exactly as before.
- `tests/test_scu_w2_rg06_repository_projection.py` — existing, unchanged, 31 tests.

Validation commands (as recorded by TASK-001; exit status and counts):

| # | Command | Exit | Observed |
|---|---|---|---|
| 1 | `python -m pytest -q -p no:cacheprovider tests/test_witness_state_projection_not_declared.py` | 0 | `4 passed in 0.17s` |
| 2 | `python -m pytest -q -p no:cacheprovider tests/test_scu_w2_rg06_repository_projection.py` | 0 | `31 passed in 1.43s` |
| 3 | `ruff check --no-cache src/l9_semantic_compiler/passes/repository_projection.py tests/test_witness_state_projection_not_declared.py` | 0 | `All checks passed!` |
| 4 | `ruff format --check --no-cache src/l9_semantic_compiler/passes/repository_projection.py tests/test_witness_state_projection_not_declared.py` | 0 | `2 files already formatted` |
| 5 | `python -m mypy src/l9_semantic_compiler/passes/repository_projection.py` | 0 | `Success: no issues found in 1 source file` |
| 6 | `grep -q '^## Lane spec' docs/campaigns/state-witness/C-W3/REPORT.md` | 0 | (this lane report's own validation) |

## Witness

Pinned specimen: `tests/specimens/l9-state-354a177/repository-spec.yaml`, which declares at
lines 363-364:

```yaml
projection_compilation:
  status: not_declared_in_this_slice
```

Before (at lane base): `projection_plan` treated the block as malformed. It raised
`InvalidSpec("RepositorySpec projection_compilation outputs is not a list", diagnostics field
projection_compilation.outputs)`, so repo-contracts reported projection status `refused`.

After (this lane): `projection_plan` returns a declared-absent plan for the same specimen:

```json
{
  "schema": "l9.semantic-compiler.repository-projection-plan/v1",
  "calculus_ref": null,
  "status": "not_declared",
  "declared_status": "not_declared_in_this_slice",
  "outputs": [],
  "target_bindings": []
}
```

So repo-contracts now reports projection status `not_declared`, not `refused`, for the pinned
l9-state 354a177 specimen, and the declared status string is preserved.

## Non-goals

- W1 (`workflow.calculus_ref`) — an authority question; not addressed by this lane.
- W4 and W5 — Foundation-gated; not addressed by this lane.
- Merge — no merge, promotion or deployment; this lane only implements and reports within its
  declared paths and does not open onto `main`.
