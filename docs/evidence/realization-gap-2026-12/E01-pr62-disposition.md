# E01 — PR #62 DevPack v1.2.3 disposition: compatibility amendment vs immutable historical replay

This record disposes PR #62 (`docs/campaigns/L9_Semantic_Compiler_Test_CoGeneration_DevPack_v1.2.3/`,
head `020c6304c81f24ccdd640d836679ea3f39fd6a72`). For every native task id it decides whether the task
needs a **compatibility amendment against current main** or must run as an **immutable historical replay
at `bc1c74c`**. It preserves every native task id, gate semantics and the measurement denominator exactly
as the DevPack states them, and lists which DevPack claims are now satisfied, contradicted or still open on
main, each cited as a repo-relative `path:line` at the campaign base revision. It changes no code and does
not copy, recreate or modify the DevPack or anything under `docs/campaigns/`.

## 1. Bases

| Name | Revision | Role in this record |
|---|---|---|
| Campaign base revision (DevPack pin) | `bfdb6bb66300a75942c949f18096d7b426cc063a` | revision every claim is cited against; the DevPack's pinned compiler main (`MANIFEST.json` `pin`; = PR #61 squash merge) |
| Current main | `b7e3f829aa2d62659a73614dfcdac2aaa47b3133` | `refs/heads/main`; the "on main" comparison target |
| Derivation worktree (container-local, not cited) | — | The worker derived this record in a container worktree whose HEAD and contract `base_sha` were container-local commits that do not exist on origin. No claim cites a container-local commit. The compiler-repository revisions this record cites are `bfdb6bb`, `b7e3f82`, `020c6304`, `ffb692d` (row C1, baseline note) and `4816abd` (§6), all on origin; the other ids it names are pins in other repositories quoted from in-repo files (Gate_SDK `bc1c74c`, `l9-conformance` `b9d8153`, State `711da68`, `.github` `dcd9d009` / `31b4f4f6` / `41df652b`). Its compiler code was identical to `b7e3f82` |
| PR #62 head | `020c6304c81f24ccdd640d836679ea3f39fd6a72` | `refs/remotes/origin/claude-mobile/ecstatic-ptolemy-gggprl`; the contract's "local ref `refs/heads/pr62-devpack`" is not present in this worktree, so the pack is read with `git show 020c6304:<path>` |
| Subject runtime replay anchor | `bc1c74c06d70126e82eba73c47df8f2f2af4bc2b` | Gate_SDK commit the 711da68 subject resolves (`EVID-011` / repair B4); the "historical replay at bc1c74c" anchor, together with `l9-conformance@b9d8153` and compiler `bfdb6bb` |

`bfdb6bb` is an ancestor of main (`git merge-base bfdb6bb b7e3f82` = `bfdb6bb`). The `bfdb6bb..b7e3f82`
delta is 17 files, all additive or consistent with the DevPack; `tests/specimens/**` is unchanged
(`git diff bfdb6bb b7e3f82 -- tests/specimens/l9-state-711da68` is empty), so the DevPack's measurement
denominator is intact on main.

## 2. Preserved verbatim — native task ids, gate semantics, denominator

Nothing in this section is altered; it restates the DevPack's machine source
(`campaign/CAMPAIGN_SOURCE.yaml`) so the preservation is auditable.

### 2.1 Native task ids (all 14, unchanged)

`TASK-001` baseline reporter · `TASK-002` declare ten deterministic mutants · `TASK-003` execute the
rendered suite end to end · `TASK-004` trace every rendered test to a case · `TASK-005` emit the per-law
assertion table · `TASK-006` derivation identity · `TASK-007` write the coverage record into the closure ·
`TASK-008` measure displacement and mutation kill · `TASK-009` derive law-grounded assertions ·
`TASK-010` consume independent birth gate after execution · `TASK-011` verify the closure after write ·
`TASK-012` preserve exact coordinate resolution · `TASK-013` place two compiler-local hard constraints ·
`TASK-014` prepare the scoped PR publication handoff. Waves: W0 `TASK-001,003,002`; W1 `TASK-004,005`;
W2 `TASK-006,009,007,008`; W3 `TASK-010,011`; W4 `TASK-012,013`; W5 `TASK-014`
(`campaign/CAMPAIGN_SOURCE.yaml:740-795`).

### 2.2 Gate semantics (unchanged, `campaign/CAMPAIGN_SOURCE.yaml:1760-1875`)

- **GATE-001** runner_integrated_and_source_verified — reporter reproduces all source-owned fixture counts;
  runner wrapper created before invocation; `l9-conformance@b9d8153` `run_closure` assigns verdicts to all 73
  executable cases against digest-verified `source.tar.gz` in a rehearsal venv recording Gate_SDK `bc1c74c`
  and l9-conformance `b9d8153` by commit; mutant declaration frozen before any run; no import failure counted
  as a kill. Failure: `BLOCKED`.
- **GATE-002** traceable_suite — `suite_test_functions_traced == suite_test_functions`; assertion table
  exposes every bound assertion and every zero-assertion executable case. Failure: `BLOCKED`.
- **GATE-003** displacement_measured — `D1_accounted` 27/27 with evidenced dispositions and `D1_asserted`
  ≥ 24/27 source-grounded, else FAILS without relaxation; `D2 = 1.0` exactly (no floor) with
  `handwritten_tests_required = 0`; `D3` non-null, > 0, ≥ 0.50 over the predeclared eligible set; no
  handwritten test exercises the subject, its compiled node or generated output; every metric recomputable
  from committed files under `docs/evidence/`; law-to-derived-assertion delta source-digest bound; three
  unresolved source-owner findings named. Failure: `BLOCKED`.
- **GATE-004** post_run_receipt_and_immutable_closure — node/suite compile to a complete closure WITHOUT a
  prior receipt; the consumed receipt is the final one, verified by `l9_conformance.receipt.verify_receipt`
  at `b9d8153`, closure digest equal to the final Phase A closure (DEC-10 OPT-10B reports, never claims);
  receipt consumed only after execution, absent/false/mismatched/forged `birth_gate` refused; closure
  verified byte-for-byte after write; a later evidence layer does not mutate its files. Failure: `BLOCKED`.
- **GATE-005** exact_coordinate_resolution_and_product_constraints — a declared exact coordinate with
  matching digest resolves; zero/two entries, path escapes and digest mismatch refuse; no implicit
  path/name fallback; both compiler-local hard constraints present without an `SC-` token;
  `invariant_refs` stays at the 28 existing entries; build does not require a post-run receipt. Failure:
  `BLOCKED`.
- **GATE-006** publication_handoff_locally_verified — the committed handoff records current branch/head SHA,
  all gate/metric evidence refs, bound source files, `candidate_authority_rehearsal`, forbidden actions and
  bounded changed files; Program Execution performs ZERO pushes/PR creations; the coordinator separately
  performs exactly one governed `make pr` after PE if L4/permissions authorize; no PR URL is fabricated.
  Failure: `BLOCKED`.

### 2.3 Denominator (unchanged)

- **D1** over the subject's 27 executable `fixture_replay` laws (law_index 31 = 27 `fixture_replay` +
  3 `static_inspection` + 1 `external_runtime_evidence`). `D1_accounted` target **27/27**; `D1_asserted`
  baseline **22/27** (0.815), target **≥ 24/27**.
- **D2** over 74 fixture cases = **73 executable** + 1 unresolved
  (`state.create.transport_idempotency_key_must_match_operation`). `D2 = 1 −
  (handwritten_tests_required / 73)`; hard gate **1.0**, no floor.
- **D3** = `killed / (killed + survived)`; floor **0.50** and `D3 > 0` is a hard gate; `error` counted
  separately, never a kill.

## 3. Per-task disposition

Decision key: **Amendment** = execute against current main `b7e3f82`, re-anchor the task's compiler base and
provenance from `bfdb6bb` to `b7e3f82` (denominator/gates unchanged; the subject reads remain valid because
the specimen is byte-identical on main). **Replay** = the task's acceptance evidence exists only at the
immutable subject-runtime pins — Gate_SDK `bc1c74c` plus `l9-conformance@b9d8153` — and must not chase the
moving `Gate_SDK@v1` tag or an unpinned runner.

| Native task id (DevPack `path:line`) | Disposition | Rationale |
|---|---|---|
| TASK-001 (`campaign/CAMPAIGN_SOURCE.yaml:797`) | Amendment against main | Counts laws/cases/assertions from the read-only specimens; `tests/specimens/**` byte-identical on main, so `22/27 / 31 / 74` still holds; only its compiler-base provenance re-anchors. |
| TASK-002 (`:865`) | Amendment against main | Declares mutants over the digest-verified extracted `source.tar.gz`, unchanged on main; no SDK runtime in this task. |
| TASK-003 (`:933`) | **Replay at bc1c74c** | Builds the rehearsal venv with `--pin constellation-node-sdk=…Gate_SDK.git@bc1c74c` and `l9-conformance@b9d8153` and runs `run_closure`; its 73-case receipt is only meaningful at those pinned revisions. The new `tools/execute_subject.py` still compiles against current main. |
| TASK-004 (`:1015`) | Amendment against main | Edits `passes/pytest_suite.py`; that pass is unchanged since `bfdb6bb`, base re-anchor only. |
| TASK-005 (`:1077`) | Amendment against main | Edits `passes/conformance_ir.py`; unchanged since base. |
| TASK-006 (`:1141`) | Amendment against main | Edits `passes/fixture_lowering.py`; unchanged since base. |
| TASK-007 (`:1208`) | Amendment against main | Edits `product/birth_closure.py` + `tools/law_coverage_report.py`; `birth_closure.py` unchanged since base. |
| TASK-008 (`:1275`) | **Replay at bc1c74c** | Re-executes the final suite through the pinned `run_closure` and runs the frozen mutants against the generated suite alone; receipt must bind to the final Phase A closure in the pinned rehearsal venv. |
| TASK-009 (`:1352`) | Amendment against main | Derivation operators over `passes/fixture_lowering.py` and read-only subject law statements, both unchanged since base; the `24/27` target is a measurement, not re-anchored. |
| TASK-010 (`:1423`) | **Replay at bc1c74c** | Verifies the final receipt with `l9_conformance.receipt.verify_receipt@b9d8153` in the rehearsal interpreter; OPT-10B is the only amendment path and is triggered by a recorded install failure of the exact pin. |
| TASK-011 (`:1492`) | Amendment against main | `product/birth_closure.py` readback verification; unchanged since base. |
| TASK-012 (`:1555`) | Amendment against main | `passes/declared_sources.py` regression tests; unchanged since base. |
| TASK-013 (`:1619`) | Amendment against main | Adds two inline hard constraints to `product-topology.yaml` (still 28 `invariant_refs`, 16 hard constraints on main); unchanged since base. |
| TASK-014 (`:1687`) | Amendment against main | Writes the publication handoff against the *current* branch/head SHA, so it must record `b7e3f82`-based head, not `bfdb6bb`. |

Net: 11 tasks amend against current main; 3 tasks (TASK-003, TASK-008, TASK-010) replay at `bc1c74c`.
No task's denominator or gate semantics changes; only the compiler-side base and the two literal claims
flagged in §4 (test baseline; birth_ready "mentions no suite") need amendment.

## 4. Claim ledger — satisfied / contradicted / still open on main

Each row cites the repo fact at the campaign base revision `bfdb6bb` (and, for changed files, at main
`b7e3f82`). "SATISFIED" = still true on main. "CONTRADICTED" = superseded by a main change and needing the
compatibility amendment. "STILL OPEN" = a runtime fact no repository state can settle without executing the
campaign.

| # | DevPack claim (source) | Base citation (`path:line` @ `bfdb6bb`) | On main (`b7e3f82`) | Status |
|---|---|---|---|---|
| S1 | Subject carries 31 laws / 74 cases / 73 executable + 1 unresolved / 27 `fixture_replay` | `tests/specimens/l9-state-711da68/fixtures/conformance/STATE_FIXTURE_CASES.yaml:115-363` (law_index 31 laws; `:119`,`:135`…`fixture_replay`, `:127`,`:167`,`:247` `static_inspection`, `:272` `external_runtime_evidence`; cases `:369-9155`, unresolved at `:1201`) | identical (specimen unchanged) | SATISFIED |
| S2 | 22/27 asserted baseline; five unasserted laws `STATE-ATOMIC-001`, `STATE-GATE-001`, `STATE-EVENT-OPT-001`, `STATE-OUTCOME-003`, `STATE-AMBIGUITY-001` | `STATE_FIXTURE_CASES.yaml:116,239,256,296,304` (the five laws; all `fixture_replay`) | identical | SATISFIED |
| S3 | Compiler topology: 16 inline `hard_constraints`, `invariant_refs` SC-001…SC-028, `final_conformance_required: true`, and no `law_index`/`fixture_case_refs`/`harness_surface_ref` | `product-topology.yaml:96-124` (28 refs), `:133-149` (16 constraints), `:411-421` (conformance block, `final_conformance_required` at `:421`); absence by whole-file read | identical | SATISFIED |
| S4 | `fixture_lowering.py` refusals `fixture_document_block_missing`, `law_index_source_not_declared` | `src/l9_semantic_compiler/passes/fixture_lowering.py:325,336` | identical | SATISFIED |
| S5 | `birth_closure.py:331` calls `verify_birth_ready` before write; `write_birth_closure` writes and never re-reads | `src/l9_semantic_compiler/product/birth_closure.py:331,418` | identical | SATISFIED |
| S6 | `birth_ready.py` verifies unresolved entries, blocking birth unknowns, `SERVER_ENTRYPOINT_OBLIGATION` and the ASGI factory | `src/l9_semantic_compiler/passes/birth_ready.py:44-48` (obligation/factory/unknown constants), `:224` (`verify_birth_ready`), `:276` (server-entrypoint check) | main adds `BLOCKED_BIRTH_OBLIGATIONS` (`birth_ready.py:92-160`) and a `blocked` verdict field (`:328`); the original checks remain | SATISFIED (additive, consistent) |
| S7 | "Neither file mentions a suite, a closure or a birth gate" (README/02 §2.2) | — (absence claim at `bfdb6bb`) | main's `birth_ready.py:92-99` now records `node.conformance_suite_run` ("the conformance suite is compiled, never run", owner `l9-conformance`) | CONTRADICTED (literal) — substance still holds; needs the amendment that the birth predicate now *names* the suite as an externally-owned blocked obligation |
| S8 | Authority lock `mode: assumed_admitted_bundle`, `assumption_basis: explicit_user_instruction`, catalogs at `dcd9d009` (v3.36.0), `baseline_revision: 31b4f4f6` | `semantics.lock.yaml:4-6,17-19` | identical | SATISFIED |
| S9 | v3.40.0 bound at `41df652b` with `authority_status: candidate_not_admitted` | `src/l9_semantic_compiler/resources/conformance/BINDING.yaml:14,17-18` | identical | SATISFIED |
| S10 | Coordinate resolves to exactly one `repository-spec.yaml` authoritative entry; no path fallback | `src/l9_semantic_compiler/passes/declared_sources.py:118-129` | identical | SATISFIED |
| S11 | Gate_SDK subject dependency pinned to `bc1c74c` (EVID-011 / B4) | `tests/specimens/l9-state-711da68/repository-spec.yaml:202-204` (`observed_resolution` `bc1c74c`); `tests/test_build_rehearsal_venv.py:17` (`SHA`) | identical, and reinforced: `tools/build_rehearsal_venv.py:46-47,92-99` refuses the moving `@v1` ref by name "owner Gate_SDK"; `tests/test_node_distribution.py:41` (`GATE_SDK_COMMIT`) | SATISFIED |
| S12 | PR #61 merged; its squash merge is `bfdb6bb` (EVID-006) | `git show bfdb6bb` commit message "…with the merged compiler (#61)" | unchanged history | SATISFIED |
| S13 | "No coverage artifact exists anywhere in `product/`" | `src/l9_semantic_compiler/product/` = `__init__.py`, `rehearsal.py`, `birth_closure.py`, `compiler.py` | identical | SATISFIED |
| C1 | Hand-written baseline "71 test modules, 1,081 `def test_` functions, 31,252 lines under `tests/`" (02 §2.2) | reproduced exactly at `bfdb6bb`: 71 modules, 1,081 functions, 31,252 lines | `b7e3f82`: 71 modules, 1,091 functions, 31,467 lines. `tests/test_birth_ready.py` and `tests/test_node_distribution.py` already exist at `bfdb6bb` and are *modified*, not added. `ffb692d` (main after #70–#72): 73 modules, 1,113 functions, 32,002 lines; the two added modules are `tests/test_authority_identity.py` (A04) and `tests/test_realization_closure.py` (C05). Counting rule and the baseline to use are in the note below. | CONTRADICTED (superseded) — amendment updates the closeout baseline |
| O1 | UNK-001: whether the rehearsal venv runs all 73 executable cases | — (runtime) | no receipt on main; nothing executed | STILL OPEN |
| O2 | UNK-003: whether ten eligible deterministic mutants exist | — (runtime) | no mutant set declared | STILL OPEN |
| O3 | UNK-010: publisher entitlement / `make pr` | — (external runtime) | not measured | STILL OPEN (owner Cursor-Governance) |
| O4 | UNK-012: CI duration effect | — (runtime) | not measured | STILL OPEN |
| O5 | D1/D2/D3 results and every acceptance case `AC-001…AC-014` | — | all `not_run`; the campaign has not been executed on main | STILL OPEN |
| O6 | Terminal sentence: a birth-ready node generates executable tests with no handwritten pytest | — | no compiled node/suite produced on main | STILL OPEN |

**Test-baseline counting rule (row C1).** All three counts are taken at the named revision from the
git object store, not from a working tree:

- **Modules:** `git ls-tree --name-only <rev> tests/` filtered to `^tests/test_[^/]*\.py$`.
- **Functions:** lines matching `^def test_` (top-level only) summed over those modules. Counting
  indented and `async def test_` as well gives the same number at all three revisions; this
  repository has no class-based or async tests.
- **Lines:** `wc -l` summed over every `*.py` under `tests/`.

This rule reproduces the DevPack's own `bfdb6bb` figures exactly (71 / 1,081 / 31,252), so it is the
rule the DevPack used. The earlier 73 / 1,105 figure was counted in the campaign worktree, which
already carried the unmerged A04 and C05 tests. It was not `b7e3f82`.

**Which baseline.** An amendment re-anchors the compiler base to the `main` it is executed against
(§3, §6), so the close-out baseline is that `main`, recounted with this rule when the amendment
runs. At publication that is `ffb692d` (73 / 1,113 / 32,002). `b7e3f82` (71 / 1,091 / 31,467) is
recorded only as the revision this record was derived against.

## 5. Unknown — not provable from this repository (external owners)

- `l9-conformance@b9d8153` `run_closure` / `verify_receipt` and the receipt schema
  `observation_or_outcome.birth_gate.birth_passable` (EVID-008) — **Unknown**, owner
  `Quantum-L9/l9-conformance` (not vendored here).
- EVID-012 (the compiled-closure fixture that errors every case because the node artifact omits
  `l9_state/retention.py`) — **Unknown**, owner `Quantum-L9/l9-conformance` (`testdata/compiled-closures/…`).
- Whether Gate_SDK's live `v1` tag currently equals `bc1c74c` — **Unknown**, owner `Quantum-L9/Gate_SDK`;
  only the specimen's recorded `observed_resolution: bc1c74c` is provable here
  (`repository-spec.yaml:202-204`).
- Global v3.40.0 admission timing (UNK-008) — **Unknown**, owner `Quantum-L9/.github`; the
  `candidate_not_admitted` status is provable (`BINDING.yaml:14`), the admission decision is external.
- Cursor-Governance `make pr` / `ops/make/publish.mk` / L4 (EVID-010) — **Unknown**, owner
  `Quantum-L9/Cursor-Governance` (not vendored here).
- Required checks and review status of the campaign's future PR — **Unknown**, owner operator/CTO (GitHub).

Everything else in §4 is provable from this repository at `bfdb6bb` (base) and re-verified at `b7e3f82`
(main) via the cited `path:line` references. No code is changed by this record.

## 6. Publication note — main moved after this record was derived (added at publication)

This record compares against `b7e3f82`. By publication, `main` also carried PR #70 (A04) and PR #71
(C05) (`git diff --stat b7e3f82 4816abd`: six files). A04 touches
`src/l9_semantic_compiler/engine/registry.py` and `engine/candidate_authority.py`. C05 adds
`src/l9_semantic_compiler/passes/realization_closure.py` and a single fail-closed call in
`product/compiler.py` `compile_node`.

None of the files cited in §3 or §4 is touched: `passes/pytest_suite.py`, `passes/conformance_ir.py`,
`passes/fixture_lowering.py`, `product/birth_closure.py`, `passes/birth_ready.py`,
`passes/declared_sources.py`, `resources/conformance/BINDING.yaml`, `semantics.lock.yaml` and
`tests/specimens/**`. So every disposition above stands, and amendment tasks re-anchor to the
then-current `main`, not to `b7e3f82`.

One behavior change applies to any amended task that runs `compile_node` on a subject with a
declared node distribution and a rendered Dockerfile. That build must now also pass the Phase A
realization closure: its install set, entrypoints and pins must agree. The State-runtime positive
fixture passes it (`tests/test_realization_closure.py`).
