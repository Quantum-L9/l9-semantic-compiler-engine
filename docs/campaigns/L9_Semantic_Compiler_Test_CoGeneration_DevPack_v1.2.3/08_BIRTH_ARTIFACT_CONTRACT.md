# 08. Two-phase birth artifact contract (no build / execution deadlock)

## 8.1 Principle

Build-ready is a **structural compile-time claim**. Independently tested is a **post-run evidence claim**. Admitted, released and deployed are separate external concerns. Neither test execution nor an unproduced runner receipt can be a prerequisite to creating the tests, node package or executable driver binding needed by that runner.

## 8.2 Phase A: immutable compiled closure

Use the existing `birth-closure` output layout and existing `l9.conformance-closure/v1` as the owner. Do not declare a new canonical container or duplicate receipt schema in this campaign.

Required for a product with final conformance declared (once any prerequisites are satisfied):

- Installable package (`node/`, existing manifest and compilation receipt).
- Stage 8 FixtureIR and target-neutral vectors derived strictly from verified authored law and contract surfaces.
- Stage 12 ConformanceIR and a case-to-law assertion trace.
- `pytest/v2` generated suite and exact case table (reusing `pytest_suite.py`).
- Verified driver factory **binding coordinate, path and digest**; product-owned driver logic must not be forged by compiler.
- Static law coverage record; distinguished states `asserted`, `unresolved_with_reason`, `non_replay_external`.
- Exact manifest, source/authority/binding/provenance coordinates, closure and SHA-256 file records.

**Do not require in this first phase:** observed case verdicts, D3 mutation score, independent `birth_gate`, live credentials, release admission, deployment identity.

A missing structurally required component refuses the strict structural claim. Ordinary `node-build` partial mode is unchanged and retains typed Unknowns.

## 8.3 Phase B: separately bound execution evidence

After Phase A exists, the independent `l9-conformance` runner consumes its immutable closure. The output is a new evidence layer referencing, rather than modifying, the Phase A compiled closure and its exact artifact manifest digest:

- Independent runner receipt with every case verdict and producer-owned receipt verification.
- `observation_or_outcome.birth_gate` plus reasons, as supplied by conformance runner, **not derived by compiler**.
- Observed per-law coverage, D1/D2/D3 metrics and eligible mutant outcomes with the predeclared mutation-set digest.
- Runtime duration and environment/driver identity.
- Evidence-layer digest + binding to the immutable Phase A manifest and authority ceiling.

A final distributable developer bundle can contain Phase A plus Phase B, using one outer file index. No generated code or source fixture may be altered by Phase B.

## 8.4 Correct ownership of readiness

1. `passes/birth_ready.py` verifies structural birth-ready properties, BEFORE runtime evidence.
2. `product/birth_closure.py` compiles/writes and re-reads the Phase A closure, checking exact bytes/digests and preventing stale results.
3. `tools/execute_subject.py` orchestrates an isolated *test* invocation outside `src/` through `l9-conformance@b9d8153` `run_closure` in the rehearsal venv, verifies the producer receipt with `verify_receipt` after the test, and records measured qualification under `docs/evidence/`. It has no independent authority to recompute `birth_passable`.
4. `l9-conformance` owns executable conformance, the `birth_gate` predicate, receipt schema and verifier. Do not change its rules in this compiler-only campaign.

**Failure matrix**

| Condition | Phase A structural build | Phase B verified qualification |
|---|---|---|
| Suite not yet executed | May complete if otherwise build-ready | Not claimed |
| Driver binding absent when required | Refuse with typed structural diagnostic | Not attempted |
| Runner receipt absent | No effect on structural build | Refuse `receipt_absent` |
| `birth_gate` missing | No effect | Refuse `birth_gate_absent` |
| `birth_passable: false` | No effect | Refuse `birth_gate_not_passable` |
| Runner receipt mismatches compiled closure or node SHA | No effect | Refuse `receipt_closure_digest_mismatch` |
| Missing/stale Phase A suite or manifest | Refuse | Refuse or no invocation |
| External authority is candidate | Candidate build proof only | `candidate_authority_rehearsal`, not admission |

Never transform a conformance `fail`, `error` or `unresolved` into `pass` to satisfy a campaign gate.

## 8.5 Post-write integrity

Re-read every Phase A file after write; compare declared paths, bytes, hashes and structural assertions. Reject truncation, added files, changed line endings, unreadable paths and stale manifests. No self-repair that would invalidate the source evidence. Independently re-verify the Phase B layer at qualification time.

## 8.6 Reproducibility

Rerender the same pinned input, target binding, profile and compiler SHA in two isolated workspaces. Phase A must be byte-identical. Phase B may include timing and environment data as separately sourced evidence; deterministic semantic results must agree and observation metadata must not be mistaken for compiler artifacts.
