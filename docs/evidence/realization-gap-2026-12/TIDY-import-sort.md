# TIDY — sort imports repo-wide and enforce ruff `I` (72 → 0)

Lane `sce-realization-gap-w3` tidy, closes finding `sce-import-sort-main`.
Base: GATE `8974f7845553786bbd05274063ddec79b43d664c` (main after #78, #79, #80
and #82 merged). Toolchain: the pinned `ruff==0.16.1` from `requirements-ci.txt`
(`ruff --version` → `ruff 0.16.1`), installed in a scratch venv outside the
repository.

## Acceptance

1. Before: `ruff check --select I --statistics .` at the GATE sha is recorded,
   with the exact count observed.
2. `ruff check --select I --fix .` is run repo-wide, and `"I"` is added to
   `[lint] select` in `ruff.toml`. Ruff configuration stays in `ruff.toml`;
   `pyproject.toml` gains no `[tool.ruff]` table.
3. After: `ruff check .` (the repository's own selection, now including `I`)
   reports 0 errors, and `ruff format --check .` is unchanged against the GATE.
4. `make test-fast` gives identical pass/fail/skip totals at the GATE and at
   this branch's head.
5. The diff contains only import-block reorderings, the `ruff.toml` select
   change and this document; the changed-file count is stated.
6. No `tests/specimens/**` content changes; `Repo.mk` is untouched.

## Evidence

### Before (GATE `8974f78`)

```
$ ruff check --select I --statistics .
72	I001	[*] unsorted-imports
Found 72 errors.
[*] 72 fixable with the `--fix` option.
```

The observed count is **72**, the same as the original brief's figure.
`ruff check .` with the repository's selection at the time
(`["E4", "E7", "E9", "F"]`): `All checks passed!`. `ruff format --check .`:
`249 files already formatted`.

The 72 findings are in 65 files: 31 under `src/l9_semantic_compiler/`, 33 under
`tests/` (none under `tests/specimens/`) and
`docs/evidence/payload-validation-successor-2026-11-08/run_evidence.py`.
Because no specimen file is affected, `ruff.toml` needs no specimen exclusion.

### Fix

```
$ ruff check --select I --fix .
Found 72 errors (72 fixed, 0 remaining).
```

65 files changed, 200 insertions, 155 deletions. Insertions exceed deletions
because isort separates standard-library, third-party and first-party import
groups with blank lines and wraps long `from` imports.

Import-only, checked per file: every changed `.py` file was compared with its
GATE version on the AST. The multiset of imported `(kind, module, level, name,
asname)` is identical, and the AST with every import statement removed is
identical (`ast.dump` ignores positions). Result: **65 of 65 files equivalent
apart from import order and grouping; 0 files with any other change.** Ruff's
`I` rule sorts only contiguous import blocks, so no import moved across a
non-import statement.

### After (this branch)

```
$ ruff check .                      # select = ["E4", "E7", "E9", "F", "I"]
All checks passed!
$ ruff check --select I --statistics .
(no output, exit 0)
$ ruff format --check .
249 files already formatted
```

`ruff format --check .` is identical to the GATE result.

### Fast test set (`make test-fast` → `repo-test-fast`)

| Revision | Result |
|---|---|
| GATE `8974f78` | `1158 passed, 1 skipped in 68.30s` |
| this branch (tidied tree) | `1158 passed, 1 skipped in 69.02s` |

Pass, fail and skip totals are identical (1158 / 0 / 1).

### Changed files

67 files: the 65 `.py` files above (import blocks only), `ruff.toml` (`"I"` added
to `[lint] select`, with its comment), and this document. `pyproject.toml`,
`Repo.mk` and `tests/specimens/**` are unchanged.

## Coordination

PR #81 (CI selection) edits `Repo.mk` and adds `tests/test_ci_selection_guard.py`.
It was open and unmerged when this branch was cut. If it merges first, main is
merged into this branch (never rebased), and the I-fix is re-run so that file is
covered too.
