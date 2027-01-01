# TEST-PARALLEL: the compiler's test suite runs in parallel

Brief-SHA256: 90f62f22860a66a67a737891001955590652541f49b25f17a9cd2898b1ede153

Quality of the tests' own run, no product change: no file under `src/` is touched. Measured commit: `a918385`
(main at `f5bd4e8`), four cores, 16 GB, Python 3.12.14, PostgreSQL 17, a user that is not root.

- AC-1: the parallel run collects exactly the tests of one full serial collection, each once.
- AC-2: on the same commit and machine, each test has the same result serially and in parallel.
- AC-3: three parallel runs of the full suite in a row give the same results.
- AC-4: the time before and after for both targets, on the same machine.
- AC-5: the PostgreSQL store test still runs in the full suite, and a missing server is still a failure where it is today.
- AC-6: no test is removed, skipped, deselected or weakened.

## Results

| Run | Tests | Passed | Skipped | Expected failure | Failed | Seconds |
| --- | --- | --- | --- | --- | --- | --- |
| `make test`, before, one process, at `5a98fdf4` | 7,750 | 7,717 | 32 | 1 | 0 | 7,154 |
| `make test`, parallel, run 1 | 7,886 | 7,851 | 32 | 1 | 2 | 553 |
| `make test`, parallel, run 2 | 7,886 | 7,851 | 32 | 1 | 2 | 557 |
| `make test`, parallel, run 3 | 7,886 | 7,851 | 32 | 1 | 2 | 578 |
| `make test`, one process, shared parse off | 7,886 | 7,851 | 32 | 1 | 2 | 7,509 |
| the modules of `make test-fast` within that run | 5,460 | 5,453 | 4 | 1 | 2 | 2,719 |
| `make test-fast`, parallel | 5,460 | 5,453 | 4 | 1 | 2 | 207 |

- The two failures are main's own since #278, serially too: `test_cli_dependency_refusal_shape_is_frozen` and
  `test_product_build_reads_exactly_the_recorded_closure`. #286 repairs both.
- AC-1: the 7,886 ids of a serial `--collect-only` are the ids of each of the three runs, each once.
- AC-3: no test differs between the three runs, the skip reasons included.
- AC-2: the serial run of this commit, with the shared parse off, is how the suite ran before. Each of its 7,886 tests has the
  same result in each of the three parallel runs, skip reasons included. It ended after #288 was merged, on 2027-01-01.
- AC-5: the store test ran and passed in each full run. With workers and `L9_STORE_ACCEPTANCE_REQUIRED=1` a missing server is an
  error, without it a skip, as before.
- AC-6: no existing test changed what it asserts of the compiler. Three tests of the recipe and the lock know the new options and pin.

## Where the time went

One process spent 184 of the 214 seconds of `tests/test_named_target_binding.py` in `yaml.safe_load`: 5,636 calls on
106 texts. `tests/test_product.py` and `tests/test_projection.py` show the same. PyYAML's parser is written in Python,
and every compile reads the same pinned documents again.

## Decisions

1. **One parse for each text and process** (`tests/shared_yaml.py`). The parse is shared and never the document: each caller gets a
   copy of its own. A text that differs by one character is parsed. What the parser refuses, an alias, a document nested
   deeper than 60, a deep stack and another recursion limit always go to the parser, because there its answer can depend
   on more than the text. `tests/test_shared_yaml.py` compares the shared parse with the parser on every committed document.
   `L9_TEST_SHARED_YAML=0` turns it off.
2. **The compiler's own checks are not shared.** `yaml_repeated_key` and the candidate preflight read a text again for each compile.
   They are what the tests are about, and the target is met without them.
3. **pytest-xdist 3.9.0**, the version of Core's toolchain lock, in `requirements-ci.txt`. Core owns it, so it is excluded from
   `uv.lock` as pytest is.
4. **Files stay whole** (`--dist=loadfile`), so a module fixture is built once, as in a serial run. The work of the full suite is
   spread well enough: no file takes more than a sixteenth of it.
5. **`TEST_WORKERS`** is `auto`, one worker for each processor the process may use. `make test TEST_WORKERS=1` uses one, `0` none. The selection guard
   admits `-n` with this one variable and this one declaration, because make puts its value into the command.
6. **No module moved** from `REPO_TEST_SLOW` to the pull-request selection, although some now take less than six seconds.

## What reads the recipes

- Core's expense judge (`tools/pr_expense_guard.py`, l9-ci-core `4d87c2ab`) gives the old and the new recipe the same verdict on all
  five events it judges: `BOUNDED_FAST`. It knows `--dist=loadfile` as one word only.
- Core's release engine and the nightly suite run `make test` and take its exit code.

## Tests that share state

None had to change. The PostgreSQL test makes a cluster and a socket of its own. Tests that measure time compare two measurements of
one process, or allow a second for what takes milliseconds; none failed under four workers.

## Not in this lane

A compile outside the tests reads the documents with the same parser, so it probably pays the same price. That is not measured here.
