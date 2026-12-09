# REL20-NOTES r2 — lane report

## Lane spec

Reproduced verbatim from the campaign source (lane REL20-NOTES r2, campaign SCE-REL, CTO-COMPILER).

### Program objective

Publish the v0.20.0 release delta inventory (DELTA.md, each commit classified) and DRAFT release notes (RELEASE-NOTES.md, carrying the exact authority-revision line the release-identity test requires) for the range 08e7f34 (exclusive) .. 9294e4e (inclusive).

### EVID-001 part (D)

(D) Recorded rulings (Cursor-Governance#1711, master-accepted): REL-D1 the v0.19.0 tag is not moved; it resolves to 9294e4e (a direct-to-main commit) while the v0.19.0 pack was cut from 08e7f34 (#109); the next release is v0.20.0 and its notes record this discrepancy. REL-D2 the next release is the pre-1.0 minor 0.20.0; the version bump is lane REL20-RESTAMP, which stacks on this change, so this lane bumps nothing. The release authority claim is the compiler _CANONICAL_AUTHORITY_REVISION Quantum-L9/.github@95015fcb19fa5125073d38b1f706088676853598 (Semantic Foundation v3.47.0, ADR-044); merged candidates are not admitted authority, so the v3.49.0 CANDIDATE record (.github#315) and the .github#316 candidate are candidate pins only.

### TASK-001 objective

Write docs/release/v0.20.0/DELTA.md for first-parent commits 08e7f3422d4ab6a21e56cec21bea1d61cf84b325 (exclusive) .. 9294e4ef50621e922fb3d68335c1f9d36a004a0a (inclusive), re-deriving every fact from git output (git log --first-parent, git show --stat, git rev-parse, git describe). You may start from the DELTA.md in the recovered draft (EVID-001), but keep its "Tag state" facts only after re-running each command. Replace its numbered list with one Markdown table, newest first, with exactly these columns: `| # | Commit | Class | Subject | PR |`. Commit is the full 40-hex SHA in backticks; PR is `#N` taken from the subject or `none`. Class is exactly one of this closed vocabulary, chosen from what `git show --stat <sha>` actually changes: `behavior-admitted` (changes compiler behaviour or output under admitted authority), `behavior-candidate-gated` (new behaviour reachable only through a pending-admission / candidate gate), `receipt-semantics` (changes what a receipt, gate or refusal claims or blocks), `build-test` (build wiring or tests only), `docs-record` (documentation, census or campaign records only). Add a "Class vocabulary" section defining the five classes, a per-class count table whose counts sum to 36, and under the table one sentence per non-docs-record commit naming the src/ or tests/ paths that justify its class. Record 9294e4e as `PR none` and state it was pushed directly to main.

### TASK-001 acceptance

DELTA.md has one table row per first-parent commit in the range (36 rows, every SHA exactly once, newest first), each with a Class from the closed five-value vocabulary, a vocabulary section, per-class counts summing to 36, and a path justification for every non-docs-record commit. No fact is recalled rather than taken from git output.

### TASK-002 objective

Write docs/release/v0.20.0/RELEASE-NOTES.md, following the section style of docs/release/v0.19.0/RELEASE-NOTES.md and starting from the recovered draft (EVID-001), with these corrections. (1) Keep the first line `Status: DRAFT, not released` and the not-authority paragraph. (2) Add a line reading: Version: `0.20.0` (target; the version bump is lane REL20-RESTAMP, which stacks on this change). and keep the fact that pyproject.toml and SemanticCompiler.version read 0.19.0 at 9294e4e. (3) Add exactly one line, on its own, byte-for-byte: Authority revision: `Quantum-L9/.github@95015fcb19fa5125073d38b1f706088676853598` followed by a sentence that this is _CANONICAL_AUTHORITY_REVISION in src/l9_semantic_compiler/product/compiler.py (Semantic Foundation v3.47.0, ADR-044). No other line may begin with `Authority revision:`. (4) Add a "Foundation state" section from EVID-001 part (B) that keeps admitted and candidate apart: v3.48.0 admitted (ADR-045) at .github main 575ed15 with the 11 pinned blobs unchanged, so no pin refresh; v3.49.0 merged as CANDIDATE only (.github#315) and .github#316 a candidate; every candidate-gated change in DELTA.md stays behind its pending-admission gate. (5) Remove every mention of commit 00d3b618 (it does not exist in the repository); say the notes were assembled from DELTA.md and the repository at 9294e4ef50621e922fb3d68335c1f9d36a004a0a. (6) Add a "v0.19.0 tag and pack discrepancy" section stating the REL-D1 facts of EVID-001 part (D) from DELTA.md: tag v0.19.0 resolves to 9294e4e, the pack was cut from 08e7f34 (#109), 36 first-parent commits lie between them, the GitHub Release v0.19.0 has no wheel or sdist assets, and the tag is not moved. (7) Add a "Direct-to-main commit 9294e4e" section from EVID-001 part (C): audit FAIL on missing evidence only; required CI had not run at that SHA; the release is cut only after required CI passes on a revision containing it. (8) Replace "Changes by area" grouping so every area cites the DELTA.md Class of its commits. (9) Keep `Artifacts` and `Consumer pins` as UNKNOWN. Assert no qualification, audit PASS or CI result anywhere.

### TASK-002 acceptance

RELEASE-NOTES.md carries exactly one whole line reading "Authority revision: `Quantum-L9/.github@95015fcb19fa5125073d38b1f706088676853598`", never mentions 00d3b618, separates admitted from candidate Foundation state, records the v0.19.0 tag/pack discrepancy and the 9294e4e audit state, and asserts no qualification, audit PASS or CI result.

## Result

Files written:

- docs/release/v0.20.0/DELTA.md
- docs/release/v0.20.0/RELEASE-NOTES.md

Per-class counts (from DELTA.md):

| Class | Count |
|---|---|
| behavior-admitted | 5 |
| behavior-candidate-gated | 9 |
| receipt-semantics | 4 |
| build-test | 4 |
| docs-record | 14 |
| Total | 36 |

Validation commands and exit status:

- `grep -qE '^\| *1 *\| *.9294e4ef50621e922fb3d68335c1f9d36a004a0a. *\| *(behavior-admitted|behavior-candidate-gated|receipt-semantics|build-test|docs-record) *\|' docs/release/v0.20.0/DELTA.md` — exit 0 (PASS)
- `grep -qE '^\| *36 *\| *.2b9ea51aa2d406d7209f5466e5cf454e13ffc130. *\| *(behavior-admitted|behavior-candidate-gated|receipt-semantics|build-test|docs-record) *\|' docs/release/v0.20.0/DELTA.md` — exit 0 (PASS)
- `grep -qE '^Authority revision: .Quantum-L9/\.github@95015fcb19fa5125073d38b1f706088676853598.$' docs/release/v0.20.0/RELEASE-NOTES.md` — exit 0 (PASS)
- `awk '/00d3b618/{exit 1}' docs/release/v0.20.0/RELEASE-NOTES.md` — exit 0 (PASS)
- `grep -qxF 'Status: DRAFT, not released' docs/release/v0.20.0/RELEASE-NOTES.md` — exit 0 (PASS)

## Non-goals

- version bump (REL20-RESTAMP)
- tag
- GitHub Release
- wheel and sdist (REL20-BUILD)
- requirements lock (DEPLOCK)
- merge
