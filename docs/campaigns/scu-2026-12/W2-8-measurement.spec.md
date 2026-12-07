# W2-8 — Cog W2 measurement report: specification

Campaign `scu-2026-12`, lane W2-8. This lane is docs plus generated evidence; there is no `src`
change.

It measures how far Cog W2 is realized compiler-first from its semantic specifications (D18 = B).
The donor `l9-cognitive-runtime@50621935` is read-only, and nothing is ported from it.

Report: [`W2-8-measurement.md`](W2-8-measurement.md).

## Inputs on `main` (9ce57a2)

| Lane | PR | Used for |
|---|---|---|
| W2-0 census | #132 | dependency-binding state, E-1 |
| W2-1 behavior contract | #131 | witness statuses, B clauses, U-05/U-06/U-07, UG routing |
| W2-1c | #140 | B05 and B02 (d) labelled INTERIM; UG-1..4 Foundation routing |
| W2-2 hierarchy census | #133 | RG list, run method |
| W2-RG03 | #135 | Cog distribution plan finding |
| W2-RG0405 | #134 | architecture file and `CLAUDE.md` for non-node products |
| W2-RG08 | #139 | witness lowering, W2-3 |
| W2-U01 | #141 | the corrected Cog input set |
| IMPL-IR-V2 | #138 | candidate v2 gate, W2-G, CAND-B2 |

## Acceptance criteria

1. **Per-witness status.** Each of COG-W01..W14 gets realizable, PENDING or UNRESOLVED, each with a
   file:line citation.
2. **Decision statuses.** The report states:
   - U-05 and U-06 as "architecturally resolved; Foundation candidate in preparation, not admitted",
     with C7, C9, W05, W06 and W12 PENDING;
   - U-07 as a typed UNKNOWN with no digest basis chosen;
   - B05, B07 and B02 (d) as interim;
   - UG-1..4 with their Foundation routing.
3. **Stages measured today.** The compiler stages each Cog root reaches, measured by running the
   compiler at current `main` on the W2 inputs. Input sha256s and the compiler sha are pinned.
4. **Open blockers.** The W2-3 gate move, the E1 binding predicates and CAND-B2's refusal.
5. **Nothing invented.** Every number comes from a run or a file. Candidate sources are labelled
   candidate, and a candidate compile is not qualification.

## Method

- **Inputs.** `docs/evidence/cog-rebirth-01/W2/u01-corrected/`, the lawful Cog set after U-01, pinned
  by its `SHA256SUMS`. Captured W2 evidence is not used as compile input; it is superseded.
- **Runs.** `docs/evidence/cog-rebirth-01/W2/w2-8-measurement/run.sh` runs `product-lock`,
  `product-build`, `implementation-build` (gate-node, dependency, and the **candidate** v2 path),
  `repo-contracts` and `birth-closure`, each twice in fresh roots `r1` and `r2`. The authority is the
  read-only authority checkout at `95015fcb`. The candidate path reads `.github#316` head `26b0ba5c`
  (objects fetched only; no ref is written).
- **Witness lowering.** `lower_declared_witnesses` is run over WS `validation.witnesses`, with the
  topology's declared public surface as the operations and no law refs (no fixture law index exists
  for W2). The output is `witness-lowering.yaml`.
- **Determinism.** Each stdout is compared between r1 and r2 after masking the run-directory name.
  The `build/` and `contracts/` trees and the generated locks are compared byte for byte. All are
  identical.
- **Pinning.** `w2-8-measurement/SHA256SUMS` pins every evidence file. `provenance.txt` records the
  compiler sha, the authority revisions and the Python version.

## Decisions (lane-local)

- **"Realizable" is the behavior-contract status** from `W2-1-behavior-contract.spec.md:25-42`.
  It is reported beside the measured compiler state, which for every witness is an UNRESOLVED
  fixture-case record. The two are kept distinct, so no witness is called realized.
- **COG-W14 is UNRESOLVED.** W2-1 places it out of the core contract (`:40`, a comparative experiment
  owned by independent validation), so none of the three statuses is "realizable".
- **Stage 14 bindings.** Stage 14 is run with both `python-gate-node@1`, the binding earlier lanes
  used, and `python-dependency-package@1`, the candidate dependency binding. Both are refused at the
  same gate before any binding is consulted.
- **Trailing blank line removed.** The repository's end-of-file fixer removed the trailing blank line
  the CLI prints after its YAML. This applies to each committed `*.stdout` file and to
  `witness-lowering.yaml`. Content is otherwise byte-for-byte the raw output, and `SHA256SUMS` pins
  the committed bytes.
- **Empty stderr files are not committed.** Every command wrote nothing to stderr, and the exit and
  stdout files carry every result.

## Verification

- Exit codes: `r1` equals `r2` for all 7 commands.
- Stdouts, trees and locks: identical across runs (masked paths only).
- `sha256sum -c` passes over `w2-8-measurement/SHA256SUMS` (34 files).
- Every repository citation in the report was read at `main` `9ce57a2`. Every `.github` citation was
  read at the sha it names (`95015fcb`, `26b0ba5c` or `77b7b35`), from the read-only authority checkout.
- Audit F143-1: E1 originally attributed #316's `gate_actions` predicate to the bound head `26b0ba5c`,
  where it is absent. The row now places that predicate at `77b7b35` and states what `26b0ba5c` declares.
  The auditor's test `test_audit_143_w2_8_e1_revision.py` is applied unchanged and registered in `Repo.mk`.
- Full test suite: NOT RUN. This is a docs and evidence lane with no source change.
