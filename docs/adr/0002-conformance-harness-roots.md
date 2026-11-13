# ADR-0002: Conformance harness roots

## Status

Accepted. Source: operator decision (2026-11-12, relayed by the coordinator) introducing the
field; operator ruling Q1 (2026-11-12) on nesting; coordinator ruling B1 (2026-11-12) on the absent
field.

## Context

A product can keep conformance-only code: the realization of its harness surface's controls and
observations. That code must never reach the compiled node, but it may live in the product's source
tree.

## Decision

The RepositorySpec gains the optional field `repository_structure.conformance_harness_roots`: a
non-empty list of repository-relative POSIX paths.

- (a) Disjointness. A harness root does not overlap, on path segments, any `provider_separation`
  path (including `gate_binding`) or any other harness root. It may nest inside an
  `implementation_roots` entry but never equals or contains one. A violation is a typed
  `InvalidSpec` refusal.
- (b) Never packaged. `node-build` refuses any artifact under a harness root. `verify_node_build`
  refuses a node directory or manifest that holds one. The manifest records
  `packaging.excluded_harness_roots`.
- (c) Closed import closure. The static import closure from the Gate binding never enters a harness
  root. The refusal names the importing module.
- (d) Declaration required. A topology that declares `conformance.harness_surface_ref` must declare
  harness roots (B1). Every harness-surface `implementation_ref` lies under exactly one harness root.

## Consequences

- Conformance harness code can sit beside product code without any risk of shipping in a node.
- A leak fails closed and names its cause.
- Rule (d)'s `implementation_ref` check runs once Stage 8 resolves the harness surface.

## Evidence

- `src/l9_semantic_compiler/passes/harness_roots.py`
- `src/l9_semantic_compiler/passes/packaging.py` (`bound_import_closure`, `excluded_roots`)
- `src/l9_semantic_compiler/product/compiler.py` (`compile_node`, `verify_node_build`)
- `tests/test_harness_roots.py`
