# C01 — Artifact obligations of a born Node: census and strict-birth enforcement

This record censuses what a born Node must carry to be reproducibly installable and runnable, then
states exactly which of those obligations the strict birth path already enforces and which it leaves
unchecked. The ten modules the objective names resolve in this repository to
`src/l9_semantic_compiler/...` (there is no top-level `passes/`, `product/`, `packaging.py` or
`cli.py`): `src/l9_semantic_compiler/passes/birth_ready.py`,
`src/l9_semantic_compiler/passes/birth_requirements.py`,
`src/l9_semantic_compiler/passes/node_distribution.py`,
`src/l9_semantic_compiler/passes/packaging.py`,
`src/l9_semantic_compiler/passes/node_deploy.py`,
`src/l9_semantic_compiler/passes/node_birth.py`,
`src/l9_semantic_compiler/passes/driver_factory.py`,
`src/l9_semantic_compiler/passes/python_node.py`,
`src/l9_semantic_compiler/product/birth_closure.py`, and
`src/l9_semantic_compiler/cli.py` (`_strict_birth_ready`).

Every claim is cited as a repo-relative `path:line` at the campaign base revision
`6ff46b56b4bc92b65bd3b4a035d6a2270c5922cb` (this worktree's `HEAD`, equal to the contract
`base_sha`). Anything not provable from this repository is marked **Unknown** with its external
owner in §4. This file changes no code; it is the only writable artifact of this task.

## 1. Census — what a born Node must carry

### 1.1 The generated composition package (installable + runnable core)

`node_modules` renders exactly the generated package files, all under `src/<package>/`:

- `src/<package>/__init__.py` and `src/<package>/composition.py` always;
  `src/<package>/asgi.py` only when a `node_runtime` graph is declared —
  `src/l9_semantic_compiler/passes/python_node.py:1047-1056`.
- `composition.py` carries the composition root `create_app` and the binding-owned
  `runtime_config` that sets allowed/idempotent actions — `python_node.py:581-802` (factory
  definition at `:773-801`).
- `asgi.py` is the server entrypoint: `build_app()` constructs the declared `node_runtime`
  objects and composes them through `create_app` — `python_node.py:879-1019` (factory at
  `:1008-1018`). The factory name is fixed: `ASGI_FACTORY = "build_app"` —
  `python_node.py:87`.
- The package name is derived from the product ref, never chosen free-form —
  `python_node.py:299-307`.

Every generated module is rendered through `ast.unparse` and re-compiled before it is returned, so
no product string is interpolated into code and the emitted source is valid Python by construction —
`python_node.py:1029-1044`.

### 1.2 The installable distribution (`pyproject.toml`)

The node distribution is the declared packaging intent, recorded as `pyproject.toml`
(`PYPROJECT_FILE = "pyproject.toml"` — `node_distribution.py:30`):

- `name`, a distinct-from-library distribution name — `node_distribution.py:163-170`;
- `version` from the only realizable source `packaging.version` — `node_distribution.py:171-188`
  (`_VERSION_SOURCES` at `:32`);
- `build_system`, `runtime_dependencies`, `requires_python`, and the explicit package layout
  (one source root, every package listed by name) — `node_distribution.py:189-237` (layout at
  `:92-124`);
- carried extras: exactly the extras the product declares for the node, nothing by default —
  `node_distribution.py:206-222`;
- import coverage: every non-stdlib module the node imports must be covered by a declared base
  dependency or a carried extra, or the build refuses naming the module —
  `node_distribution.py:58-89`.

An absent `packaging` block means the node declares no distribution at all (built, not installable)
— `node_distribution.py:149-151`.

### 1.3 Verified bound source (the product's own implementation bytes)

Under `INCLUDE_VERIFIED_BOUND_SOURCE` the product's bound source files are copied byte-for-byte from
their declared repository coordinates, each digest recorded, nothing edited/renamed/regenerated —
`packaging.py:30`, `:76-129`, `:132-145`. `DEPEND_ON_PRODUCT_WHEEL` has no bound wheel coordinate and
is refused — `packaging.py:43-55`. The transitive import closure follows every statically importable
product module; a dynamic import with a non-literal name or a relative import escaping the root is
refused — `packaging.py:292-445`.

### 1.4 The birth package contracts (`.l9/*` + root documents)

`node_birth` emits, each only when fully determined — `node_birth.py:14-34`:

- `Repo.mk` (four Repository Execution V2 leaves) — `node_birth.py:75`, `:437-516`;
- `.l9/ci.json` (`l9.ci-consumer/v1`) — `node_birth.py:76`, `:519-532`;
- `src/<package>/asgi.py` (rendered by `python_node`) — `node_birth.py:19`;
- `.l9/node-runtime.json` (machine-readable runtime environment contract) —
  `node_birth.py:77`, `:535-594`;
- `.l9/gate-registration.json` (Gate registration manifest, as data) — `node_birth.py:78`,
  `:597-625`;
- `.l9/architecture.yaml` (`l9.architecture-spec/v1`) — `node_birth.py:79`, `:807-888`;
- `.l9/ownership.yaml` (`l9.ownership-spec/v1`) — `node_birth.py:80`, `:891-928`;
- `.l9/repo-contracts.json` (`l9.repo-contracts/v1`, the index of every contract file plus
  compiled-document digests) — `node_birth.py:81`, `:978-1005`;
- `README.md`, `AGENTS.md`, `llm.txt`, `ARCHITECTURE.md` — compiled root documents (ADR-0005) —
  `node_birth.py:28-30`.

All are rendered under the compiler-local candidate binding `l9.binding/node-birth-package@1` and
recorded `candidate_not_admitted` — `node_birth.py:68`, `:3-5`, `:73`.

### 1.5 Deploy artifacts (`.l9/deployment.yaml` + `Dockerfile`)

`node_deploy` emits the product-determined deploy files — `node_deploy.py:41-42`:

- `.l9/deployment.yaml` (`l9.deployment-profile/v2`), the product-determined part only; the
  human-owned `targets` section is never written — `node_deploy.py:16-18`, `:75`,
  `:332-473`;
- `Dockerfile`, serving exactly the composition root `src/<package>/asgi.py` (`build_app`) —
  `node_deploy.py:23-25`, `:481-577`, rendered at `:580-627`.

The Dockerfile derives from the candidate image binding `l9.binding/python-gate-node-image@1`
(`node_deploy.py:46-47`): base image `python:3.12-slim` (`:172`), venv `/opt/node` (`:178`),
uvicorn in factory mode over `<package>.asgi:build_app` (`:566-576`), and requires the
`constellation-node-sdk` distribution that carries the ASGI server (`:185-186`, `:537-545`).

### 1.6 The conformance closure and driver factory

When conformance is required, `birth-closure` produces `birth-requirements.json` always, and under
`conformance/` the `closure.json`, `conformance-ir.json`, `fixture-ir.json`, the rendered pytest/v2
`suite/`, and the `node/` build — `birth_closure.py:30-38`. The driver factory
(`repository_structure.conformance_driver`, `module:factory`) is located and parsed statically, never
imported by the compiler — `driver_factory.py:10-11`, `:69-144`.

### 1.7 The strict birth floor (REQUIRED_BIRTH_ARTIFACTS)

`birth_ready` fixes the minimum artifact set whose absence leaves the package non-runnable or
non-installable — `birth_ready.py:60-75`:

| # | artifact | line |
|---|---|---|
| 1 | `.l9/architecture.yaml` | `birth_ready.py:64` |
| 2 | `.l9/ci.json` | `birth_ready.py:65` |
| 3 | `.l9/gate-registration.json` | `birth_ready.py:66` |
| 4 | `.l9/node-runtime.json` | `birth_ready.py:67` |
| 5 | `.l9/ownership.yaml` | `birth_ready.py:68` |
| 6 | `.l9/repo-contracts.json` | `birth_ready.py:69` |
| 7 | `AGENTS.md` | `birth_ready.py:70` |
| 8 | `ARCHITECTURE.md` | `birth_ready.py:71` |
| 9 | `README.md` | `birth_ready.py:72` |
| 10 | `Repo.mk` | `birth_ready.py:73` |
| 11 | `llm.txt` | `birth_ready.py:74` |

Note the floor does **not** include `pyproject.toml`, `Dockerfile` or `.l9/deployment.yaml`; those
are checked by dedicated obligations in §2.1 rather than by the artifact-floor loop.

## 2. What strict birth enforces

### 2.1 The `verify_birth_ready` predicate

`verify_birth_ready` is a pure verdict over one compiled NodeBuild — `birth_ready.py:156-169`. Its
seven refusal obligations:

1. **Product manifest resolved** — the `ProductManifest.unresolved` list must be a well-formed empty
   list; any gap the manifest still names keeps the node from being born —
   `birth_ready.py:184-205`.
2. **No blocking birth Unknown** — every `birth.unknowns` entry whose `field` is not externally
   owned is a blocking refusal — `birth_ready.py:92-110` (applied at `:206-207`). Externally owned
   coordinates are `node_id`, `internal_url` (`:40`) and the `deployment` family
   (`deployment`, `deployment.owner_team`, `deployment.secrets_project_slug`,
   `deployment.environment.<NAME>`) — `birth_ready.py:40-57`. These are permitted and reported,
   never refused.
3. **Server-entrypoint obligation discharged** — `server_entrypoint` must appear in the birth
   record's `generated_obligations` — `birth_ready.py:36`, `:208-215`.
4. **ASGI composition root exists** — `src/<package>/asgi.py` must be emitted, valid Python, and
   define a top-level `build_app()` — `birth_ready.py:113-130` (applied at `:216-220`).
5. **Every REQUIRED_BIRTH_ARTIFACT present** — each of the eleven §1.7 paths must be in both the
   manifest's `birth.artifacts` and the artifact payload — `birth_ready.py:221-229`.
6. **Installable distribution declared** — `manifest.distribution` must carry both `pyproject` and
   `name` — `birth_ready.py:230-238`.
7. **No conformance waiver** — a product that declares `conformance.required_classes` but sets
   `final_conformance_required` to anything but `true` is an unauthorized opt-out, refused by name —
   `birth_ready.py:133-153` (applied at `:239-241`).

The verdict is evidence about one build, never admission: `"grants_authority": False` —
`birth_ready.py:264`.

### 2.2 The `_strict_birth_ready` command

`node-build --birth-ready` runs `_strict_birth_ready` — `cli.py:128-192`, invoked at `:677-689`:

1. **Verify the written package** — `verify_node_build(out / "node")` — `cli.py:144`. This checks
   the receipt is valid and its output digest equals the manifest digest
   (`compiler.py:3537-3546`); every generated artifact's bytes match its recorded digest and parse
   (`:3547-3561`); every included bound source matches its recorded digest (`:3562-3564`); the
   `pyproject.toml` matches its recorded digest (`:3565-3577`); every birth artifact matches its
   recorded digest (`:3578-3585`); no conformance harness source is present (`:3586-3602`); and the
   whole directory is attested, no strays (`:3603-3609`).
2. **Run the predicate** — `verify_birth_ready(...)` — `cli.py:146-148`; a refusal returns
   `status: refused` with typed failure `l9.semantic-compiler.error/BIRTH_NOT_READY` and exit 2 —
   `cli.py:149-155`, `:699-701`.
3. **Bind the same artifact closure** — `compile_birth_closure(..., strict=True)` recompiles the
   node through the shared birth path — `cli.py:156-166`. In strict mode a product that declares no
   conformance closure is refused outright — `birth_closure.py:199-216`; and the recompiled node is
   re-verified with `verify_birth_ready`, its `birth_ready` verdict stored in the requirements and a
   non-ready verdict refused — `birth_closure.py:330-347`.
4. **Prove the closure binds the written artifact** — the receipt's output digest and the manifest's
   `manifest_digest` must be identical between what this command wrote and what the closure recompiled,
   compared before anything is persisted — `cli.py:170-185`.

## 3. What strict birth leaves unchecked

Each of these is a real obligation of a born Node that no strict-birth check discharges:

- **The conformance suite is compiled, never run.** "Nothing here executes product code or the
  suite" — `birth_closure.py:26`. `_strict_birth_ready` only *compiles* the closure
  (`cli.py:156-166`); the final conformance receipt that would make the node `realized` is issued by
  `l9-conformance` and verified as an external input the compiler "does not yet model" —
  `cli.py:702-707`.
- **Installability is declared, not executed.** Strict birth checks that `pyproject` + `name` exist
  (`birth_ready.py:230-238`) and that every import is covered by a declared dependency
  (`node_distribution.py:58-89`); it never runs `pip install`. The `repo-setup` leaf exists in
  `Repo.mk` (`node_birth.py:484-490`) but strict birth does not execute it.
- **The Docker image is never built or run.** `image_build` returns a payload
  (`node_deploy.py:481-577`); no step builds the image or starts the container, so the serving
  command (`uvicorn ... --factory <package>.asgi:build_app`, `node_deploy.py:566-576`) is never
  exercised.
- **The deployment `targets` section is human-owned and never emitted/checked** — servers, ingress,
  allowed refs, secrets environments — `node_deploy.py:16-18`, `:75`.
- **Externally owned unknowns remain open at birth.** `node_id`, `internal_url` and the `deployment`
  family are permitted and reported, not resolved — `birth_ready.py:40-57`, `:242-249`. `node_id`
  is established by Gate runtime admission (`node_birth.py:613-617`) and `internal_url` is
  per-environment deployment input (`node_birth.py:619-623`).
- **Secrets and signing material are named, never verified as provisioned.** Non-secret environment
  values must be declared (`node_deploy.py:399-435`); secret variables are delivered by the
  deployment's Infisical render and "named, never valued" here — `node_deploy.py:343-344`. Gate
  signing keys are "provisioned per environment; the generated code never sets or defaults it" —
  `node_birth.py:575-590`.
- **Core-owned files are not covered by strict birth.** `.l9/repo-workflow.json`, `Makefile` and
  `requirements-ci.txt` are written by Core's `tools.l9_repo stamp` at birth, never by this compiler
  — `node_birth.py:11-12`, `:103-104`. None of them is in `REQUIRED_BIRTH_ARTIFACTS`
  (`birth_ready.py:63-75`), so strict birth does not verify Core's stamp ran — yet the `repo-setup`
  leaf installs `-r requirements-ci.txt` (`node_birth.py:487-489` with `CORE_REQUIREMENTS` at
  `:102`), making the born node's setup depend on a Core-owned file the strict path never checks.
- **The driver factory is statically checked, never imported or run** — `driver_factory.py:10-11`;
  its runtime behavior under the rehearsal subprocess is outside the compiler's checks.
- **Product behavior is bound, never executed by the compiler.** The inbound implementation is
  "injected by the caller and type-checked, never constructed" and the generated code is derived,
  not product behavior — `python_node.py:6-17`, `node_birth.py:5-6`.

## 4. Unknowns and external owners

- **Whether the compiled conformance suite actually passes at runtime** is **Unknown — not provable
  from this repository** (the compiler only renders the suite; it never runs it,
  `birth_closure.py:26`). External owner: `l9-conformance` (the final receipt source named at
  `cli.py:702-707`).
- **Whether `pip install` of the node distribution succeeds, and whether the Docker image builds and
  the container actually serves** is **Unknown — not provable from this repository** (metadata is
  declared, `node_distribution.py:224-250`, but no install/build/run is executed). External owner:
  the deployment/build runtime (`l9-deploy` owns the `l9.deployment-profile/v2` schema,
  `node_deploy.py:54-55`) and Core's toolchain.
- **Whether Core's `tools.l9_repo stamp` has produced `.l9/repo-workflow.json`, `Makefile` and
  `requirements-ci.txt` for a given birth** is **Unknown — not provable from this repository**
  (Core writes them; this compiler never emits them, `node_birth.py:11-12`). External owner:
  Quantum-L9 Core tooling (`l9-ci-core`; the `repo-*` leaves are the portable ABI and tool versions
  are Core-owned per `Repo.mk:1-14`).
- **Whether the human-owned deployment `targets`, the Infisical-delivered secrets, and the per-
  environment Gate signing keys are actually provisioned** is **Unknown — not provable from this
  repository** (they are declared as externally owned, `birth_ready.py:40-57`, and never valued
  here, `node_deploy.py:343-344`, `node_birth.py:575-590`). External owner: the deployment
  environment / Infisical / human operator and the Gate runtime trust configuration.
- **Whether `node_id` and `internal_url` are assigned at birth time** is **Unknown — not provable
  from this repository** (they are environment/runtime facts this compiler reports but never
  fabricates, `birth_ready.py:40-57`). External owner: Gate runtime admission
  (`node_birth.py:613-617`) and the per-environment deployment (`node_birth.py:619-623`).

Every other claim above is provable from this repository at
`6ff46b56b4bc92b65bd3b4a035d6a2270c5922cb` via the cited `path:line` references.
