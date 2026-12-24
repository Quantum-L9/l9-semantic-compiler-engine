# Synthetic dependency product for the dependency conformance closure (tests only)

Names no real product. `tests/synthetic_dependency_product.py` lays it over a re-declared dependency
topology; `tests/test_dependency_closure.py` compiles its closure through the CLI.

- `src/` is product-owned source. The import package's `__init__.py` is deliberately absent: the
  package build generates it.
- `conformance/invariants.yaml` is the product's own law; `conformance/fixture-cases.yaml` its
  fixture document (declared witnesses, multi-step cases, the surface binding).
