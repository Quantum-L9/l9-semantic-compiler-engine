# A01 — Campaign baseline (sce-realization-gap-w1 / TASK-001)

This record fixes the compiler base revision, the admitted authority identities the compiler
consumes, the native repository commands, and the full-suite baseline result, each cited as a
repo-relative `path:line` at the campaign base revision. This file changes no code; it is the only
writable artifact of this task.

## 1. Compiler base revision

| Item | Value | Evidence |
|---|---|---|
| Campaign base revision | `fb5fadc1b53995c0d62b10dedfabfffa7826152d` | `git rev-parse HEAD` in this worktree; equals the contract `base_sha` |
| Short form | `fb5fadc` | same |
| Working tree at base | clean (no tracked modifications) | `git status --porcelain` returns empty |

## 2. Admitted authority identities

### 2.1 Canonical authority revision (compiler pin)

- `_CANONICAL_AUTHORITY_REVISION = "dcd9d0092740756c19ac681d399bd438409bdc52"` —
  `src/l9_semantic_compiler/product/compiler.py:129`. The objective names this file
  `product/compiler.py`; in this repository that path resolves to
  `src/l9_semantic_compiler/product/compiler.py` (no top-level `product/` directory exists).
- Provenance of the pin, per the in-file comment — `src/l9_semantic_compiler/product/compiler.py:122-128`:
  Quantum-L9/.github `main` at `dcd9d009` (2026-11-11, #239, Semantic Foundation v3.36.0, ADR-033),
  admitted on the repository owner's direction (2026-11-13); it replaces the prior pin `b085dba0`, an
  ancestor.

### 2.2 Canonical catalog pins (compiler)

`_CANONICAL_CATALOG_PINS` — `src/l9_semantic_compiler/product/compiler.py:143-191` — binds 9 catalogs
as `(artifact_id, git blob sha, semantic digest)`, each required at
`source_revision == dcd9d009...` (`src/l9_semantic_compiler/product/compiler.py:220-224`):

| lock key | artifact_id | git blob sha | semantic digest |
|---|---|---|---|
| `product_kinds.yaml` | `l9.product-kinds/global@1` | `7f68d961e5f4744cc1ceadd2390fd0fa417e8c48` | `sha256:cd0adc27357214ed8b7967fdf64683ca5b4df1dbcd6730df6c1d19a976d7d797` |
| `node_archetypes.yaml` | `l9.node-archetypes/global@1` | `c1d0b422c3b7cc7ee9ce1b9cfc34de19ed992571` | `sha256:6aa95b453f67006ea9f6ad7b28e5df2967cb870f9a1ab5e2f599cfe868a433a5` |
| `dependency_archetypes.yaml` | `l9.dependency-archetypes/global@1` | `88fb55a52086a69d11ae0193a7ac17576baec6c1` | `sha256:934ccbcd322ae4244061cacf81e965234405542a773e4d7ee2fa5c964bceeb0b` |
| `authority_model.yaml` | `l9.authority-model/global@1` | `b0337e8912470d76ae64a7cbd0bd95752384f7b2` | `sha256:23a87cfd57ce7676c054b9d0e4861d2edf4382a821130a16ca24fc8be775e63e` |
| `product_topology.schema.yaml` | `l9.schema/product-topology@1` | `a0aecfddae89425f54ed55340f3a71dd18e73c17` | `sha256:3bf12a6549b45c804d24c87c5f4599becbbe1115c254de31adebb89032e70598` |
| `repository_registry.yaml` | `l9.repository-registry/global@1` | `25e281d388d9acb92f563426756e1b0e15571ba6` | `sha256:cb8a9b0f27d3b7dce453cb92bb2dfd833d63de91252c64c9a42142ae0aab04df` |
| `binding_catalog.yaml` | `l9.binding-catalog/global@1` | `b759261ad9484ec94a86e206cc3875008a29e546` | `sha256:c0d8c06da3409bf056e3219e78c073ab0d933407eec1c28901d31b6c2835b839` |
| `implementation_ir.schema.yaml` | `l9.schema/implementation-ir@1` | `79f41ae3b9acbc479cc8125a9ea830061091cf79` | `sha256:3acfaf8a068a91d37513e6c2de30fb63b491c759c5e975ac0908ec5e3b953da2` |
| `technology_capabilities.yaml` | `l9.technology-capabilities/global@1` | `6925c6963b60b1fd1d631da37229e82a7d28bb28` | `sha256:93dbcfcb6416416e93cfedb6d14a1c0fb70e57a1403e2ae2e4af4db73e8521f7` |

### 2.3 `semantics.lock.yaml`

- Authority repository `Quantum-L9/.github` — `semantics.lock.yaml:3`.
- `baseline_revision: 31b4f4f699becb1437b4804c308650bbad60c00e` — `semantics.lock.yaml:4`.
- `mode: assumed_admitted_bundle`, `assumption_basis: explicit_user_instruction` — `semantics.lock.yaml:5-6`.
- `effective_revision: l9-semantic-compiler-product-closure@1` — `semantics.lock.yaml:7`.
- `admitted_bundle` path `authority/admitted/semantic-compiler-foundation`, `source_archive_sha256`
  `1a15f5c2…4848d`, `domain_artifact` `l9.semantic-compiler-domain/global@1` — `semantics.lock.yaml:8-11`.
- `current_global_sources` — `semantics.lock.yaml:12-70`. 13 entries:
  - 9 carry full pins (`path` + `blob_sha` + `semantic_digest` + `source_revision: dcd9d009…`),
    matching §2.2 exactly.
  - 4 carry only `blob_sha` (no path, digest, or source_revision): `canonical_sources.yaml`
    (`semantics.lock.yaml:28-29`), `generic_compiler_manifest.yaml` (`semantics.lock.yaml:35-36`),
    `projection_profiles.yaml` (`semantics.lock.yaml:52-53`), `repository_classes.yaml`
    (`semantics.lock.yaml:59-60`).
- `resolved_product_closure.conformance_profile` — `semantics.lock.yaml:100-112`: owner_repository
  `Quantum-L9/l9-assurance`, owner_revision `56b72844151a1c75cb01fc5cfd85c85690e57ae6`,
  `profile_id: l9.semantic-compiler-core`, `profile_version: 1.0.0`, path
  `authority/admitted/l9-assurance/semantic-compiler-core.profile.yaml`, digest
  `sha256:5452f875dceeb412da82fed501735dceb17ce36b72b3e3e88c27d28703537a73`,
  `admission_mode: assumed_admitted_for_product_closure`.

### 2.4 `authority/admitted/**` inventory (25 files at the base revision)

`.github/` (9): `binding_catalog.yaml`, `repository_registry.yaml`, `product_topology.schema.yaml`,
`node_archetypes.yaml`, `implementation_ir.schema.yaml`, `authority_model.yaml`,
`dependency_archetypes.yaml`, `product_kinds.yaml`, `technology_capabilities.yaml`.

`l9-assurance/` (2): `semantic-compiler-core.profile.yaml`, `PROFILE_BINDING.yaml`.

`semantic-compiler-foundation/` (14): `README.md`, `UNKNOWN_IMPACT.yaml`, and under `semantics/`
`workflow_spec.schema.yaml`, `target_observation.schema.yaml`, `compiler_stage_receipt.schema.yaml`,
`semantic_compiler.yaml`, `workflow_calculus.yaml`, `compiler_projection_metadata.schema.yaml`; under
`patches/` `semantic_dependency_model.patch`, `error_taxonomy.patch`, `contracts.patch`,
`canonical_sources.patch`, `binding_catalog.patch`, `receipt_catalog.patch`.

## 3. Native repository commands (Repo.mk)

| Phase | Target | Command | Evidence |
|---|---|---|---|
| setup | `repo-setup` | `python3 -m pip install --only-binary :all: -r requirements-ci.txt`; `python3 -m pip install -e '.[dev]'` | `Repo.mk:22-24` |
| validate | `repo-validate` | `python3 -m l9_semantic_compiler validate-seeds` | `Repo.mk:28-29` |
| check | `repo-check` | `python3 -m ruff check .`; `python3 -m ruff format --check .`; `python3 -m mypy` | `Repo.mk:34-37` |
| test | `repo-test` | `python3 -m pytest -q tests` | `Repo.mk:39-40` |

- `.PHONY: repo-setup repo-validate repo-check repo-test` — `Repo.mk:17`.
- The root `Makefile` routes the portable ABI to the repo-* leaves: `setup`→`repo-setup`,
  `validate`→`repo-validate`, `check`→`repo-check`, `test`→`repo-test` — `Makefile:30-33`.
- `Repo.mk` is repository-owned and hand-maintained; tool versions are Core-owned (`l9-ci-core`) —
  `Repo.mk:1-14`.

## 4. Full-suite baseline result

- Command: `python3 -m pytest -q tests` (the `repo-test` leaf, `Repo.mk:40`).
- Result at campaign base `fb5fadc`: **Unknown — not established from this repository.**
  - The full test catalog belongs to CI and is refused for in-session execution by the repository
    governance hook; the override `L9_FULL_PYTEST_AUTHORIZED` is human/ops-only, and setting it here
    would widen authority (forbidden by this task). Targeted in-session runs are permitted, but a
    targeted run is not the full-suite baseline.
  - The same refusal is recorded in-repo: `reports/end-session/governance-handoff/2026-11-07-pr24-88dea1c80dc8.md:15`
    ("full test catalog belongs to CI", override human-only) and the workaround "relied on CI for the
    full catalog" at `reports/end-session/governance-handoff/2026-11-07-pr24-88dea1c80dc8.md:25`.
- External owner: Quantum-L9 repository-execution CI (`l9-ci-core`). The `repo-*` leaves are the
  portable ABI and tool versions are Core-owned (`Repo.mk:1-14`); the full-suite result is produced
  by CI, not by this repository's local state.

## 5. Limits / Unknowns

- Full-suite baseline result at `fb5fadc` is Unknown (§4); external owner is Quantum-L9 CI
  (`l9-ci-core`). No full-suite result is recorded in this repository at `fb5fadc`.
- Every other claim above is provable from this repository at `fb5fadc` via the cited
  `path:line` references.
