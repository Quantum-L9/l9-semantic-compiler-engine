# SCE-STALE-TEST-01: `test_no_applicable_binding_is_a_typed_refusal` stale on main

Lane SCE-STALE-TEST-01 (CTO ASSIGN B9), FIX-FIRST on compiler main `2b315b9`.

## Reproduction

`python3 -m pytest -q tests/test_birth_ready.py::test_no_applicable_binding_is_a_typed_refusal`
on `2b315b9`: `Failed: DID NOT RAISE UnresolvedReference`. `resolve_target_binding(authority,
"dependency")` returns `l9.binding/python-dependency-package@1` instead of refusing.

## First bad commit

Outside the reported range: the test already fails at its start, `5226b02` (#176 merge). Bisected
over #176's commits from pre-merge main `00310d5` (pass):

| Commit | Result |
|---|---|
| `00310d5` (main before #176) | pass |
| `3899f72` docs(SCE-REPIN): lane spec | pass |
| **`a66b376`** feat(SCE-REPIN): move the .github pin 575ed15e -> 88f6f96c | **fail** (first bad) |
| `cbef7a5`, `5226b02`, `2b315b9` | fail |

`a66b376` re-vendors `authority/admitted/.github/binding_catalog.yaml` at admitted v3.55.0
(`88f6f96c`, ADR-046), whose v3.50.0 content adds `l9.binding/python-dependency-package@1` with
`applies_to.product_kind: dependency` (`binding_catalog.yaml:188-196`).

## Classification (rules/95): test defect

The selection code is unchanged and correct: with one applicable binding it resolves it. The test
encoded a fact of the old pin (`575ed15e`: a dependency has no binding). #176's own re-baseline
(`28c1014`, CTO ANSWER B12 Q1) moved the equivalent dependency-selection assertions in
`tests/test_dependency_realization_seam.py` but did not reach this one, because
`tests/test_birth_ready.py` is in `REPO_TEST_SLOW` (`Repo.mk:55`) and Core's `make test-fast`
never runs it.

## Repair (test only; intent preserved)

- The test still proves its claim, a typed `UnresolvedReference` naming the kind for a product kind
  the pinned catalog binds no target for. The witness kind is now `sdk`, the catalog's own declared
  unresolved kind (`product_kinds.yaml` `catalog_status.unresolved_kinds`), which no binding
  declares. It also asserts the refusal names the catalog revision.
- New `test_the_pinned_catalog_resolves_the_dependency_binding` asserts the now-true positive:
  `dependency` resolves to `l9.binding/python-dependency-package@1`, matching #176's re-baseline.
- No product code, skip, or weakened assertion.

## Verification

`tests/test_birth_ready.py` (whole module), `tests/test_dependency_realization_seam.py`,
`tests/test_ci_selection_guard.py`: 61 passed. The slow module is not part of Core's fast run, so CI
does not exercise this file; the local run is the evidence.
