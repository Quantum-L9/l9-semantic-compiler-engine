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
refuses an Unreleased section above the `## 0.19.0` heading. The CTO answered CW1-2 with option A:
no CHANGELOG change in this lane, and the entry goes into the v0.20.0 release notes through REL20.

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

### Re-run at the repinned revision `575ed15e` (after merging AUTHORITY-REPIN #153 @ `61dc1ac`)

This run is at merge commit `2bba42c`, with the same setup and commands as above and
`--authority-revision 575ed15e534530ae9f94af3b50fbdd37a12535dc`. The wheel sha256 is
`c680bf39d81b358fe0fa7476f3b45d124d5709859a0f1c9c25eaafc7f7e395d0`, installed in a clean venv
outside the checkout.

```text
product-lock                 -> status: generated, effective_revision Quantum-L9/.github@575ed15e…  (exit 0)
product-build (global@1)     -> 4 files; resolved: false; unresolved: [resolved_manifest_gate:repository_structure_realized] (exit 2)
                                byte-identical to a wheel built from the base 61dc1ac: identical stdout,
                                product-manifest 4f2e7afb…, product-topology.ir c97035a5…,
                                repository-spec.ir 0ca5a76e…, workflow-spec.ir b22bfb94…
calculus_ref removed         -> same 4 files; workflow-spec.ir.yaml calculus_ref: {status: not_declared, value: null}
                                (the base wheel refuses this same input: INVALID_SPEC, field workflow.calculus_ref,
                                rule required, which is witness finding W1)
calculus_ref unknown@1       -> refused INVALID_SPEC, rule calculus_ref_must_resolve
calculus_ref ""              -> refused INVALID_SPEC, rule blank_or_omitted_values_must_not_be_silently_defaulted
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
- After merging #153 (`2bba42c`), 15 modules: the 13 above plus `test_authority_pin_move_v3_48.py`
  and `test_release_identity.py`. Result: 332 passed, 1 skipped, 1 failed. The failure is
  `test_release_identity.py::test_claimed_authority_revision_is_the_compiler_canonical_revision`,
  **inherited from the base**: it fails identically on #153's head `61dc1ac` (the v0.19.0 release
  claim still names 95015fcb). It belongs to the REL20 lanes, and the CTO named it out of this
  lane's scope (GATE CW1-3).
- Full suite: NOT RUN (gate). CI's result is reported on the PR.

## r4 adoption (CTO ASSIGN CW1-R): re-verified by the adopting builder

The adopting builder re-ran everything above and treated the prior records as input only.

### Merge of origin/main

`origin/main` @ `83abeea` (#151 and DEPLOCK #155) merged into the branch at `222677e` (no
rebase). The `Repo.mk` repo-test-fast conflict keeps both lines in sorted order:
`tests/test_witness_state_projection_not_declared.py`, then
`tests/test_witness_state_unmodified.py`. Merge commit `222677e` recorded the conflict markers, and
`187deec` removes them.

The branch carries #153's repin head `61dc1ac`. #153 is closed. Its successor #154
(`claude/sce-rel-authority-repin-r2` @ `83a66278`) descends from `61dc1ac`, so merging main after
#154 lands brings in only #154's two later commits (`f40e0dd`, `83a6627`).

### Re-verified source facts (at `187deec`)

- Bundle and packaged `workflow_spec.schema.yaml` are byte-identical (`cmp`). sha256 is
  `16c7e59d6230ce29660c2c4974fa2f1fe9f47bfc62ce3ccccd72b18f1d67f1dd`, equal to
  `_WORKFLOW_SPEC_SCHEMA_SHA256`.
- Bundle and packaged `workflow_calculus.yaml` are byte-identical (`cmp`). sha256 is
  `a0094d1bb0242dc7b24ebe332bd18a813ba9953012e70890f618f9009690a0c6`, equal to
  `_WORKFLOW_CALCULUS_SHA256`.
- `passes/validate.py` and `product/compiler.py` contain no `parents[` path walk. The calculus is
  loaded through `importlib.resources`.

### Targeted tests (at `187deec`)

`tests/test_workflow_spec_seed_schema.py`, `tests/test_witness_state_unmodified.py`,
`tests/test_witness_state_projection_not_declared.py`, `tests/test_product.py` and
`tests/test_rehearse_product.py`: **218 passed** (76 s).

### Wheel proof (at `187deec`, Python 3.13.18)

The wheel was built from the checkout with `pip wheel --no-deps --no-build-isolation`:
`l9_semantic_compiler-0.19.0-py3-none-any.whl`, sha256 `a271b875…befe45`. It contains
`resources/workflow_calculus.yaml` and `resources/workflow_spec.schema.yaml`. It was installed into
a clean venv in a scratch directory outside the checkout, and every command below ran there from
the installed package (`python -m l9_semantic_compiler`). The installed resources hash to
`a0094d1b…a0c6` and `16c7e59d…f1dd`.

The subject is a copy of `tests/specimens/l9-state`, which declares
`calculus_ref: l9.workflow-calculus/global@1`. The authority root is a non-shallow
Quantum-L9/.github checkout.

```text
product-lock --authority-revision 575ed15e534530ae9f94af3b50fbdd37a12535dc
  -> status: generated, effective_revision Quantum-L9/.github@575ed15e…  (exit 0)
product-build (global@1, calculus-resolving)
  -> 4 files; resolved: false; unresolved: [resolved_manifest_gate:repository_structure_realized] (exit 2)
     product-manifest 4f2e7afb…, product-topology.ir c97035a5…, repository-spec.ir 0ca5a76e…,
     workflow-spec.ir b22bfb94…
product-build (calculus_ref removed)
  -> same 4 files; workflow-spec.ir.yaml: calculus_ref: {status: not_declared, value: null}
product-build (calculus_ref: l9.workflow-calculus/unknown@1)
  -> refused, l9.semantic-compiler.error/INVALID_SPEC, field workflow.calculus_ref,
     rule calculus_ref_must_resolve (exit 2)
product-build (calculus_ref: "")
  -> refused, INVALID_SPEC, field workflow.calculus_ref,
     rule blank_or_omitted_values_must_not_be_silently_defaulted (exit 2)
```

Base comparison, using the same commands from a wheel of this branch without the C-W1 commits.
That tree is `git merge-tree --write-tree 61dc1ac origin/main` = `5ddaa16c`: #153's repin plus
current main. Its global@1 output files are **byte-identical** (`diff -r`). It refuses the
calculus_ref-removed input with `INVALID_SPEC`, field `workflow.calculus_ref`, rule `required`,
which is witness finding W1. Exit 2 is the specimen's existing unrealized-structure gate. It is
unchanged.

These digests equal the prior builder's re-run at `2bba42c`.

### repo-test-fast (at `187deec`)

`make repo-test-fast`: **2138 passed, 3 skipped, 1 xfailed, 1 failed** (648 s). The one failure
is `tests/test_release_identity.py::test_claimed_authority_revision_is_the_compiler_canonical_revision`:
`docs/release/v0.19.0/RELEASE-NOTES.md claims ['95015fcb…'], compiler is 575ed15e…`.

This failure is inherited from the repin base, not caused by C-W1. The same module fails the same
way on #153's head `61dc1ac` (1 failed, 3 passed, 1 skipped). It passes on #154's head `83a66278`
(4 passed, 1 skipped), whose restamp commit `f40e0dd` (SCEREL-D5 / MR14) moves the release claim to
0.20.0 at `575ed15e`. Per step 2, main is merged in again after #154 lands, before publication, and
this test is re-run there. This lane does not publish while it is red.

Full suite: NOT RUN (gate). CI reports its result on the PR.
