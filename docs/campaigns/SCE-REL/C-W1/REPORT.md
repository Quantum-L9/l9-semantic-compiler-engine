# SCE-REL C-W1: `workflow.calculus_ref` optional, resolved when declared

Spec: [`docs/campaigns/SCE-REL/C-W1.spec.md`](../C-W1.spec.md) (Brief-SHA256 `a2246998…0e843`; the
body after line 1 hashes to that value).
Basis: the operator ruling on witness finding W1 ("Compiler over-reaches"), revived by master
ruling MR13 and decision SCEREL-D4. Recorded in
[`authority/admitted/semantic-compiler-foundation/README.md`](../../../../authority/admitted/semantic-compiler-foundation/README.md).

## What changed

| Target | Change |
|---|---|
| 1 | `calculus_ref` removed from `properties.workflow.required` in the bundle schema and the packaged copy, and nothing else. Both copies are byte-identical, sha256 `16c7e59d…f1dd`, and the new value is bound in `passes/validate.py` `_WORKFLOW_SPEC_SCHEMA_SHA256`. |
| 2 | An absent `calculus_ref` passes Stage 1. `compile_product` reports it in `workflow-spec.ir.yaml` as `calculus_ref: {status: not_declared, value: null}`. The value is never filled in. |
| 3 | A declared `l9.workflow-calculus/global@1` keeps the prior IR shape. Its product-build output is byte-identical to the origin/main wheel (see the wheel proof below). |
| 4 | A declared value other than the packaged calculus `artifact_id` is refused with `INVALID_SPEC` (field `workflow.calculus_ref`, rule `calculus_ref_must_resolve`). A blank value is refused under `blank_or_omitted_values_must_not_be_silently_defaulted`. |
| 5 | `resources/workflow_calculus.yaml` is a byte-exact copy of the bundle's `semantics/workflow_calculus.yaml` (sha256 `a0094d1b…a0c6`). It is bound by digest and loaded with `importlib.resources` (`passes/validate.py` `workflow_calculus()`). The module has no `parents[` and no `__file__`. Existing package-data (`resources/*.yaml`) already ships it, so `pyproject.toml` is unchanged. |
| 7 | `tests/test_workflow_spec_seed_schema.py`: each case that asserted the retired requirement now asserts the new contract (omitted passes, global@1 resolves, unknown is refused under `calculus_ref_must_resolve`, packaged calculus matches the bundle byte-for-byte, no source-tree walk). The blank-refusal, section, nested and non-mutation cases are unchanged. `tests/test_witness_state_unmodified.py` is new and registered in `repo-test-fast` in its own commit. The docstring of `tests/workflow_calculus_overlay.py` no longer claims that the specimens refuse. |

Decision recorded: the brief's one `## Unreleased` CHANGELOG entry is **not** made.
`tests/test_release_identity.py::test_newest_changelog_release_heading_is_the_package_version`
refuses an Unreleased section above the `## 0.19.0` heading. This was raised to the CTO as
CW1-2. Recommendation: the v0.20.0 DELTA inventory owner records C-W1.

## Wheel proof (target 8)

Run at commit `e65c8d9` on Python 3.13.18. `$W` is a scratch directory outside the checkout, and
`$A` is the `.git` directory of a non-shallow Quantum-L9/.github checkout. The authority revision is
the compiler's pin on this base, `95015fcb…`. AUTHORITY-REPIN moves that pin to `575ed15e`. On this
base, `575ed15e` is refused with `REVISION_MISMATCH` as expected. The proof is re-run at
`575ed15e` after the repin branch is merged in, and that rerun is recorded below.

```text
$ pip wheel --no-deps --no-build-isolation -w $W/dist .
  l9_semantic_compiler-0.19.0-py3-none-any.whl  sha256 31fe425e563cfb363e1d53495dbc1f8c1c000c89e9b2cc28b03e659a167038f8
  contains l9_semantic_compiler/resources/workflow_calculus.yaml, .../workflow_spec.schema.yaml
$ python3 -m venv $W/venv && $W/venv/bin/pip install $W/dist/*.whl
$ cd $W && $W/venv/bin/python -c "import l9_semantic_compiler; print(l9_semantic_compiler.__file__)"
  $W/venv/lib/python3.13/site-packages/l9_semantic_compiler/__init__.py
  installed resources: workflow_calculus.yaml a0094d1b…a0c6, workflow_spec.schema.yaml 16c7e59d…f1dd

# subject = a copy of tests/specimens/l9-state (declares calculus_ref: l9.workflow-calculus/global@1)
$ $W/venv/bin/python -m l9_semantic_compiler product-lock --topology subject/product-topology.yaml \
    --repository-spec subject/repository-spec.yaml --workflow-spec subject/workflow-spec.yaml \
    --authority-root $A --authority-revision 95015fcb19fa5125073d38b1f706088676853598 \
    --output subject/semantics.lock.yaml
  status: generated   (exit 0)

$ $W/venv/bin/python -m l9_semantic_compiler product-build --output-dir out ... \
    --workflow-spec subject/workflow-spec.yaml --authority-lock subject/semantics.lock.yaml --authority-root $A
  files: 4 IR/manifest files; resolved: false; unresolved: [resolved_manifest_gate:repository_structure_realized]  (exit 2)
  # The same command from a wheel built from origin/main cedf9d6 gives identical stdout and
  # byte-identical files (product-manifest 7a217350…, product-topology.ir c97035a5…,
  # repository-spec.ir 0ca5a76e…, workflow-spec.ir b22bfb94…). Exit 2 is this specimen's existing
  # unrealized-structure gate, unchanged.

# the same build with the WorkflowSpec edited:
  calculus_ref removed     -> same 4 files; workflow-spec.ir.yaml: calculus_ref: {status: not_declared, value: null}
  calculus_ref: l9.workflow-calculus/unknown@1
                           -> status: refused, typed_failure: l9.semantic-compiler.error/INVALID_SPEC,
                              field: workflow.calculus_ref, rule: calculus_ref_must_resolve
  calculus_ref: ""         -> refused INVALID_SPEC, field workflow.calculus_ref,
                              rule blank_or_omitted_values_must_not_be_silently_defaulted
```

## Validation

- Targeted run: 312 passed. Modules: `tests/test_workflow_spec_seed_schema.py`, `test_witness_state_unmodified.py`,
  `test_product.py`, `test_rehearse_product.py`, `test_seeds.py`, `test_ci_selection_guard.py`,
  `test_repo_test_fast_insertion_only.py`, `test_harness_data_files.py`,
  `test_content_to_record_specimen.py`, `test_selfhost.py`, `test_compile.py`, `test_failures.py`,
  `test_packaging.py`.
- `make repo-check`: ruff check, ruff format --check and mypy are clean at `cac9b61`. The first run
  flagged one line that needed formatting, fixed in `cac9b61`.
- `make repo-test-fast`: 2112 passed, 3 skipped, 1 xfailed (844 s).
- Full suite: NOT RUN (gate). CI's result is reported on the PR.
