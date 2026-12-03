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

## Status: `blocked`

The run did not start. The first command of the pipeline was refused by this
worker window's permission ceiling before it could build a venv or fetch any pin:

```
python3 tools/build_rehearsal_venv.py /tmp/l9-e02-rehearsal/venv tests/specimens/l9-state-711da68/repository-spec.yaml /tmp/l9-e02-rehearsal/venv-receipt.json --pin constellation-node-sdk=git+https://github.com/Quantum-L9/Gate_SDK.git@bc1c74c06d70126e82eba73c47df8f2f2af4bc2b --with pytest==9.1.1
```

The refusal: Claude Code's permission mode returned `"This command requires
approval"` and did not execute it. `tools/build_rehearsal_venv.py`,
`tools/rehearse_product.py` and `tools/run_conformance_suite.py` are not among
this contract's pre-authorized validation commands, so a Program Execution
worker cannot run them. The scratch directory `/tmp/l9-e02-rehearsal` (outside
the worktree, as the contract requires) was itself refused for the same reason.

Consequences, stated exactly:

- No rehearsal venv was built, so there is no `venv-receipt.json` and no
  interpreter / pip / installed-set receipt.
- No Gate_SDK commit and no l9-conformance commit was fetched or installed.
- No case was executed, so this record claims **no case outcome** and carries
  **no executed-case count**. The per-case classification below is the taxonomy
  the observation would have used; every count in it is zero and unclaimed.

The blocker is recorded verbatim in `E02/baseline.json` (`status: blocked`,
`command`, `error`). Per the contract, a blocked record is not a fabricated
outcome and does not exercise OPT-10B: OPT-10B applies only when the exact pin
is recorded as refused *by the install*, which never happened here.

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

## Counting rule (never applied here)

A `baseline_observed` record classifies **every case the runner collected** into
exactly one of the seven classes above, counted at the revision the run was
performed against, never a worktree carrying unmerged commits. The seven counts
sum to `case_total`. A `skip` is collected but never executed, so
`executed_cases == case_total - skip`; every other class (including
`compile_error` and `dependency_install_refusal`) counts as executed. A run in
which every case was skipped therefore has zero executed cases and is refused.
`tools/suite_baseline.py` enforces this equation. Because this record is
`blocked`, the executed-case count is
zero and is not claimed; no revision is cited as "counted at" for a count that
was never taken. The denominator (73 executable cases of the specimen, 74
fixture cases minus 1 unresolved) is stated by `E01-pr62-disposition.md` §2.3
and is not re-derived here.

## Record layout

- `docs/evidence/realization-gap-2026-12/E02/baseline.json` — the committed
  baseline record (`status: blocked`).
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
  pins, a `suite_digest` or `closure_digest` that is missing, empty or not
  `sha256:` + 64 lowercase hex on either the record or the receipt, and a
  receipt digest that does not match the record (stale).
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
`020c6304c81f24ccdd640d836679ea3f39fd6a72` (PR #62 head) and
`42b06ca02b72f3beaaa37a672d68a6312167a1a0` (the contract base, this worktree's
current HEAD) are on `origin` and were verified with
`git merge-base --is-ancestor`. No commit of this worktree is cited, and no
compiler source was changed by this record.
