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
