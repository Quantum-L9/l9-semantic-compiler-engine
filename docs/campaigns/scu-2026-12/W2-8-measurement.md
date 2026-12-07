# W2-8 — Cog W2 measurement: how far W2 is realized compiler-first

**Result.** Cog W2 is not realized: no ImplementationIR exists for it.
- **Contract.** Of the 14 workflow witnesses, 10 are *realizable* by contract (3 of them only through
  an interim rule), 3 are PENDING admission of U-05/U-06, and 1 is UNRESOLVED (out of contract).
- **Compiler today.** The compiler at `main` `9ce57a2` takes all three Cog roots through Stage 13. It
  emits an **unresolved** ProductManifest, failing 2 of 25 gates. Every Stage 14 path is refused at
  the resolved-manifest gate, and Stage 15 is never reached.
- **Repository contracts.** `repo-contracts` emits 7 files with 3 named Unknowns.
- **Witness lowering.** All 14 witnesses lower to UNRESOLVED fixture-case records, with 0 cases.

The donor `Quantum-L9/l9-cognitive-runtime@50621935` is read-only. Nothing is ported from it (D18 =
B). Every number below comes from a run under `docs/evidence/cog-rebirth-01/W2/w2-8-measurement/` or
from a cited file. Candidate sources are labelled candidate. A candidate compile is not
qualification.

Spec: [`W2-8-measurement.spec.md`](W2-8-measurement.spec.md).

## Coordinates

| Input | Coordinate |
|---|---|
| Compiler | `Quantum-L9/l9-semantic-compiler-engine` `main` @ `9ce57a2358093005c1e7990bacf6aae9a32006ef` (0.19.0) |
| Admitted authority | `Quantum-L9/.github` `95015fcb19fa5125073d38b1f706088676853598` (v3.47.0), read through the authority checkout |
| Candidate authority (v2 run only) | `.github` `refs/pull/316/head` = `26b0ba5cae3176c6dfb90df15ad9bf1f9596ba33`, **candidate, not admitted** |
| Cog inputs | `docs/evidence/cog-rebirth-01/W2/u01-corrected/` (the lawful set after W2-U01, #141), pinned by its `SHA256SUMS` |
| Measurement evidence | `docs/evidence/cog-rebirth-01/W2/w2-8-measurement/` (`run.sh`, `provenance.txt`, `r1/`, `r2/`, `witness-lowering.yaml`, `SHA256SUMS`) |

**Input sha256:**
- `product-topology.yaml`: `ad01c86c32abc52767d72e96e6b05eefd7d42de01bea55f06b707379c328531d`
- `repository-spec.yaml`: `253556451a588ecdd56eb73cbd165c97d51bf483ca5ea3d2df679fb043443859`
- `workflow-spec.yaml`: `80b04aac578840743a2cadb06603f1eaeab0626c39ca2265fcb675df6c09fe2a`
- `semantics.lock.yaml` as `product-lock` regenerated it in both runs:
  `12d632c89ff4742e5b34c792bd56cec1ee982c05204d5aecbf6b2e73f30cd59f`. That is byte-identical to the
  lock in `u01-corrected`.

## 1. Stages each Cog root reaches today

**Method.** `run.sh` runs each command twice, in fresh scratch roots `r1` and `r2`, holding only the
three roots. Exit codes are in `r{1,2}/*.exit`, and outputs are in `r{1,2}/*.stdout`. Every stdout is
identical between r1 and r2 once the run-directory name is masked. The `build/` trees (4 files), the
`contracts/` trees (7 files) and both locks are byte-identical.

| # | Command | Exit r1/r2 | Result (`r1/<#>.stdout`) |
|---|---|---|---|
| 1 | `product-lock` at `95015fcb` | 0 / 0 | lock generated (sha above) |
| 2 | `product-build` (Stages 1–13) | 2 / 2 | All three roots lowered to IR (`product-topology.ir.yaml`, `repository-spec.ir.yaml`, `workflow-spec.ir.yaml`). ProductManifest emitted with `resolved: false`: 9 unresolved entries; failing gates `repository_structure_realized` and `unresolved_hard_semantic_gaps_empty` of 25 (`r1/product-manifest.yaml`, sha256 `f15ad8bd…`, `manifest_digest` `sha256:2bc2ea91…`) |
| 3a | `implementation-build --target-binding l9.binding/python-gate-node@1` (Stage 14) | 2 / 2 | `UNSATISFIED_PRECONDITION`, resolved-manifest gate. Failed: `repository_structure_realized`, `unknown_unidentified:0`..`6` |
| 3b | `implementation-build --target-binding l9.binding/python-dependency-package@1` (Stage 14) | 2 / 2 | the same refusal |
| 4 | `implementation-build`, **candidate** v2 (`--pending-admission-gate …implementation-ir-v2-pending-foundation-admission@1`, candidate revision `26b0ba5c`) | 2 / 2 | the same refusal, before any v2 emission |
| 5 | `repo-contracts` | 0 / 0 | `status: emitted`: `.l9/architecture.yaml`, `.l9/ownership.yaml`, `.l9/repo-contracts.json`, `AGENTS.md`, `ARCHITECTURE.md`, `README.md`, `llm.txt`. Unknowns: `commands.validate` (blocks `CLAUDE.md`), `distribution.artifact_forms` (blocks `tooling_profile`), `repository.role` (blocks `metadata.role`, `identity.role`) |
| 6 | `birth-closure` | 2 / 2 | `UNRESOLVED_REFERENCE`: the binding catalog at `95015fcb` declares no target binding for kind `dependency`; `pending_admission: Quantum-L9/.github#305` |

Per root:

| Root | Furthest stage reached | Where it stops |
|---|---|---|
| `product-topology.yaml` (PT) | Stage 13 ProductManifest, unresolved | PT U03 and U04 are two of the 7 `unknown_unidentified` entries |
| `repository-spec.yaml` (RS) | Stage 13, unresolved; repository contracts emitted | `repository_structure_realized` (declared `src/` and `tests/` are not realized); RS U02R, U03 and U05 |
| `workflow-spec.yaml` (WS) | Stage 13 as `workflow-spec.ir.yaml` (`l9.workflow-ir/v1`), unresolved | WS U03 and U04. No lowering of `state_machine`, `passes` or `transitions` (W2-2 RG-07, `W2-2-realization-census.md:136`) |

No root reaches Stage 14 or Stage 15. The seven Unknowns are the sources' own declared unknowns,
listed in `r1/2-product-build.stdout`. W2-G, the same refusal, was recorded at
`IMPL-IR-V2.spec.md:83-94`.

**Witness lowering (RG-08, `passes/fixture_lowering.py` `lower_declared_witnesses`).**
- Run over WS `validation.witnesses`: `witness-lowering.yaml`, sha256 `59e726f2…`.
- The result is 0 cases, 0 refusals and 14 UNRESOLVED.
- Each witness carries the reasons `witness_polarity_not_declared`, `witness_clause_not_cited`,
  `witness_input_not_declared` and `witness_expected_result_not_declared`.
- The `digest_basis` is `unknown`, `U-07`.

This matches `W2-RG08.spec.md:112`: the witnesses declare prose `given` and `expect` only, and nothing
is synthesized.

## 2. COG-W01..W14

**What the columns mean.**
- **Status** is the behavior-contract status:
  - *realizable*: deterministically realizable from WS, PT, admitted law and the Cog-local
    **candidate** clauses B01–B10
    (`docs/evidence/cog-rebirth-01/behavior-contract/mission-demand-behavior.candidate.yaml`,
    candidate);
  - *PENDING*: waits on an admission;
  - *UNRESOLVED*: outside the realizable contract.
- **Compiler today** is the measured state: every witness lowers to UNRESOLVED (§1), and no
  ImplementationIR exists. *Realizable* is therefore a contract property, not a realization.

| Witness | Status | Citation | Compiler today |
|---|---|---|---|
| COG-W01, all mandatory satisfied | realizable | `W2-1-behavior-contract.spec.md:27` | unresolved (`witness-lowering.yaml`) |
| COG-W02, one mandatory witness absent | realizable, through **interim** B07 (UG-1) | `W2-1-behavior-contract.spec.md:28`, `:54` | unresolved |
| COG-W03, stale or mismatched witness | realizable | `W2-1-behavior-contract.spec.md:29` | unresolved |
| COG-W04, self-declared satisfied flag | realizable, through **interim** B02 (d) (UG-3) | `W2-1-behavior-contract.spec.md:30`, `:49` | unresolved |
| COG-W05, equivalent requirements | **PENDING** (U-06 admission) | `W2-1-behavior-contract.spec.md:31`, `:68`, `:70` | unresolved |
| COG-W06, unknown activation condition | **PENDING** (U-05 admission; UG-2) | `W2-1-behavior-contract.spec.md:32`, `:67`, `:70` | unresolved |
| COG-W07, optional missing, hard satisfied | realizable | `W2-1-behavior-contract.spec.md:33` | unresolved |
| COG-W08, irrelevant evidence or reordering | realizable, through **interim** B05 (U-07/UG-4) | `W2-1-behavior-contract.spec.md:34`, `:52` | unresolved |
| COG-W09, material change during fulfillment | realizable | `W2-1-behavior-contract.spec.md:35` | unresolved |
| COG-W10, new witness, unchanged demand | realizable | `W2-1-behavior-contract.spec.md:36` | unresolved |
| COG-W11, memory vs rule; unauthorized capability | realizable | `W2-1-behavior-contract.spec.md:37` | unresolved |
| COG-W12, incompatible / unsat / ambiguous | **PENDING** (U-05, U-06 admission) | `W2-1-behavior-contract.spec.md:38`, `:70` | unresolved |
| COG-W13, budget too small | realizable | `W2-1-behavior-contract.spec.md:39` | unresolved |
| COG-W14, comparative read-only mission | **UNRESOLVED**: out of contract, a comparative experiment owned by independent validation (W5) | `W2-1-behavior-contract.spec.md:40` | unresolved |

**Count.** 10 realizable (W02, W04 and W08 through interim rules), 3 PENDING (W05, W06, W12) and 1
UNRESOLVED (W14). The witness texts are at `W2/u01-corrected/workflow-spec.yaml:367-409`.

## 3. Decision statuses

| Item | Status | Citation |
|---|---|---|
| U-05 (no executable satisfaction predicate) | architecturally resolved; Foundation candidate in preparation, not admitted | `W2-1-behavior-contract.spec.md:63`, `:67` |
| U-06 (no semantic-equivalence merge criterion) | architecturally resolved; Foundation candidate in preparation, not admitted | `W2-1-behavior-contract.spec.md:63`, `:68` |
| C7, C9, COG-W05, COG-W06, COG-W12 | PENDING until that admission | `W2-1-behavior-contract.spec.md:70` |
| U-07 (digest basis for generated outputs and Stage 15 `target_artifacts`) | typed UNKNOWN, no digest basis chosen; owned by `Quantum-L9/.github` | `W2-1-behavior-contract.spec.md:91`; measured as `digest_basis: unknown, U-07` in `witness-lowering.yaml` |
| B05 (digest law by reference plus a local sort rule) | interim, a consumer reading pending U-07 (UG-4) | `W2-1-behavior-contract.spec.md:52` |
| B07 (aggregation across per-requirement results) | interim, pending UG-1; no `unsat` | `W2-1-behavior-contract.spec.md:54` |
| B02 (d) (trusted verifier set) | interim, a consumer reading pending R5-4 (UG-3) | `W2-1-behavior-contract.spec.md:49` |
| UG-1 | Foundation routing: a new generic aggregation residual | `W2-1-behavior-contract.spec.md:99` |
| UG-2 | Foundation routing: folded into R5-7 (applicability) | `W2-1-behavior-contract.spec.md:100` |
| UG-3 | Foundation routing: folded into R5-4 (evidence obligations) | `W2-1-behavior-contract.spec.md:101` |
| UG-4 | Foundation routing: stays U-07, a typed UNKNOWN | `W2-1-behavior-contract.spec.md:102` |

## 4. Open blockers

| Blocker | State | Evidence |
|---|---|---|
| W2-3 gate move | Pending. `repository_structure_realized` is still a pre-build gate requiring the declared roots, so W2 fails it (§1, runs 2–4). RG-08's suites stay unwired until W2-3 | `W2-RG08.spec.md:102-108`; `r1/3a-…stdout` |
| E1 binding predicates | CTO-QUESTION E-1 was raised against #316 at its earlier head `77b7b35`, where a `gate_actions` predicate refused any non-empty `interfaces.actions` (`binding_catalog.yaml:218-220` @ `77b7b35`), while the compiler's `gate_exposure` counts only Gate transport. At the bound candidate `26b0ba5c` that predicate is absent: the `python-dependency-package@1` selection block declares `gate_exposure` with `selection_path: none` and `carried_as: unresolved_realization`, stating that Gate exposure is not a selection predicate (`semantics/binding_catalog.yaml:218-226` @ `26b0ba5c`). Whether E-1 is thereby resolved is the CTO's ruling; this report does not state it. Cog W2 as relayed is `python_ecosystem_unresolved` | `W2-0-dependency-closure.md:200-219` (bound to `77b7b35`); `.github` `26b0ba5c` `semantics/binding_catalog.yaml:203-226`; `W2-RG03.spec.md:100-109` |
| CAND-B2 | Refused. The Stage 13 manifest is unresolved, so Stage 14 refuses every path, the candidate v2 path included (runs 3a, 3b and 4). No v1 or v2 ImplementationIR, and so no CAND-B2 digest, can exist | `W2-RESOLVE.spec.md:82-84`; `IMPL-IR-V2.spec.md:94`; `r1/4-…stdout` |
| Dependency target binding | No admitted binding for `dependency`; `.github#305`/#316 pending | `r1/6-birth-closure.stdout`; `W2-0-dependency-closure.md` |

## 5. Reusable gaps closed since W2-2, as they apply to Cog

| Gap | Lane | Effect on Cog today |
|---|---|---|
| RG-03 distribution plan | #135 | Plan unresolved for Cog: `python_ecosystem_unresolved` plus four undeclared fields (`W2-RG03.spec.md:100-109`) |
| RG-04 architecture file | #134 | Emitted, with `repository.role` a named Unknown (run 5) |
| RG-05 `CLAUDE.md` | #134 | Withheld: Cog's RS declares no `commands.validate` (run 5) |
| RG-08 witnesses to cases | #139 | All 14 unresolved (§1) |
| U-01 `product_ref` | #141 | Corrected input set accepted by `repo-contracts` (run 5) |

## Not claimed

- No realization, qualification or admission.
- The candidate v2 run (4) uses an audited but unadmitted `.github` head. It produced no output.
- *Realizable* in §2 is a contract status, not an executed result.
- Full test suite: NOT RUN. Not applicable; this is a docs and evidence lane.
