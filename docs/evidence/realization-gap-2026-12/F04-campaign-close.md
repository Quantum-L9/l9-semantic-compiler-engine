# F04: Campaign close for sce-realization-gap

Lane `sce-realization-gap-w3` F04. This record changes no code. It is bound to:

- **sce gate:** `fea45a69824713bb61d6c542436146b21f283752` (`main`, the merge of #124). Every sce commit
  cited below is a first-parent ancestor of it on `origin/main`.
- **Authority:** `Quantum-L9/.github@95015fcb19fa5125073d38b1f706088676853598` (admitted v3.47.0), the
  compiler's pin since A04c (#88). Read from the read-only checkout; the checkout's `origin/main` was
  `7ed3ac5`, of which `95015fcb` is an ancestor.

**Outcome.** 22 items are DONE and 6 are blocked: 4 BLOCKED and 2 BLOCKED-with-owner. Under the
counting rule in §2, no blocked item counts as PASS. The core compiler succeeds at compile time.
Behavioural generation is not admitted. The native test campaign has 0 passing cases. Cross-domain
executable realization is not claimed. State is not operationally ready, and nothing here claims
production readiness.

## 1. Dispositions

Each "Evidence" path is a file at the cited commit. The "Commit" column gives the first-parent merge
on sce `origin/main`, unless the row names another repository.

| Item | Disposition | Commit (PR) | Evidence |
|---|---|---|---|
| A01 | DONE | `36a71d3` (#65) | [`A01-baseline.md`](A01-baseline.md) |
| A02 | DONE | `36a71d3` (#65) | [`A02-authority-delta.md`](A02-authority-delta.md) |
| A03 | DONE | `Quantum-L9/.github@95015fcb` (.github #302) | `semantics/` at `95015fcb`: v3.47.0, ADR-044, `l9.projection/stage-provider-bindings@2`, the `.github` stage projection that D01 names A03 ([`D01-behavior-sufficiency.md`](D01-behavior-sufficiency.md) rows C16 and :146). Its pinned bytes are recorded in [`A04c-pin-move.md`](A04c-pin-move.md) |
| A04 | DONE | `1caf0a4` (#70) | Authority identity binding at the `.github@dcd9d009` pin: `src/l9_semantic_compiler/engine/candidate_authority.py`, `tests/test_authority_identity.py` |
| A04b | DONE | `8974f78` (#79) | [`A04b-pin-move.md`](A04b-pin-move.md) (dcd9d009 → acbd296b, revision-coherence rule A′) |
| A04c | DONE | `11bc428` (#88); AC-03 `e3a7e4a` (#91) | [`A04c-pin-move.md`](A04c-pin-move.md); [`A04c-admission-closure.md`](A04c-admission-closure.md) and [`A04c-admission-closure.json`](A04c-admission-closure.json) (`DOWNSTREAM_USABLE` at `95015fcb`) |
| Import-sort tidy | DONE | `fd4c398` (#83) | [`TIDY-import-sort.md`](TIDY-import-sort.md) |
| CI-selection guard | DONE | `52cb898` (#81) | [`CI-selection.md`](CI-selection.md) |
| B01 | DONE | `36a71d3` (#65) | [`B01-provider-closure.md`](B01-provider-closure.md) |
| B02a | DONE | `95ff14e` (#87) | [`B02-provider-compatibility.md`](B02-provider-compatibility.md) (B02a) |
| B03a | DONE | `d75106f` (#89) | [`B03-runtime-qualification.md`](B03-runtime-qualification.md) (B03a) |
| C01 | DONE | `36a71d3` (#65) | [`C01-artifact-obligations.md`](C01-artifact-obligations.md) |
| C02 | DONE | `f3646bd` (#68) | Distribution plan: `src/l9_semantic_compiler/passes/node_distribution.py`, `tests/test_node_distribution.py` |
| C03 | DONE | `b7e3f82` (#69) | Deploy Dockerfile pinned by digest: `src/l9_semantic_compiler/passes/node_deploy.py`, `tests/test_node_deploy.py`, `docs/adr/0009-node-deploy-artifacts.md` |
| C04 | DONE | `5d525ab` (#67) | Strict birth: `src/l9_semantic_compiler/passes/birth_ready.py`, `tests/test_birth_ready.py` |
| C05 | DONE | `4816abd` (#71) | Phase A realization closure: `src/l9_semantic_compiler/passes/realization_closure.py`, `tests/test_realization_closure.py` |
| D01 | DONE | `ffb692d` (#72) | [`D01-behavior-sufficiency.md`](D01-behavior-sufficiency.md) |
| D02, branch 2b | DONE (records 2b) | `bb56fa6` (#85) | [`D02/D02-behavior-pilot.md`](D02/D02-behavior-pilot.md), `tests/test_behavior_pilot_c3.py` |
| D02, branch 2a | BLOCKED-with-owner | `bb56fa6` (#85) | Same record, which states that Step 2a is not taken. Owners: `.github` must admit a behaviour-contract kind for C3, and `l9-state` must promote SOS C3 beyond candidate. Waits on the owner launching the seam CTO |
| E01 | DONE | `99e844f` (#73), `42b06ca` (#75) | [`E01-pr62-disposition.md`](E01-pr62-disposition.md) |
| E02 | DONE (record); rehearsal unresolved | `10421e6` (#78), `3439cc8` (#80), `96b5d23` (#82), `ac44230` (#86) | [`E02-generated-suite-baseline.md`](E02-generated-suite-baseline.md), [`E02/baseline.json`](E02/baseline.json) (`BLOCKED`), [`E02/rehearsal-af00129c/run-record.json`](E02/rehearsal-af00129c/run-record.json): 0 of 74 cases and 0 of 31 obligations resolved |
| E03 | BLOCKED-with-owner | evidence at `ac44230` (#86) | `l9-state` is kept frozen by its owner. `birth-closure` refuses on two declarations that `l9-state` owns (`conformance_driver_not_declared`, and `UNRESOLVED_REFERENCE` on the inbound adapter `implementation_ref`). Both are in `closure_refusals` of [`E02/rehearsal-af00129c/run-record.json`](E02/rehearsal-af00129c/run-record.json) |
| F01 | DONE | `8d2b81b` (#74) | [`F01-comparison-baseline.md`](F01-comparison-baseline.md) |
| F02 | DONE | `11fb69d` (#90) | [`F02-shadow-compile.md`](F02-shadow-compile.md), [`F02/results.json`](F02/results.json) |
| B02b | BLOCKED (BLK-1) | evidence at `95ff14e` (#87) | [`B02-provider-compatibility.md`](B02-provider-compatibility.md) lines 87–106. No admitted ProductTopology field exists for per-port required capability tokens, the deployment profile or the server version. Owners: `.github` (schema) and `l9-state` (declaration) |
| B03b | BLOCKED (BLK-3, BLK-4; also GAP-Q, GAP-V) | evidence at `d75106f` (#89) | [`B03-runtime-qualification.md`](B03-runtime-qualification.md) lines 62–73. BLK-3: no admitted channel for owner-verified `l9.receipt/conformance@1` receipts (owners `l9-conformance` and `.github`). BLK-4: the D2 receipt shape against the receipt kernel and family (owners `.github` and `l9-conformance`). GAP-Q is owned by `.github`, GAP-V by `l9-state` |
| D03 | BLOCKED | (none) | Depends on D02 branch 2a and on B02b, both blocked above |
| F03 | BLOCKED | (none) | Depends on E03 and B03b, both blocked above, and needs external runtime authorization. No production-ready claim is made |

BLK-2 is not cited because it is not recorded anywhere in the evidence tree on origin. BLK-1, BLK-3
and BLK-4 are named exactly as their source records name them.

## 2. Counts by class

**Counting rule.** Every row in §1 counts exactly once, in exactly one class. D02 is split into its
two branches because they have different terminal states. A04c's AC-03 receipt is evidence for A04c
and is not a separate item. F04 (this record) is not counted. PASS is allowed only for DONE.
BLOCKED and BLOCKED-with-owner never count as PASS, and neither does a DONE record whose measured
result is unresolved: E02 is DONE as a record, but its rehearsal passes 0 cases.

| Class | Count | Items | Counts as PASS |
|---|---|---|---|
| DONE | 22 | A01, A02, A03, A04, A04b, A04c, import-sort tidy, CI-selection guard, B01, B02a, B03a, C01, C02, C03, C04, C05, D01, D02-2b, E01, E02, F01, F02 | yes, as delivered records and changes. E02's rehearsal result is unresolved, not passed |
| BLOCKED | 4 | B02b, B03b, D03, F03 | **no** |
| BLOCKED-with-owner | 2 | D02-2a, E03 | **no** |
| DEFERRED | 0 | none | **no** |
| **Total** | **28** | | 22 of 28 DONE; 0 of 6 blocked counted as PASS |

## 3. Baseline against successor

The baseline is F01, at citation revision `4816abd` with authority `.github@dcd9d009`. The successor
is F02, with the installed compiler at `11bc428` and authority `.github@95015fcb`. CTO-QUESTION: no
record on origin defines the campaign's "six metric dimensions". It is not in F01, F02, A01, any
campaign PR body, or an org code search. The six axes below are the ones F01 and F02 actually measure.

| Axis | Baseline (F01) | Successor (F02) | Change |
|---|---|---|---|
| 1. Outcome class: original State `ce0c4973` | Resolved, `build.unresolved == ()` (F01 §3.2, from committed tests) | `product-build` exit 0, resolved (F02 §3) | unchanged, now measured on the installed artifact |
| 1. Outcome class: current State `711da68` | Rehearsal only: 31 obligations, 0 refusals, `execution: pending`. No `product-build` result (F01 §3.3) | Exit 2 as committed (`repository_structure_realized` false). Resolved, exit 0, with the source extracted (F02 §3.2) | new measurement; the false gate is an input-mode effect |
| 1. Outcome class: current State `ec92985` | No `product-lock` or `product-build` result (F01 §2a) | Refused at `product-lock` with `UNRESOLVED_REFERENCE`: 7 declared inputs are not carried (F02 §3.2) | new measurement; an input-mode limit, not a defect |
| 1. Outcome class: Content-to-Record (negative control) | Exit 2, "compiled, not resolved" (F01 §3.4) | Exit 2, "compiled, not resolved" (F02 §3.3) | unchanged |
| 2. Gates and false gates | CTR: 2 false gates (`repository_structure_realized`, `unresolved_hard_semantic_gaps_empty`) | 25 gates per manifest. False gates: 0 (original State), 1 (`711da68` as committed), 2 (CTR, the same two) | CTR unchanged; the gate count is now stated |
| 3. Unresolved entries | CTR: exactly the 6 declared unknowns | CTR: 8 unresolved, which is the 6 declared unknowns plus the 2 false gates. Original State: 0 | unchanged in substance; the counting rule is now explicit (F02 §3) |
| 4. Authority revision | `.github@dcd9d009` (v3.36.0) | `.github@95015fcb` (v3.47.0) on every manifest, with one lock digest across all three successful locks | moved through A04b and A04c; dcd9d009 replay is kept under rule A′ |
| 5. Frozen-repeat determinism | Not measured as a repeat | Run 2 equals run 1 for all four comparators. Benchmark source hashes are the same before and after (F02 §3, §4) | new and positive |
| 6. Runtime execution | `execution: pending` everywhere (F01 §4–5) | Not claimed (F02 §6). E02 rehearsal at `l9-conformance@af00129c`: 0 of 74 cases and 0 of 31 obligations resolved, closure refused | no runtime result in either |

**Comparative value.** Compile-time results are now deterministic, tied to a known revision, and
produced by an installed artifact against an admitted authority. Every refusal is typed and names
its owner, and nothing that is blocked is reported as passing. The campaign did not change any
runtime result. No case has executed and passed.

## 4. Manual-intervention ledger

Sources: the PEC patch ledger at
`Quantum-L9/Cursor-Governance@59302a88:docs/campaigns/12-03-26/pec-hardening/PATCH_LEDGER.md`, and
the sce history on origin. That ledger cites the compiler CTO's workarounds only as P8, P9 and P11.
The rest of P1–P15 is not on origin.

| Ref | Intervention | Verifiable on origin | Source |
|---|---|---|---|
| P8, P9 | The container lacked `gh` and `gitleaks`, so the `make pr` overlap and security gates failed closed and needed a host-side workaround | yes | PATCH_LEDGER row H1 (Cursor-Governance #1481) |
| P11 | The campaign base bound evidence to `origin/main` without saying so; a BLOCKED worker result was read as a probe failure | yes | PATCH_LEDGER rows H3 (#1485) and G4c (#1394) |
| P1–P7, P10, P12–P15 | Not described on origin | **Unknown** | owner: the compiler CTO session's own ledger (not published) |
| Route change | PEC mediated-write refusal (unmediated byte-exact writes refused). A04c and later lanes were therefore done by Claude lanes, not PEC | yes (the refusal) | PATCH_LEDGER rows D2 and E4 (#1437); A04c onward are non-`pec:` merges (#88 onward) |
| Container-local commit | F01 was derived at container commit `6154e4f`, which is not on origin. Every claim was re-cited at `4816abd` | yes | [`F01-comparison-baseline.md`](F01-comparison-baseline.md) §1 |
| Gate-writer rewrites | `style: commit gate writer rewrites so make pr finishes once` on C04 and C02 | yes | `2c30932` (in #67), `24c9a47` (in #68) |
| Invented digest corrected | C03 replaced an invented base-image digest with the real `python:3.12-slim` digest | yes | `7646287` (in #69) |
| EOF rewrite | A pre-commit end-of-file rewrite changed a committed E02 log, so the digest was rebound and the as-run digest recorded separately | yes | [`E02-generated-suite-baseline.md`](E02-generated-suite-baseline.md), #86 |
| Worker permission ceiling | The first E02 attempt was refused before any command ran, then rerun under owner decision D6 | yes | [`E02-generated-suite-baseline.md`](E02-generated-suite-baseline.md) lines 124–135 |

## 5. Master rulings and owner decisions

| Ref | Kind | Content | Evidence |
|---|---|---|---|
| A′ | master (CTO) ruling | The catalogs' bytes decide the revision. Authority fields carry the revision derived from the bytes, and a differing label only goes to `authority.declared_labels`. A label never grants authority | [`A04b-pin-move.md`](A04b-pin-move.md) line 84, #79 |
| D5 | ruling | Harness binding checked by `verify_closure` (the "ruling-D5 harness binding") | [`E02-generated-suite-baseline.md`](E02-generated-suite-baseline.md) line 183 |
| D6 | owner decision | "yes authorize the E02 rehearsal run" (run 1) | [`E02-generated-suite-baseline.md`](E02-generated-suite-baseline.md) line 124 |
| DEC-10 OPT-10B | owner decision | The harness pin moves to `l9-conformance@af00129cd6163be41c8fe858baf964fd4424a0f2`. Reports are made, never claims | [`E02-generated-suite-baseline.md`](E02-generated-suite-baseline.md) lines 30–40; [`E01-pr62-disposition.md`](E01-pr62-disposition.md) line 60; #86 |
| D3 | owner decision | Cursor-Governance PEC campaign PRs do not merge during that campaign | PATCH_LEDGER decision D3 |
| D1 = C, D2 = A | owner decisions | Recording of owner decisions; scope-disjoint parallel mutation | PATCH_LEDGER decisions D1 and D2 |

## 6. The five verdicts

| Question | Verdict | Basis |
|---|---|---|
| Core compiler success | **PASS, compile time only** | F02: all four comparators get deterministic outcome classes tied to a revision, from the installed artifact against admitted v3.47.0, with identical frozen repeats. At `fea45a69`, `make test-fast` in the CI-pinned venv reports 1801 passed, 3 skipped, 1 xfailed. Provider compatibility in the manifest (B02b) is blocked and not claimed |
| Behavioural research outcome | **Negative result recorded; generation NOT REALIZED** | D01 maps sufficiency. D02 takes branch 2b: no behaviour-contract kind is admitted, so no lowering, digest code or table entry is generated. Branch 2a is BLOCKED-with-owner |
| Native test campaign | **NOT PASS (blocked)** | E02 at `l9-conformance@af00129c`: the harness installs and the runner runs. The closure is refused on two declarations owned by `l9-state`, so 0 of 74 cases and 0 of 31 obligations are resolved. `baseline.json` is `BLOCKED`. E03 is BLOCKED-with-owner |
| Cross-domain generalization | **NOT DEMONSTRATED** | F02 §6: there is no independently executed non-State runtime control. Content-to-Record has no implementation, and the F1 positive control produces no runtime artifact. Only the compile-time negative control generalizes |
| State operational readiness | **NOT READY** | In this campaign, `711da68` `birth-closure` refuses on two declarations owned by `l9-state` (E03). Later, outside this campaign, #98 (`5b8ceb8`) realized `l9-state@354a177` with both refusals cleared, but the independent runner errors on all 70 cases, so 0 behaviours are independently verified. B03b and F03 are blocked. No production-ready claim |

## 7. Open owner questions

| # | Question | Owner | Unblocks |
|---|---|---|---|
| Q1 | Admit a ProductTopology field for per-port required capability tokens, the deployment profile and the server version (BLK-1 schema) | `Quantum-L9/.github` | B02b, D03 |
| Q2 | Declare those values for State once the field is admitted (BLK-1 declaration) | `Quantum-L9/l9-state` | B02b, D03 |
| Q3 | Admit a channel for owner-verified `l9.receipt/conformance@1` receipts (BLK-3) | `Quantum-L9/l9-conformance` and `Quantum-L9/.github` | B03b, F03 |
| Q4 | Reconcile the D2 receipt shape with the receipt kernel and family (BLK-4) | `Quantum-L9/.github` and `Quantum-L9/l9-conformance` | B03b, F03 |
| Q5 | Close GAP-Q | `Quantum-L9/.github` | B03b |
| Q6 | Close GAP-V | `Quantum-L9/l9-state` | B03b |
| Q7 | Admit a behaviour-contract kind for C3 | `Quantum-L9/.github` | D02-2a, D03 |
| Q8 | Promote SOS C3 beyond candidate | `Quantum-L9/l9-state` | D02-2a, D03 |
| Q9 | Declare `repository_structure.conformance_driver` and name the inbound-adapter registration callable in `implementation_ref` (the two closure declarations; `l9-state` is currently frozen by its owner) | `Quantum-L9/l9-state` | E03, then F03 |
| Q10 | Authorize an external runtime run of the State node | the operator (owner) | F03 |
| Q11 | Define the campaign's "six metric dimensions" (§3 uses the six axes F01 and F02 measure) and publish P1–P15 | the master CTO | an exact restatement of §3 and §4 |

## 8. Independent audit of the evidence

Done in this session, read-only, at `fea45a69`:

- **Ancestry.** Every sce commit in §1 and §4 is an ancestor of `fea45a69` on `origin/main`.
  `.github@95015fcb` is an ancestor of `.github` `origin/main`.
- **Files.** Every evidence path linked in §1 exists at `fea45a69`. BLK-2 is not found anywhere in
  the evidence tree.
- **Machine-readable values**, re-read from the committed files:
  - `E02/rehearsal-af00129c/run-record.json` gives 74 cases and 31 obligations, none resolved, harness `af00129c`, and two `closure_refusals`, both owned by `Quantum-L9/l9-state`.
  - `E02/baseline.json` is `BLOCKED`.
  - `A04c-admission-closure.json` is `DOWNSTREAM_USABLE` at `95015fcb`.
- **Suite.** `make test-fast` at `fea45a69` in the CI-pinned venv (mypy 2.3.0 toolchain) reports
  1801 passed, 3 skipped, 1 xfailed in 697.93 s, exit 0. The full CI catalog was **NOT RUN** here.
- **Not audited.** The P1–P15 entries not on origin, any runtime result (none exists), and the
  combined-revision proof, which the CTO runs (`cto_integrate`) on this record's head.
