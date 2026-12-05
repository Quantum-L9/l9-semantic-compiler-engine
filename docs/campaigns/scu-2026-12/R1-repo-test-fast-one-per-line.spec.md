# R1 — `repo-test-fast`: one test module per line

- Campaign: `scu-2026-12`. This lane is directed by the master, through the compiler CTO.
- Write paths: `Repo.mk` (the `repo-test-fast` recipe and its comment only), and this spec.
- Base: `origin/main` @ `08e7f3422d4ab6a21e56cec21bea1d61cf84b325`.

## Problem

Each campaign lane registers its fast test module by appending it to the single
physical line of the `repo-test-fast` recipe in `Repo.mk`. As a result, every
pair of open lane PRs conflicts textually on that one line: #112, #114, #115,
and P2 and A3 when they publish. This is the root cause of the overlap class.
It is not a property of any one PR.

## Change

- The recipe lists exactly one test module per physical line, with backslash
  continuations. The command and flags (`$(PYTHON) -m pytest -q -p no:cacheprovider`)
  stay on the first line.
- A one-line comment sits directly above the recipe: `# One test module per line; append new modules at the end.`
- The module set and order are unchanged: the same 69 entries, in the same order.
- Nothing else in `Repo.mk` changes.

After this change, two lanes that each append a module add different lines at
the end of the list. That is an adjacent-hunk merge, not a rewrite of one shared
line.

## Acceptance criteria

1. The `repo-test-fast` recipe has one module per physical line, backslash-continued.
2. The module set and order equal main's at the merge base, plus any modules
   merged in later. Proof is below.
3. `tests/test_ci_selection_guard.py` passes and is not edited. Its
   `_logical_lines` already joins backslash-continued lines.
4. The diff is confined to the recipe and its comment.

## Evidence (merge base `08e7f34`)

### Pytest invocation: identical

`$(PYTHON)` was replaced with an argv dumper (`python3 -I argv_dump.py`, which
prints `json.dumps(sys.argv[1:])`). The target was then run once against
`git show origin/main:Repo.mk` and once against this branch's `Repo.mk`:

| | Arguments | Test modules | sha256 of the argv JSON |
|---|---|---|---|
| main `Repo.mk` | 74 | 69 | `56f2dcf4d435cc8c627b36f2a06fe3444c2ff7f264c90bbac68f995084bfdb46` |
| this branch | 74 | 69 | `56f2dcf4d435cc8c627b36f2a06fe3444c2ff7f264c90bbac68f995084bfdb46` |

`cmp` reports the two outputs identical. The argument list starts
`-m pytest -q -p no:cacheprovider`, followed by the 69 modules in main's order.

### `make -n repo-test-fast`

`make -n` echoes the recipe text, so the raw output changes. The branch output
carries `" \<newline><tab>"` continuations. After those continuations are
replaced with a single space, the branch output is byte-identical to main's.

| | sha256 of `make -n -f Repo.mk repo-test-fast PYTHON=python3` |
|---|---|
| main (raw) | `5cd778e3cc35e51cf6aecaebf832f5717629fbb54cac6379682a926c2386bec0` |
| this branch (raw) | `6106117690b7a35a93b4f3e9bcddc3695f704f3cdebb6b18d2d8454c57bc0340` |
| this branch, continuations normalized | equal to main (True) |

The shell joins the continuations before it executes the command. That is why
the pytest argv above is identical.

### Guard

`python -m pytest -q -p no:cacheprovider tests/test_ci_selection_guard.py`: 18 passed.
`git diff origin/main -- tests/test_ci_selection_guard.py` is empty.

## Sequencing

Open lane PRs append to main's single line. Whenever main is merged into this
branch after one of them lands, every module it added is carried into the
one-per-line list, appended at the end in main's order, and no entry is dropped.
The argv proof above is then re-run against the new merge base, and this
section records the new base and digest.

### Re-proof after merging main @ `42d2f10` (2026-12-05)

Main at `42d2f10` includes #115 (`2b9ea51`), which appended two modules:
`tests/test_scu_p0_auditor_admission_witness.py` and
`tests/audit/test_audit_115_precondition_after_p2.py`. To resolve the merge, I
took main's `Repo.mk` verbatim and re-applied the same one-per-line transform.
Both modules are carried at the end of the list, in main's order. No entry was
dropped. The list now has 71 modules.

| | Arguments | Test modules | sha256 of the argv JSON |
|---|---|---|---|
| main `Repo.mk` @ `42d2f10` | 76 | 71 | `5f300a00b3b5dc3382dea928ae54c02e38a58e02d58c36d9ac40b9f95cdd2bd7` |
| this branch after the merge | 76 | 71 | `5f300a00b3b5dc3382dea928ae54c02e38a58e02d58c36d9ac40b9f95cdd2bd7` (`cmp`: identical) |

`make -n`: main's raw output is `9ab4ea0c…a026ad` and the branch's raw output is
`731d4df4…0132b`. With continuations normalized, the branch output equals
main's (True).

`git diff origin/main -- Repo.mk` touches only the comment and the recipe. The
guard test `tests/test_ci_selection_guard.py` passes (18) and is unedited.

## Publication

`PR_OVERLAP=ignore PR_REMEDIATE=0 l9 pr`. PR_OVERLAP=ignore: sole overlap is Repo.mk repo-test-fast; this PR removes that overlap class (CTO compiler, scu-2026-12).
