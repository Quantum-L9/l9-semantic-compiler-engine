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
