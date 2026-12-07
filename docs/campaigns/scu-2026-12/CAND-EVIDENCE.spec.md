# CAND-EVIDENCE — candidate receipts reachable for independent audit: specification

Campaign `scu-2026-12`, lane CAND-EVIDENCE, builder. Docs and evidence only: no product code.

## Why

The auditor failed CAND-C2 on CC-2: the receipt's bundle lived only in the producing session's
scratchpad, so no other session could read it. This lane commits the CAND-C2 and CAND-F02
bundles to this repository byte for byte, so anyone can verify them from a clone.

## What is committed

`docs/evidence/scu-2026-12/cand-receipts/`:

- `README.md`: states that these are candidate-only observations and not qualification, and gives
  the pins and the reproduce commands.
- `CAND-C2/` and `CAND-F02/`: each is the extracted bundle tree, committed unmodified.
  - `driver/`
  - `run/` (CAND-C2) or `result.json` (CAND-F02)
  - `SHA256SUMS`
  - `LISTING.txt`
  - the receipt `.md`
  - the deterministic `.tar.gz` of the same tree
- `ruff.toml`: a nested Ruff configuration that excludes this subtree only. It extends the root
  config.
  - **Why it is needed:** the `driver/*.py` files are byte-pinned by `SHA256SUMS` and by the
    tarball sha256 stated in each receipt. Formatting or fixing them would break the digests the
    auditor verifies.
  - **What it leaves alone:** nothing else in the repository is excluded, and the root
    `ruff.toml` is unchanged.

## Acceptance

- [ ] `sha256sum -c SHA256SUMS` passes inside `CAND-C2/` and inside `CAND-F02/`.
- [ ] `sha256sum CAND-C2/CAND-C2.tar.gz` =
      `3cc5f1c1e6429d24e916237f8ee4f0355fd431b0bf2bab931138544ce50e6fad`, the value the CAND-C2
      receipt states.
- [ ] `sha256sum CAND-F02/CAND-F02.tar.gz` =
      `5ecacd2d6b1aeb21bdee590c717c8fafe7376bf6c39a16649081bbabce4baf10`, the value the CAND-F02
      receipt states.
- [ ] Each extracted tree is byte-identical to the contents of its tarball: `diff -r` between the
      unpacked tarball and the tree differs only by the tarball file itself.
- [ ] No file under `src/`, `tests/` or the root configuration changes.
- [ ] `ruff check .` and `ruff format --check .` pass. `--show-files` lists no file under
      `cand-receipts/` and still lists the other `docs/evidence` Python files.
- [ ] The README says "candidate-only, not qualification" and gives the pins and the reproduce
      commands.
- [ ] Size is reported, not trimmed: the directory is about 1.1 MB, 73 files.

## CC-1 addendum (after the auditor's count was relayed)

- [ ] `CAND-C2-CC1/` states the unit of the CAND-C2 counts (the declared manifest closure, `cand_a2.py:44-95`) and why the admitted column falls while the totals grow (121 → 123 → 126).
- [ ] It reports the auditor's (a)/(b)/(c) under an instrumented `_GitObjectStore.blob_at` at compiler `9ce57a23`, and they equal the auditor's 82/0/0, 84/10/2 and 86/13/2.
- [ ] It names the 5 at #324 and says they are not coordinate sources. It corrects the CAND-A2 to CAND-A5 description of the unit and changes no past count.
- [ ] `CAND-C2/` is unchanged (`sha256sum -c` still passes), and `CAND-C2-CC1/` passes its own `sha256sum -c`.

## Not in scope

- Re-running either candidate.
- Any change to the receipts' content.
