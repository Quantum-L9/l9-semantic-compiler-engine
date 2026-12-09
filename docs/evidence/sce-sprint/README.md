# SCE rapid usability sprint: evidence

Compiler-local evidence only. Nothing here is a conformance verdict or an independent assurance claim.

## Generated behavioural-test mutation witness (S4)

- Record: [`mutation_witness.l9-state-354a177.json`](mutation_witness.l9-state-354a177.json)
- Tool: [`tools/mutation_witness.py`](../../../tools/mutation_witness.py)
- Catalog: [`tests/fixtures/mutation/l9-state-354a177.yaml`](../../../tests/fixtures/mutation/l9-state-354a177.yaml) (`sha256:8b487413…`)
- Specimen: frozen `tests/specimens/l9-state-354a177`. Each mutation is applied to a disposable copy; the specimen archive is never modified.
- Authority: `Quantum-L9/.github@575ed15e` (v3.48.0, the latest admitted)
- Runner: l9-conformance `42dcd69`, which ran the compiled suite (`sha256:512e9f05…`)

| Measure | Value |
|---|---|
| Baseline cases | 73 pass, 1 unresolved (74 generated) |
| Mutants | 6 (5 expected killed, 1 control) |
| Killed as expected | 5 / 5 |
| Killed by an assertion `fail`, not only an `error` | 3 |
| Control survived | 1 / 1 |
| Status | `witness_passed` |

Denominators were rechecked by `tests/test_generated_suite_traceability.py` (16 passed): 74 cases, 27 fixture-replay laws, 31 obligations, 74/74 traced, 22/27 laws asserted.

### Limits

- The baseline has one unresolved case, and 7 of 31 obligations are unresolved, so a rehearsal reports `rehearsal_failed` by design. That is rehearsal, not conformance.
- Independent conformance of real State@354a177 ends in `error`: `product-topology.yaml` is not laid out (G1-D). Unblocking it needs harness-surface@2 to be admitted in Quantum-L9/.github (a v3.49+ candidate, not admitted) and State to declare `data_files`.
- Two kills (tenant-key, fence-not-incremented) surface only as `error` (a pydantic bound), not as an assertion failure.

## Governed product evolution witness (S5)

- Record: [`evolution_witness.l9-state-354a177.json`](evolution_witness.l9-state-354a177.json)
- Tool: [`tools/evolution_witness.py`](../../../tools/evolution_witness.py)
- Catalog: [`tests/fixtures/evolution/l9-state-354a177.yaml`](../../../tests/fixtures/evolution/l9-state-354a177.yaml)
- Predecessor: the frozen State@354a177 specimen. Each successor is a disposable copy carrying exactly-once edits.
- Stages: `product-build`, `implementation-build`, `repo-contracts` (in-process CLI, `--source-root`) and the rehearsal suite compilation, giving 91 keyed outputs, of which 74 are generated cases.
- Determinism: the predecessor was compiled twice with byte-identical results.

| Successor | Stage codes | Regenerated | Byte-identical | Generated cases |
|---|---|---|---|---|
| `repository-mission-summary` (RepositorySpec text) | as predecessor | 9 | 82 | 0 changed / 74 |
| `fixture-case-undeclared` (fixture bytes, no redeclared digest) | suite **refused** (`product_file_digest_mismatch`) | — | — | none generated |
| `fixture-case-governed` (fixture + topology fixture digest + RepositorySpec topology digest) | as predecessor | 7 | 84 | **1 changed / 73 identical** |

Status: `witness_passed`; every expected change and every expected non-change held.

### Findings

- A semantic edit propagates only through declared digests. A fixture change regenerates exactly one generated case, but only once the topology redeclares the fixture digest and the RepositorySpec redeclares the topology digest. Without both redeclarations, compilation refuses.
- `implementation-ir.yaml` changes on any product-input change, because it binds `manifest_digest`. That is a provenance change, not a content change.

### Limits

- The witness measures what was regenerated; it does not reuse stages. The prior-receipt machinery (`engine/incremental.py`) serves only the projection `compile`, and product stages rebuild everything on each run. Product-stage reuse is a remaining obligation and is not claimed.
- The successor edits are authored evidence on disposable copies. They are not State semantics and nothing upstream was changed.

## Admitted-capability census (S6)

- Latest admission: Quantum-L9/.github semantic foundation **v3.48.0** (ADR-045, owner-confirmed 2026-12-06), which the compiler lock pins at `575ed15e` ([`semantics.lock.yaml`](../../../semantics.lock.yaml)). As of `.github` main `2dc0210` (2026-12-09), no later admission ADR exists.
- The v3.49.0–v3.55.0 successors are candidates and are not admitted.
  - Those carrying a capability the compiler already models stay behind their candidate gates and are not consumed as authority: `l9.schema/implementation-ir@2` ([`passes/implementation.py`](../../../src/l9_semantic_compiler/passes/implementation.py)) and `l9.harness-surface/v2` `data_files` (emitted only from a declared `conformance.harness_surface_ref`).
  - The others (`python-dependency-package` binding, `workflow_spec.schema`, `port_obligation_ir`, `selector_model_v2`, `ir_catalog`) are not consumed at all.
- Consequence for State: the independent conformance run stays at `error` until harness-surface@2 is admitted and State declares `data_files` (G1-D). This sprint admitted nothing and widened no gate.

## Integrated qualification and second product (value extraction)

Integrated tree: `main` at `97a6217`, after #154, #156, #157, #158, #159, #161 and #162 landed. #160 was closed as superseded because it added no diff over `main` + #159. The same commands as [`docs/PRODUCT-REHEARSAL-GUIDE.md`](../../PRODUCT-REHEARSAL-GUIDE.md) were used for every product, with no product-specific compiler change.

### l9-state @354a177

| Step | Result |
|---|---|
| `product-build` | exit 2: it names the unprovenanced roots `contracts/`, `src/` and `tests/` |
| `implementation-build` | `realizable`, with `python-gate-node@1` auto-selected |
| `repo-contracts` | `emitted` |
| `birth-closure --source-revision 354a177e…` | `closure_compiled` |
| Generated suite | 73 of 74 cases pass and 1 is unresolved (`state.create.transport_idempotency_key_must_match_operation`, G3). Of 31 obligations, 24 pass and 7 are unresolved. The record says `rehearsal_failed` by design. |
| Independent runner (l9-conformance @42dcd69) | `overall_verdict=error`, `birth_passable=false`, receipt `sha256:0d664a46fee78e10791ebc8d1953b1521253749e7742983c7c8b92cfbade540c` |
| Mutation witness | `witness_passed`: 5 of 5 mutants killed (3 by assertion) and the control survived |
| Evolution witness | `witness_passed`: the governed successor changes 1 of 74 cases |

### Second real product: l9.semantic-compiler (this repository)

- `repo-contracts`: `emitted`; each projection is reported `not_admitted`.
- `product-build`: names its unrealized roots.
- `implementation-build`: refused. At `575ed15e` there is no target binding for product kind `dependency`. The `python-dependency-package` binding is a candidate pending admission at Quantum-L9/.github#305.
- No fixture cases are declared, so no behavioural suite exists to generate.

### Candidate specimen: content-to-record

- `product-build`: names its 6 declared material unknowns.
- `implementation-build`: refused by the resolved-manifest gate.
- `repo-contracts`: `emitted`.

### l9-graphiti-memory

This repository declares a `product-topology.yaml` and was the intended second runtime product. Reading it was denied in this session, so it was not run. That is a missing permission, not a compiler result.

### Smallest external unblockers for State realization

| Gap | Owner | Smallest unblocker |
|---|---|---|
| G1-D | Quantum-L9/.github, then l9-state | admit `l9.harness-surface/v2`; State declares `data_files` |
| G3 | Quantum-L9/.github fixture IR | a fixture-context transport idempotency key |
| G4, G5 | l9-conformance | static and runtime qualifiers |
| G8 | l9-state | a fixture profile |
| G9 | l9-ci-core | `pip-audit` |
| Self-product binding | Quantum-L9/.github#305 | admit the `python-dependency-package` binding |
| SonarCloud (not a required check) | l9-ci-core#472 | restore the organization quota |

None of these was implemented around. The release hold stands: no tag, release or deployment was made.

### Integrated baseline (release candidate, not released)

- Source: `main` at `97a6217`, version `0.20.0`.
- `SOURCE_DATE_EPOCH=$(git log -1 --format=%ct) python -m pip wheel --no-deps .` produced the same bytes on two builds: `sha256:0b6f9e173631de83333958a01f4aa81a3ca63dfb7acfaf2a26b75086789689e0`. A build without the pinned epoch differs only in its timestamps.
- In a fresh venv, the installed `l9-semantic-compiler` on the prepared State gave the same results as the source tree. `product-build` exits 2, `implementation-build` and `repo-contracts` exit 0, and `birth-closure` compiles the closure.
