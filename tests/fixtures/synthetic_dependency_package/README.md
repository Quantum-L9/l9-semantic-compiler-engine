# Synthetic dependency package fixture

TEST-ONLY. A generic synthetic `dependency` product used by
`tests/test_python_dependency_package.py` to prove the dependency-package lowering
(`src/l9_semantic_compiler/passes/python_dependency.py`). It is not admitted authority and no
compile reads it.

`residual/` is the product-owned residual implementation: the source the ImplementationIR's
`implementation_ref` coordinates name, and the initializer of the one declared package the compiler
does not generate. The import package's own `__init__.py` is absent on purpose: the compiler
generates it.
