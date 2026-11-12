# ADR-0003: Node distribution from declared metadata only

## Status

Accepted. Sources:
- operator decisions D-PKG (INCLUDE_VERIFIED_BOUND_SOURCE), D-CLOSURE (static import closure) and
  D-DIST (a declared `packaging.node_distribution`), recorded 2026-11-11;
- coordinator rulings F-M2-1 (declared-dependency coverage), F-M2-2 (explicit layout), declared
  extras and F-NB-1 (stray outputs), recorded 2026-11-11 and 2026-11-12.

## Context

A compiled node must be installable, but the compiler may not invent package metadata, infer
dependencies from imports, or rely on setuptools auto-discovery.

## Decision

- The packaging mode is explicit, with no default. Bound product source is carried byte for byte
  along its static import closure. A dynamic import that cannot be resolved statically is refused.
- `pyproject.toml` is rendered only from the RepositorySpec `packaging` block:
  - name from `node_distribution.name`;
  - version through `node_distribution.version_source.ref` (only `packaging.version` is realized);
  - extras only as listed in `node_distribution.extras`;
  - an explicit setuptools `packages` / `package-dir` layout.
  An absent or unrealizable field fails closed, naming it. An absent `packaging` block yields no
  pyproject.
- Every non-stdlib top-level import of the node must be covered by a declared base dependency or a
  carried extra. Transitive provision does not count, and no import-name mapping is inferred.
- `node-build` refuses to write into, and verification refuses to attest, a node directory holding
  entries outside the plan. Nothing is deleted.
- The production `semantics.lock.yaml` is unchanged. `setuptools>=75` is a development-only
  dependency, used to prove the wheel layout.

## Consequences

- A node either builds into an installable distribution whose contents equal the plan, or it is
  refused with the field or module that blocks it.

## Evidence

- `src/l9_semantic_compiler/passes/packaging.py`
- `src/l9_semantic_compiler/passes/node_distribution.py`
- `src/l9_semantic_compiler/passes/repository_operations.py`
- `tests/test_packaging.py`, `tests/test_node_packaging.py`, `tests/test_node_distribution.py`,
  `tests/test_node_output_attestation.py`, `tests/test_repository_operations.py`
