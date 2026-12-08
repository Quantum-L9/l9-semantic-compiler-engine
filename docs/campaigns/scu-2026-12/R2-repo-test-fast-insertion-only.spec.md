# R2 — `repo-test-fast`: adding a module is a pure line insertion

- Campaign: `scu-2026-12`. This lane is directed by the master, through the compiler CTO.
- Base: `origin/main` @ `5ad6ec6f` (R1 #116 merged).
- Write paths:
  - `Repo.mk`: the `repo-test-fast` recipe and its comment only;
  - this spec;
  - `tests/test_repo_test_fast_insertion_only.py` and its fast-selection entry. These were added by the CTO ANSWER addendum.

## Problem

R1 put the list one module per line. Appending a module still edited the
previous last line, because it had to add the ` \` continuation. Two lanes that
appended concurrently therefore still conflicted on that one line. #112 and A3
were blocked on exactly this.

## Mechanism chosen: sorted list above a fixed final line

The recipe lists its modules one per line, sorted by path. The final line is
fixed: `tests/test_ci_selection_guard.py`. It never changes and has no
continuation. The comment above the rule states the rule in one line:

`# One test module per line, sorted; insert new modules in sorted position, never below the fixed final line (tests/test_ci_selection_guard.py).`

Adding a module inserts one line, with ` \`, at its sorted position above the
final line. No existing line is edited.

I considered the "fixed final line only" option and rejected it. In that
scheme every lane inserts at the same point, directly above the final line.
git merges two different insertions at the same point as a **conflict**, so
that option does not remove the overlap. Sorted insertion spreads additions
across the gaps of the list.

I measured this with `git merge-tree --write-tree` on two branches from a
common base:

| Case | Result |
|---|---|
| Two insertions in different gaps (even adjacent gaps separated by one unchanged line) | clean (exit 0) |
| Two insertions in the same gap | conflict (exit 1) |

The residual risk is limited to two concurrent lanes whose new module paths
sort between the same two existing neighbours.

`tests/test_ci_selection_guard.py` already joins backslash-continued lines,
reads the list in any order, and accepts this layout **unchanged**. That is
why the fixed final line is a real test module and not a sentinel token.

## Evidence

### Committed proof (`tests/test_repo_test_fast_insertion_only.py`, in the fast selection)

- `test_recipe_is_sorted_above_a_fixed_final_line` checks four things: the
  body is sorted and unique; the final line is `tests/test_ci_selection_guard.py`
  with no continuation; the rule comment is present; and the guard's own
  `fast_selection` returns exactly this list.
- `test_adding_a_module_edits_no_existing_line` applies the rule to the live
  `Repo.mk`. The `difflib` opcodes contain exactly one `insert` of one line,
  with no `replace` and no `delete`.
- `test_concurrent_additions_merge_without_conflict` builds two simulated lane
  commits from the live `Repo.mk` in a temporary repository, in different gaps.
  `git merge-tree --write-tree` exits 0. The merged file equals the two
  additions applied in sequence, and the guard accepts it, with the fixed final
  line still last.

Run: `pytest -q -p no:cacheprovider tests/test_repo_test_fast_insertion_only.py tests/test_ci_selection_guard.py`
gives 21 passed. `tests/test_ci_selection_guard.py` is unedited.

### Module set: unchanged, plus R2's own test

I replaced `$(PYTHON)` with an argv dumper and ran the target against main's
and this branch's `Repo.mk`:

| | Arguments | Modules | Command and flags |
|---|---|---|---|
| main @ `5ad6ec6f` | 76 | 71 | `-m pytest -q -p no:cacheprovider` |
| this branch | 77 | 72 | identical |

The set difference is exactly `{tests/test_repo_test_fast_insertion_only.py}`
added, with nothing removed. There are no duplicates.

`make -n -f Repo.mk repo-test-fast PYTHON=python3` sha256:
- main: `731d4df4d839b32f6a5fe2f1d6585375a542b8f123bc594d82c316cbb8e0132b`
- branch: `520a224a6edb85a9cc15d04401d5d85fba3b5af56320aab30a57938e5c70c7b9`

The digests differ only through the order and the added module. As sets of
modules, the two are equal apart from the new module.

### Order change is safe

pytest runs each listed file whole: the guard forbids every selection option
except `-q`, `-v` and `-p no:cacheprovider`. The modules share no
cross-module fixtures. There is no `conftest.py` under `tests/` and no
session-scoped fixture.

To check it empirically, I ran the same 71 modules twice with `--junitxml`:
once in main's order and once in the new sorted order, with the fixed final
line last.

| Order | Result | Wall |
|---|---|---|
| main's order | 1603 passed, 3 skipped, 1 xfailed | 132 s |
| sorted order | 1603 passed, 3 skipped, 1 xfailed | 137 s |

Per-test outcomes across all 1607 test cases are identical in both runs.
Their sha256 is `ca0583115518cd2fbf393282fea44185294654ae6ee76ec76b759996eb672a84`.

### Diff scope

`git diff origin/main -- Repo.mk` changes only the comment line and the module
lines of the recipe. The command line, the rule line and the rest of `Repo.mk`
are untouched.

### Re-proof after merging main @ `4b14517` (#114)

#114 appended `tests/scu_2026_12_audit/test_audit_114_p1_closure_census.py`
in R1 layout. That edited R1's last line, which is the overlap class this lane
removes. I resolved the merge from this branch's `Repo.mk` by inserting that
module at its sorted position, which is the new rule.

The branch now has 73 modules, against 72 on main. The set difference is
exactly `{tests/test_repo_test_fast_insertion_only.py}` added and nothing
removed. Command and flags are identical, and there are no duplicates.

`make -n` sha256:
- main @ `4b14517`: `e3c24a81…0d59`
- branch: `f7163fea…a951`

These differ by order and the added module only.

`pytest tests/test_repo_test_fast_insertion_only.py tests/test_ci_selection_guard.py tests/scu_2026_12_audit/test_audit_114_p1_closure_census.py`
gives 22 passed.

### Re-proof after merging main @ `9208b98` (#112, #118)

#112 added `tests/scu_2026_12_audit/test_audit_112_a0_census_citations.py`
and #118 added `tests/test_scu_a3_pattern_port_obligations.py`, both in R1
layout. I resolved the merge from this branch's `Repo.mk` by inserting each
module at its sorted position under the new rule.

The branch now has 75 modules, against 74 on main. The set difference is
exactly `{tests/test_repo_test_fast_insertion_only.py}` added and nothing
removed. Command and flags are identical, and there are no duplicates.

`make -n` sha256:
- main @ `9208b98`: `f174cd8d…d259`
- branch: `b12fd438…d28a`

These differ by order and the added module only.

`pytest` on the insertion-only test, the guard and both newly carried modules
gives 52 passed.

## Publication

`PR_OVERLAP=ignore PR_REMEDIATE=0 l9 pr`, used only if the gate's sole overlap
is the Repo.mk `repo-test-fast` list. That is a CTO decision the master
accepted, and the PR body carries the justification. This PR removes that
overlap class, so later lanes add a module by pure insertion.
