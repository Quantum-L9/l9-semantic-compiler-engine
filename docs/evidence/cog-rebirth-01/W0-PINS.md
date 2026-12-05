# W0 — pins (lane W4-COG, COG-SEMANTIC-REBIRTH-01)

Observed 2026-12-04 21:10 EST, by `git ls-remote` against each repository's `refs/heads/main` and by local reads at the SHAs below. These are pins as observed, not admission claims.

| Coordinate | SHA | How observed |
|---|---|---|
| Compiler `Quantum-L9/l9-semantic-compiler-engine` origin/main | `612366993fb260c277f496dd4129baa361fe3616` | `git ls-remote … refs/heads/main`; package `l9-semantic-compiler` 0.18.0 (`pyproject.toml`) |
| Compiler canonical authority revision at that SHA | `95015fcb19fa5125073d38b1f706088676853598` | `src/l9_semantic_compiler/product/compiler.py:134` `_CANONICAL_AUTHORITY_REVISION` |
| Runbook reference engine | `6bc49d8036de663f6baa2c405c0e4347829fd45e` | One commit behind origin/main. `git diff --stat 6bc49d8 612366993 -- src pyproject.toml semantics.lock.yaml` is empty: #101 changed only `docs/evidence/realization-fidelity-w4/WIT2/WORK-ORDER-CEG.md`, so the compiler code is identical. |
| `Quantum-L9/.github` main | `7ed3ac561c24443b4d687511beab8be940ef527f` | `git ls-remote`; managed checkout `$HOME/.l9/authority/.github` HEAD == origin/main, non-shallow |
| `.github` admitted release | v3.47.0, merge `95015fcb19fa5125073d38b1f706088676853598` | `docs/semantic-foundation/v3.47.0/MANIFEST.md`: "Release status: **ADMITTED ADDITIVE SUCCESSOR** (ADR-044, 2026-12-03)"; `95015fcb` = "Merge pull request #302". v3.48.0 (`fd8c16d`, on main) is "**ADDITIVE SUCCESSOR CANDIDATE** (not admitted)" and is excluded. |
| `Quantum-L9/l9-repo-template` main | `f621f95be567c3dc2f8966006c8472450a717d66` | `git ls-remote`; last commit "ci(settings): let the schedule apply, not only plan (#80)", 2026-11-24 23:24 EST |
| Factory `scripts/birth-runner/semantic-compiler.pin.json` | engine `f3883cbbb4f4e982f96bfac0b3eca08ad7e711a6` (0.17.0), `authority_revision` `dcd9d0092740756c19ac681d399bd438409bdc52` | file read at `f621f95` |
| Factory `scripts/birth-runner/activation.pin.json` `l9_conformance` | `b9d8153797f053712443e96b328cd49babe4f856` | file read at `f621f95` (differs from conformance main below) |
| `Quantum-L9/l9-conformance` main | `af00129cd6163be41c8fe858baf964fd4424a0f2` | `git ls-remote` |
| `Quantum-L9/l9-cognitive-runtime` (donor) main | `50621935a3b745c52313f443fd802212b6a5daa9` | `git ls-remote`; unchanged from the pack's donor pin |

## Pin comparison

- Factory engine pin `f3883cbb` (0.17.0) ≠ compiler main `61236699` (0.18.0).
- Factory authority pin `dcd9d009` ≠ compiler authority `95015fcb` (admitted v3.47.0).
- The mismatch is still open. W3-FACTORY-PROBE.md carries the evidence. This lane does not override, move or reinterpret the pin.

## G1 — `Quantum-L9/l9-conformance#10`

`gh api repos/Quantum-L9/l9-conformance/issues/10` at 2026-12-04 21:11 EST returned:

```json
{"closed_at":null,"comments":0,"state":"open","state_reason":null,"title":"Closure route drops harness data files (no data_files in l9.conformance-closure/v1); all cases error in setup","updated_at":"2026-12-05T01:12:43Z"}
```

**OPEN**, 0 comments. Recent PRs: none open on the runner (#3 is the governance seed). This lane does not touch G1 (G1-C owns it).

## Pack intake

`pack-v0.4/` is on this branch at `034db15` (CTO intake commit). Inside it, `sha256sum -c SHA256SUMS.txt` returns OK for all 17 lines (2026-12-04 21:10 EST). Tarball-level check (`cog-pack-v0.4.tgz`, sha256 `bc0cc8ad…99f5`): **not applicable**. A CTO DIRECTIVE (queued 2026-12-04 21:09 EST) changed the intake: no base64 parts are sent, and the verified pack on this branch at `pack-v0.4/` is the intake. That on-branch `SHA256SUMS.txt` check above is the integrity evidence. The W2 compile used scratch copies of the three roots, never the files in place.
