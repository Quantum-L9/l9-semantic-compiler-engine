# SCE-M2-LOCKED-INSTALL: the node image installs from the product's hash lock

CNV-16 qualifiability correction. This is not authority. CTO ASSIGN of 2026-12-11; the ruling is
recorded in `docs/campaigns/state-first/R1-V0.21.0-PREP.md` section 3.1.

Governing projection: `l9.projection/coding-agent-execution@1`, bundle `@acbd296b0714`
(L9-UNKNOWN-001, L9-VALIDATION-001, L9-CORRECTNESS-001).

## Problem

The emitted Dockerfile's second `pip install` names the declared requirement *specifiers*, and pip
resolves those ranges and every transitive dependency against the live index at build time. The
code says so itself: `src/l9_semantic_compiler/passes/node_deploy.py:564-570` ("not a lock"),
rendered at `:643-649`. So the image is not reproducible from the qualified node artifact, which
breaks the deployed witness's subject binding for STATE-BUDGET-002 (obligation 8).

## Contract

1. The image's dependency closure is read from the product's lock, `uv.lock`, beside its
   RepositorySpec. Nothing is resolved: the closure is the locked graph walked from the
   distribution's locked `dependencies`, plus the locked `optional-dependencies` of each extra the
   node distribution carries.
2. **Registry packages** install with `pip install --require-hashes --no-deps -r <file>`. There is
   one `name==version` line per package, carrying every sha256 the lock records and the package's
   markers.
3. **Git packages:** pip's hash-checking mode cannot hash a VCS checkout. Per the pip docs
   (Context7 `/websites/pip_pypa_io_en_stable`, *Secure installs*), it "prevents the combination of
   hashed requirements with local directories or VCS URLs". Each git package therefore installs
   `--no-deps` as `name @ git+URL@<40-hex>`, at the commit the lock resolved. The immutable commit
   is its integrity binding, as `node_distribution.py` and `tools/build_rehearsal_venv.py` already
   treat it. State's Gate SDK is such a package (l9-state `uv.lock:229-231`, `bc1c74c`).
4. **No lock:** the Dockerfile is not emitted. Instead the compiler records a typed Unknown,
   `packaging.dependency_lock`. This follows the file's fail-closed law (`node_deploy.py:19-22`).
   There is never a fallback to ranges.
5. **A lock that cannot be read exactly** raises `UnresolvedReference`, and nothing is repaired.
   Cases: unparseable TOML, a lock version other than 1, the distribution or a requested extra
   absent, an edge to a package the lock does not hold, a package held twice (a forked
   resolution), a registry package without a sha256, a git source without a 40-hex commit, any
   other local source, or a marker mixing quote characters.
6. **The project itself** is installed `--no-deps` as before (`'.[extras]'`), after the locked
   closure.

Lane-local decisions:
- Markers are carried textually for pip to evaluate, joined `and` along a path and `or` across
  paths. The compiler does not evaluate markers.
- Order is by normalized package name, so the output is deterministic.
- No new dependency resolver and no new dependency. The repository had no `uv.lock` reader to
  reuse; the reader uses stdlib `tomllib`, as `realization_closure.py:145` already does.

## Status

| Part | State |
|---|---|
| `locked_install_closure` (reader, items 1–3, 5) in `node_deploy.py` | done |
| `tests/test_node_deploy_locked_install.py` (16 tests: locked product, refusals, State lock determinism) + `repo-test-fast` registration | done |
| `render_dockerfile` emitting the locked install (items 2, 3, 6) and the no-lock Unknown (4) | **pending CTO answer** |
| wiring the lock from `compile_node` (`product/compiler.py:3549`, `:3660`, `:3893`) | **pending CTO answer** (outside write paths) |
| `realization_closure._install_set` (`realization_closure.py:113-119`), which parses the Dockerfile install line | **pending CTO answer** (outside write paths) |

## Open (CTO-QUESTION)

1. Write paths: `product/compiler.py` (wiring only) and `passes/realization_closure.py`
   (`_install_set` reads the install line the render changes).
2. Lock declaration: no admitted RepositorySpec field declares a lock. The recommendation is
   `uv.lock` at the product root, with no contract field.
3. The VCS split in item 3.

## Evidence

- State lock fixture: `tests/fixtures/sce_m2/l9-state-7ca8434.uv.lock`, byte-identical to
  l9-state `uv.lock` at `7ca84343f12717c55ee66c77bb0abddc72ee63ee` (blob `be21024f`, sha256
  `f97b5209…ba547`).
- From that lock, with extra `server`, the reader gives one VCS pin,
  `constellation-node-sdk @ git+https://github.com/Quantum-L9/Gate_SDK.git@bc1c74c06d70126e82eba73c47df8f2f2af4bc2b`.
  Every registry line is `==` and hashed; dev-only packages and the project are excluded.
