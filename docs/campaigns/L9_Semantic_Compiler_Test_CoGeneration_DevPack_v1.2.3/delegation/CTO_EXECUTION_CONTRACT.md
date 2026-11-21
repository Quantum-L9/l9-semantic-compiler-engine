```yaml
repository_access:
  writable:
    - https://github.com/Quantum-L9/l9-semantic-compiler-engine
  read_only:
    - https://github.com/Quantum-L9/.github
    - https://github.com/Quantum-L9/l9-conformance
    - https://github.com/Quantum-L9/l9-harness
    - https://github.com/Quantum-L9/l9-ci-core
    - https://github.com/Quantum-L9/l9-repo-template
    - https://github.com/Quantum-L9/Cursor-Governance
  unlisted_repositories: no_access
```

# CTO execution handoff: Test Co-Generation v1.2.3

This is the proposed implementation contract for one compiler-only campaign. It is not itself a permission grant or admission. Operator activation authorizes scoped local changes and one local publication handoff; the same CTO/coordinator performs a separate governed PR publication action afterward, never merge/deploy.

## Objective and immutable references

Read the exact compiler current `main` first (review baseline `bfdb6bb66300a75942c949f18096d7b426cc063a`, PR #61 merged). Do not overwrite its retired branch. Treat `source-inputs/l9-content-to-record.semantic-spec.yaml` as unmodified design context. The executable read-only witness is the pinned State 711da68 specimen, whose `source.tar.gz` supplies original code and driver. No archived Content-to-Record implementation is required.

The user-approved goal is to make a birth-ready node emit structurally complete generated tests, fixture vectors, bindings, static law coverage and provenance, then independently run them to produce verified post-run evidence.

## First steps, without unnecessary human stops

1. Validate extracted ZIP via `scripts/validate_pack.py` and inspect `03A_UNKNOWN_DISPOSITION_LEDGER.md`, `16_EXECUTION_ENVELOPE.md`, `17_ACTIVATION_READINESS.md`.
2. Bind current authority from `.github` at immutable SHA and verify target-local toolchain/CI interface. In the executor, run the current Cursor-Governance `campaign-check-input` on `campaign/CAMPAIGN_SOURCE.yaml`. This pack's validator does not substitute for it.
3. Work from an authorized fresh feature branch. Run existing repo-owned `setup`, `validate` and `test` using `Repo.mk`, establishing baseline before mutation.
4. W0 order is TASK-001 → TASK-003 → TASK-002. Each new script must be implemented before invoking that task's validation command. Verify State archive digest before disposable extraction, never mutate specimens.
5. Continue W1-W4 by the native `dependency_edges` DAG. Derive cases from verified semantic sources and produce generated test functions. Preserve all typed Unknowns and authored source identities.
6. Phase A emits node, FixtureIR, ConformanceIR, suite, vectors, static per-law coverage and exact driver binding as one immutable closure. Phase B runs the independent owner-owned conformance engine over **that** closure and records observed outcomes, birth_gate and mutations in detached evidence. Do not require Phase B before Phase A or reinterpret Conformance's verdict in compiler code.
7. Verify every completed task's declared negative probes, exact source SHA, derived metric arithmetic and pack's full acceptance matrix. Have TASK-014 write/commit/validate a local publication handoff. After native Program Execution terminates, resume in this same CTO session and attempt exactly one governed PR from the Cursor-Governance owner with `WS` pointing to compiler checkout, only after actual permission/L4 preflight. The PE worker itself can never push or create PRs. No raw pushes, no force-push, no merge.

## Decisions already resolved

- No need for absent old `l9-content-to-record` product tree.
- State fixture `coordinate` entries ARE present. **Do not** write a path fallback to compensate for nonexistent gap.
- #61 is merged. Use fresh branch, not a destructive overwrite.
- Birth-gate receipt is produced and verified **after** execution, not input to generation.
- D2 measures compiler-generated pytest functions for **existing owner-authored fixture cases**. It does not certify autonomous semantic case invention.
- Three disputed State classifications remain source-owner facts until changed at their owner. Do not relabel for D1 target.
- v3.40.0 remains candidate, so all results are `candidate_authority_rehearsal`.

## Definition of done

Every GATE-001 through GATE-006 in the machine campaign records actual pass/fail/refusal evidence; all acceptances are evaluated without lowering targets; per-law coverage and D1/D2/D3 are independently recomputable; the CTO opens the PR only if governance permits; PE reports only the verified local handoff. If a genuine outside-authority or permission block appears, finish independent work and report its exact owner, not a guess or an invented PR URL.

Follow `campaign/CAMPAIGN_SOURCE.yaml` for executable task identity, `12_WORKSTREAMS.md` for dependency interpretation, and `14_DEFINITION_OF_DONE.md` for the completion threshold. **No mandatory pause at AP-2/AP-3.**

## Important native executor boundary

At the verified current `Cursor-Governance/environment/program-execution/scripts/compile_campaign_source.py`, task ceilings for `push` and `pull_request` are forced false. The native runner is local-commit-only. Do not submit a native task that invokes `make pr` and expect it to execute. The same authorized CTO session completes its governed publisher invocation after PE returns a committed source SHA, and verifies the actual PR URL without altering any compiler tests or claims.
