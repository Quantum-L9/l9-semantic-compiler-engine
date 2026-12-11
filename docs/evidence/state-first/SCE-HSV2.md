# SCE-HSV2 (B13): harness-surface v2 `data_files` on State main

Lane brief: [`docs/campaigns/state-first/SCE-HSV2.spec.md`](../../campaigns/state-first/SCE-HSV2.spec.md).
Obligation: ADR-046:94 (Quantum-L9/.github `88f6f96`, v3.55.0), "Consume harness data files and execute
State conformance".

Evidence grade: **candidate authority rehearsal**. These are observations, not admission and not
qualification (L9-EVIDENCE-001, L9-ASSURANCE-001).

## What already existed (reused, not rewritten)

ADR-046:71 records "the compiler does not consume `data_files`". That row was measured against compiler
`main` `2a8fc06` (0.20.0, ADR-046 "Unresolved"). Compiler #165 (`c45df60`, G1-D) has since added
consumption. This lane adds no consumption code.

| Concern | Existing code |
|---|---|
| v2 document rules (form, existence, emission) | `src/l9_semantic_compiler/passes/harness_surface.py:68-236` |
| Surface resolution through the bound raw-bytes digest | `src/l9_semantic_compiler/passes/driver_factory.py:166-186` |
| Emission of exactly the declared files, each bound by sha256 | `src/l9_semantic_compiler/passes/driver_factory.py:219-276` |
| v2 schema pin read only for a v2 surface | `src/l9_semantic_compiler/product/birth_closure.py:148-202` |
| Pin record | `src/l9_semantic_compiler/resources/conformance/HARNESS_SURFACE_V2.yaml` |

### Schema bytes: candidate pin vs admitted

`semantics/harness_surface_v2.schema.yaml` has git blob `fc818239b55e4a354a271eddc30f7c1186ca98e1` at both
`be3bc27` (the v3.51.0 candidate the pin names) and `88f6f96` (admitted v3.55.0). Its sha256 is
`7d9cf953db203507eac51fd4af47baae570ba89727f56a9de37e7e2e3b3b5750` at both. The vendored bytes equal the
admitted bytes. The pin record still says `authority_status: candidate_not_admitted`, `revision: be3bc27`,
`release: v3.51.0`. Re-pinning is lane B12's (SCE-REPIN); this lane changes no pin or lock.

## Tests added

`tests/test_harness_surface_v2_data_files.py`. v1 and v2 documents were already covered there and in
`tests/test_harness_data_files.py`; the three negatives below are new:

| Test | Asserts |
|---|---|
| `test_a_v2_surface_with_a_mismatched_digest_declares_no_data_file` | with the surface digest mismatched, the emitter emits nothing and `harness_data_files_undeclared` stays open |
| `test_a_v2_surface_whose_bytes_drift_from_its_digest_refuses_the_closure` | `birth-closure` exit 2, no `closure.json`, refusal `product_file_digest_mismatch` on field `harness_surface` |
| `test_a_v2_declared_but_absent_data_file_refuses_the_closure` | `birth-closure` exit 2, no `closure.json`, refusal under the existence rule naming the absent path |

Targeted run: `pytest tests/test_harness_surface_v2_data_files.py tests/test_harness_data_files.py`:
40 passed. Full suite NOT RUN locally (CI owns it).

## Run 1: State main × compiler main (pin still candidate)

Command: `tools/g1d_state_witness.sh <l9-state> 3ec2157 <compiler> c45df60 <out> <python>`. That script
reads git objects only, then runs `birth-closure` followed by `l9-conformance-run --timeout 60`.

| Component | Version |
|---|---|
| State | `3ec2157c5191895dd21a623484de61a80cf475dd` (main) |
| Compiler | `c45df60d65e647424a8e17a04a0c981df3264cdf` (main, 0.20.0) |
| Runner | Quantum-L9/l9-conformance `21dfe59` (main), pytest 9.1.1 |
| Gate SDK | `constellation-node-sdk` tag `v1` |

| Result | Value |
|---|---|
| `birth-closure` exit | 0 |
| Closure | `l9.conformance-closure/v1`, digest `sha256:1748b351…c893`, `authority_status: candidate_not_admitted` |
| `harness_surface_v2` binding in closure | ref `l9.harness-surface/v2`, digest `sha256:7d9cf953…5750`, source `.github@be3bc27` v3.51.0, `candidate_not_admitted` |
| `driver_factory.data_files` | `contracts/STATE_HARNESS_CONTRACTS.yaml` (`sha256:479614a0…ab5c`), `contracts/STATE_HARNESS_SURFACE.yaml` (`sha256:445cb49b…f968`), `product-topology.yaml` (`sha256:6c4084c8…1fc9`) |
| Harness files bound by the runner | 7 (the harness root plus the 3 declared data files) |
| `l9-conformance-run` exit | 1 |
| Cases | 131 pass |
| Obligations | 24 pass, 7 unresolved (31 total) |
| Overall verdict | `unresolved`, `birth_passable=false`, grade `candidate_authority_rehearsal` |
| Receipt | `receipt_digest` `sha256:b226ef6ac39ada0d5c59bdb6f0ff96863a5a130e308a8fcd24cbb7034c6f8d07` |

The first attempt ran in an environment without pytest. Every case came back `error` ("no junit report
produced"). That was an environment defect in the runner venv, not a product result. The run above
installed the runner's pinned pytest 9.1.1.

### Remaining refusals and open obligations, by owner

`birth-closure` refused nothing. The runner's `birth_gate` names these:

| Obligation | Class | Owner |
|---|---|---|
| `obl.STATE-IDEMP-001`, `obl.STATE-GATE-001`, `obl.STATE-PROBLEM-001` | `fixture_replay`, unresolved | fixture-context idempotency (G3, .github#304 / candidate #346): fixture-ir@2, lane B9 |
| `obl.STATE-DOMAIN-001`, `obl.STATE-PROVIDER-001`, `obl.STATE-BIRTH-001` | `static_inspection`, open evidence | outside this lane (G4/G5 evidence obligations) |
| `obl.STATE-BUDGET-002` | `external_runtime_evidence`, open evidence | outside this lane (G4/G5 evidence obligations) |
| grade capped at `candidate_authority_rehearsal` | closure `authority_status: candidate_not_admitted` | admitted pins: lane B12 (SCE-REPIN). G1 provenance (CNV-17, FND-L2) |

No obligation errors, and no data-file setup error (the G1-D `FileNotFoundError: product-topology.yaml`
class) occurs on State main.

## Run 2: State main × this lane on B12's admitted pin

This lane stacks on B12 (SCE-REPIN r2, compiler#176, branch `claude/sce-repin-v3-55-r2`, head `94d9191`).
B12 re-pins `resources/conformance/HARNESS_SURFACE_V2.yaml` to `authority_status: admitted`, source
`.github@88f6f96c2c1d7b61d7be3ede05df603f2174110b` v3.55.0, and leaves the schema bytes unchanged.

An earlier run of this section, on superseded B12 #172 (`a42aacf`) and State `0672443`, gave the same
verdicts (receipt `sha256:ce5bc46b…`).

Command: `tools/g1d_state_witness.sh <l9-state> ee0f468 <compiler> 3fffa32 <out> <python>`, with the same
runner, pytest and Gate SDK as Run 1.

| Component | Version |
|---|---|
| State | `ee0f4684aad9087c2d22a3df624801d5fd9b4a84` (main; it moved from `3ec2157` between the runs) |
| Compiler | `3fffa329d2ae94551677d1ab55af907765585f00` (this lane on B12 r2 `94d9191`) |

| Result | Value |
|---|---|
| `birth-closure` exit | 0 (`status: closure_compiled`) |
| `harness_surface_v2` binding in closure | ref `l9.harness-surface/v2`, digest `sha256:7d9cf953…5750`, source `.github@88f6f96` v3.55.0, **`admitted`** |
| Closure | digest `sha256:bbf2b1cc…73f9`, `authority_status: candidate_not_admitted` (see below) |
| `driver_factory.data_files` | the same 3 files and digests as Run 1 (State did not change them) |
| Harness files bound by the runner | 7 |
| `l9-conformance-run` exit | 1 |
| Cases | 131 pass |
| Obligations | 24 pass, 7 unresolved |
| Overall verdict | `unresolved`, `birth_passable=false`, grade `candidate_authority_rehearsal` |
| Receipt | `receipt_digest` `sha256:a129dc3915b927289828419a9c135ddba25529bf8016721194f6b4663f42d814` |

Targeted tests on `3fffa32`: `tests/test_harness_surface_v2_data_files.py`,
`tests/test_harness_data_files.py` and `tests/test_witness_state_unmodified.py` gave 42 passed.

### Remaining refusals after the admitted v2 pin

`birth-closure` refused nothing. The same 7 runner obligations stay open, with the same owners as in Run 1.
The v2 pin no longer caps the closure. It is still `candidate_not_admitted`, and the grade still caps at
`candidate_authority_rehearsal`, because `resources/conformance/BINDING.yaml`
(`l9.binding/conformance-closure@1`: fixture-ir v1, conformance-ir v1, harness-surface v1) still names
`.github@41df652` v3.40.0 `candidate_not_admitted`. B12 did not re-pin that binding. It is a pin, so it is
outside this lane: the fixture-ir successor is fixture-ir@2 (B9), and the authority provenance is G1
(CNV-17, FND-L2).
