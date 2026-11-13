# ADR-0001: Conformance-gated node status

## Status

Accepted. Source: operator decision D-NODE-NOCONF (R5 campaign, recorded 2026-11-11), with the
coordinator ruling that conformance realization is owned by l9-conformance.

## Context

`node-build` compiles a Python Gate Node and can verify its own artifacts, but it cannot produce
conformance evidence about the running node. Before this decision the CLI reported `realized` for
any successful build.

## Decision

- `node-build` reports `built_unrealized` for every build it produces. The node manifest records
  `realized: false` and the Stage 12 conformance status.
- A rehearsal that `node-build` runs itself may report at most `rehearsal_passed` or
  `rehearsal_failed`. This change contains no rehearsal; the rule binds the one that follows.
- `realized` requires a final conformance receipt issued by l9-conformance, an external input
  (python-gate-node@1, `final_conformance_is_required_before_generated_artifacts_count_as_realized`).
  Nothing `node-build` computes can set it.
- The receipt's `verification_basis.conformance` is `not_compiled` or `compiled_not_executed`,
  never `pass`.

## Consequences

- No consumer can mistake a compiled node for a conformant one.
- Realization becomes a separate, auditable step with its own receipt.
- A manifest whose `realized` was edited to true is still reported as `built_unrealized`.

## Evidence

- `src/l9_semantic_compiler/cli.py` (node-build status)
- `src/l9_semantic_compiler/product/compiler.py` (`compile_node`: `realized`, `conformance`,
  `verification_basis`)
- `tests/test_node_packaging.py::test_node_build_never_reports_realized_from_its_own_run`
- `tests/test_node_packaging.py::test_ledger_node_includes_its_static_import_closure_unchanged`
- `tests/test_python_node.py::test_n24_failed_generation_leaves_no_stale_receipt`
- `tests/test_python_node.py::test_cli_node_build_reports_generated_bound_and_unresolved`
