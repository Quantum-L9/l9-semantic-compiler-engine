Status: RELEASED 2026-12-09, tag `v0.20.0`, on the operator's explicit instruction

# l9-semantic-compiler v0.20.0: release notes

This document is not authority. The tag, the GitHub release and any package publication belong to
the CTO, after audit PASS and required CI at the exact merged revision. Nothing here authorizes
them.

Version: `0.20.0` (target). `pyproject.toml` and `SemanticCompiler.version` read `0.20.0` from the
SCE-REL AUTHORITY-REPIN change (master ruling MR14 (A) folds the REL20-RESTAMP version bump into it);
they read `0.19.0` at `9294e4e`.

Authority revision: `Quantum-L9/.github@575ed15e534530ae9f94af3b50fbdd37a12535dc`

This is `_CANONICAL_AUTHORITY_REVISION` in `src/l9_semantic_compiler/product/compiler.py`: the `.github` main commit (#335) that admits Semantic Foundation v3.48.0 (ADR-045). It replaces `95015fcb` (v3.47.0, ADR-044); no consumed catalog changes bytes (`docs/evidence/sce-rel/AUTHORITY-REPIN.md`).

These notes were assembled from `DELTA.md` and the repository at `9294e4ef50621e922fb3d68335c1f9d36a004a0a`.

Commits that reached `main` after that range, up to `83abeea6babb98ff76f2da0c66c1fb87a7cbb03c`, are not in `DELTA.md`; section 2 lists them separately and gives them no DELTA.md Class.

## 1. Foundation state

Admitted and candidate Foundation state are kept apart.

- **Admitted:** v3.48.0 admitted (ADR-045) at `.github` main `575ed15`, with the 11 pinned blobs
  unchanged; the pin is relabelled to `575ed15e` (SCE-REL AUTHORITY-REPIN), with no catalog refresh.
- **Candidate:** v3.49.0 merged as CANDIDATE only (`.github#315`), and `.github#316` is a candidate.
- Every candidate-gated change in `DELTA.md` stays behind its pending-admission gate.

## 2. Changes by area

Grouped by the `Class` each commit carries in `DELTA.md`; every area cites its DELTA.md Class.

### behavior-admitted (DELTA.md Class) — 5 commits

Changes to compiler behaviour or output under admitted authority.

- `9294e4e` — fix(rehearsal): report pre-build product gate separately (PR none)
- `c91dc78` — W2-RG08: declared witnesses lowered to fixture cases; local-call pytest driver (#139)
- `d725227` — feat(scu-2026-12): W2-RG03 — generic Python distribution plan through the admitted pyproject binding (#135)
- `081c973` — feat(scu-2026-12): W2-RG0405 — non-node architecture file (RG-04) and product-neutral CLAUDE.md (RG-05) (#134)
- `064cbf9` — feat(sce-gdr-01/E3): generic templated-text target and pinned opaque-asset passthrough (#123)

### behavior-candidate-gated (DELTA.md Class) — 9 commits

New behaviour reachable only through a pending-admission / candidate gate.

- `736e17e` — W2-RG06: consume RepositorySpec projection_compilation behind a pending-admission gate; no node binding for a non-node product (#145)
- `e689e6d` — feat(projection): SCU P3 — F1 successors consume reference_closure, independently checked; pinned to the v3.49.0 CANDIDATE (.github#315) (#126)
- `a162e9e` — feat(scu-2026-12): W2-RG02 — dependency-package binding selection behind the pending-admission candidate route (#142)
- `0217ba4` — feat(scu-2026-12): IMPL-IR-V2 — candidate l9.implementation-ir/v2 behind a pending-admission gate (bound to .github#316 @ 26b0ba5c) (#138)
- `ba84894` — feat(scu-2026-12): D22W-MAP — typed additional_properties value descriptor in candidate-v2 (#136)
- `5b59a66` — fix(scu-2026-12): PHASE-F1-2 — named gate for the pending-admission closure operation (#127)
- `094faae` — feat(projection): SCU P2 computed membership closure as the F1 candidate reference_closure operation (#117)
- `91e1d79` — feat(scu-2026-12/A4): resolve derived port obligations against existing qualified bindings (#120)
- `9208b98` — feat(scu-2026-12/A3): derive pending-admission port_obligation_ir from selected patterns (#118)

### receipt-semantics (DELTA.md Class) — 4 commits

Changes to what a receipt, gate or refusal claims or blocks.

- `a343e8e` — W2-3: repository_structure_realized requires realization evidence (post-build gate, ruling c2) (#144)
- `2084aac` — fix(scu-2026-12): PHASE-F2 — receipts claim only what the producer witnessed (PHASE-AUDIT F2-1..F2-4) (#129)
- `09d1c37` — fix(scu-2026-12): PHASE-F1-1 — Stage 8/12 gates block acceptance, not the build (#128)
- `daf7ad7` — fix(sce-gdr-01/GDR-E1): a missing declaration input is a typed refusal (F2) (#122)

### build-test (DELTA.md Class) — 4 commits

Build wiring or tests only.

- `9ce57a2` — fix(scu-2026-12): W2-U01 — product_ref equals the bound topology's product.id (#141)
- `bdebb04` — build(Repo.mk): repo-test-fast admits modules by pure line insertion (scu-2026-12/R2) (#119)
- `5ad6ec6` — build(Repo.mk): list repo-test-fast modules one per line (scu-2026-12/R1) (#116)
- `2b9ea51` — test(scu-p0): witness the auditor-admission membership regression (#115)

### docs-record (DELTA.md Class) — 14 commits

Documentation, census or campaign records only.

- `5fdd66d` — docs(scu-2026-12): CAND-EVIDENCE — candidate receipts CAND-C2 and CAND-F02 committed for independent audit (#146)
- `9bf65da` — docs(scu-2026-12): W2-8 — Cog W2 measurement report with pinned compiler runs (#143)
- `c74df19` — docs(scu-2026-12): W2-1c — label B05 and B02(d) INTERIM; record Foundation routing of UG-1..UG-4 (#140)
- `2b646c4` — docs(scu-2026-12): W2-1 — U-05/U-06 architecturally resolved (Foundation candidate in preparation, not admitted); ownership split and guardrails (#137)
- `5283faa` — W2-2: realization-hierarchy census for Cog W2 (compiler-first, D18 = B) (#133)
- `271b8a2` — docs(scu-2026-12): W2-1 — mission-demand behavior-contract closure (#131)
- `6831532` — docs(scu-2026-12): W2-0 — Cog W2 dependency-closure census (#132)
- `289ef23` — docs(scu-2026-12): W2-RESOLVE — Cog W2 unknowns record, owner decisions, named dependencies (#130)
- `40a60d0` — F04: close the realization-gap campaign with dispositions, counts and five verdicts (#125)
- `fea45a6` — docs(scu-2026-12): PHASE-AUDIT — compiler checks against the lifecycle boundary (#124)
- `9cd1739` — docs(sce-gdr-01): W1 baseline, authority closure and W2/W3 failure map (#121)
- `1db2ac4` — docs(scu-2026-12): A0 pattern realization census (#112)
- `4b14517` — docs(scu-2026-12): P1 selector/schema membership dependency census (#114)
- `42d2f10` — docs(scu-2026-12/A5): comparative witness census for pattern-to-port derivation (#113)

### After the DELTA.md range (no DELTA.md Class) — 4 commits

First-parent commits on `main` after `9294e4e`, through `83abeea`, newest first (`git log --first-parent 9294e4e..83abeea`).

- `83abeea` — build(deps): commit a hash-pinned runtime lock for Core pip-audit (DEPLOCK) (#155)
- `bca8673` — Declared selection: also refuse a non-string unknown_owner declaration (completes ENGINE-F04-1) (#148)
- `8d8cee5` — fix(projection): a declared-absent projection_compilation is not_declared, not malformed (State witness W3) (#151)
- `cedf9d6` — docs(release): v0.20.0 DELTA inventory and DRAFT release notes (REL20-NOTES) (#150)

### Release-preparation range (no DELTA.md Class)

These are the first-parent commits on `main` after `83abeea`, through the release PR. Each one landed with required CI green at its head.

- #154: SCE-REL AUTHORITY-REPIN moves the `.github` pin from `95015fcb` to the admitted `575ed15e`.
- #156: the rehearsal `product_gate` stage is pinned in both directions.
- #157: SCE-REL C-W1 r4 makes `workflow.calculus_ref` optional, resolves it when it is declared, and reads the calculus safely from the wheel.
- #158: SCE-REL TEST-COGEN-R2 makes the generated suite traceable and law-grounded (static, compile-time).
- #159: release identity treats a dated release's authority claim as history.
- #161: usability. Stages take `--source-root`, the unique target binding is selected automatically, unrealized roots are reported in detail, and the mutation witness is added.
- #162: the governed evolution witness is added, along with the admitted-capability census.
- #163: the product rehearsal guide is added, with the integrated qualification and the external blockers.
- #110, #111: the build backend is pinned to `setuptools==84.1.0` and `wheel==0.46.2`.
- This release PR: the CHANGELOG is dated and these notes are finalised.

## 3. v0.19.0 tag and pack discrepancy

REL-D1 facts from `DELTA.md`:

- The tag `v0.19.0` resolves to `9294e4e`.
- The pack was cut from `08e7f34` (#109).
- 36 first-parent commits lie between them (`08e7f34..9294e4e`).
- The GitHub Release `v0.19.0` has no wheel or sdist assets.
- The tag is not moved.

## 4. Direct-to-main commit 9294e4e

- Commit `9294e4e` was pushed directly to `main` (PR none).
- The audit FAIL on `9294e4e` is on missing evidence only.
- Required CI had not run at that SHA.
- The release is cut only after required CI passes on a revision containing it.

## 5. Artifacts

The wheel and sdist are built with `tools/release_build.py` at the tagged commit. The script builds twice and records `l9.semantic-compiler.release-build/v1`. The wheel, the sdist and that record are attached to the GitHub Release `v0.20.0`, and the record gives their sha256. Nothing is published to a package index.

## 6. Consumer pins

Consumers that pin `v0.19.0` or an exact commit can move to `v0.20.0`. This release opens no bump PRs in consumer repositories.

## 7. Qualification, audit and CI status

- **Required CI:** `Analyze (central Core)`, the only required check on `main`, was green at the head of every PR in the release-preparation range and of the release PR.
- **Compiler-local qualification:** recorded in `docs/evidence/sce-sprint/README.md`. On l9-state @354a177 the generated suite passes 73 of 74 cases, with 1 unresolved. The mutation and evolution witnesses passed.
- **Independent conformance:** l9-conformance gave `overall_verdict=error` for State. The blocker is G1-D, which is owned outside this repository.
- **Audit:** no independent audit PASS was obtained for this revision. These notes claim none, and the compiler's own verification is not independent assurance. The release was cut on the operator's explicit instruction.
- **Known open alerts:** `pymongo` in the frozen State specimens under `tests/specimens/`. These are frozen inputs that must not be modified, and neither the wheel nor the sdist contains them.
