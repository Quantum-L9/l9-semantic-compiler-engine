# G1-D witness: State harness data files reach the independent runner

Evidence grade: **candidate authority rehearsal**. `l9.schema/harness-surface@2` is a Semantic Foundation
v3.51.0 candidate (Quantum-L9/.github `be3bc27`, #306), not admitted. Nothing here is admitted qualification.

## Procedure

`tools/g1d_state_witness.sh <l9-state> <rev> <compiler> <rev> <out> <python>` reads committed git objects only
(`git archive`):

1. It exports both repositories.
2. It pins State's authority to the compiler's admitted catalogs.
3. It runs `birth-closure` with the exported compiler.
4. It lays out `work/closure` and `work/product`.
5. It runs `l9-conformance-run --timeout 60`.

| Component | Version |
|---|---|
| Runner | Quantum-L9/l9-conformance `42dcd69`, installed from a `git archive` copy |
| Gate SDK | tag `v1` (`5c1cfc2`) |

## Result

| | Before | After |
|---|---|---|
| State | `354a177` (harness-surface v1) | `597654c` (v2, `data_files` declared) |
| Compiler | `7d14ca7` | `6f82406` (v2 consumption) |
| `birth-closure` exit | 0 | 0 |
| `driver_factory.data_files` emitted | `contracts/STATE_HARNESS_SURFACE.yaml` only | `product-topology.yaml`, `contracts/STATE_HARNESS_SURFACE.yaml`, `contracts/STATE_HARNESS_CONTRACTS.yaml` |
| Cases run | 131 | 131 |
| Case outcomes | 131 error (exit 1) | 131 pass (exit 0) |
| Obligations | 24 error, 7 unresolved | 24 pass, 7 unresolved |
| Overall verdict | `error` | `unresolved` |
| Receipt | `sha256:4ced0a98…` | `sha256:947287dc…` |

### What failed before

The harness, laid out with only the v1-declared data file, fails in `create_driver()` with
`FileNotFoundError: product-topology.yaml`. This reproduces out of the runner on the same bytes. It is the
G1-D missing-data setup-error class, and it is gone after the change.

### What the harness received after

The harness root (4 harness files) and exactly the 3 declared files, each bound by raw-bytes sha256. It did
not receive the product repository.

## Not claimed

`unresolved` is not State conformance, and harness initialization is not full conformance. The 7 unresolved
obligations fall into two groups:

- **Fixture-replay laws:** `STATE-IDEMP-001`, `STATE-GATE-001` and `STATE-PROBLEM-001`. Their only case is the
  G3 case `state.create.transport_idempotency_key_must_match_operation`, which is unresolved until fixture
  context can declare the transport idempotency key.
- **Static-inspection and runtime-evidence laws:** `STATE-DOMAIN-001`, `STATE-PROVIDER-001`, `STATE-BIRTH-001`
  and `STATE-BUDGET-002`. These are open evidence obligations (G4/G5, outside this campaign).

`birth_passable` is false.

## Files

| File | sha256 |
|---|---|
| `receipt-before-state-354a177-compiler-7d14ca7.json` | `31096b7d8bc6be8bed31f4b16e447fc9b976b9868129df0f0a58eaa57ae443bc` |
| `receipt-after-state-597654c-compiler-6f82406.json` | `f18c2a032ce5bb82be208020d735dbef030499803517b05803cb181eda6f5232` |
| `provenance-before.txt` | |
| `provenance-after.txt` | |
