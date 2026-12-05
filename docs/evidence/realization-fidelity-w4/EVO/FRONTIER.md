# W4-EVO — the realization frontier, prepared for governed evolution

Campaign `sce-realization-fidelity-w4`, lane W4-EVO. Docs only: this file adds no semantics, admits
nothing and writes no Memory (D3). It reads merged evidence and states what it shows; every number
cites a merged SHA or a receipt in the tree. **Fact** and **Inference** are labelled. Where evidence was
looked for and not found, the entry says **UNKNOWN** and where it was looked for.

Evidence base (merged unless marked):

| Ref | Merge SHA | What it holds |
|---|---|---|
| engine #89 B03a | `d75106f9a1` | runtime qualification carried as separate evidence (`docs/evidence/realization-gap-2026-12/B03-runtime-qualification.md`) |
| engine #90 F02 | `11fb69d33b` | shadow compile of each comparator, outcome classes |
| engine #91 A04c AC-03 | `e3a7e4a527` | v3.47.0 downstream admission receipt (`docs/evidence/realization-gap-2026-12/A04c-admission-closure.json`) |
| engine #92 W4-WIT2 | `0a69585cba` (head `a960694d4e`) | second-witness selection ([`WIT2/SELECTION.md`](../WIT2/SELECTION.md)); carries the F92-1 fix |
| engine #93 W4-REC | **open** (head `0412025ffc`) | reconciliation and realization ladder; not cited for numbers |
| engine #94 W4-WIT2b | `7dc6635ffa` | CEG product-owner work order ([`WIT2/WORK-ORDER-CEG.md`](../WIT2/WORK-ORDER-CEG.md)) |
| engine #100 W4-WIT2 | `e0f9e67eb0` | corrects the work order's stale Gate SDK pin and State-reference notes |
| engine #95 G6 | `2a98375761` | `suite_baseline` separates structural validity from outcome |
| engine #96 G7 | `a09056653b` | rehearsal copy labels the authority revision its bytes are bound at |
| engine #97 | `bdee94535f` | typed refusal for a missing declaration input (`src/l9_semantic_compiler/cli.py`) |
| engine #98 W4-STATE | `5b8ceb86dc` | fresh read-only realization of l9-state@354a177 ([`STATE/STATE-354a177-realization.md`](../STATE/STATE-354a177-realization.md), run record `STATE/rehearsal-354a177/run-record.json`) |
| Cursor-Governance #1511 W4-DOG | `22d69e9169` | projection reuse probe and baseline (`docs/evidence/dogfood-w4/BASELINE.md` there) |
| Cursor-Governance #1515 W4-DOG-REUSE | `37f54da16c` | run-scoped verdict reuse (`docs/evidence/dogfood-w4/REUSE-RESULT.md` there) |

## 1. What a successor realization costs today

### 1.1 Compute (Fact, W4-STATE `steps.jsonl`, #98 `5b8ceb86dc`)

One fresh realization of l9-state@354a177, per step:

| Step | Exit | Wall (s) | Share |
|---|---|---:|---:|
| compiler-install (fresh venv) | 0 | 3.48 | 1.6% |
| rehearsal-venv | 0 | 11.06 | 5.2% |
| prepare (`_product_copy`) | 0 | 0.08 | 0.0% |
| birth-closure | 0 | 3.32 | 1.6% |
| conformance-run (`l9-conformance-run --timeout 60`) | 1 | 185.45 | 87.1% |
| rehearse-product | 0 | 6.11 | 2.9% |
| own-lock-birth-closure | 0 | 3.33 | 1.6% |
| suite-baseline | 0 | 0.06 | 0.0% |
| **Total** | | **212.89** | |

The independent runner is 87% of compute, and in this run it produced **0** independently verified
behaviors: 70 collected cases, 131 case runs, all `fixture_setup_error` (receipt
`sha256:c362eb931a4a5738ab385d064c7bc95b8953887ffc66c9dcedf4b2d2e1c7a17a`, `overall_verdict: error`,
`birth_passable: false`). The compiler's own, non-independent runner reports 73/74 cases and 24/31
obligations passing over the same suite.

### 1.2 Engineering (Fact)

- **7 manual steps** per realization (STATE §6, listed with owners in §2 below).
- **3 compiler fixes** were needed during the W4-STATE realization before its evidence could be read
  correctly: G6 (#95), G7 (#96), and the typed-refusal fix (#97).
- **1 governance fix** to the local gate: a workspace `.gitleaksignore` honoured by `make pr`
  (Cursor-Governance #1513, merged `1a68da2c14`; STATE §4.2).
- **Footprint:** #98 is +34 676 lines over 83 files, almost all the immutable specimen
  `tests/specimens/l9-state-354a177/` and the rehearsal evidence.

### 1.3 Mode verification in the governance plane (Fact, CG #1511 `22d69e9169`, #1515 `37f54da16c`)

| Measure | Value | Source |
|---|---:|---|
| Verifications to evaluate CTO + architect + planner once | 22 | BASELINE.md |
| Distinct composition digests among them | 10 | BASELINE.md |
| Repeats of an already-verified digest | 12 (28.43 s of 50.94 s) | BASELINE.md |
| Bundle components reused `unchanged_source` from lock to authority `7ed3ac56` | 53 of 53 | BASELINE.md |
| Two rounds of three modes, no memo → run-scoped memo | 83.02 s → 46.19 s | REUSE-RESULT.md |
| Same-mode repeat in one process | 42.14 s → 0.27 s (22/22 reused) | REUSE-RESULT.md |
| Cross-mode repeats captured by the memo | 0 (mode is in the key) | REUSE-RESULT.md |

**Inference.** A successor realization's dominant cost is not compilation (birth-closure 3.32 s) but
the independent qualification run, and today that run buys no verified behavior until G1 is closed.

## 2. Manual engineering steps that remain, with owners

From STATE §6 (#98 `5b8ceb86dc`). The owner column names the repository that would have to change for
the step to stop being manual; it is a routing statement, not a decision.

| # | Manual step | Why it is manual (Fact) | Owner |
|---|---|---|---|
| M1 | Build the specimen from l9-state git objects (plain files, deterministic `source.tar.gz`, `SPECIMEN.yaml` with blob sha1s) | no tool exists; the builder was checked by reproducing the 711da68 archive byte for byte | Quantum-L9/l9-semantic-compiler-engine (`tools/`) |
| M2 | Call `tools/rehearse_product.py` `_product_copy` through a hand-written shim | private function, no CLI | Quantum-L9/l9-semantic-compiler-engine |
| M3 | Lay out the runner work directory (`closure/`, `product/`) by hand | no command assembles it | Quantum-L9/l9-semantic-compiler-engine |
| M4 | Choose `--schemas` and `--authority-revision` for `rehearse_product.py` by hand | not derived from the lock | Quantum-L9/l9-semantic-compiler-engine (G7, #96, now records the bound revision; selection is still manual) |
| M5 | Diagnose runner errors with a `subprocess.run` wrapper | the receipt carries no case output and case directories are deleted | Quantum-L9/l9-conformance |
| M6 | Transcribe baseline counts from the receipt into `baseline.json` | no transcription tool | Quantum-L9/l9-semantic-compiler-engine (`tools/suite_baseline.py`) |
| M7 | `git archive` a copy of the product for the own-lock run | keeps the source repository unwritten | Quantum-L9/l9-semantic-compiler-engine (process) |

Governance plane (CG #1515 `37f54da16c`, REUSE-RESULT.md): a CTO, architect or planner CLI call still
re-verifies every bundle, because `projection_mode` evaluates one mode once per process and nothing
persists between calls. Cross-run reuse is recorded there as an **operator decision**, not built.
Owner: Quantum-L9/Cursor-Governance.

## 3. Artifacts safely reusable unchanged, with proof

| Artifact | Proof it is reusable unchanged (Fact) | Source |
|---|---|---|
| l9-state driver factory | digest `sha256:efa18eeb…662c` identical between the rehearsal copy and l9-state's own-lock (dcd9d009) closure; the two conformance IRs differ only in `authority`, `provenance`, `subject` | STATE §3, `closure/closure.json`, `own-lock/closure.json` (#98) |
| Fixture and obligation denominators | 74 cases and 31 obligations, equal to E02's | STATE §2, `closure/fixture-ir.json`, `closure/conformance-ir.json` (#98) |
| l9-conformance 0.2.0 wheel | `sha256:51615f85…737a`, the same artifact as E02 | STATE header (#98) |
| 711da68 specimen and E02 evidence | byte-unchanged against the base | STATE §7 (#98) |
| Compiler 0.18.0 install | RECORD `sha256:7064e3bb…a903` | `rehearsal-354a177/compiler-install.json` (#98) |
| CEG facts already held | 20 facts listed "reuse, do not re-derive", each with a file and line | WORK-ORDER-CEG §3 (#94 `7dc6635ffa`) |
| Governance projection bundles | 53/53 components reused on `unchanged_source` from their lock revision to authority `7ed3ac56`; decisions byte-identical with and without verdict reuse | CG BASELINE.md (#1511), REUSE-RESULT.md (#1515) |

**Inference.** For a successor realization of the same product, only the closure's `authority`,
`provenance` and `subject` move; the driver, denominators and conformance wheel can be carried forward
and re-checked by digest rather than rebuilt.

## 4. Escaped-defect and regression record

"Escaped" means found after the producing lane had already reported its work, by audit, CI or a later
lane.

| Id | What escaped (Fact) | Class | Found by | Fixed in | State |
|---|---|---|---|---|---|
| F90-1 | Two §4 source-hash rows of the F02 evidence (`F02-shadow-compile.md:174` l9-state-711da68 and `:177` content-to-record) were not the hash of the committed specimen they cited (Finding 1), plus a nit: the "Installed RECORD sha256" was the digest of an LF copy, not of the installed CRLF bytes (Finding 2). The id "F90-1" was never posted on GitHub; the primary record is [#90 comment 7412177266](https://github.com/Quantum-L9/l9-semantic-compiler-engine/pull/90#issuecomment-7412177266) (AUDIT FAIL at `ff8ede3`). | lane evidence defect | audit (auditor session `session_01FYrDGWc6v86wNXbzquoTmK`) | `157dc7ae95`, `bebf946037`; merged in #90 `11fb69d33b` | merged |
| F92-1 | EIE and CEG runtime shape scored inconsistently in the second-witness selection | lane evidence defect | audit (failing test `tests/audit/test_audit_92_runtime_shape.py`, blob `10c8485b`, red at `eb04081`) | `b9dca16c22`: runtime shape now compares the deployed unit's process model; scores Gate 6→5, CEG 5→4, SEO-Bot 7→6, EIE 5; merged in #92 `0a69585cba` | merged |
| F93-1 | **Retracted audit finding.** The auditor asserted the #90 audit had one finding; it had two (comment 7412177266, unknown to the auditor). F93-1 and its patch `728c048` were withdrawn on 2026-12-05. The record exists only in the AUDIT session's verdicts, never on GitHub. | auditor defect (false premise) | the auditor, on review | withdrawn; no change to #93 | retracted |
| A94-1 | The #94 audit PASS missed a stale Gate SDK pin: the work order's W4 and W10 named `bc1c74c0` (v1.3.2), while CEG's `uv.lock` pins `5c1cfc20` (v1.3.4). No GitHub id was assigned; this row's id is local to this record. | auditor escape | the CEG CTO, under D-7 | #100 `e0f9e67eb0` | merged |
| F97-1 | `tests/test_missing_node_inputs.py` ran in no CI-selected suite | CI selection gap | audit; CI red at `dde47f9` (1 failed, 1452 passed) | `f9e8768589` (Repo.mk fast-select), in #97 `bdee94535f` | merged |
| G1 | Harness data files never reach the independent runner: `l9.conformance-closure/v1` `driver_factory` has no `data_files`, and the l9-conformance closure route omits them, so 70/70 cases error in setup | external dependency limitation | W4-STATE realization, minimal witness `STATE/g1-witness/` | routed to l9-conformance and the closure contract's semantic owner | open (routed) |
| G6 | `tools/suite_baseline.py` printed `PASS` over 70 `fixture_setup_error`, 0 `valid_pass` | compiler defect | W4-STATE realization | #95 `2a98375761` | merged |
| G7 | rehearsal closure recorded `authority_revision` `31b4f4f6` while its bytes came from `95015fcb` | compiler defect | W4-STATE realization | #96 `a09056653b` | merged |
| G9 | Core's pip-audit treats the immutable specimen `pyproject.toml` as a changed manifest, audits a root with no lock, fails "audit incomplete" (not a required check) | external dependency limitation | CI on #98 (run 47449925002, job 145448796791) | routed to Quantum-L9/l9-ci-core; no root lock added | open (routed) |

Also found in this campaign's governance lanes (Fact, CG #1511 / #1515): an id-less change line read as
an entry id `content` (Codex review, #1511); two BASELINE prose counts contradicting their own table
(audit F1511-1/2); test files collected by no required check (#1511, the same class as F97-1); a reuse
key that omitted transitive verifier code (Codex review, #1515). Each was fixed before merge.

**Inference.** Three classes recur: (a) evidence that reports a form check as an outcome, or a number
the cited source does not reproduce (G6, F90-1, F1511-1/2, F92-1); (b) new tests that no required CI job
runs (F97-1, #1511); (c) the audit itself escaping or erring (F93-1, a false premise; A94-1, a PASS that
missed a stale pin). Class (b) is now caught by the selection guards in both repositories; classes (a)
and (c) have no mechanical check, and (c) leaves no GitHub record when the finding is retracted.

## 5. Ordered next increments

Ordered by what each unblocks. Each is a proposal for the CTO; none is started by this lane.

1. **Close G1 at its owners** (l9-conformance; closure-contract semantic owner). Until the runner lays
   out declared data files, every independent run of a State-pattern product scores 0 verified
   behaviors (§1.1). Highest leverage: it turns 185 s of compute into evidence.
2. **Settle #93** (realization ladder), the one campaign PR still open; its numbers cannot be cited
   until it merges. #92 has merged (`0a69585cba`); its rule 4 names EIE while #94 chose CEG under
   operator directive D6, and #92 records that choice separately.
3. **Turn M1–M4 and M6 into compiler tools** (engine): specimen builder, a public CLI over
   `_product_copy`, runner layout, lock-derived `--schemas`/`--authority-revision`, receipt-to-baseline
   transcription. Removes 5 of the 7 manual steps.
4. **Make runner failures observable in the receipt** (M5; l9-conformance): keep per-case output so a
   failed independent run can be classified without ad-hoc instrumentation.
5. **Second witness through its owner**: the CEG work order (#94) executed by the CEG owner, then a
   realization of CEG with the tools from step 3.
6. **Remaining semantic gaps at their owners**: G3 fixture-IR term (`Quantum-L9/.github`), G4/G5
   independent qualifiers (l9-conformance), G8 fixture profile (l9-state).
7. **G9 at Core** (l9-ci-core): exempt immutable specimen manifests from the pip-audit trigger.
8. **Governance-plane reuse, operator decisions only**: cross-mode reuse needs the mode-independence
   proof the CTO named; cross-run persistence needs an operator decision (CG REUSE-RESULT.md).
