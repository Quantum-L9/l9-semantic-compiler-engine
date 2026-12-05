# W2 — native compile (lane W4-COG, COG-SEMANTIC-REBIRTH-01)

**Result:** `product-lock` exit **0**, generated a derived lock. `product-build` exit **2**, `resolved: false`. The replay of the same inputs produced byte-identical lock, IR and manifest. Two `resolved_manifest_gate` checks fail and seven material Unknowns remain. The engine-side required-conformance probe (`birth-closure`) refuses because the admitted catalog declares no target binding for `dependency`. No ProductManifest is resolved, and none is claimed.

Run window: 2026-12-04 21:12–21:14 EST.

## Environment

| Item | Value | Evidence |
|---|---|---|
| Compiler | `Quantum-L9/l9-semantic-compiler-engine@612366993fb260c277f496dd4129baa361fe3616` (= origin/main per W0), package 0.18.0 | `W2/engine-provenance.txt` (HEAD, 0 dirty paths) |
| Install | `uv venv` + `uv pip install ./engine` into an isolated venv; Python 3.13.18 | `W2/venv-freeze.txt`, `W2/python-version.txt` |
| Authority | full `git clone --no-local` of `$HOME/.l9/authority/.github` (non-shallow, HEAD `7ed3ac56`) holding admitted v3.47.0 `95015fcb19fa5125073d38b1f706088676853598` | `W2/authority-provenance.txt` |
| Inputs | scratch copies (`cp -p`) of the three `pack-v0.4/semantic-source/` roots, unmodified | `W2/run*/out/input.sha256` |
| Harness | one script runs each attempt in a fresh directory and captures cmd/stdout/stderr/exit | commands quoted below |

Input digests (sha256 of raw bytes; identical in every run):

| Root | sha256 |
|---|---|
| `product-topology.yaml` | `ad01c86c32abc52767d72e96e6b05eefd7d42de01bea55f06b707379c328531d` |
| `repository-spec.yaml` | `23a408eb203f3f2d1df125ec5cdb6f5e50c1838499d2f87419dbb75efcef2833` |
| `workflow-spec.yaml` | `71b294d6e3fb872ee6f5afefd9cf1af673b2b4358c8ec85600a97834793bc5b9` |

## Commands and exits

Run from the scratch product root. `$W` = `/tmp/claude-0/s/588001548113/scratchpad/w2`. The exact strings, including absolute paths, are in `W2/run*/out/*.cmd`.

| Run | Command | Exit | stdout / stderr |
|---|---|---|---|
| run1 | `l9-semantic-compiler product-lock --topology product-topology.yaml --repository-spec repository-spec.yaml --workflow-spec workflow-spec.yaml --authority-root $W/authority --authority-revision 95015fcb19fa5125073d38b1f706088676853598 --output semantics.lock.yaml` | 0 | `W2/run1/out/product-lock.stdout` (2450 B, `status: generated`) / `.stderr` (0 B) |
| run1 | `l9-semantic-compiler product-build --topology product-topology.yaml --repository-spec repository-spec.yaml --workflow-spec workflow-spec.yaml --authority-lock semantics.lock.yaml --authority-root $W/authority --output-dir $W/run1/build` | 2 | `W2/run1/out/product-build.stdout` (1591 B, `resolved: false`) / `.stderr` (0 B) |
| run2 | same two commands, fresh directory, same inputs | 0 / 2 | `W2/run2/out/` |
| run3-conf | `product-lock` as run1 plus `--conformance-root /home/user/l9-conformance --conformance-revision af00129cd6163be41c8fe858baf964fd4424a0f2`, then the same `product-build` | 0 / 2 | `W2/run3-conf/out/` |
| run4-closure (probe) | `l9-semantic-compiler birth-closure --output-dir $W/run4-closure/closure --topology … --repository-spec … --workflow-spec … --authority-lock semantics.lock.yaml --authority-root $W/authority --source-revision 034db15ce938305f8d30f4084155daa2d9e0b511` (no `--target-binding`; `node-build` and `python-gate-node@1` deliberately not used) | 2 | `W2/run4-closure/out/birth-closure.stdout` / `.stderr` |

**Byte-exact capture.** The CLI's YAML stdout ends in `\n\n`, and the harness's `.cmd` files end in `' \n'`. The publication gate's `end-of-file-fixer` and `trailing-whitespace` hooks normalize those two endings in readable text files, so the copies under `W2/run*/out/` carry exactly those whitespace normalizations and nothing else. The unmodified bytes of every `run*/out/*` file (34 files) are in `W2/raw-outputs.tar.gz`, a deterministic tar built with `--sort=name`, a fixed mtime and `gzip -n`; it is binary, so the hooks skip it. Their sha256 values are in `W2/raw-outputs.sha256`. Verify with `mkdir x && tar -xzf W2/raw-outputs.tar.gz -C x && (cd x && sha256sum -c ../W2/raw-outputs.sha256)`. The byte sizes quoted above are of the raw files. Locks, catalogs, IRs and manifests were stored unchanged; the hooks did not touch them.

Stored outputs, as emitted:

- `W2/run1/out/semantics.lock.yaml` (`12d632c8…cd59f`). `W2/run1/product/authority/*.yaml` holds the seven lock-derived catalogs. `W2/run1/product.sha256` lists every lock-time file.
- `W2/run1/build/product-manifest.yaml` (`64c559a9…50844`; `manifest_digest: sha256:0874af5a…baf2`), `product-topology.ir.yaml` (`b28cd35d…92af`), `repository-spec.ir.yaml` (`3bed307a…f2a7`), `workflow-spec.ir.yaml` (`69998291…92dc`).

## Replay (determinism)

`diff -r run1/build run2/build` and `diff -r run1/product run2/product` are both empty (exit 0; `W2/run1-vs-run2.*.diff`). Lock, the seven catalogs, three IRs and manifest are byte-identical.

`product-build.stdout` differs only in the absolute `--output-dir` path echoed in `files:` (`W2/run1-vs-run2.build-stdout.diff`). With `/run1/` and `/run2/` normalized to the same token, the two are identical.

run3-conf: the lock and manifest are byte-identical to run1. The conformance root was accepted and bound nothing. The topology declares `conformance.profile_refs: []`, and `product/compiler.py:2017-2018` resolves profiles only when `profile_refs` is non-empty. The flag is ignored with no diagnostic. This is an observation, not a refusal; the gap itself surfaces as topology U04 below.

## product-build refusal (verbatim, `W2/run1/out/product-build.stdout`)

```yaml
resolved: false
unresolved:
- 'product-topology: U03: …'
- 'product-topology: U04: …'
- 'repository-spec: U02R: …'
- 'repository-spec: U03: …'
- 'repository-spec: U05: …'
- 'workflow-spec: U03: …'
- 'workflow-spec: U04: …'
- resolved_manifest_gate:repository_structure_realized
- resolved_manifest_gate:unresolved_hard_semantic_gaps_empty
```

(The full text of each entry is in the stored file. 23 of 25 gate checks are `true`, see `product-manifest.yaml` `resolved_manifest_gate`.)

## Coverage matrix

Dispositions: **G** generated (emitted by the compiler from the roots and admitted authority), **X** externally bound (resolved against an admitted external owner record), **R** product-owned residual, **U** unresolved. Digest is the sha256 of the source root unless a narrower digest is named. Root abbreviations: PT `product-topology.yaml` (`ad01c86c`), RS `repository-spec.yaml` (`23a408eb`), WS `workflow-spec.yaml` (`71b294d6`).

| # | Obligation | Source pointer | Disp. | Emitted artifact / binding (digest) | Gate / evidence | Owner |
|---|---|---|---|---|---|---|
| 1 | Derived authority lock against admitted v3.47.0 | PT `/build`, CLI `--authority-revision` | G | `semantics.lock.yaml` `12d632c8…`; 7 catalogs at `95015fcb` (blob SHAs in lock) | `derived_authority_lock_verified: true` | compiler |
| 2 | ProductTopology schema validity | PT `/schema` | G | `product-topology.ir.yaml` `b28cd35d…`; schema `product_topology.schema.yaml` blob `29021246` | `product_topology_schema_valid`, `source_product_topology_valid: true` | compiler / .github |
| 3 | RepositorySpec exact raw-byte topology binding | RS `/product_binding` | G | binds `sha256:ad01c86c…` | `product_topology_exact_binding_current: true` | compiler |
| 4 | ProductKind `dependency` | PT `/product/kind` | X | `.github@95015fcb:semantics/product_kinds.yaml` blob `7f68d961` | `product_kind_resolved: true` | .github |
| 5 | Archetype `semantic-subsystem@1` | PT `/product/archetype_ref` | X | `dependency_archetypes.yaml` blob `88fb55a5` | `product_archetype_resolved: true` | .github |
| 6 | Identity topology / resolution contract | PT `/identity` | X | `l9.contract/identity-topology@1`, `identity-resolution@1`; manifest `/identity` | `identity_topology_resolved`, `identity_resolution_contract_resolved`, `dependency_identity_dimensions_resolved: true` | .github |
| 7 | Product id `l9.cognitive-runtime` vs RS `l9.product/l9-cognitive-runtime` continuity; destination availability | RS `/unknowns/material/0` (U02R) | U | manifest keeps both coordinates (`/product/id`, `/identity/dimensions/product`) | listed unresolved | factory / repo owner (publication facts) |
| 8 | Capability `mission-demand` + inbound port + public programmatic surface | PT `/capabilities`, `/ports`, `/interfaces` | G | manifest `/capabilities`, `/ports`, `/interfaces` | `capability_closure_resolved`, `required_ports_resolved`, `required_adapters_resolved: true` | compiler |
| 9 | Behaviour behind `mission-demand` | PT `/capabilities`, WS `/passes` | R | none emitted (no implementation lowering for dependency) | — | Cog implementation lane (W4) |
| 10 | Architecture: `dependency-package@1` required pattern | PT `/architecture` | X | pattern ref, manifest `/architecture` | `architecture_obligations_resolved: true` | .github |
| 11 | Hard constraints / provider independence | PT `/requirements/hard_constraints`, `/providers` | G | manifest `/requirements`, `/providers` | `hard_requirements_resolved`, `provider_bindings_admissible: true` | compiler |
| 12 | Admission requirements / authority | PT `/admission` | X | `l9.authority/product-admission`; `decision_ref: null` (no admission made) | `admission_requirements_resolved`, `admission_authority_resolved: true` | .github admission owner |
| 13 | Workflow contract coordinate via RepositorySpec single-file coordinate (pack G04) | RS `/source_surfaces` → `l9.cognitive-runtime.contract/mission-demand@1` → `workflow-spec.yaml` | G | `repository-spec.ir.yaml` `/…/workflow/0`; manifest `target_contract_closure_digest: sha256:8c5f15f8…` | `repository_source_surfaces_resolved: true` | compiler |
| 14 | WorkflowSpec / RepositorySpec owner scope (schema from compiler's assumed-admitted bundle) | PT `/unknowns/material/0`, RS `/unknowns/material/1`, WS `/unknowns/material/0` (U03 ×3) | U | — | listed unresolved | .github semantic owner + compiler CTO |
| 15 | Executable predicate / realization binding for the workflow | WS `/unknowns/material/1` (U04) | U | `workflow-spec.ir.yaml` `69998291…` is IR only, no lowering | listed unresolved | compiler (capability) / binding owner |
| 16 | Conformance class `core` covers archetype obligation | PT `/conformance/required_classes` | X | class list vs archetype classes | `conformance_requirements_resolved: true` (by design a profile is required only when declared: `compiler.py:2573-2577`) | .github |
| 17 | Conformance profile, fixtures, conformance IR for `core` | PT `/conformance/profile_refs` (empty), PT `/unknowns/material/1` (U04) | U | manifest `/conformance/compilation`: fixtures `schema_unbound`, conformance `stage_12_not_compiled`, `profile_refs: []` | listed unresolved; run3-conf binds nothing | l9-conformance owner |
| 18 | Required birth closure (final_conformance_required: true) | PT `/conformance/final_conformance_required` | U | run4-closure refusal: no target binding for `dependency` | `birth-closure` exit 2 | .github binding owner + compiler CTO (red witness RW-1) |
| 19 | Repository structure realized (`src/`, `tests/`, `.l9/`) | RS `/repository_structure/implementation_roots` | U → R | none (semantic-only seed) | `repository_structure_realized: false` (`compiler.py:1388-1395`, `:2582`) | Cog implementation lane (W4) |
| 20 | Packaging build system | RS `/packaging/build_system: unknown`, RS `/unknowns/material/2` (U05) | U | manifest echoes `build_system: unknown` | listed unresolved | Cog product owner; factory (activation part) |
| 21 | No hard semantic gaps | all `/unknowns/material/*` | U | 7 entries | `unresolved_hard_semantic_gaps_empty: false` (`compiler.py:2584`) | per rows 7, 14, 15, 17, 20 |
| 22 | Compiler-core contract catalog | RS (none declared) | — | manifest `/compiler_contracts`: `declared_refs: []`, `catalog_digest: null`; not applicable, nothing declared | — | — |
| 23 | Governance profile separate from identity | PT `/identity` | G | — | `governance_profile_separate_from_identity: true` | compiler |

## Refusal classification

| Refusal | Class | Why | Route |
|---|---|---|---|
| `resolved_manifest_gate:repository_structure_realized` | local spec gap (product-owned residual) | Declared roots do not exist in a semantic-only seed. The compiler is right to refuse, and it fakes nothing. | W4 realization |
| U02R (RS) | local spec gap: publication-only fact | Name availability and identity continuity are factory and owner facts, not compile facts | factory / W6 |
| U03 (PT, RS, WS) | global meaning gap: schema owner not admitted (corrected from "binding gap: owner scope" at audit F103-1) | The schema meaning has no admitted owner, so there is nothing for a binding to bind to. `.github@95015fcb semantics/product_topology.schema.yaml:546-548` disclaims the RepositorySpec schema, and `l9.schema/workflow-spec@1` / `l9.workflow-calculus/global@1` exist only in the compiler's `assumed_admitted_bundle` (engine `semantics.lock.yaml:2-10,85-86`). See UNKNOWNS.md. | .github semantic owner (admission) + compiler CTO |
| U04 (PT) | conformance gap | No independent `core` profile is declared or bound for this dependency | l9-conformance owner |
| U04 (WS) | binding gap | No admitted executable binding for the workflow's predicates | binding owner / compiler CTO |
| U05 (RS) | local spec gap (+ factory compatibility, see W3) | `build_system: unknown` is declared by the product | Cog owner; factory |
| `birth-closure` UNRESOLVED_REFERENCE (run4) | **binding gap** (primary) and **compiler-owned capability gap** (secondary): RW-1, the compiler part **closed at `4bd4a711`** (DEP-C #107) | The catalog at `95015fcb` has six `class: target` entries. Only `:154` `l9.binding/python-gate-node@1` carries an `applies_to.product_kind` (`node`). Separately, `passes/binding_selection.py:22-23,38-42` admits only `technology: python` + `transport_technology: gate-sdk` as a lowering, so a future dependency binding of another transport would not be selected either. | .github binding owner; compiler CTO |

U03 is the only global meaning gap. It concerns admission of schemas that already exist (an owner is missing), not new meaning: no representation-loss counterexample was found, and no new global primitive is proposed. No compiler output contradicted the roots.

## RW-1 — red witness (recorded at `61236699`; **closed at `4bd4a711`** by DEP-C #107)

Status: closed. DEP-C #107 (squash `4bd4a711`) made target-binding selection product-kind aware and lets birth closure realize a Dependency without the Node stage. RW-1 is no longer an open gap. The remaining refusal, that no admitted target binding exists for `dependency`, is the binding gap `.github#305`. A rerun of this compile at the new main is the next lane, in its own PR. The record below is kept as observed at `61236699`.

A dependency product that declares `final_conformance_required: true` cannot obtain a required birth closure from the engine at `61236699`.

Command: run4-closure above, exit 2. `W2/run4-closure/out/birth-closure.stdout`, verbatim:

```yaml
diagnostics:
  field: --target-binding
  product_kind: dependency
  required_target:
    technology: python
    transport_technology: gate-sdk
  revision: 95015fcb19fa5125073d38b1f706088676853598
message: the pinned binding catalog declares no target binding for this product kind
status: refused
typed_failure: l9.semantic-compiler.error/UNRESOLVED_REFERENCE
```

Expected for a resolved local-composition dependency: a closure whose lowering is a dependency package with no Gate transport, or a typed refusal naming the missing dependency binding. Observed: the refusal names a Gate-SDK target, the only lowering the selection code knows. The refusal fails closed, which is correct. It is still the engine-side half of pack G08, see W3-FACTORY-PROBE.md. This lane does not change `binding_selection.py`, the catalog, or the inputs.

## Not run

`node-build`, `implementation-build`, `repo-contracts`, and any `--target-binding l9.binding/python-gate-node@1`: out of scope (NON-GOALS). W01–W14 conformance witnesses: NOT RUN (W5). Independent behavioural review of the native interpretation: NOT RUN; nothing was lowered to review.
