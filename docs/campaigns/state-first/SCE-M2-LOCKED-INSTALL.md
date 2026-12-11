# SCE-M2-LOCKED-INSTALL: the node image installs from the product's hash lock

This is a CNV-16 qualifiability correction, carried by this PR. It is not authority. The CTO
assigned it on 2026-12-11 and approved the design (CTO ANSWER, 02:35Z, resent 03:17Z). The ruling
is recorded in `docs/campaigns/state-first/R1-V0.21.0-PREP.md` section 3.1.

Governing projection: `l9.projection/coding-agent-execution@1`, bundle `@acbd296b0714`
(L9-UNKNOWN-001, L9-VALIDATION-001, L9-CORRECTNESS-001).

## Consumer break (read first)

**A node product without `uv.lock` beside its RepositorySpec no longer gets a Dockerfile.**
`node-build` and `birth-closure` record the typed Unknown `packaging.dependency_lock` (blocks
`Dockerfile`), and strict birth-ready refuses on it. The compiler never falls back to installing
declared ranges. Memory and every other v0.21.0 consumer must commit a `uv.lock` that locks
exactly the declared `packaging.runtime_dependencies` (plus the node's extras) before rebuilding
on v0.21.0. A lock that does not lock those requirements is refused as stale
(`UnresolvedReference`).

## Problem

The emitted Dockerfile's second `pip install` named the declared requirement *specifiers*, and pip
resolved those ranges and every transitive dependency against the live index at build time
(`node_deploy.py:564-570` at `5226b02` said "not a lock"; rendered at `:643-649`). So the image
could not be reproduced from the qualified node artifact, which broke the deployed witness's
subject binding for STATE-BUDGET-002 (obligation 8).

## Contract

1. **Lock.** The lock is `uv.lock` at the product root, beside the RepositorySpec. There is no new
   contract field (CTO ruling). `compile_node` reads it and passes the bytes through `_birth_plan`
   to `image_build`.
2. **Closure.** The closure is read, never resolved (`locked_install_closure`). It is the locked
   graph walked from the lock project's own `dependencies`, plus the locked `optional-dependencies`
   of each extra the node distribution carries. Each edge's marker is carried for pip to evaluate:
   markers are joined with `and` along a path and `or` across paths, and double-quoted.
3. **Registry packages.** These are written in the build stage to `/tmp/node-requirements.lock` as
   `name==version [; marker] --hash=sha256:…` (every hash the lock records). They are installed with
   `pip install --require-hashes --no-deps -r /tmp/node-requirements.lock`.
4. **Git packages: the stated exception to hash checking.** pip's hash-checking mode cannot hash a
   VCS checkout. Per Context7 `/websites/pip_pypa_io_en_stable`, *Secure installs*, it "prevents
   the combination of hashed requirements with local directories or VCS URLs". Each git package
   is therefore installed `--no-deps` as `name @ git+URL@<40-hex>`, at the commit the lock
   resolved. That immutable commit is its integrity binding (CTO ruling), as in
   `node_distribution.py` and `tools/build_rehearsal_venv.py`. A git source without a 40-hex
   commit is refused. `git` is installed in the build stage only when the locked closure holds a
   git package.
5. **The node itself.** It is installed `--no-deps '.[extras]'` last, as before.
6. **No lock.** The Dockerfile is not emitted, and a typed Unknown `packaging.dependency_lock` is
   recorded. This is the file's fail-closed law (`node_deploy.py:19-22`). There is never a fallback
   to ranges.
7. **Refused with `UnresolvedReference`, never repaired.** This covers:
   - unparseable TOML, or a lock version other than 1;
   - the distribution or a requested extra absent;
   - an edge to a package the lock does not hold;
   - a package held twice (a forked resolution);
   - a registry package without a sha256;
   - a git source without a 40-hex commit;
   - any other local source;
   - a marker mixing quote characters;
   - no declared distribution name;
   - a **stale lock**: the lock project's direct edges are not exactly the declared requirement
     names.
8. **Provenance in the image.** The Dockerfile's third line names the lock and its sha256
   (`# Dependency closure: exactly the one locked by uv.lock sha256:…`). A
   `# Declared requirements (covered by the lock): '…'` line lists the declared requirements.
   `realization_closure._install_set` returns those declared requirements only when every declared
   name is among the names the install actually pins. Otherwise it returns the pinned set, so the
   existing `deploy_install_set_mismatch` comparison fails and names both.

Lane-local decisions:
- The compiler does not evaluate markers.
- Output is ordered by normalized package name.
- No new dependency and no resolver: stdlib `tomllib` is used, as in `realization_closure.py`.
  The repository had no `uv.lock` reader to reuse.
- The stale-lock check is added so that a lock can never silently install something other than
  what is declared.

## Change

| File | Change | Scope |
|---|---|---|
| `src/l9_semantic_compiler/passes/node_deploy.py` | `image_build(lock=…)`, `render_dockerfile` (locked install), `locked_install_closure` and its constants | approved write path |
| `src/l9_semantic_compiler/product/compiler.py` | lock wiring only: read at `compile_node` (`:3561`), pass at `_birth_plan` (`:3672` call, signature), pass at `image_build` (`:3905`, plus `distribution_name` in `resolved`), and the `DEPENDENCY_LOCK` import | approved (`:3549/:3660/:3893` before #176 shifted them by 12) |
| `src/l9_semantic_compiler/passes/realization_closure.py` | `_install_set` parser only (item 8) | approved |
| `tests/test_node_deploy_locked_install.py` (new, in `repo-test-fast`), `tests/locked_products.py` (new), `tests/fixtures/sce_m2/**` (real locks, `README.md` provenance) | tests and fixtures | approved |
| `tests/test_birth_closure.py`, `tests/test_witness_state_unmodified.py`, `tests/test_node_distribution.py`, `tests/test_node_deploy.py` | fixture products are given a real lock; changed expectations are listed below | approved |

## Changed test expectations

Every change follows from the emitted bytes or from giving a fixture product a real lock. None
loosens the no-lock refusal.

| Test | Before | After | Why |
|---|---|---|---|
| `tests/test_birth_closure.py` `_state` | 711da68 specimen copied with no lock | gets `state-711da68/uv.lock` | the image now needs the product's lock (item 1) |
| `tests/test_witness_state_unmodified.py` `_prepared` | 354a177 specimen with no lock | gets State's own `uv.lock` at `354a177` | same |
| `tests/test_node_distribution.py` `_with_packaging` | packaging only | `STATE_PACKAGING` gets its real lock; any other packaging is a product without a lock | the lock must be the lock of the declaration (item 7, stale lock) |
| `tests/test_node_deploy.py` `FIXTURE_RESOLVED`, `_fixture_image` | no distribution name, no lock | `distribution_name: l9-ledger` and `ledger-fixture/uv.lock` | items 1 and 7 |
| `test_fixture_dockerfile_serves_the_generated_composition_root` | asserted `' && …pip install --no-cache-dir '` plus the declared specifiers `'pydantic>=2.9.0'` and `'…Gate_SDK.git@v1'` installed | asserts the lock line, `--require-hashes --no-deps -r /tmp/node-requirements.lock`, `'psycopg==3.2.3 --hash=…`, `'pydantic==2.14.4 --hash=…`, and the SDK at the locked commit `5c1cfc2…`; asserts no declared range and no `@v1` on any RUN line; asserts the declared coverage line | the emitted install changed (items 3, 4, 8). Stricter than before. |
| `test_no_git_requirement_installs_no_build_tools` | the declared `constellation-node-sdk==1.3.2` meant no git | the same declaration with a lock that holds no git package means no git | build tools now follow the locked closure (item 4). The inline unit lock is labelled as such. |
| `test_no_runtime_or_distribution_emits_no_image` | `image_build(...)` | the same, plus `lock=None` | new keyword; same Unknowns |
| `test_state_with_a_deployment_declaration_emits_both_deploy_artifacts` | `'pymongo==4.18.2'`, `'rfc8785==0.1.4'`, `'fastapi>=0.115.0'` installed | `'pymongo==4.18.2 --hash=…`, `'rfc8785==0.1.4 --hash=…`, `'fastapi==0.167.0 --hash=…`, and the SDK at `bc1c74c…` | the emitted install changed (items 3, 4) |
| `test_state_9c97188_determines_neither_deploy_artifact_and_names_what_it_must_declare` | image Unknowns `["node_runtime"]` | `["node_runtime", "packaging.dependency_lock"]` (`lock=None`; the specimen carries no lock) | the new Unknown (item 6). Stricter. |

New tests:
- `test_a_git_package_in_the_lock_needs_git_at_build_time_only`
- `test_a_product_without_a_lock_emits_no_image_and_never_falls_back_to_ranges`
- `test_a_lock_that_does_not_lock_the_declared_requirements_is_refused`
- the 16 reader tests in `tests/test_node_deploy_locked_install.py`: locked product, extras, markers,
  every refusal, and the State lock (`l9-state` `7ca8434`). The State lock's closure pins the Gate
  SDK at `bc1c74c`, every registry pin is `==` and hashed, and the closure is identical across two
  runs.
- The State specimen's Dockerfile and deployment profile are byte-identical across two node builds
  (existing `test_state_deploy_artifacts_are_byte_deterministic`, now over the locked install).

## Verification after merging main `1b416f3` (#179 SCE-G8-NODE-LINT, #178)

The merge was clean, with no conflict, and needed no rebase. M2 re-pins no digest:
`tests/test_dependency_realization_seam.py` (#179's `BASE_NODE_MANIFEST` / `closure.json`) passes
unchanged on top of #179's values. Its State product declares no `node_runtime`, so no Dockerfile
enters that closure.

I ran the `repo-test-fast` selection plus every node-birth and Dockerfile module (131 modules).
Result: 2539 passed, 7 skipped, 1 xfailed, 9 failed. The 9 are exactly the set listed below, and
the two `REPO_TEST_SLOW` ones fail identically at `1b416f3`, so they are not digest drift. ruff,
ruff format (444 files) and mypy are clean.

## Verification (this session, before the `1b416f3` merge)

- `ruff check .`: pass. `ruff format --check .`: 440 files formatted. `mypy`: no issues in 90
  source files. These are the Core-pinned versions `ruff==0.16.1` and `mypy==2.3.0`.
- Every test module that births a node or renders a Dockerfile (34 modules plus the new one): 603
  passed, 5 skipped, 2 failed. Both failures also fail identically at unmodified `origin/main`
  `5226b02`, and both are `REPO_TEST_SLOW` (not in PR CI):
  - `tests/test_birth_ready.py::test_no_applicable_binding_is_a_typed_refusal` does not raise.
    `authority/admitted/.github/binding_catalog.yaml:196` now carries a `product_kind: dependency`
    binding after #176's re-vendor. It is a stale premise in B12's scope, reported, not fixed here.
  - `tests/test_node_distribution.py::test_built_wheel_contains_exactly_the_planned_packages_and_modules`
    raises `BackendUnavailable: Cannot import 'setuptools.build_meta'`. This is a local
    environment gap.
- `repo-test-fast` selection: 2291 passed, 3 skipped, 1 xfailed, 7 failed. All 7 are
  `tests/test_sce_gdr_e1_missing_input.py`, which spawns `python -m l9_semantic_compiler` without
  the package installed (`No module named l9_semantic_compiler`). They fail identically at
  `5226b02`; CI installs the package (`repo-setup`).
- Full suite: `NOT RUN` (gate). CI is the authority.
