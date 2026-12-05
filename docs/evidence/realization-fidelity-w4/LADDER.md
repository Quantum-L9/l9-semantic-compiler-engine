# Realization ladder (campaign sce-realization-fidelity-w4)

This ladder states how far authoritative meaning has travelled. It starts at the shared foundation
(`Quantum-L9/.github`), passes through this compiler, and ends in running software that others have
verified. There are four levels. Each has a definition, the evidence that proves it, and the
existing tool or receipt that measures it. Every lane of campaign `sce-realization-gap` sits on
exactly one level.

**Reaching a lower level never implies a higher one.** Each level has its own evidence and its own
measuring tool.

- A pinned revision whose bytes are proven (level 1) does not mean the compiler executes the
  meaning that revision admitted (level 2).
- Executed meaning does not mean a projection is admitted for downstream use (level 3).
- A downstream admission for one projection subject says nothing about another subject. It does
  not show that a real product compiles, installs, runs or conforms (level 4).
- A compile-time outcome class is not an executed realization. Passing compiler tests is not
  independent conformance.

## Levels

### Level 1 — Authority revision adoption

**Definition.** The compiler pins one `Quantum-L9/.github` revision, and every catalog it consumes
is proven, by bytes, to be the admitted content at that revision.

**Evidence that proves it.** Three facts:

- the pinned revision is `_CANONICAL_AUTHORITY_REVISION` in
  `src/l9_semantic_compiler/product/compiler.py`, currently `95015fcb19fa5125073d38b1f706088676853598`
  (v3.47.0);
- each pinned catalog's git blob sha and semantic digest are verified against that revision;
- historical replays stay distinct from current authority and are never mixed with it.

**Measured by.**

- The compiler's catalog verification: `_CANONICAL_CATALOG_PINS` with `_pinned_catalog` and
  `_verify_canonical_catalog`.
- `tests/test_authority_pin_move.py` and `tests/test_authority_pin_move_v3_47.py`.
- The pin-move records `docs/evidence/realization-gap-2026-12/A04b-pin-move.md` and
  `A04c-pin-move.md`.

### Level 2 — Semantic consumption

**Definition.** The compiler executes newly admitted meaning: a rule the foundation admitted is
evaluated by compiler code, with results proven on the canonical fixtures. Carrying the bytes is not
enough.

**Evidence that proves it.** Two things:

- one evaluator that reads the admitted rule from the pinned catalog;
- a parity suite over the canonical fixture set, with a test that the read catalogs are identical at
  the pin.

**Measured by.**

- `tests/test_provider_compatibility.py`, in particular `test_every_canonical_fixture_holds`
  (32 fixtures).
- The B02a evaluator `src/l9_semantic_compiler/passes/provider_compatibility.py`.
- Its record `docs/evidence/realization-gap-2026-12/B02-provider-compatibility.md`.

### Level 3 — Projection-specific downstream admission

**Definition.** For one named projection subject, the foundation's admission closure finds the
admitted projection usable by this compiler at a stated revision.

**Evidence that proves it.** A receipt from
`<.github>/.claude/skills/l9-projection-admission/scripts/check_admission_closure.py --require downstream`
for that exact subject, with verdict `DOWNSTREAM_USABLE`. The receipt binds:

- the compiler revision, with `dirty: false`;
- the `.github` head;
- the admission commit;
- the subject digest.

**Measured by.** That checker and its receipt. The one receipt that exists is
`docs/evidence/realization-gap-2026-12/A04c-admission-closure.json`, PR #91, A04c AC-03:
`DOWNSTREAM_USABLE` for `l9.projection/stage-provider-bindings@2` against the v3.47.0 admission
(`95015fcb`). It covers **that subject only**. W4-REC re-ran it and reproduced the verdict
(`REC/RECONCILIATION.md` §3).

### Level 4 — Product realization

**Definition.** A real product is compiled from its declarations by the installed compiler,
installed, and run, and an owner that is not the compiler finds it conformant.

**Evidence that proves it.** Four pieces, all for the same product revision:

- a `product-build` that resolves, from the installed artifact;
- an installed and executed realization;
- a receipt from an independent conformance runner;
- a statement of the manual engineering that was still required.

**Measured by.**

- `l9-semantic-compiler product-lock` / `product-build`, run from an installed wheel (the F02 method).
- `tools/build_rehearsal_venv.py`, `tools/rehearse_product.py` and `tools/run_conformance_suite.py`.
- The l9-conformance harness receipt (E02, `docs/evidence/realization-gap-2026-12/E02/`).
- The strict-birth verdict `verify_birth_ready` (C01). It is evidence about one build, never
  admission.

No product has reached level 4. Campaign `sce-realization-fidelity-w4` measures it through E02, F02
and its own lanes W4-STATE and W4-WIT2. The W4 lanes are not realization-gap lanes, so they are not
placed in the table below.

## Placement of every realization-gap lane

Status reads as follows. **On main** means the lane's record is merged. **Open** means its PR is not
merged. **Blocked** means the lane cannot proceed until a named owner acts. Evidence paths are under
`docs/evidence/realization-gap-2026-12/` unless shown otherwise.

| Lane | Level | Status | Evidence |
|---|---|---|---|
| A01 | 1 | On main: baseline of the pinned revision (`dcd9d009` at the time), the nine catalog pins and the full-suite baseline | `A01-baseline.md` |
| A02 | 1 | On main: delta between the pinned authority, what the passes consume, and the historical specimens | `A02-authority-delta.md` |
| A04b | 1 | On main (#79): pin `dcd9d009` (v3.36.0) → `acbd296b` (v3.46.0), bytes proven; replays kept distinct | `A04b-pin-move.md` |
| A04c | 1 | On main (#88): pin `acbd296b` → `95015fcb` (v3.47.0). Its AC-03 receipt is the level-3 evidence; it is a sub-obligation of this lane, not a separate lane (#91, merged as `e3a7e4a`) | `A04c-pin-move.md`; AC-03: `A04c-admission-closure.md` |
| B01 | 2 | On main: the compiler checks provider independence and name membership, never per-token compatibility | `B01-provider-closure.md` |
| B02a | 2 | On main (#87): one admitted provider-compatibility evaluator, proven on 32 canonical fixtures; no manifest result changed | `B02-provider-compatibility.md` |
| B02b | 2 | Blocked (BLK-1): no admitted product-side source for required capabilities, deployment profile and server version, so no ProductManifest field can carry the result | `B02-provider-compatibility.md` §B02b |
| B03a | 2 | On main (#89, merge `d75106f`): runtime qualification carried as evidence separate from the compatibility result; obligations reconciled in `REC/RECONCILIATION.md` §1 | `B03-runtime-qualification.md` |
| B03b | 2 | Blocked (BLK-1, BLK-3, BLK-4; GAP-Q, GAP-V): no channel of owner-verified receipts, and the consumption shape lacks the receipt-kernel coordinates | `B03-runtime-qualification.md` §B03b |
| C01 | 4 | On main: census of what a born Node must carry, and which obligations strict birth enforces or leaves unchecked | `C01-artifact-obligations.md` |
| D01 | 2 | On main: C1–C18 State-owned behavior concerns, each with its compiler binding and a lowering-sufficiency verdict | `D01-behavior-sufficiency.md` |
| D02 | 2 | On main (#85), outcome blocked. The C3 lowering pilot took branch 2b (not admitted): no behavior-contract kind is admitted at the pin, and SOS C3 is still `candidate` | `D02/D02-behavior-pilot.md` |
| E01 | 4 | On main: disposition of the PR #62 DevPack tasks into compatibility amendment or immutable historical replay | `E01-pr62-disposition.md` |
| E02 | 4 | On main (#78, #80, #82, #86), outcome blocked. The harness installs at l9-conformance `af00129c` and its runner runs, but the runner's closure cannot be built for the specimen as declared (owner `Quantum-L9/l9-state`) | `E02-generated-suite-baseline.md`, `E02/` |
| F01 | 4 | On main: frozen comparison specimens, with what each generates, binds and leaves unresolved | `F01-comparison-baseline.md` |
| F02 | 4 | On main (#90, merge `11fb69d`): every comparator shadow-compiled from the installed wheel. It gives **compile-time outcome classes only**: F02 measures toward level 4 and does not reach it | `F02-shadow-compile.md`; `REC/RECONCILIATION.md` §2 |

A lane on level 4 measures product realization. Being on that level does not mean any product has
reached it.

## Gap taxonomy

Every lane classifies each gap it finds into exactly one of these classes, verbatim:

missing product declaration | unresolved shared semantics | compiler defect | external dependency limitation | product-owned behavior | independent qualification gap

The open blockers above, classified by this lane:

| Blocker | Class | Owner |
|---|---|---|
| B02b BLK-1: no admitted schema field carries a product's required capabilities, deployment profile and server version | unresolved shared semantics (once a field is admitted, an absent product value is a missing product declaration, owned by the l9-state product owner) | `Quantum-L9/.github` |
| B03b BLK-3: no channel of owner-verified `l9.receipt/conformance@1` instances into the compiler | independent qualification gap | l9-conformance with `Quantum-L9/.github` |
| B03b BLK-4: the D2 consumption shape lacks the receipt-kernel coordinates, so currentness cannot be evaluated | unresolved shared semantics | `Quantum-L9/.github` with l9-conformance |
| B03 GAP-Q: State's `server_authoritative_time_in_query_filters` is `unknown` in the MongoDB binding | unresolved shared semantics | `Quantum-L9/.github` (binding catalog vendor citation) |
| B03 GAP-V: State's deployed MongoDB server version is unknown | missing product declaration | the l9-state product and deployment owner |
| D02 (a): no behavior-contract kind is admitted at the pin | unresolved shared semantics | `Quantum-L9/.github` |
| D02 (b): SOS C3's rule is still `status: candidate` | product-owned behavior | `Quantum-L9/l9-state` |
| E02: the runner closure cannot be built for the specimen as declared | missing product declaration | `Quantum-L9/l9-state` |
| F02 §4 source hashes (fixed on #90 at `157dc7a` and `bebf946`, merged as `11fb69d`) | not a realization gap: it was an evidence defect in the record, and is fixed | — |

No compiler defect is open in this ladder. A compiler defect found by a later lane is entered here,
at the level where it was found.
