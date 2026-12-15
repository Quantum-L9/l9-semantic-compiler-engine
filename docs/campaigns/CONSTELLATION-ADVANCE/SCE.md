<!-- Lane spec for CONSTELLATION-ADVANCE lane SCE. The brief below is carried verbatim; package sections are appended after it. -->

Brief-SHA256: a63285829d906546382a68c61c8e330fd32e8a59ce57328f5ea1366aad3a5e7f

_The digest is over the brief text between the BRIEF markers, UTF-8, LF line endings, with a single trailing newline, as received by the SCE builder session._

<!-- BRIEF:START -->
# Lane SCE — CONSTELLATION-ADVANCE

Brief-Kind: builder
Campaign: CONSTELLATION-ADVANCE. CTO: session_01FYrDGZ7SaEKX7XEmzKugTx (CTO-CONSTELLATION). Repository: Quantum-L9/l9-semantic-compiler-engine. Observed starting main: 238928504fb2fe3951a0249ed59807801435089a.

## WHY
The Compiler landed fixture IR v2 (#171), product-authored provenance (#175), consumer-owned composition-root disposition (#167) and the v0.22.0 release identity (#186), but the published release is still v0.21.0 and the combination is unqualified. This lane qualifies them, lands #195, and is the producer side of Integration B: Compiler -> State.

## REPOSITORIES
Campaign repository set: Quantum-L9/l9-meta-injector, Quantum-L9/l9-constellation-topology, Quantum-L9/l9-state, Quantum-L9/l9-semantic-compiler-engine. Every other Quantum-L9 repository (including Quantum-L9/.github, Cursor-Governance, l9-ci-core, l9-ci-sdk, l9-harness, l9-assurance) is READ-ONLY under standing authorization; read it freely, never ask.

## SCOPE
- Exclusive mutation scope: `Quantum-L9/l9-semantic-compiler-engine` only. You get no cross-repository mutation authority because an integration crosses repositories; cross-repo needs go to the CTO as CTO-QUESTION or CTO-BLOCKER.
- Non-goals: no Semantic Foundation (Quantum-L9/.github) or Cursor-Governance changes, no production infrastructure, credentials, security settings, semantic admissions, release publication or deployment. Protected Docker/compose/.env/deploy paths are untouchable.
- Do not create work to stay busy; prefer completing existing PRs over a parallel reimplementation. Inspect the latest main before acting on any reference below: they are discovery coordinates, not instructions to reproduce obsolete work.
- One PR per work package, each based on fetched origin/main unless it must stack on an open campaign PR (then say so in its spec). Adopting an existing open PR: push your commits to its branch; do not open a duplicate.
- Never merge. The CTO merges under operator grant CA1. Never contact the operator or any other session; report only by CTO-STATUS / CTO-QUESTION / CTO-BLOCKER lines in your own transcript.
- Priority order for successive packages: P0 validated defects and open-PR obligations that block integration or qualification; P1 complete already-authorized campaigns and remove satisfied holds; P2 connect existing capabilities and prove producer-consumer compatibility; P3 release-candidate qualification and operational readiness; P4 validated remaining defects that materially increase capability, reliability or simplicity.
- Efficiency: reuse receipts and existing evidence, targeted tests while developing, full required verification only at the qualification boundary; no new frameworks or orchestration layers; do not convert an upstream problem into a local workaround.
- Uncertainty (CA4): decide evidence-, policy- and bounded-realization choices yourself and record them in the PR. An authority-reserved or external blocker: write CTO-BLOCKER with exact coordinates, park only the dependent package, continue the rest. When nothing can proceed, end the turn.

## SPEC
Lane spec path: `docs/campaigns/CONSTELLATION-ADVANCE/SCE.md` (in Quantum-L9/l9-semantic-compiler-engine; carry this brief verbatim there in your first PR).

### SCE-01 — Existing defect remediation (adopt PR #195)
Validate each narrowed exception boundary and each deliberately retained broad exception in #195. Preserve meaningful failure classification and typed Unknown behaviour; do not narrow mechanically or weaken error reporting to cut scanner counts. Remediate on #195's branch until qualified.

### SCE-02 — Qualify newly admitted realization capabilities
Establish combined current-main behaviour of #171, #175, #167, the self-host qualification corrections and #186. Verify current authority bindings and exact schema bytes. Required negative controls: unadmitted semantics stay refused or unresolved; modified and untracked source cannot masquerade as provenanced committed source; dependency products get no fabricated composition root; fixture idempotency context survives realization; unsupported schema or authority combinations fail truthfully. Never regenerate or alter upstream authority.

### SCE-03 — State realization witness (Integration B)
Use the smallest sufficient State realization witness (read-only State checkout at an exact sha) exercising the new capabilities. Record compiler, authority and State source revisions, generated closure, artifact digests and conformance disposition. Classify every failure as compiler defect, product declaration, authority gap or independent-conformance defect. Repair only Compiler-owned failures; never modify State — report State-side findings to the CTO.

### SCE-04 — Release and downstream readiness
Qualify the v0.22.0 candidate including self-host and installed-artifact behaviour; identify qualified downstream consumers and the smallest compatibility gaps; prepare publication evidence through existing machinery without inventing release authority.

Acceptance:
- SCE-01: each narrowed handler has a test raising the now-uncaught type or proving the narrowed type is the only one raised; each retained broad handler carries a reason and preserves classification; no error message or Unknown type is lost.
- SCE-02: a test per negative control (five) fails truthfully on current main and is green after any required repair; authority binding shas and schema digests are recorded.
- SCE-03: committed witness record under `docs/campaigns/CONSTELLATION-ADVANCE/evidence/` with compiler sha, State sha, authority sha, closure and artifact digests, and the disposition of every failure by class.
- SCE-04: installed-wheel self-host run recorded for v0.22.0 candidate, with the downstream consumer list and gaps.
- Repository CI is green on every PR head.

## PUBLISH
Per work package: scoped commits (explicit pathspecs), then `python3 ops/autonomy/l4_local.py authorize-release` from the governance clone as its own call, then, as a separate call, `PR_REMEDIATE=1 make pr` (equivalently `PR_REMEDIATE=1 l9 pr` / `make -C "$HOME/.cursor-governance" pr WS="$PWD"`). The first PR carries this brief verbatim at the spec path below with a `Brief-SHA256: <sha256 of this brief as sent>` line; later packages append their package section to that same spec file in their own PR. Subscribe to your PR and fix every red check the same turn (fix-first, even when red at base). When CI is green report `CTO-STATUS: ready-for-audit <owner>/<repo>#<n> <40-hex head>`. Repair auditor-delivered failing tests on the same PR and report the new head the same way. After merge, take the next package without waiting for an ASSIGN unless the CTO has redirected you; report `CTO-STATUS: idle` only when every package is done or blocked.

## DECISIONS
OPERATOR DECISIONS (verbatim from decisions.json; binding on this lane; a superseded decision is omitted):
CA1 [2026-12-14T02:50:54Z] Merge authority for campaign PRs in l9-meta-injector, l9-constellation-topology, l9-state, l9-semantic-compiler-engine?
  Answer: GRANTED — CTO merges eligible campaign PRs via cto_train/stack_safe_merge without further operator approval
  Note: Operator directive CONSTELLATION-ADVANCE 2026-12-13, typed in CTO session session_01FYrDGZ7SaEKX7XEmzKugTx: 'Merge authority is granted for eligible campaign PRs in all four assigned repositories. No additional operator merge approval is required within that grant.' It does not authorize bypassing required checks, explicit holds, admission requirements or release restrictions.
CA2 [2026-12-14T02:51:14Z] Swarm topology?
  Answer: GRANTED — one builder per repo (META, TOPO, STATE, SCE) plus exactly one shared auditor, all nested directly under this CTO; no sub-CTOs, PEC workers or auxiliary swarms
  Note: Operator directive CONSTELLATION-ADVANCE 2026-12-13, typed in CTO session session_01FYrDGZ7SaEKX7XEmzKugTx: 'One dedicated coding agent per repository. Exactly one shared independent auditor. Six agents total, including yourself. All five children must be nested directly under your CTO session.'
CA3 [2026-12-14T02:51:34Z] Mutation scope boundary?
  Answer: GRANTED — mutation only in the four repos; every other Quantum-L9 repo read-only; no changes to Semantic Foundation, Cursor-Governance, external repos, production infrastructure, credentials, security settings, semantic admissions, or reserved release/deployment decisions
  Note: Operator directive CONSTELLATION-ADVANCE 2026-12-13, typed in CTO session session_01FYrDGZ7SaEKX7XEmzKugTx: Section 2 exclusions verbatim; builders get no cross-repo mutation authority because an integration crosses repos.
CA4 [2026-12-14T02:51:54Z] Uncertainty handling while the operator is unavailable?
  Answer: GRANTED — A evidence-determined / B policy-determined / C bounded reversible realization: decide and record. D authority-reserved or external / E runtime permission: record the exact blocker, park only dependent work, continue every independent lane
  Note: Operator directive CONSTELLATION-ADVANCE 2026-12-13, typed in CTO session session_01FYrDGZ7SaEKX7XEmzKugTx: Section 14 zero-human-intervention policy; never send discretionary questions; never invent authorization.
CA5 [2026-12-14T02:52:14Z] Builder publish path and release limits?
  Answer: GRANTED — PR_REMEDIATE=1 make pr; builder owns its PR to ready; no release publication that needs an unavailable reserved decision; held PRs (State #31 #46 #55) stay held until their prerequisite is proven
  Note: Operator directive CONSTELLATION-ADVANCE 2026-12-13, typed in CTO session session_01FYrDGZ7SaEKX7XEmzKugTx: Sections 5, 9 (STATE-04), 7 (META-03), 10 (SCE-04).
<!-- BRIEF:END -->

---

## SCE-01 record — PR #195 adopted

Adopted: Quantum-L9/l9-semantic-compiler-engine#195 (`agent/claude-code/SCE-NARROW-EXCEPT`), based on main @238928504fb2fe3951a0249ed59807801435089a. No duplicate PR was opened.

The builder validated each site against the code it guards. Disposition:

| Site | Disposition | Why it is correct |
|---|---|---|
| `engine/loader.py` `load_document_bytes` | narrowed to `ValueError, RecursionError` | Decode errors (`UnicodeDecodeError`), `JSONDecodeError` and `MalformedYAML` are all `ValueError`. Deep JSON nesting is `RecursionError`. Each still becomes `InvalidSpec("malformed document …")`. |
| `engine/loader.py` `safe_load_yaml` | **retained broad**, with a reason | The `try` holds only `yaml.safe_load`. PyYAML's safe constructors raise `AttributeError`, `KeyError` or `IndexError` on malformed explicit tags, so any failure there is malformed input. It is re-raised typed as `MalformedYAML(ValueError)` with the original type name kept in the message. |
| `passes/bind.py` `BindingRegistry` | narrowed to `OSError, ValueError` | The registry is read with `read_text` (`OSError`, `UnicodeDecodeError`) and parsed with `safe_load_yaml`. The `exception_type` diagnostic is unchanged. |
| `passes/structural.py` `structurally_validate` | narrowed to `ValueError, RecursionError` | A json-schema artifact that is not an object is now refused explicitly. Before, it was refused only because the `AttributeError` was swallowed. |
| `passes/pattern_port_obligations.py` `load_pinned_inputs` | narrowed to `OSError, SemanticCompilerError` | `load_document` raises only those two (`InvalidSpec` is a `SemanticCompilerError`). The `catalog_bytes_unreadable` classification is kept. |
| `product/compiler.py` `_pinned_catalog` | narrowed to `OSError, SemanticCompilerError` | Same callee. The `None` result is kept. |
| `product/compiler.py` `_target_contract_index` | narrowed to `OSError, SemanticCompilerError, TypeError, ValueError, RecursionError` | `digest()` has no canonical JSON form for a YAML date or a non-finite float, so it raises `TypeError` or `ValueError`. A self-referential alias raises `RecursionError`. The fail-closed `None` is kept. |
| `product/compiler.py` `verify_product_lock` | narrowed to `OSError, ValueError` | The lock is read through `read_text` and `safe_load_yaml`. `lock_unreadable` is kept. |
| `product/compiler.py` `compile_product` local catalog | narrowed to `OSError, SemanticCompilerError` | `_local_contract_ids` is now shape-total. A non-mapping `semantic_algebra` reads as incomplete, so the only remaining faults are the loader's. |
| `candidate_synthesis_cli.py` ×2 | **retained broad**, with a reason | CLI boundary. `SemanticCompilerError` is emitted as itself; any other fault becomes a typed internal failure, never a traceback. |
| `engine/compiler.py` `_render_transactionally` ×4 | **retained broad**, with a reason | Preflight cleanup, staging cleanup, commit with rollback, and per-file rollback. Each one cleans up and re-raises, or records the fault and reports it. |
| `engine/compiler.py` `SemanticCompiler._at` | **retained broad**, with a reason | Pass boundary. `SemanticCompilerError` is bound to its pass; any other fault becomes `InternalFailure` with `exception_type`. |
| `product/compiler.py` git object-store wrappers ×4 | **retained broad**, with a reason | `SemanticCompilerError` is re-raised. Raw decoder and I/O faults (`OSError`, `zlib.error`, `struct.error`, `ValueError`, `IndexError`) become `UnresolvedReference` with the error type in the diagnostics. Closing that set cannot be proven. |

That is 12 retained broad handlers (the PR body's 11, plus the `safe_load_yaml` parser boundary added in the second commit), each with an `l9.baseline.python.broad-except` reason. There are 9 narrowed sites. In `tests/test_narrow_except.py`, every narrowed site keeps its prior result for every expected read or parse failure, and has a negative control showing that an unexpected fault now propagates. No error message, diagnostic key or Unknown type is removed.

Builder evidence at head `c23954366ac01decdb21f07443a67caec1b723c5`: `tests/test_narrow_except.py` 53 passed; `ruff check`, `ruff format --check` and `mypy` were clean with the `requirements-ci.txt` toolchain. The fast selection result is recorded on the PR.

---

## SCE-02 record: qualify the newly admitted realization capabilities

Published as Quantum-L9/l9-semantic-compiler-engine#196, based on main. Evidence: `docs/campaigns/CONSTELLATION-ADVANCE/evidence/SCE-02.md`.

- **Authority bindings and exact schema bytes.** All six vendored or carried schemas, and the v3.57.0 `HASHES.sha256`, are byte-identical to the upstream `.github` blobs at their pinned revisions:
  - v1 schemas at `41df652b`
  - harness-surface@2 at `88f6f96c`
  - fixture-ir@2 at `f2e8d0a5`
  - implementation-ir@2 at `c4037484`
- **Negative controls.** Controls 1 to 4 are already pinned by the tests of #167, #175 and #171, named in the evidence file.
- **Control 5 additions.** `tests/test_sce02_negative_controls.py` adds the refusals that no test reached:
  - a v2 fixture document whose v2 schema is unbound is refused with exactly `fixture_ir_schema_unbound`, emits no `fixture-ir.json`, and never falls back to v1;
  - each of the five vendored schemas with tampered bytes raises `UnsatisfiedPrecondition`.
  - A v1-fallback mutation makes the unbound test fail.
- **Repairs to `src/`:** none required.

---

## SCE-03 record: State realization witness (Integration B)

Published as Quantum-L9/l9-semantic-compiler-engine#199. Evidence: `docs/campaigns/CONSTELLATION-ADVANCE/evidence/SCE-03-state-witness.md`.

**Inputs:**

- Compiler: `23892850` (0.22.0)
- State: `l9-state@bf09595d` (read-only)
- Authority: `.github@88f6f96c`, from State's lock

**Outcome:**

- `node-build --birth-ready` is `birth_ready` and byte-identical across two builds.
- The compiled conformance suite passes 74 of 74 cases against State's own driver, including the fixture-ir v2 idempotency-key case.
- The closure and artifact digests are recorded in the evidence file.

**Failures by class:**

- Compiler defects: none.
- Product declaration: S-1, State's committed `AGENTS.md`/`README.md` still say `make-v1` while State declares `make-v2`. This is State-owned and reported to the CTO.
- Authority gaps:
  - A-1: the `conformance-closure@1` schemas are candidate v3.40.0, so the closure stays `candidate_not_admitted`. Owned by Semantic Foundation.
  - A-2: State's v3.55.0 lock keeps the v3.57/v3.58 capabilities out of reach. State-owned.
- Independent-conformance defects: none.

---

## SCE-04 record: release and downstream readiness

Published as Quantum-L9/l9-semantic-compiler-engine#200. Evidence: `docs/campaigns/CONSTELLATION-ADVANCE/evidence/SCE-04-release-readiness.md`, with the `tools/release_build.py` record `SCE-04-release-build.json` (at `23892850`). The record at `f63152a`, after #195, is reproduced inside the readiness record.

**v0.22.0 candidate**

- The wheel and sdist rebuild identically.
- The installed wheel's `self-host` reaches `fixed_point: PASS`. It is byte-identical to the source run, and so is its State `node-build`.
- This was checked at `23892850` and again at `f63152a`, after #195.

**Downstream consumers**

| Consumer | Pinned version | Status |
|---|---|---|
| l9-state | 0.20.0 | Qualified by SCE-03 |
| Cursor-Governance | 0.20.0 | Gap: bundle re-pin |
| l9-repo-template | 0.18.0 | Gap: re-pin plus `authority_revision` `88f6f96c` |
| Website-Bot | 0.19.0 | Gap: re-pin plus `package_digest` and qualification |

Each gap is consumer-owned, and none requires a compiler change.

**Not exercised:** no release authority. Publication stays with Core's release engine under a separate dispatch, and the dispatched commit must be re-qualified.

---

## Day 2 (CTO ASSIGN SCE-D2)

These are the day-2 packages, with the CTO's specification for each. Rulings in force: there is no auditor, and reserved items (release publication, admission, deploy, credentials, protected infrastructure) are never acted on. `Quantum-L9/.github` and `Quantum-L9/Cursor-Governance` are read-only.

### SCE-05: v0.22.0 exact-revision release preparation (C1)

The specification:

- One PR from main `4909a67c`. It changes only `CHANGELOG.md` (the `## 0.22.0` heading takes a real date), `docs/release/v0.22.0/RELEASE-NOTES.md` (date and status) and this section.
- That PR's merge commit is the frozen release revision.
- After it merges, run `tools/release_build.py --revision <frozen sha>` (exit 0, `identical: true`) and the installed-wheel `self-host --root .` on a clean clone of the frozen sha (`fixed_point: PASS`, `proof_digest`).
- Record both runs in a second, docs-only PR under `docs/campaigns/CONSTELLATION-ADVANCE/evidence/SCE-05-*`. That keeps the evidence outside the release subject, because `SOURCE_DATE_EPOCH` moves the digests.
- Before that second PR merges, establish read-only whether Core's release engine (`Quantum-L9/l9-ci-core`, the `l9 release` path) tags an explicit revision or only main HEAD. If it can tag only HEAD, hold the evidence PR until after the tag.
- Publication itself is CA9, which is reserved. No release is dispatched.

Record for PR 1:

- **Date:** `## 0.22.0 - 2026-12-14`, in the engine's `## X.Y.Z - YYYY-MM-DD` format, which `tests/test_release_identity.py` enforces.
- **Authority claim:** the notes and the CHANGELOG section both still claim `88f6f96c`, the current `_CANONICAL_AUTHORITY_REVISION`. Once dated, the record is historical.
- **Precedent:** v0.21.0 was dated in its own release PR (#185) and published by the engine after merge.
- **Frozen revision:** reported after merge, together with the PR 2 evidence.

### SCE-06: compiler authority convergence (C2), plan only

The specification:

- `src/l9_semantic_compiler/product/compiler.py:161` `_CANONICAL_AUTHORITY_REVISION` pins `88f6f96c` (Foundation v3.55.0). State #55 hit `REVISION_MISMATCH` against it.
- The plan names the target admitted `.github` release and sha, the catalog and closure verification that must pass, the exact lock keys at `:163` that change, the affected tests, and the order relative to G8 admission (CA11).
- No code changes and no bare SHA swap. Execution waits for CA11.
- The plan is delivered as CTO-STATUS text in the lane transcript.

### SCE-09: product-compile routing (CA-PLAN-SCE-09; CA-ANS-SCE-11 / master MC-A53)

The plan was approved in part.

#### P1: one product build per birth-closure attempt (approved; this PR)

The ruling:

- P1 is approved as written: one PR from main.
- Required witnesses:
  - the State birth-closure is byte-identical to main;
  - `compile_product` runs once (was twice) and `target_contract_index` once (was three times);
  - refusal ordering and refusal records are unchanged;
  - the median wall time over 5 runs is below main's.
- No State coupling, no new Foundation primitive, no change to the `compiler.py` authority pin, and no release.

The record:

- **Results:** all four witnesses pass, and every remaining product stage keeps its behaviour. The numbers are in [evidence/SCE-09-single-product-build.md](evidence/SCE-09-single-product-build.md).
- **Compiler capability gained:** a State birth-closure compiles its product once instead of twice and builds its target-contract index once instead of three times. It is 43% faster (median of 5: 2.937 s → 1.670 s) and its closure is byte-identical to main.

#### P2: reuse across attempts through the compiler's local stage store (deferred; ready candidate, no code)

P2 is recorded here as a ready, evidence-backed candidate. No P2 code exists.

**Boundaries.** Each product stage would be a checkpoint, with a stage receipt of the admitted family `l9.receipt/compiler-stage@1` under `l9.contract/semantic-compiler-resumable-stage@1`, held in the compiler's own `StageCheckpointStore` with the SCE-08 index:

| Stage | Checkpointed output |
|---|---|
| `PB1.product_build` | `ProductBuild` (plain data) |
| `PB2.implementation` | `ImplementationBuild` (`implementation_ir`, `receipt`, `blockers`) |
| `PB3.conformance_rehearsal` | conformance IR, fixture IR, suite bytes and refusals |
| `PB4.node_build` | the `NodeBuild` manifest, receipt and artifact plan |

Further design points:

- **Reuse predicate:** the admitted contract's predicate. The stage's recorded read-set is re-digested, and the authority revision, compiler version and upstream checkpoint must all be the same. Any change recomputes the stage and every stage after it.
- **Opt-in:** a `--resume-profile` option on `birth-closure`, `product-build` and `node-build`, off by default.
- **Prerequisite:** the checkpoint writer moves to libyaml's dumper first. The digest binds the document, not the bytes. With the current pure-Python writer, each cold run would cost about +0.50 s (+17%); with libyaml about +0.07 s (+2%).

**Witnesses.**

| Kind | Witness |
|---|---|
| Positive | A warm unchanged run reuses PB1–PB4, and its closure is byte-identical. |
| Positive | Warm < cold, median of 5, on State and on non-State `content-to-record` (PB1). |
| Positive | A store written before P2 still works. |
| Negative | A change to one declared contract source recomputes PB1 and everything after it. |
| Negative | A change only to the implementation input recomputes PB2 and everything after it, and reuses PB1. |
| Negative | A tampered checkpoint is refused. |
| Negative | No reuse after an authority or compiler-version change. |
| Negative | A missing store recomputes. |
| Negative | No reuse across products. |
| Negative | Read-set completeness: the mandatory guard (below) fails on any unrecorded read. |

**Read-set recorder conditions (binding on any P2 work).**

1. It stays compiler-internal: it lives in `engine/loader.py` and is used only by the product-stage session.
2. It is not exported. It is not public API, not a CLI surface, and not a Foundation primitive or contract.
3. A guard that fails on an unrecorded read is mandatory. A test fails if any product stage opens a file that the recorder did not record, so an input missing from the read-set can never let a stale checkpoint be reused.

**Estimated value after P1 (inferred: no product-path store exists to measure).**

- **What would be left:** after P1, a State birth-closure takes 1.67 s. A warm unchanged run would still pay about 0.35 s of glue (CLI input reading, schemas, requirements), about 0.02 s of input digests, about 0.015 s of checkpoint verification and about 0.03 s of writing.
- **Estimated warm time:** about 0.4 s, roughly 4× faster.
- **Non-State bound:** for an unchanged `content-to-record` product-build, the saving is bounded by `compile_product`'s 0.19 s of 0.38 s.

**Revisit trigger.** A measured product compile where the cost left after P1 matters, for example repeated birth-closure or product-build runs in CI, self-host or rehearsal. P2 is then planned again from this record, starting with the plan, and no code is written before approval.

### SCE-11: authority convergence at `.github@56e0bb25` (L8b, master ASSIGN MC-A241), evidence only

The specification:

- Run `tools/authority_convergence.py` at `56e0bb25` (`Quantum-L9/.github` main).
- Record the per-key delta against the pinned `88f6f96c`.
- The pin does not move.

Brief-SHA256 `b5bb24ed8abd4bcd1bf0edf82e098b21a30e4a155f31ea563c5016b03f122b64`.

The record ([evidence/SCE-11-authority-convergence.md](evidence/SCE-11-authority-convergence.md)):

- **Result:** exit 0, `convergent: true`, nothing refused. Of the nine pinned keys, 7 are unchanged and 2 are changed-valid:
  - `binding_catalog.yaml`: `454e3187` → `c1869bd3`
  - `technology_capabilities.yaml`: `153ae7e7` → `00b60a1c`
- **Cause:** both changes come from `.github` `5a86419` (F-M161), which renames the technology id `gate-sdk` to `gate-sdk-transport`.
- **Consequence for a pin move:** it is not catalog-only. `passes/python_node.py:51` `TRANSPORT_TECHNOLOGY = "gate-sdk"` and three tests name the old id. They would change in the same change as the pin, together with the `88f6f96c` replay override and the replay bytes.
- **Not established:** admission of `56e0bb25` (CA11) and a compile at the target. NOT RUN.
- **Pin:** `_CANONICAL_AUTHORITY_REVISION` stays `88f6f96c`.

### SCE-12: capability-delta assessment (L8b widened by CTO DIRECTIVE MC-A245; stale-pin rule MC-A252), evidence only

The record ([evidence/SCE-11-authority-convergence.md](evidence/SCE-11-authority-convergence.md), section "SCE-12"). Every finding is labelled fact or inference.

- **Operational today:** State's node product compiles at the `88f6f96c` pin. The evidence is the v0.22.1 wheel and `STATE-S3` (validator PASS, suite 78/78). Compiler main `052e650` has the same `src/` as v0.22.1. Nothing blocks the current path.
- **Admitted but unrealized:** for the `dependency` product kind, `l9.binding/python-dependency-package@1` is admitted at the pin, but Stage 15 has only the Python Gate Node lowering. That lowering refuses the binding with `LoweringUnavailable` (`passes/python_node.py:410-417`). This is corrected after the CTO approved the lowering: it is **not** realizable at the pin. `.github` ADR-046 records an admitted, unresolved gap: at `88f6f96c` every dependency IR carries an unresolved composition root. The binding's rules fail closed on that. The fix, IR v2 disposition `consumer_owned`, lands after the pin in `.github` `f6cb86e`. The current refusal shape is also frozen for the l9-repo-template peer (DEP-C). So dependency realization depends on convergence. No candidate is left that can be realized now without a CTO ANSWER. **Decision (master MC-A276, option b):** dependency realization stays blocked and recorded. There is no repin in this campaign. An SCE `.github` repin is always its own coordinated lane, never a side effect.
- **Convergence:** a move to `56e0bb25` needs these together: the pin, the replay override and bytes, the `gate-sdk` → `gate-sdk-transport` rename at `passes/python_node.py:51`, and three tests (SCE-11).
- **Stale-pin rule:** the pin is not enrolled in Core's binding-convergence engine (there is no `.l9/bindings.yaml`). Enrollment alone would not converge it: `.github` publishes no release tag for an admitted Foundation revision (only `v1` and `v3.1.0`), and no binding class fits a Python-constant pin. The pin stays.
- **State #55:** its blocker is the admission of `.github` #416, not a compiler REVISION_MISMATCH. State's lock is at `88f6f96c` (`l9-state/docs/campaigns/CONSTELLATION-ADVANCE/evidence/STATE-DEPS-416.md`). The earlier framing in this file and in `SCE-A4-handoff.md` is out of date.
- **Optional modernization, not done:**
  - stale `PENDING_ADMISSION` `#305` text;
  - stale xfail reason text;
  - SCE-09 P2;
  - `--resume-profile`;
  - deploy-profile expressiveness;
  - digest attestation for `src/`;
  - WorkflowSpec evaluator;
  - `realized` status.
- **No correction is made in this PR.**
