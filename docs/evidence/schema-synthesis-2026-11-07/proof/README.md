# Candidate end-to-end proof harness

`run_candidate_proof.py` is a repaired copy of the archived, never-executed
`campaign-root/run-candidate-proof-32.py` in `../halted-campaign-evidence.zip`.
That original stays in the archive unchanged. The repaired copy was run for PR #26
against an exact committed compiler revision; its results are in
[`../PR26-CLOSEOUT.md`](../PR26-CLOSEOUT.md) and the byte-exact `candidate-proof-runs-5639d7d.zip`
(SHA-256 in `candidate-proof-runs-5639d7d.zip.sha256`, per-file digests in
`candidate-proof-runs-5639d7d.MANIFEST.sha256`).

It proves candidate-only behavior. It does **not** prove admission, canonical
status, producer/consumer qualification, legacy compatibility or authenticity.

## Repairs made to the archived harness

| ID | Defect in the archived harness | Repair |
|---|---|---|
| D1 | Default interpreter was a hard-coded sandbox path (`/home/ubuntu/...`). | `--venv-python` defaults to the interpreter running the harness. |
| D3 | Only the stale-source control checked *why* it failed; the selector and source-order controls passed on any `REVISION_MISMATCH`. | Every negative control asserts its own diagnostic context or message. |
| D4 | The synthetic absent-grammar control hits the early gate and proves no binding, but was not labelled as such. | Labelled as an early gate. Added an `unbound-grammar-ref` control that gets past the gate and fails on the missing grammar pin. |
| D5 | The real profile pins came from the same resolver the CLI uses, yet the summary called them independently resolved. | The summary says so. Each profile record digest is also recomputed by an independent PyYAML parse of `git show` bytes, and the selector-model blob is checked with `git show`. |
| D6 | Tampered-check exit codes were the literal `2`, not measured values. | Records the measured exit codes. |
| D7 | Only the harness process was checked to import the checkout's `src/`. | A recorded subprocess with the CLI's exact environment prints the imported module path; it must be inside the checkout's `src/`. |
| D8 | Nothing showed that `schema-candidate-check` passes a tampered pair whose manifest is recomputed. | Added that expected-pass control. It must report `authenticity: not_established`, `admission: not_granted` and `producer_consumer_qualification: not_evaluated`. |
| D10 | The tamper target was chosen by list position. | Chosen by `source_class`. |

D2 (the real authority commit `290bcd90…` absent from a local clone) and D11
(running against a live, concurrently edited checkout) are operating
requirements, not code defects. Run against a clean clone at the exact commit,
and a checkout that has `290bcd90…` at `HEAD`. A shallow fetch is enough.
D9 (placeholder compiler repository identity) is kept and disclosed. The
`executable_digest` is a hash of the interpreter binary only.

## Run

```bash
COMPILER_COMMIT=<full 40-hex commit under test>
git clone --no-local <compiler repository> "$WORK/compiler"
git -C "$WORK/compiler" checkout --detach "$COMPILER_COMMIT"
git init "$WORK/github" && git -C "$WORK/github" fetch --depth=1 \
  https://github.com/Quantum-L9/.github 290bcd90378577392640cea9c6053c178423f0da
git -C "$WORK/github" checkout --detach FETCH_HEAD
python -m venv "$WORK/venv" && "$WORK/venv/bin/pip" install PyYAML jsonschema pytest

"$WORK/venv/bin/python" -B -I "$WORK/compiler/docs/evidence/schema-synthesis-2026-11-07/proof/run_candidate_proof.py" \
  --compiler-root "$WORK/compiler" --compiler-commit "$COMPILER_COMMIT" \
  --authority-root "$WORK/github" \
  --authority-revision 290bcd90378577392640cea9c6053c178423f0da \
  --output-dir "$WORK/out-1"
```

Run it twice into separate output directories, each in a fresh process, to
compare candidate bytes across independent harness runs.

The harness refuses an existing output directory, a dirty compiler worktree,
ignored importable files under `src/` or `tests/`, or a `HEAD` that differs from
the requested commit. It rechecks the compiler afterwards. On failure it writes
an incomplete `summary.json` and exits nonzero.

## What it records

- Synthetic authority (S0, plus a real child commit S1 for the stale-source
  control) and governance (G1 grammars, G2 operation/dialect/bindings), built by
  the checked-out `tests/test_schema_synthesis_end_to_end.py::_synthetic_fixture`.
  All synthetic governance is self-authored and unauthenticated. Git bundles
  preserve the exact objects.
- Two `schema-synthesize` subprocesses on the same request. It compares the
  complete stdout, stderr and each document byte for byte, and re-hashes each
  document against both digest manifests.
- `schema-candidate-check` on the original pair, on two old-digest tampered
  copies (both must fail with `REVISION_MISMATCH`), and on a redigested tampered
  copy. That copy passes, which shows digest consistency is not authenticity.
- Seven synthetic negative controls, each with its intended reason, and none
  emitting a partial schema.
- Real `.github@290bcd90…`: profiles, sources and selector model resolved, blob
  hashes confirmed by `git show`, and profile digests recomputed independently.
  Two real controls follow:
  - empty grammar list: the early gate, which proves no binding;
  - placeholder grammar pin: gets past authority, profile, selector-model,
    source-order and source pins, then stops with `UNRESOLVED_REFERENCE` on the
    absent, owner-controlled operation document.

  No schema is produced for the real authority. The 18 missing schemas are
  neither generated nor claimed.

`commands.jsonl` and `commands/` hold every subprocess's argv, cwd, sanitized
environment, stdout, stderr and exit code.
