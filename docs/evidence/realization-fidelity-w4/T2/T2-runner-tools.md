# T2 — M2 and M3 as compiler tools (FRONTIER §5 increment 3)

Lane T2 of campaign `sce-realization-fidelity-w4`. It closes two of the seven manual engineering steps
that W4-STATE recorded for the l9-state `354a177` realization (`EVO/FRONTIER.md` M2 and M3;
`STATE/STATE-354a177-realization.md`, "Manual engineering steps required", items 2 and 3).

| Step | Before | After |
|---|---|---|
| M2 | `tools/rehearse_product.py` `_product_copy` called through a hand-written shim (`steps.jsonl` step `prepare`: `python3 <scratch>/prepare.py ...`) | `python tools/rehearse_product.py <specimen> --compiler-root . --prepare-into <dir>` |
| M3 | the runner work dir laid out by hand: `closure/` from `<bc-out>/conformance`, `product/` from the prepared copy | `python tools/runner_workdir.py <bc-out> <product copy> <work>` |

## 1. What was built

**M2: `--prepare-into DIR`** on `tools/rehearse_product.py`.

- It runs the same function every rehearsal runs on. That function is now public as `product_copy`, and
  `_product_copy` stays bound to it, so W4-STATE's citations still resolve.
- It writes the copy to `DIR/<specimen name>`, prints that path, and stops.
- It takes no rehearsal flag. `--schemas`, `--authority-revision`, `--driver`, `--out`, `--python` and
  `--venv-receipt` are refused with it, and a rehearsal without `--prepare-into` still requires its four
  flags. It refuses a copy that already exists.

**M3: `tools/runner_workdir.py BIRTH_CLOSURE_OUT PRODUCT_ROOT WORK`.**

It writes `WORK/closure` as a byte copy of `BIRTH_CLOSURE_OUT/conformance` and `WORK/product` as a byte
copy of `PRODUCT_ROOT`. The layout is the runner's own contract, read from the installed
`l9-conformance@af00129cd6163be41c8fe858baf964fd4424a0f2` (wheel 0.2.0), the pin W4-STATE used:

| Contract | Source |
|---|---|
| `<work>/closure/closure.json` is "the compiler's `<out>/conformance/`"; `<work>/product` is "the product checkout holding the driver harness"; the run writes `<work>/receipt.json` | `l9_conformance/runner.py:809-820` |
| `l9-conformance-run` takes no path from argv; it refuses a missing `closure/closure.json` and runs against `<work>/product` | `l9_conformance/runner.py:849-885`, `:888-894` |
| `ir`, `fixture_ir`, `suite_dir`, `artifact_dir` and `artifact_manifest` resolve against `closure.json`'s directory, each relative and contained; `closure.json` is a regular file, not a symlink | `l9_conformance/closure.py:113-125`, `:128-137`, `:210-252` |
| `product/` is a directory holding `driver_factory.harness_root` | `l9_conformance/closure.py:360-375` |
| the compiler writes the closure under `<out>/conformance/`, every path relative to it | `src/l9_semantic_compiler/product/birth_closure.py:81-88`, `:358-372` |

Every check runs before anything is written, and a refusal exits 2 and writes nothing. The tool imports
neither l9-conformance nor product code. It copies files and never links them, so the runner's
containment checks see the files themselves. The runner still verifies every digest. l9-conformance is
not changed. G1 stays routed as l9-conformance#10.

**Tests** (TDD: red at `e869d9b`, green at `ce664a5`), registered in `Repo.mk` `repo-test-fast`:

- `tests/test_rehearse_product.py`, 5 new tests: the CLI copy equals a direct `product_copy` call file
  for file; rehearsal flags are refused; rehearsal flags are still required without it; an existing copy
  is refused; a bad compiler lock (unparseable, or with no single source revision) is a typed
  refusal, checked before anything is copied.
- `tests/test_runner_workdir.py`, 14 tests: the layout and copies; a refused existing work dir that is
  left untouched; a work dir inside the product root or the closure directory (Codex P2 on #104); an unparseable
  `closure.json` (invalid JSON, invalid UTF-8, a non-finite number), refused as a typed error; a missing `closure.json`; a wrong schema; a missing, an escaping and an absolute closure
  path; a missing harness root.

Result: `tests/test_rehearse_product.py`, `tests/test_runner_workdir.py` and
`tests/test_ci_selection_guard.py`, plus the auditor's `tests/audit/test_audit_104_runner_workdir_refusal.py`
  (F104-1, committed byte-exact), give 46 passed. Ruff, ruff format and mypy are clean on the changed
files.

## 2. Acceptance: the l9-state 354a177 rehearsal, re-run with the new commands

The inputs were the same pins as #98:

- compiler `11bc428681a0abe1200ce1e0d85389b4a0d20e90`, installed from a `git archive` export into a fresh
  venv;
- the rehearsal venv from `tools/build_rehearsal_venv.py`, with Gate_SDK `bc1c74c0`, l9-conformance
  `af00129c` and pytest 9.1.1. Its receipt's `installed` set equals #98's `venv-receipt.json` exactly.

The tools came from this branch.

```
python tools/rehearse_product.py tests/specimens/l9-state-354a177 --compiler-root . --prepare-into BC
<cvenv>/bin/python -m l9_semantic_compiler birth-closure --output-dir BC-OUT \
    --source-root BC/l9-state-354a177 --source-revision 354a177e0fa7e3e50d7954df00ea9b5f796fccf7
python tools/runner_workdir.py BC-OUT BC/l9-state-354a177 RUN
(cd RUN && <venv>/bin/l9-conformance-run --timeout 60)
```

No shim was used and nothing was laid out by hand. Every command exited as #98's did: prepare 0,
birth-closure 0, the runner 1 (a non-pass receipt). The runner took 194 s.

| | #98 (W4-STATE) | This run |
|---|---|---|
| `overall_verdict` | `error` | `error` |
| `birth_passable` | `false` | `false` |
| evidence grade | `candidate_authority_rehearsal` | `candidate_authority_rehearsal` |
| case runs / obligations | 131 / 31 (24 error, 7 unresolved) | 131 / 31 (24 error, 7 unresolved) |
| receipt identity | `sha256:c362eb931a4a5738ab385d064c7bc95b8953887ffc66c9dcedf4b2d2e1c7a17a` | `sha256:874107534e34e87af6dd63505d421dd522f10bdd0f60e57253665c39a39dcb1d` |

**The receipt digest is not the same, for two causes. Neither is in the new tools.**

1. **The authority revision (G7, #96).** #98's copy labelled its lock `effective_revision` with the lock's
   `baseline_revision`, `31b4f4f6`. Since the G7 fix, `product_copy` labels it with the revision of the
   bytes it copies, `95015fcb` (`tools/rehearse_product.py` `authority_source_revision`). The receipt's
   `governing_coordinates.canonical_authority.revision` is therefore `95015fcb…`, not `31b4f4f6…`. Every
   digest that binds the closure changes with it: the closure, the product-manifest closure, the
   conformance and fixture IRs, the rendered suite, and the node artifact's manifest, receipt and five
   files. This change is intended: the G7 fix corrects the #98 label.
2. **The run's clock.** The receipt identity hashes every field except itself and `receipt_digest`
   (`l9_conformance/receipt.py:93-104`). That includes `emitted_at`, the run's wall clock (`runner.py:722`,
   `:804`). Each case's `record_digest` is its `junit_digest` (`runner.py:691-698`), the digest of the
   case's pytest `--junitxml` file (`runner.py:613`). *Inference:* pytest's JUnit XML records the run's
   timestamp and durations, so these 131 digests change on every run. As a result, no re-run of the
   runner can reproduce `c362eb93…`, at any compiler revision.

**Proof that these are the only causes (diagnostic, not counted).** The diagnostic prepared a second
copy with `--prepare-into`. It restored the pre-G7 label in that copy's `semantics.lock.yaml` with one
line (`effective_revision: Quantum-L9/.github@31b4f4f6…`), and changed nothing else.

- Birth-closure output is byte-identical (`cmp`) to #98's committed evidence. The files compared were
  `birth-requirements.json`, `closure.json` (`sha256:667f0423…e452` both), `conformance-ir.json`,
  `fixture-ir.json` and the node evidence (`artifact-manifest.yaml`, `compilation-receipt.yaml`).
- The diagnostic then assembled the work dir with `tools/runner_workdir.py` and ran the runner. Against
  #98's receipt, the only differing fields are `emitted_at`, the 131 `junit_digest` and 131
  `record_digest` values, and the `receipt_digest` and `receipt_identity` derived from them. The identity
  was `sha256:7eab077b…c071`.

So `--prepare-into` and `tools/runner_workdir.py` reproduce #98's inputs exactly. Everything else the
receipt records is equal, field for field.

### 2.1 Field-level proof

[`receipt_diff.py`](receipt_diff.py) diffs two receipts leaf by leaf, keeping list indices. It can
exclude two named field classes, each a fixed list of path patterns:

- **clock:** `emitted_at`, the 131 `junit_digest` and 131 `record_digest` values, and
  `receipt_digest`/`receipt_identity`;
- **g7:** the authority revision label and the closure-bound digests derived from it.

Both receipts this lane produced are committed under [`receipts/`](receipts/).

| Diff | Excluded | Differing fields |
|---|---|---|
| re-run `874107534e…` vs #98 `c362eb93…` | none | 282 |
| re-run vs #98 | clock | **17**, every one a g7-class field ([`receipts/rerun-vs-98-excluding-clock.tsv`](receipts/rerun-vs-98-excluding-clock.tsv)) |
| re-run vs #98 | clock + g7 | **0** |
| pre-G7 diagnostic `7eab077b…` vs #98 | none | 265 (all clock-class) |
| pre-G7 diagnostic vs #98 | clock | **0** |

The 17 fields, each the re-run's value against #98's, with its cause:

| Field | Cause |
|---|---|
| `governing_coordinates.canonical_authority.revision`: `95015fcb…` vs `31b4f4f6…` | G7 label (#96): the copy's lock `effective_revision` is now the revision of the copied bytes |
| `governing_coordinates.conformance_closure.digest`: `2a2feb3f…` vs `667f0423…` | `closure.json` records `authority_revision` |
| `governing_coordinates.conformance_closure.product_manifest_closure_digest` | the product manifest binds the lock's `effective_revision` |
| `governing_coordinates.conformance_ir.digest`, `.semantic_digest` | the conformance IR binds the manifest closure |
| `governing_coordinates.fixture_ir.digest`, `.semantic_digest` | the fixture IR binds the closure digest |
| `governing_coordinates.rendered_suite.digest`, `.files[1].sha256` | the suite's case table binds the IR closure digest |
| `exact_subject_ref.node_artifact.manifest_digest`, `.files[3,11,12,38,39].sha256`, `.compilation_receipt.receipt_digest`, `.receipt_identity` | the node artifact carries the manifest and lock it was built from |

The per-field causes trace the closure's dependency chain. The diagnostic proves them together: it
restores only the G7 label, and those same 17 fields then equal #98's. Every other field is identical: verdict, grade, birth gate, open obligations, every case's id and exit
code, and every obligation's verdict.

## 3. What remains manual

These steps are unchanged by this lane:

- M1, building the specimen;
- M4, choosing `--schemas` and `--authority-revision`;
- M6, transcribing the baseline;
- M7, the `git archive` copy for the own-lock run;
- M5, runner diagnostics, which belong to l9-conformance.

G1 still makes every case error in setup, because the runner lays out no declared data files. It is
routed as l9-conformance#10.
