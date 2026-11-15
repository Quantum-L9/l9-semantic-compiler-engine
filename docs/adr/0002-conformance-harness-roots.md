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

## Amendment (0.16.1, 2026-11-15): the harness's product imports are node source

Rule (c) seeded the closure only from the Gate binding and the runtime construction graph. The
harness runs *against* the node, so a product module reached only through the harness was silently
dropped (State 0.16.0: `l9_state/retention.py`, imported by `l9_state_conformance_harness`, absent
from the compiled node; every executable conformance case errored). Rules (b) and (c) are unchanged;
the closure gains one seed:

- When `repository_structure.conformance_driver` is declared, its module (resolved by
  `resolve_driver_factory`) seeds the closure. Harness files are traversed but never packaged and
  contribute no external modules; every product module they reach, and its own closure, is
  packaged. A product module still may never import into a harness root.
- Fail closed: a declared driver that does not resolve, or a harness-imported product module with no
  source file, refuses node-build naming the module and its importer.
- The node manifest records the seed in `packaging.conformance_driver_seeds` (additive field of
  `l9.semantic-compiler.node-artifact-manifest/v1`).
