# Dependency lock

2026-12-29. `make setup` installs this package's runtime and test dependencies from the committed `uv.lock`. Before this date it resolved the open ranges in `pyproject.toml` at install time, so an upstream release could change what `make check` ran against without any change here.

## What is locked

`uv.lock` is the only source of the versions of:

- the runtime dependencies (`PyYAML`, `jsonschema`) and everything they pull in;
- the `dev` extra (`setuptools`);
- the `solver` extra (`z3-solver`).

`Repo.mk` `repo-setup` runs `uv sync --locked --no-build`: it installs exactly the locked versions, checks every file against the hash the lock records, installs wheels only, and fails when `uv.lock` no longer matches `pyproject.toml`. It never re-resolves.

`requirements.txt` is an export of the same lock (runtime and `solver`), kept for readers that take a hashed requirements file. It is never edited by hand.

## What is not locked here

Core-owned tools (`ruff`, `mypy`, `pytest`, `pytest-xdist`, `uv`, `pip`, `pre-commit`, `bandit`, `pip-audit`, `semgrep`) are deliberately not in `uv.lock`. `[tool.uv] exclude-dependencies` in `pyproject.toml` keeps them out, even when another package requires one. Their versions belong to `Quantum-L9/l9-ci-core`; `requirements-ci.txt` mirrors them, together with the two type-stub packages, and `make setup` installs that file after the locked set. A Core version bump edits `requirements-ci.txt` only.

The packages those tools themselves require (for example `pluggy` for `pytest`) are not pinned by either file. Core's own installer does not pin them either.

## Changing a dependency

1. Run `uv add <package>`, or edit `pyproject.toml`.
2. Run `uv lock`.
3. Run `uv export --frozen --extra solver --no-emit-project --format requirements.txt --output-file requirements.txt`.
4. Commit `pyproject.toml`, `uv.lock` and `requirements.txt` together.

To take newer versions of what is already declared, run `uv lock --upgrade` (or `--upgrade-package <name>`), then steps 3 and 4.

A version restamp is a lock change too: `uv.lock` records this package's own version, so after changing `version` in `pyproject.toml` run `uv lock` and commit the result. `make setup` fails until that is done.

## The rpds-py bound

`rpds-py` arrives through `jsonschema`. Version 2026.12.2 dropped Python 3.11 and its stubs use 3.12 syntax, which mypy refuses at this package's `python_version` 3.11. `[tool.uv] constraint-dependencies` holds it below that version. Remove the bound when `requires-python` moves to 3.12.

## What checks it

`tests/test_dependency_lock.py` runs in the required pull-request selection and needs no network. It fails when:

- `uv.lock` is stale against `pyproject.toml` (`uv lock --check --offline`, and a direct comparison of the declared requirements);
- a Core-owned tool, or anything `requirements-ci.txt` pins, appears in `uv.lock`;
- a locked package has no wheel or no hash;
- `requirements.txt` disagrees with `uv.lock`;
- the `rpds-py` bound is missing, or `requirements-ci.txt` pins a locked package again;
- `repo-setup` stops installing from the lock.
