# 12. Executable workstreams, owned commands and ordering

## 12.1 Strict task/owner model

`campaign/CAMPAIGN_SOURCE.yaml` is the native executable task definition. No task-local `dependencies` or `dependency_ids` can conflict with `dependency_edges`. The native v2 compiler expects `dependency_edges.from` to be **predecessor** and `.to` successor, independent of documentary kind. Do not infer missing commands before a task creates its tool.

Writable repository: `Quantum-L9/l9-semantic-compiler-engine` only. State 711da68 is read-only, including its `source.tar.gz`. `.github`, Conformance, Harness, CI Core and Cursor-Governance are read-only.

| Wave | Ordered units | Exact deliverable | Validation ownership |
|---|---|---|---|
| W0 | 001 then 003 then 002 | Baseline law reporter, actual detached suite runner, reproducible mutant declaration | compiler `Repo.mk` + new tools after implementation |
| W1 | 004 then 005 | Trace generated pytest test-function identity to case and assertion-law index | compiler `pytest/v2` / fixture passes |
| W2 | 006 -> 009 -> 007 -> 008 (008 re-executes the final suite) | Source-bound derivation, static law coverage, after-run D2/D3 reports | compiler lowering, tool reporting |
| W3 | 011 and 010 after W2 | Byte-exact readback of compiled closure; independently verified post-run Conformance birth-gate | compiler birth closure; Conformance receipt producer (read-only) |
| W4 | 012 and 013, after relevant W1 contract work | Preserve exact coordinate source resolver; add two compiler-local hard constraints | `declared_sources.py` current invariant, product topology owner |
| W5 | 014 after W3/W4 | Committed PR handoff with bound evidence; separate CTO governed PR attempt after native PE | PE local commit, then Cursor-Governance outside PE |

## 12.2 Deterministic measurement sequence

1. Inspect the source tree at the exact Git SHA and verify the specimen file hashes.
2. TASK-001 **creates** `tools/law_coverage_report.py`, then the declared test command may run. It inspects the 202a630 baseline, proves 711da68 law/fixture bytes identical, and binds all later measurement to 711da68.
3. TASK-003 **creates** `tools/execute_subject.py`, validates the 711da68 `SPECIMEN.yaml` source archive digest, extracts only into a disposable sandbox, renders Stage 8/12 suite and runs the independent runner. It records actual per-case verdicts and proves source tree immutability. If no executable test runs, G0 fails; do not issue a false PASS.
4. TASK-002 sees **verified extracted source**, declares ten eligible deterministic mutants (or reports the actual lower number) and seals identities **before** probes run. No site selection based on previously observed kills.
5. TASK-004/005 verify every generated test function maps to the product-authored fixture case and law assertions. This does not establish independent case synthesis.
6. TASK-006/009 derive supported semantic assertions from verified sources, use the declared profile and enforce traceability; cases lacking sufficient semantics retain exact owners and dispositions. Do not relabel State laws.
7. TASK-007 writes derived, static per-law coverage to the compiled artifact. TASK-008 executes the predeclared mutants in isolation; writes D1/D2/D3 measurements and observed outcomes into a **detached post-run evidence envelope** with the compiled closure digest.
8. TASK-011 re-reads compiled byte closure. TASK-010 checks the **Conformance-owned** `birth_gate` from the independent receipt **after** execution; it does not change the pre-build structural predicate or duplicate the conformance algorithm.
9. TASK-012 tests the existing exact RepositorySpec `coordinate` resolver. Missing/ambiguous/escaping/digest-mismatched entries refuse. **No filename or pathname fallback** is permitted. TASK-013 adds only the two candidate compiler-local constraints; do not add a global `SC-` id.
10. TASK-014 writes and validates a **local publication handoff**, using no push or PR authority. Once native PE is finished, the same authorized CTO/coordinator uses the verified Cursor-Governance `make pr` owner with `WS` bound to compiler worktree and proper L4/permissions. No raw push.

## 12.3 Handling real blockers

A new tool's absence is **a task to implement**, not a preflight failure. The external receipt's absence **before** running tests is expected; its absence **after** running is a falsifying result, not a reason to edit birth readiness. A missing ability to publish is an external permission blocker after local validation, not license to bypass.

The accepted test targets D1_accounted=27/27, D1_asserted>=24/27, D2=1.0 over 73 authored executable cases, D3>=0.5 over ten predeclared eligible mutants. These are measured targets, **never presumed passes**. D2 does not count original fixture scenario authorship as generated.
