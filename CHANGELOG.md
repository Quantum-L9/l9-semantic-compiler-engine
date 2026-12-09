# Changelog

## 0.20.0 (DATE-AT-TAG)

Release notes (DRAFT): `docs/release/v0.20.0/RELEASE-NOTES.md`; delta inventory:
`docs/release/v0.20.0/DELTA.md`.

Authority revision: `Quantum-L9/.github@575ed15e534530ae9f94af3b50fbdd37a12535dc`

- Version 0.20.0 in `pyproject.toml` and `SemanticCompiler.version` (SCE-REL, master ruling MR14 (A):
  the restamp is folded into the authority repin). The v0.19.0 tag is not moved: it resolves to
  `9294e4e`, while the v0.19.0 pack is `08e7f34` (#109); the 36 commits between them are carried
  here, and the GitHub Release `v0.19.0` has no wheel or sdist assets.
- Authority repin (SCE-REL AUTHORITY-REPIN): `_CANONICAL_AUTHORITY_REVISION` moves from
  `95015fcb` (v3.47.0, ADR-044) to `575ed15e`, the `.github` main commit (#335) that admits
  v3.48.0 (ADR-045). No consumed catalog changes bytes, so the move relabels the authority;
  `95015fcb` becomes a historical replay with no override. v3.49.0 through v3.55.0 are recorded by
  `.github` as candidates (not admitted) and are not consumed. Evidence:
  `docs/evidence/sce-rel/AUTHORITY-REPIN.md`.

## 0.19.0 (2026-12-05)

First formal release (operator decision D12, campaign sce-realization-fidelity-w4). Earlier
versions were never tagged; consumers pinned exact commits, and the factory's interim pin is
`6fa635d`. Release notes: `docs/release/v0.19.0/RELEASE-NOTES.md`.

Authority revision: `Quantum-L9/.github@95015fcb19fa5125073d38b1f706088676853598`

- Version 0.19.0 in `pyproject.toml` and `SemanticCompiler.version`; `tests/test_release_identity.py`
  fails when the package version, the runtime `__version__`, this heading or the claimed authority
  revision disagree, and refuses an undated heading when the release is tagged.
- Reproducible release artifacts. The build backend is pinned exactly
  (`setuptools==80.9.0`, `wheel==0.45.1`). `tools/release_build.py` builds the wheel and sdist twice
  from `git archive` exports of one commit with `SOURCE_DATE_EPOCH` set to the commit time, writes
  the sdist as a canonical archive (sorted members, clamped times, neutral ownership, fixed gzip
  header), and records both builds' sha256 (`l9.semantic-compiler.release-build/v1`). This replaces
  the F02 finding that wheel zip bytes differed between rebuilds.
- Dependency realization seam (DEP-C, ADR-0007 amendment 2026-12-05). Target-binding selection is
  product-kind aware: a binding applies when its `applies_to.product_kind` is the product's kind,
  and its technology and transport come from the binding, not from constants. `birth-closure` runs
  the Node stage, strict birth-ready and the node artifact fields only for `node`; any other kind is
  lowered under its own binding without node-build, Gate transport or constellation identity, and is
  refused if it exposes Gate actions. With the admitted catalog (@95015fcb) a `dependency` has no
  binding and is refused at the binding stage with a typed `UNRESOLVED_REFERENCE` naming the kind,
  the revision and `Quantum-L9/.github#305`. Node selection and the node closure are byte-identical
  to before. No dependency binding is admitted; the one used by
  `tests/test_dependency_realization_seam.py` is a test-only `synthetic_*` fixture.
- Closure harness data files (W4-STATE G1-C, ADR-0007 additive note). The emitted
  `l9.conformance-closure/v1` `driver_factory` carries an optional `data_files: [{path, sha256}]`,
  matching l9-conformance@42dcd69a. Entries are only admitted product declarations, today
  `conformance.harness_surface_ref`. They are product-relative, outside `harness_root`, raw-bytes
  `sha256:`, sorted and unique, and the field is omitted when empty. Birth requirements record the
  typed unknown `harness_data_files_undeclared`, because no admitted declaration names the other
  files a harness reads.
- Second real product through the compile path: `tests/specimens/content-to-record/` holds the
  `l9.content-to-record` v1.1 candidate (provider-neutral content to target record) and
  `tests/test_content_to_record_specimen.py` compiles it through `product-lock` and `product-build`
  against the canonical authority store. The candidate needed two source corrections before it
  would compile (a missing `projection_compilation` block and a missing
  `provenance.source_revision`), and its topology revision moved to 0.2.1 so the exact digest
  binding stays current. The test asserts the product identity, the verified authority revision,
  the exact topology binding, and that the unresolved set is exactly the six unknowns the pack
  declares, so a candidate can compile without pretending to be resolved.
  Two further corrections keep its false gates honest: the five domain contracts are each
  declared as a digest-bound `coordinate` in its own file (the custom combined document indexed no
  identity, so contract, port and adapter closure were false by accident), and the inherited
  `l9.pattern/authority-candidate-admission@1` is declared (topology 0.2.2). The only false gates
  left are `repository_structure_realized` (no implementation source) and the declared unknowns.
- Birth-ready acceptance (ADR-0010). `node-build` and `birth-closure` gain `--birth-ready`, a
  strict mode that leaves every existing behaviour and exit status untouched when absent:
  - `passes/birth_ready.py` owns the predicate: no blocking Unknown outside the externally-owned
    coordinates (`node_id`, `internal_url`, and the `deployment` family of the l9-deploy deployment
    profile), the `server_entrypoint` obligation discharged, `src/<package>/asgi.py` defining
    `build_app`, all eleven birth artifacts present, an installable distribution with its
    `pyproject.toml`, and no product flag waiving declared conformance classes.
  - `node-build --birth-ready` verifies the written package byte-for-byte, then binds the closure of
    the same artifact; the two manifests must share a `manifest_digest`, and a refusal clears any
    earlier closure evidence.
  - `passes/binding_selection.py` makes `--target-binding` optional only when the pinned catalog
    declares exactly one applicable binding for the product kind, and refuses with every candidate
    when several do.
  - `--source-root` rebases the five declaration inputs on one bounded source root; the bare
    filename defaults are unchanged.
- `compile_birth_closure` gains `strict`, which refuses a product that declares conformance classes
  without `final_conformance_required: true` instead of returning an unbound requirement record.
- `node_runtime.lifecycle` names one declared object the SDK runs as the node's startup hook. It is
  constructed, passed to `create_app` as `lifecycle_hook`, and recorded in `.l9/node-runtime.json`;
  omitting it leaves the generated entrypoint unchanged. This is generic runtime lifecycle support:
  the compiler knows the protocol, not the product's initialization.
- `--source-root` now bounds *explicit* inputs too: an overridden path is resolved under the root
  and refused with `INVALID_SPEC` when it escapes, instead of being read from the caller's
  directory.
- `--birth-ready` compares the closure's artifact digest with the written node *before* persisting
  anything, and clears the closure on a mismatch, so a refusal cannot leave conformance evidence
  for a different artifact.
- `node-build` reports `target_binding_selection` (`explicit`, or `unique_applicable_catalog_entry`
  with the catalog revision and the single candidate), so an untyped coordinate is never silent.
- The birth-ready vocabulary names the deploy coordinate the compiler actually emits. ADR-0009
  replaced the two pre-0.18.0 literals (`l9-deploy deployment-profile/v2`, `image build contract`)
  with one field family -- `deployment`, `deployment.<field>`, `deployment.environment.<NAME>` --
  so `is_externally_owned()` recognises the family instead of a stale list. Without it a declared
  deployment block was refused at birth for coordinates the compiler must never fabricate.
- `deployment_profile` no longer refuses a declared `deployment.environment` value when no
  `node_runtime` graph is declared: consumption is unknown, not false, so the profile is withheld
  with the `node_runtime` Unknown instead of turning an incomplete declaration into a hard error.
  A value no object consumes is still refused once a graph exists.
- The State specimen overlays the `deployment` block State owns
  (`environment.L9_STATE_MONGO_DATABASE: l9_state`) without touching the immutable 711da68 evidence
  bytes, so the birth-ready and birth-closure paths compile the same declarations State must make.

Release narrative before 0.14.0 lives in `README.md` ("Adversarial hardening") and `docs/adr/`.

## 0.18.0 (2026-11-16)

- Node deploy artifacts (ADR-0009, campaign L9-NODE-PIPELINE-01 lane E). `node-build` now emits
  `.l9/deployment.yaml` and `Dockerfile` from the birth pipeline. The two `undetermined_artifacts()`
  Unknowns are removed:
  - The l9-deploy `l9.deployment-profile/v2` schema, with the `l9.health-probe/v1` schema it
    references, is a pinned compiler input. It is byte-exact from `Quantum-L9/l9-deploy@6a95731` in
    `resources/l9_deploy/` and verified by git blob, SHA-256 and `$id` on every load. The birth
    record carries the pin (`birth.deploy.schema_input`).
  - `.l9/deployment.yaml` holds only the product-determined part (project, artifact image, runtime
    port and user, `/v1/ready` probes, release, migrations disabled, secrets). It never holds
    `targets`, and it is validated against the pinned schema before emission.
  - The candidate binding `l9.binding/python-gate-node-image@1` (extends `python-gate-node@1`)
    determines the base image, the two-stage build and the serving command:
    `uvicorn --factory <package>.asgi:build_app` on `0.0.0.0:8000`.
  - The new RepositorySpec declaration `deployment` (`l9.node-deployment/v1`) holds `owner_team`,
    `secrets_project_slug` and values for the non-secret `node_runtime` variables. Anything
    undeclared is a typed Unknown, and the file it blocks is not emitted.
  - The runtime contract names the SDK verifying keys (`L9_VERIFYING_KEYS_JSON`) and the container
    bind (`HOST=0.0.0.0`).
- New specimen `tests/specimens/l9-state-9c97188` (State's RepositorySpec at the birth-payload head).
- The version-stamped 711da68 rehearsal conformance-IR digest is re-pinned.

## 0.17.0 (2026-11-15)

- Per-class conformance (ADR-0008), contract change to the product lock and the conformance
  closure. A node with several conformance classes declares one fixture profile and one
  fixture-case set per class:
  - Lock: `resolved_product_closure.conformance_profiles`, one coordinate per declared profile ref
    (`semantic_ref`, `conformance_class`, `owner_repository`, `owner_revision`, `path`, `digest`,
    `authority_status: candidate_not_admitted`). `conformance_profile_coordinate_bound` and
    `conformance_profile_artifact_current` verify every coordinate and its raw bytes. The single
    `conformance_profile` binding is unchanged.
  - `product-lock --conformance-root R --conformance-revision C` resolves each profile from the
    owner catalog (`catalog/INDEX.yaml`) in the owner's git object store, then verifies and
    materializes it. `verify_product_lock` accepts this one optional closure key.
  - Rehearsal and `birth-closure` accept one `fixture_case_refs` document per class, keyed by
    `conformance_class` + `profile_ref`. The documents are combined deterministically in
    `required_classes` order into one fixture IR, one conformance IR (every class profile declared)
    and one suite. Fail closed on a class with no set, a set for an undeclared class, a duplicate
    class or profile, a profile bound to another class, and a law or case owned by two sets.
  - `l9.conformance-closure/v1` gains `fixture_case_sets` (keyed products only), one digest-bound
    entry per class with its profile digest and `candidate_not_admitted`.
- The version-stamped 711da68 rehearsal conformance-IR digest is re-pinned.

## 0.16.1 (2026-11-15)

- Fix (`node-build`, `birth-closure`): the compiled node now carries every product module the
  declared conformance driver (`repository_structure.conformance_driver`) imports. The static import
  closure was seeded only from the Gate-bound coordinates and runtime seeds, so a product module
  reached only through the conformance harness was silently dropped (State: `l9_state/retention.py`,
  imported by `l9_state_conformance_harness`, made every executable conformance case `error` against
  the compiled node). The driver module now seeds the closure: harness files are traversed but never
  packaged and add no node dependencies; every product module they reach, and its own closure, is
  packaged. Fail closed: a declared driver that does not resolve, or a harness-imported product
  module with no source file, refuses node-build naming the module and its importer.
- Node manifest `packaging.conformance_driver_seeds` records the driver module that seeded the
  closure (empty when no driver is declared).
- The version-stamped 711da68 rehearsal conformance-IR digest is re-pinned.

## 0.16.0 (2026-11-15)

- New command `birth-closure` (ADR-0007): `birth-requirements.json` (birth class, conformance
  requirement, one profile admission candidate per required class) and, when the topology declares
  `conformance.final_conformance_required: true`, the conformance closure under `conformance/`
  (`closure.json` `l9.conformance-closure/v1`, conformance IR, fixture IR, pytest/v2 suite, node
  artifact). A required closure that cannot be built refuses with exit 2; it is never omitted.
- Compiler-local candidate binding `l9.binding/conformance-closure@1`: byte-exact fixture-IR,
  conformance-IR and harness-surface schemas from `Quantum-L9/.github@41df652b` (v3.40.0
  candidate), verified before use; closures record `candidate_not_admitted`.
- New optional RepositorySpec fields `repository_structure.conformance_driver` and
  `repository.birth_class`.
- `rehearse()` records the validated fixture IR under `artifacts.fixture_ir`.

## 0.15.0 (2026-11-15)

- `.l9/repo-contracts.json` adds `tooling_profile` (`python` | `typescript` |
  `python+typescript`) beside `compiled_documents`, from ProductTopology
  `distribution.artifact_forms` only (ADR-0006); never from file shapes. Undeclared or unmapped
  ecosystems omit the field and record a typed Unknown. Only `python_package -> python` is mapped.
- Stable reader `repo_contracts.declared_tooling_profile`; constant `TOOLING_PROFILES`.
- Evidence: State golden index declares `python`.

## 0.14.0 (2026-11-14)

- Compiled node documentation (ADR-0005, supersedes part of ADR-0004): `node-build` and
  `repo-contracts` emit `README.md`, `AGENTS.md`, `llm.txt` and `ARCHITECTURE.md` from compiled
  facts only; undetermined values are rendered `unresolved`; output is byte-deterministic.
- Product prose: a RepositorySpec `source_surfaces` entry with
  `semantic_role: compiled_document_prose` under a declared documentation root is carried into one
  `l9:product-prose` region with source path and digest.
- `.l9/repo-contracts.json` adds `compiled_documents: [{path, sha256}]`; `.l9/ownership.yaml`
  lists the documents as compiler-derived; `verify_node_build` attests them.
- Drift: `repo_contracts.check_compiled_documents(root)` and `repo-contracts --check`
  (recompile and diff, exit 1 on drift, writes nothing).
- Breaking: `repo-contracts --agents-md` is refused; `RepoContractsBuild.agents_block` and the
  `agents_md_text` argument of `write_repo_contracts` are removed.
- Evidence: State at Quantum-L9/l9-wip `ec92985b` (PR #40), `tests/golden/l9-state-ec92985`.
