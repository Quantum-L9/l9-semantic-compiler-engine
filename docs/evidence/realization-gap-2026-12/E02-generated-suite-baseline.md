# E02 — W0 generated-suite baseline (TASK-003 replay at `bc1c74c`)

This record reproduces the DevPack's W0 generated-suite baseline for
`TASK-003` (execute the rendered suite end to end) against the specimen
`tests/specimens/l9-state-711da68`. `E01-pr62-disposition.md` §3 disposes PR #62
DevPack `TASK-003`, `TASK-008` and `TASK-010` as **Replay** at Gate_SDK
`bc1c74c06d70126e82eba73c47df8f2f2af4bc2b` with l9-conformance
`b9d8153797f053712443e96b328cd49babe4f856`; this E02 record is the first half of
that replay — the W0 baseline observation.

Specimen provenance: `tests/specimens/l9-state-711da68` is an l9-state product
snapshot carried from `Quantum-L9/l9-wip`, not a revision of `Quantum-L9/l9-state`.
Its `SPECIMEN.yaml` records `provenance.source_repository: Quantum-L9/l9-wip`,
`source_pull_request: Quantum-L9/l9-wip#39` and `source_revision:
711da6842378eea88d5dace26ffa48bedd632a7b`; `711da68` in this record always means
that l9-wip commit.

The DevPack `TASK-003` objective (read with `git show
020c6304c81f24ccdd640d836679ea3f39fd6a72:docs/campaigns/L9_Semantic_Compiler_Test_CoGeneration_DevPack_v1.2.3/campaign/CAMPAIGN_SOURCE.yaml`,
never checked out, never modified) is: build the rehearsal venv with
`tools/build_rehearsal_venv.py --pin
constellation-node-sdk=git+https://github.com/Quantum-L9/Gate_SDK.git@bc1c74c06d70126e82eba73c47df8f2f2af4bc2b
--with pytest==9.1.1` plus l9-conformance at
`git+https://github.com/Quantum-L9/l9-conformance.git@b9d8153797f053712443e96b328cd49babe4f856`,
compile the Phase A birth-closure, run l9-conformance `run_closure` with the
rehearsal interpreter, and record the W0 baseline receipt with per-case verdicts.

## Status: `blocked` (run performed; the record cannot be `baseline_observed`)

Owner decision D6 ("yes authorize the E02 rehearsal run") authorized the run. It
was performed at `main` `10421e66b1f0b80b1a6a9250e6ae1b43d5c0f924` (the merge of
PR #78), with the venv, receipt and rehearsal output in a scratch directory
outside the worktree. No file under `tools/**` or `src/**` was changed.

An earlier attempt (before D6) was refused by a worker permission ceiling before
any command ran; that attempt fetched nothing and claimed nothing.

### What ran, exactly

1. Venv build, the recorded command (scratch paths shown as `<scratch>`), exit 0:

   ```
   python3 tools/build_rehearsal_venv.py <scratch>/venv tests/specimens/l9-state-711da68/repository-spec.yaml <scratch>/venv-receipt.json --pin constellation-node-sdk=git+https://github.com/Quantum-L9/Gate_SDK.git@bc1c74c06d70126e82eba73c47df8f2f2af4bc2b --with pytest==9.1.1
   ```

   Receipt `E02/rehearsal/venv-receipt.json`, file digest
   `sha256:0037587a99993b0d622df11fe37b063ec1b5d78f36c05974eb3a810aaf52b3ff`:
   Python 3.13.18, pip 26.2.2, 35 installed distributions. Its requirement list is
   the specimen's five declared runtime dependencies (the Gate_SDK one replaced by
   the pin) plus `pytest==9.1.1`. The only VCS install is `constellation-node-sdk`
   1.3.2 at commit `bc1c74c06d70126e82eba73c47df8f2f2af4bc2b`, which equals the pin.
   **No `l9-conformance` distribution is installed.**

2. Rehearsal with execution (the run of record in `tools/rehearse_product.py`'s
   docstring), printed `rehearsal_failed`, exit 0:

   ```
   python3 tools/rehearse_product.py tests/specimens/l9-state-711da68 --compiler-root . --schemas tests/specimens/github-semantics-f1-v3.40.0/semantics --authority-revision Quantum-L9/.github@44e02a090ea0e27f91c8fe3c245e2033ad80699f --driver l9_state_conformance_harness.driver:create_driver --python <scratch>/venv/bin/python --venv-receipt <scratch>/venv-receipt.json --timeout 900 --out <scratch>/out
   ```

   `tools/rehearse_product.py` executes the suite through
   `tools/run_conformance_suite.py` (`run_suite`), so the suite runner ran inside
   this command and was not invoked separately. The T5-E check found the
   interpreter's installed set equal to the receipt (`refusals: []`), and the
   record's `venv_receipt_sha256` equals the receipt digest above.

### What it observed

From `E02/rehearsal/rehearsal_record.json` (`stages.execution.status: completed`)
and `E02/rehearsal/pytest.log` (`1 failed, 73 passed, 1 warning in 3.76s`):

| Quantity | Value |
|---|---|
| Fixture cases collected (`case_total`) | 74 |
| `valid_pass` | 73 |
| `skip` (unresolved) | 1 |
| `compile_error`, `dependency_install_refusal`, `runner_error`, `fixture_setup_error`, `assertion_failure` | 0 each |
| Executed cases (`case_total - skip`) | 73 |
| Obligations in `conformance_ir` (31): `pass` / `unresolved` | 24 / 7 |

The 73 executed cases equal the denominator that `E01-pr62-disposition.md` §2.3
states (74 fixture cases minus 1 unresolved).

The one non-passing case, classified per rule 95:

- `state.create.transport_idempotency_key_must_match_operation` is class `skip`
  (unresolved, never executed). pytest reports it `FAILED` because the rendered
  suite raises `conftest.L9Unresolved` for a non-executable disposition
  (`blocked_by: urn:l9:state:unknown:FixtureContextTransportIdempotencyKey`). The
  fixture IR's `unresolved` entry gives the cause: the `fixture_ir@1` invocation
  context declares only `tenant_ref`, `principal_ref`, `authorization_ref` and
  `budget_ms`, so a Gate transport `idempotency_key` that differs from
  `request.operation_id` cannot be expressed. Owner: `Quantum-L9/l9-state` (the
  specimen's single unresolved case); the expressibility limit is the
  `fixture_ir@1` context surface. This is the expected outcome of an unresolved
  case, not a product defect.

The seven `unresolved` obligation verdicts (`STATE-BIRTH-001`, `STATE-BUDGET-002`,
`STATE-DOMAIN-001`, `STATE-GATE-001`, `STATE-IDEMP-001`, `STATE-PROBLEM-001`,
`STATE-PROVIDER-001`) are the rehearsal's obligation-level aggregation. They are
reported as observed and are not case counts.

### Digests bound from the executed suite

`tools/rehearse_product.py` writes no fixture IR file. The executed suite's
fixture IR was therefore regenerated by the same in-process stages 1-6
(`l9_semantic_compiler.product.rehearsal.rehearse`, with the same specimen copy,
schemas, authority revision and driver; no product code is imported) and written
to `E02/rehearsal/fixture-ir.json`. It is bound to the run, not assumed:

- its semantic digest is
  `sha256:110ab24c2b8fafadeec2a07476d29c5b5ab5f2a24946ce04eafcb6d4d1e8f5a7`,
  equal to the run's `digests.fixture_ir` and to `conformance_ir.json`
  `subject.fixture_ir_digest` and `provenance.fixture_ir_digest`;
- its `subject.closure_digest` and `provenance.closure_digest` are both
  `sha256:7ba974518f3c4a2a35bb32c7d848583e56c3584ca8fe617204bc960e5534fd8f`,
  equal to the run's `digests.product_manifest_closure`;
- the suite it renders is byte-identical to the four executed suite files.

So `suite_digest = sha256:110ab24c…f5a7` and
`closure_digest = sha256:7ba97451…fd8f` are available to an observed record.

### Why the committed record is still `blocked`

A `baseline_observed` record carrying exactly the counts and digests above, the
copied receipt and the copied fixture IR was evaluated with
`tools/suite_baseline.py` and refused for exactly one reason:

```
receipt installed l9-conformance commit differs from the declared pin: None != 'b9d8153797f053712443e96b328cd49babe4f856'
```

The cause is that the recorded command cannot install l9-conformance:

- `l9-conformance` is not in the specimen's `packaging.runtime_dependencies`.
- `tools/build_rehearsal_venv.py` refuses a `--pin` that replaces no declared
  requirement, and accepts `--with` only as `name==version`, never a VCS URL.
- No rehearsal tool calls l9-conformance's `run_closure` (it exists at
  `b9d8153`, `l9_conformance/runner.py`), and the rendered suite imports no
  l9-conformance module.

The DevPack `TASK-003` objective includes l9-conformance `run_closure`, so the
gap is between that objective and this repository's rehearsal toolchain. Closing
it needs either a tool change under `tools/**` or a changed checker contract,
and both are outside this lane. The record is therefore `blocked` with that
command and refusal, and claims no count. Every number in this section comes
from the committed evidence files under `E02/rehearsal/`.

## Classification taxonomy and owner routing

A `baseline_observed` record classifies every case the runner attempted into
exactly one of these seven classes, with the raw log line that classifies it.
The table also routes each failure class to its owner; routing is fixed whether
or not any case was observed.

| Class | Meaning | Owner |
|---|---|---|
| `compile_error` | The generated suite (or the product source it imports) fails to collect/import/compile. | `Quantum-L9/l9-state` for subject source, `Quantum-L9/l9-semantic-compiler-engine` for suite rendering |
| `dependency_install_refusal` | A declared or pinned dependency was refused at install time (e.g. a moving ref without a 40-hex pin). | Dependency owner: `Quantum-L9/Gate_SDK` for `constellation-node-sdk`, `Quantum-L9/l9-conformance` for `l9-conformance` |
| `runner_error` | The runner (`l9-conformance@b9d8153` `run_closure`, or the rehearsal pytest wrapper) crashed or wrote no outcome record. | `Quantum-L9/l9-conformance` |
| `fixture_setup_error` | A case's fixture/setup raised before its assertion ran. | `Quantum-L9/l9-state` (fixture/harness) |
| `assertion_failure` | A case ran and its bound assertion failed. | `Quantum-L9/l9-state` (subject behaviour) |
| `valid_pass` | A case ran and every bound assertion passed. | none (no failure) |
| `skip` | A case was collected but skipped (unresolved or runner skip policy). | `Quantum-L9/l9-conformance` (skip policy); the specimen's single unresolved case is owned by `Quantum-L9/l9-state` |

## Counting rule

A `baseline_observed` record classifies **every case the runner collected** into
exactly one of the seven classes above, counted at the revision the run was
performed against, never a worktree carrying unmerged commits. The seven counts
sum to `case_total`. A `skip` is collected but never executed, so
`executed_cases == case_total - skip`; every other class (including
`compile_error` and `dependency_install_refusal`) counts as executed. A run in
which every case was skipped therefore has zero executed cases and is refused.
`tools/suite_baseline.py` enforces this equation. The observed run above,
counted at `10421e66`, satisfies it (73 = 74 − 1), but because the committed
record is `blocked`, the record itself carries no count.

## Record layout

- `docs/evidence/realization-gap-2026-12/E02/baseline.json` — the committed
  baseline record (`status: blocked`), naming its evidence files.
- `docs/evidence/realization-gap-2026-12/E02/rehearsal/` holds the D6 run's
  evidence, copied from the scratch output. File sha256 digests as committed:
  - `venv-receipt.json`: `0037587a99993b0d622df11fe37b063ec1b5d78f36c05974eb3a810aaf52b3ff`
    (byte-identical to the run's receipt)
  - `fixture-ir.json` (regenerated, bound as above): `7d2df8efa86b1c0d7244aed7a6b81f7a935e00432b4112e9f07c9ab257438d72`
  - `rehearsal_record.json`: `8c9b08fb7e74235a028126cd2bd88c622ac91e8108fdf09b75d3c82089fa3458`
    (byte-identical to the run's output)
  - `conformance_ir.json`: `770e96c4d09f16543bbe318b2595d6cd7daeebc9aad50506ba0503be4dd74267`
  - `pytest.log`: `3f5b94770a21b70bc1228af82e22356356de7132b1625df9435bf99761b776f4`

  The last two are whitespace-normalised by this repository's
  `end-of-file-fixer` and `trailing-whitespace` hooks: a final newline was added
  to `conformance_ir.json`, and the trailing space was removed from two
  `pytest.log` lines. As written by the run, their digests were
  `bb134165f981c665431078d9bad5992be347a143f810ec3f0d7e30a6a7c73503` and
  `2db41680fb91623711403c376c59388f74498f8e2548f39a847e35dd6ef37126`. The
  conformance IR's semantic digest is unchanged by this normalisation:
  `sha256:3efc6e59dd51ad86af18b5ce4a96ced2d284938e21116851564e062449d162db`,
  equal to the run's `digests.conformance_ir`.
- `tools/suite_baseline.py` — stdlib-only checker. It accepts a well-formed
  `blocked` record (exit 0, printing `BLOCKED`, never `PASS`). It refuses (exit
  1) any record, `blocked` or `baseline_observed`, whose declared
  `pins.gate_sdk` is not `bc1c74c06d70126e82eba73c47df8f2f2af4bc2b` or whose
  `pins.l9_conformance` is not `b9d8153797f053712443e96b328cd49babe4f856`, even
  when a receipt agrees with the wrong pin. It also refuses a
  `baseline_observed` record with zero executed cases, an `executed_cases` that
  breaks the counting rule above, a count under any class outside the seven
  above, counts that do not sum to the case total, a receipt that lists the same
  distribution more than once (names compared after PEP 503 normalisation), a
  receipt whose installed Gate_SDK or l9-conformance commit differs from the
  pins, a record `suite_digest` or `closure_digest` that is missing, empty or
  not `sha256:` + 64 lowercase hex, a missing, unreadable, wrongly-typed or
  internally inconsistent suite IR (below), and a record digest that does not
  match the one bound from the suite IR (stale).

  **Digest source.** The venv receipt binds only the installed Gate_SDK and
  l9-conformance commits: `tools/build_rehearsal_venv.py` emits no suite or
  closure digest, so requiring digests on the receipt would make every real
  observed run fail. Both digests are bound instead from the evidence of what
  was executed, the compiler-emitted fixture IR of the rendered suite
  (`<out>/conformance/fixture-ir.json`, `l9.fixture-ir/v1`), which an observed
  record names as `suite_ir`. `closure_digest` is that IR's
  `subject.closure_digest`, the consumed ProductManifest closure digest (see
  `FixtureEvidence` in `src/l9_semantic_compiler/passes/fixture_ir.py`), and it
  must equal the IR's `provenance.closure_digest`. `suite_digest` is the IR's
  semantic digest as `engine/canonical.py` computes it, the value the
  conformance IR binds as `fixture_ir_digest`.
- `tests/test_suite_baseline.py` — proves each refusal with its own synthetic
  record, one acceptance, and that the committed `E02/baseline.json` evaluates
  to `BLOCKED`.
- `E02/LANE-SPEC.md` — the acceptance list this lane is held to.
- `E02/scope-disjointness-a04b-e02.json` — the A04b/E02 scope-disjointness proof,
  re-checked against base `42b06ca`.

## Revision provenance

Every commit id cited here resolves on origin or is an other-repository pin
checked by its own owner (the contract pins `bc1c74c06d70126e82eba73c47df8f2f2af4bc2b`,
`b9d8153797f053712443e96b328cd49babe4f856` and `711da6842378eea88d5dace26ffa48bedd632a7b`
are commits of `Quantum-L9/Gate_SDK`, `Quantum-L9/l9-conformance` and
`Quantum-L9/l9-wip` respectively and are not objects of this repository).
The in-repository commits, and the ref each was checked against:

- `42b06ca02b72f3beaaa37a672d68a6312167a1a0` is the contract base. Checked
  against `origin/main`: the GitHub compare API reports `42b06ca...main` as
  `identical` (0 ahead, 0 behind) at the time of this record, so it is
  `origin/main`'s tip and lies on `main`.
- `020c6304c81f24ccdd640d836679ea3f39fd6a72` is the head of open PR #62 (branch
  `claude-mobile/ecstatic-ptolemy-gggprl`). Checked against that PR's head ref,
  not against `main`: it is **not** an ancestor of `42b06ca`. The compare API
  reports `42b06ca...020c630` as `diverged` from merge base `bfdb6bb`, with
  `42b06ca` 44 commits ahead of `020c630` and 1 commit behind it. It is read
  here only with `git show 020c630:<path>` from the PR's ref.

- `10421e66b1f0b80b1a6a9250e6ae1b43d5c0f924` is the revision the D6 run was
  performed against: `origin/main` when the run was performed (the merge of
  PR #78).

No unmerged commit of this worktree is cited, and no compiler source was changed
by this record.
