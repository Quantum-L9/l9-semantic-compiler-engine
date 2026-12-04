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

## Status: `blocked` (the harness now installs at `af00129c` and its runner runs, but the runner's closure cannot be built for this specimen as declared; owner `Quantum-L9/l9-state`)

### Run 3 (DEC-10 OPT-10B): harness `l9-conformance@af00129c` installs; the closure is refused

The owner decided DEC-10 OPT-10B: the harness pin is
`l9-conformance@af00129cd6163be41c8fe858baf964fd4424a0f2`, the merge of #8 on
`Quantum-L9/l9-conformance` `main`. At that commit the harness ships a
pip-installable wheel, its packaged catalog and schemas, and the
`l9-conformance-run` entry point. Run 3 was performed at `main`
`fd4c3981c1ded27c5760e25c6435c23a0ba58484` with every venv and output in a
scratch directory outside the worktree. Gate_SDK is `bc1c74c` (read only through
its pin).

| Step | Command | Exit | Result |
|---|---|---|---|
| venv | `python3 tools/build_rehearsal_venv.py <scratch>/venv tests/specimens/l9-state-711da68/repository-spec.yaml <scratch>/venv-receipt.json --pin constellation-node-sdk=git+https://github.com/Quantum-L9/Gate_SDK.git@bc1c74c06d70126e82eba73c47df8f2f2af4bc2b --with pytest==9.1.1 --harness-pin l9-conformance@af00129cd6163be41c8fe858baf964fd4424a0f2` | 0 | the harness installs: the receipt's `harness` records `l9-conformance` 0.2.0, pinned and installed commit `af00129c…`; the wheel pip built from that commit is `l9_conformance-0.2.0-py3-none-any.whl`, `sha256:51615f85c54b399b43b87b36e02c7e517b0d4f5001908a87fe391e744a00737a` |
| closure | the specimen prepared by `tools/rehearse_product.py`'s `_product_copy`, unchanged, then `python3 -m l9_semantic_compiler birth-closure --output-dir <scratch>/bc-out --source-root <scratch>/bc/l9-state-711da68 --source-revision 711da6842378eea88d5dace26ffa48bedd632a7b` | 2 | refused, `UNSATISFIED_PRECONDITION`, with two refusals (below); no closure written |
| runner | `cd <scratch>/run && <scratch>/venv/bin/l9-conformance-run --timeout 60` (`closure/` empty, `product` is the prepared specimen) | 2 | `REFUSED: no closure at <scratch>/run/closure/closure.json`; no receipt |

`l9-conformance-run` takes no path arguments. It runs `<cwd>/closure/closure.json`
against `<cwd>/product` and writes `<cwd>/receipt.json`. `--harness-pin` is an
argument of the venv build, which records the harness in the venv receipt.

The two closure refusals are the remaining gaps #80 named. Supplying
`--source-revision` (from the specimen's `SPECIMEN.yaml`) cleared #80's third
refusal.

| Refusal | Field | Owner | Correction |
|---|---|---|---|
| `conformance_driver_not_declared` | `repository_structure.conformance_driver` | `Quantum-L9/l9-state` | declare the driver factory (`module:factory`) under the declared conformance harness root in `repository-spec.yaml` |
| `l9.semantic-compiler.error/UNRESOLVED_REFERENCE` | `node-build` | `Quantum-L9/l9-state` | name the callable that registers the inbound adapter's Gate handlers in `product-topology.yaml` (`implementation_ref` is path-only) |

**Measured result.** The runner executed nothing, so no receipt exists. Counting
rule: the denominators are run 1's conformance IR, unchanged
(`E01-pr62-disposition.md` §2.3), 74 fixture cases and 31 obligations. Each is
counted exactly once, in exactly one of pass, fail, error or unresolved, from the
`l9-conformance-run` receipt only. A case or obligation the runner did not
execute is unresolved, owned by the owner of the refusal that prevented
execution. Counted at revision `fd4c3981c1ded27c5760e25c6435c23a0ba58484`:

| | pass | fail | error | unresolved |
|---|---|---|---|---|
| cases (74) | 0 | 0 | 0 | 74 |
| obligations (31) | 0 | 0 | 0 | 31 |

Every unresolved case and obligation is named, with owner `Quantum-L9/l9-state`
and the blocking refusals as reason, in `E02/rehearsal-af00129c/run-record.json`.
Run 1's no-harness outcomes are not counted here.

**Digest-bound receipt.** `E02/rehearsal-af00129c/run-record.json` records:
- the exact harness commit, pinned and installed;
- the wheel's filename and sha256, and that pip built it from source at the pin
  rather than downloading it;
- the venv receipt with its sha256 (`sha256:cc18eaeccfc6afe7ea24935e1afc3f0437c5e503dd624fa4d19b6136fec4df58`);
- the commands, the exit codes and the two refusals;
- the counts and the counting rule;
- the sha256 of every carried log (`harness-install.log`, `birth-closure.log`,
  `runner.log`).

`harness-install.log` and `runner.log` are carried byte-identical to the as-run
logs. `birth-closure.log` differs from its as-run bytes by one trailing blank
line, which the repository's end-of-file hook removed. Its as-run sha256 is kept
in `as_run_log_sha256` (`sha256:b53abfc33cd0a08cb25c5f660ab556c019b48abcd4516349834504c79e823360`),
and `evidence` binds the carried file.

The install blocker of run 2 (`b9d8153`, owner `Quantum-L9/l9-conformance`) is
cleared by DEC-10 OPT-10B. `baseline.json` stays `blocked`, naming the closure
refusals, and records the amended harness in its `harness` block. Under DEC-10
OPT-10B the contract pin itself moved to `af00129c`. `tools/suite_baseline.py`'s
`L9_CONFORMANCE_PIN` now names it, and `baseline.json`'s `pins.l9_conformance`
was set from that tool's `EXPECTED_PINS`, not hand-edited. The record and its
checker therefore name the same harness that was installed and run.

This record serves PR #62 DevPack v1.2.3's native tasks `TASK-003` (execute the
rendered suite end to end), `TASK-008` (measure displacement and mutation kill)
and `TASK-010` (consume the independent birth gate after execution), all three
**Replay at bc1c74c** (`E01-pr62-disposition.md` §3). Their denominator is kept
unchanged from `E01-pr62-disposition.md` §2.3:

- **D1** over the subject's 27 executable `fixture_replay` laws (law_index 31 =
  27 `fixture_replay` + 3 `static_inspection` + 1 `external_runtime_evidence`);
  `D1_accounted` target 27/27, `D1_asserted` baseline 22/27, target ≥ 24/27.
- **D2** over 74 fixture cases = **73 executable** + 1 unresolved
  (`state.create.transport_idempotency_key_must_match_operation`);
  `D2 = 1 − (handwritten_tests_required / 73)`, hard gate 1.0.
- **D3** = `killed / (killed + survived)`, floor 0.50, `D3 > 0` hard gate.

None of the three tasks is satisfied by this record. TASK-003 requires execution
through the pinned l9-conformance runner, and that runner can be neither
installed at its pin nor fed a closure for this specimen (below). TASK-008 and
TASK-010 depend on TASK-003's receipt.

Two runs were performed, both at `main` `10421e66b1f0b80b1a6a9250e6ae1b43d5c0f924`
(the merge of PR #78), with every venv, receipt and output in a scratch directory
outside the worktree. Gate_SDK is `bc1c74c` in both.

- **Run 1** (owner decision D6, "yes authorize the E02 rehearsal run"): the
  recorded command, which carries no harness. The suite ran; counts are below.
  Its receipt records no l9-conformance harness, so `tools/suite_baseline.py`
  keeps a record built from it `BLOCKED`.
- **Run 2** (the E02-rehearsal-v2 scope change): the same build with
  `--harness-pin l9-conformance@b9d8153797f053712443e96b328cd49babe4f856`
  (added to `tools/build_rehearsal_venv.py` by this PR). The install of that
  exact pin was refused, so no venv carries the harness and the suite never ran
  against it. This is the blocker the committed record names.

An earlier attempt (before D6) was refused by a worker permission ceiling before
any command ran; that attempt fetched nothing and claimed nothing.

### Run 2: the harness pin is refused at install

```
python3 tools/build_rehearsal_venv.py <scratch>/venv2 tests/specimens/l9-state-711da68/repository-spec.yaml <scratch>/venv2-receipt.json --pin constellation-node-sdk=git+https://github.com/Quantum-L9/Gate_SDK.git@bc1c74c06d70126e82eba73c47df8f2f2af4bc2b --with pytest==9.1.1 --harness-pin l9-conformance@b9d8153797f053712443e96b328cd49babe4f856
```

Exit 1, no receipt written. `E02/rehearsal/harness-install.log` is the full pip
output (trailing whitespace stripped; the as-run log's sha256 was
`ab28cea1cd4fb6dcf8ba9ffe701c84605cd6f7ef657ff8479ee0395e320661a6`). pip resolved
the harness to exactly the pin (`Resolved
https://github.com/Quantum-L9/l9-conformance.git to commit
b9d8153797f053712443e96b328cd49babe4f856`), then failed at `Getting requirements
to build wheel`:

```
error: Multiple top-level packages discovered in a flat-layout: ['catalog', 'schemas', 'receipts', 'testdata', 'l9_conformance'].
```

Cause, read from the pin (`pyproject.toml` at `b9d8153`, fetched read-only): it
declares `[project]` but no `[build-system]` and no package discovery, so pip
falls back to setuptools, whose automatic discovery refuses a flat layout with
several top-level packages. Classification: `dependency_install_refusal`, owner
`Quantum-L9/l9-conformance`. This is not a defect of the harness pin mechanism:
the pin resolved to the requested commit, and the build of that commit's source
failed.

This is a recorded install failure of the exact l9-conformance pin, the
condition under which `E01-pr62-disposition.md` names DEC-10 OPT-10B as the
amendment path. Choosing that amendment is not this record's decision; it is
reported here and not exercised.

### The l9-conformance runner: entrypoint, contract, and why it cannot run here

Read-only from `Quantum-L9/l9-conformance@b9d8153797f053712443e96b328cd49babe4f856`:

- **Entrypoint.** `scripts/run_conformance.py` (no path arguments; only
  `--timeout`) runs `l9_conformance.runner.run_closure(ClosureRunRequest)`. Its
  inputs live in fixed places under the checkout's `work/`: the compiler's
  `<out>/conformance/` directory at `work/closure/` (`closure.json`), and the
  product checkout holding the conformance driver harness at `work/product/`. It
  writes `work/receipt.json` (`l9-conformance/conformance-receipt@1`). Exit 0 is
  a pass receipt, 1 a non-pass receipt, and 2 a refusal with no receipt.
- **Contract.** `ClosureRunRequest(closure_path, product_root, source_revision,
  timeout_seconds, python_executable, catalog_index)` (`runner.py:105-114`).
  `verify_closure` checks the `l9.conformance-closure/v1` (`closure.py`): the IR
  raw digest, the fixture IR, the `law_index`, the byte-exact suite file table,
  the node artifact manifest, the ruling-D5 harness binding, and the driver
  digest. Only then does `run` execute each case in a fresh process with
  `python_executable`.
- **The runner runs from its source tree.** `runner.py` resolves
  `REPO_ROOT = Path(__file__).resolve().parents[1]`, `CATALOG_INDEX =
  REPO_ROOT/catalog/INDEX.yaml` and `SCHEMA_FILE =
  REPO_ROOT/schemas/conformance-receipt-1.schema.json`. `catalog/` and
  `schemas/` sit outside the `l9_conformance` package, so the runner needs a
  checkout at the pin. A wheel install would not carry those directories even
  if it could be built, which at `b9d8153` it cannot (run 2).
- **The closure.** The producer is `l9-semantic-compiler birth-closure`
  (`src/l9_semantic_compiler/product/birth_closure.py`, ADR-0007). It was run on
  this specimen as committed (copied and prepared exactly as
  `tools/rehearse_product.py` prepares it, with no declaration changed):

  ```
  python3 -m l9_semantic_compiler birth-closure --output-dir <scratch>/bc-out --source-root <scratch>/bc/l9-state-711da68
  ```

  It exited 2 (`UNSATISFIED_PRECONDITION`, "the product requires a conformance
  closure that cannot be built") with three typed refusals:

  | Refusal | Field | What is missing | Who corrects it |
  |---|---|---|---|
  | `source_revision_not_supplied` | `--source-revision` | the run supplied no source revision | the caller; the specimen's provenance `711da6842378eea88d5dace26ffa48bedd632a7b` supplies it |
  | `conformance_driver_not_declared` | `repository_structure.conformance_driver` | the RepositorySpec declares no driver factory (`module:factory`); `tools/rehearse_product.py` takes it as `--driver`, which `birth-closure` does not | `Quantum-L9/l9-state`: declare `l9_state_conformance_harness.driver:create_driver` in `repository-spec.yaml` |
  | `l9.semantic-compiler.error/UNRESOLVED_REFERENCE` | node-build | the inbound adapter's `implementation_ref` is `src/l9_state/bindings/gate.py`, a module, not the callable that registers its Gate handlers | `Quantum-L9/l9-state`: name the callable (e.g. `src/l9_state/bindings/gate.py::bind_handlers`) in `product-topology.yaml`, with the RepositorySpec's topology digest updated |

  `tests/test_birth_closure.py` reaches a closure only by patching a copy with
  exactly these declarations, plus a deployment block. A rehearsal that did the
  same would assert product declarations the owner has not made, and l9-state is
  read-only here. So the runner was not run over a patched specimen, and no
  runner receipt exists.

Consequently the execution evidence below never went through the conformance
runner. It is bounded, per-case and per-obligation evidence from run 1, and it
is not a conformance receipt.

### Run 1: the suite without a harness

The rest of this section describes run 1. Each case and obligation is
dispositioned individually in `E02/rehearsal/dispositions.json`. That file is
derived deterministically from run 1's `rehearsal_record.json`,
`conformance_ir.json` and `fixture-ir.json`, and it is digest-bound to the
receipt, record, log, suite, closure, conformance IR and outcomes. Nothing in
it is collapsed into a PASS: 73 cases are `observed_pass_bounded`, 1 is
`unresolved`, 24 obligations are `observed_pass_bounded` and 7 are
`unresolved`, each with its reason and owner.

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

The seven `unresolved` obligations are the rehearsal's obligation-level
aggregation and are not case counts. Each is dispositioned here; the reasons
are the conformance IR's own:

| Obligation | Verification class | Disposition and reason | Owner |
|---|---|---|---|
| `obl.STATE-BIRTH-001` | `static_inspection` | unresolved: static inspection is never proven by fixture replay | `Quantum-L9/l9-state` (static evidence) |
| `obl.STATE-DOMAIN-001` | `static_inspection` | unresolved: same | `Quantum-L9/l9-state` (static evidence) |
| `obl.STATE-PROVIDER-001` | `static_inspection` | unresolved: same | `Quantum-L9/l9-state` (static evidence) |
| `obl.STATE-BUDGET-002` | `external_runtime_evidence` | unresolved: external runtime evidence is never proven by fixture replay | `Quantum-L9/l9-state` (runtime evidence) |
| `obl.STATE-GATE-001` | `fixture_replay` | unresolved: a witness case is unresolved (the transport-idempotency case) | `Quantum-L9/l9-state` |
| `obl.STATE-IDEMP-001` | `fixture_replay` | unresolved: same witness case | `Quantum-L9/l9-state` |
| `obl.STATE-PROBLEM-001` | `fixture_replay` | unresolved: same witness case | `Quantum-L9/l9-state` |

These 3 + 1 non-fixture obligations are the 4 laws that D1's denominator
excludes (31 = 27 + 3 + 1). The other 24 obligations are
`observed_pass_bounded`, listed in `dispositions.json`.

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

### Why run 1 cannot be `baseline_observed`

Run 1's command cannot install l9-conformance at all: `l9-conformance` is not in
the specimen's `packaging.runtime_dependencies`, and `--pin` (which stays
strict) refuses a pin that replaces no declared requirement. Its receipt
therefore records no harness. The rendered suite imports no l9-conformance
module, and no rehearsal tool calls l9-conformance's `run_closure` (which exists
at `b9d8153`, `l9_conformance/runner.py`).

A `baseline_observed` record carrying exactly the counts and digests above, the
copied receipt and the copied fixture IR was evaluated. Before this PR's checker
change, `tools/suite_baseline.py` refused it (`receipt installed l9-conformance
commit differs from the declared pin: None != 'b9d8153797f053712443e96b328cd49babe4f856'`).
With the checker as changed here, the same record passes every rule and is kept
`BLOCKED` (exit 0, never `PASS`):

```
BLOCKED
the venv receipt records no l9-conformance harness, so the declared pins.l9_conformance 'b9d8153797f053712443e96b328cd49babe4f856' is not evidenced (build the venv with --harness-pin l9-conformance@b9d8153797f053712443e96b328cd49babe4f856)
```

Run 2 is that build, and its install was refused (above). The committed record
is therefore `blocked` with run 2's command and refusal, and claims no count.
Every number in this section comes from the committed evidence files under
`E02/rehearsal/`.

### The harness pin (this PR's tool change)

- `tools/build_rehearsal_venv.py --harness-pin NAME@<40-hex commit>` installs a
  known harness (`HARNESS_SOURCES`, today only `l9-conformance` from
  `git+https://github.com/Quantum-L9/l9-conformance.git`) at exactly that
  commit, in the same `pip install --report` as the runtime requirements. It is
  recorded under the receipt's own `harness` field (name, source, pinned commit,
  installed commit, version, URL) and never in `requirements`. It is refused if
  it is malformed, unknown, pinned twice, declared by the product as a runtime
  requirement, absent from the install report, or installed at any other
  commit. `--pin` is unchanged.
- `tools/suite_baseline.py` reads the l9-conformance commit from the receipt's
  `harness` entry. A receipt that predates the field is read from `installed`,
  which keeps the existing synthetic receipts valid. A commit that differs from
  `pins.l9_conformance`, or a harness entry that disagrees with its `installed`
  row, is refused. A receipt that records no harness keeps an otherwise valid
  observed record `BLOCKED`, never `PASS`; any other refusal still wins.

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
- `docs/evidence/realization-gap-2026-12/E02/rehearsal/` holds both runs'
  evidence, copied from the scratch output. `harness-install.log` is run 2's
  (sha256 `9dc8bce8783bc61307c07c2df6e53d5cae148e9623d9ab3859db87b4f863c30e`
  as committed). `dispositions.json` is derived from run 1's files (above).
  The rest are run 1's. File sha256 digests as committed:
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
  `pins.l9_conformance` is not `af00129cd6163be41c8fe858baf964fd4424a0f2` (DEC-10
  OPT-10B; `b9d8153797f053712443e96b328cd49babe4f856` before it), even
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
  to `BLOCKED`. The harness tests are appended after the existing ones, which
  are byte-identical: a harness at the pin passes; a harness commit differing
  from the pin, a harness disagreeing with its installed row, and a harness
  recorded twice are refused; a receipt with an empty harness, or with neither
  a harness field nor an l9-conformance row, stays `BLOCKED`; a missing harness
  does not mask another refusal.
- `tests/test_build_rehearsal_venv_harness.py` — the builder without the
  network. `build` runs its commands through a stub that stands in only for the
  processes; requirement composition, report parsing and the receipt are the
  builder's own code. The tests cover: a `--pin` replacing no requirement is
  still refused; a harness pin is installed at its commit and recorded under
  `harness`, not in `requirements`; a build without one records an empty
  harness; a harness installed at another commit, or missing from the report,
  is refused; and malformed, unknown, repeated or product-declared harness
  pins are refused.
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
