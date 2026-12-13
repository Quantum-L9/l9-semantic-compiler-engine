# SCE-M2-LOCKED-INSTALL fixture locks

Every lock here is a real `uv.lock`: either copied byte for byte from a product revision, or
produced by `uv lock` (uv 0.11.32, 2026-12-11) from the `pyproject.toml` stored beside it. None was
written by hand. A node image installs exactly what its product's lock records
(`src/l9_semantic_compiler/passes/node_deploy.py` `locked_install_closure`). A test that births a
fixture product gives that product one of these locks (`tests/locked_products.py`).

| Lock | Product it locks | Provenance | sha256 |
|---|---|---|---|
| `l9-state-7ca8434.uv.lock` | l9-state at `7ca84343f12717c55ee66c77bb0abddc72ee63ee` | copied from l9-state `uv.lock` (blob `be21024f52f3f3993f6cb1616e8c255f4e58bb2a`) | `f97b5209fb187ad5338acb3e4b1e53195830d0b1a9ace3e8e97fa0db864ba547` |
| `state-354a177/uv.lock` | `tests/specimens/l9-state-354a177` | copied from l9-state `uv.lock` at `354a177e0fa7e3e50d7954df00ea9b5f796fccf7` (blob `ef2f5d6a1728fd601798bcd700c4add30875ec65`) | `9a0b33fb2ab27f3455ef9cfd48bde21a4c79dcaba0b54634ee32bca28ac339ab` |
| `state-711da68/uv.lock` | `tests/specimens/l9-state-711da68` (no lock at its source revision, l9-wip `711da684…`) | `uv lock` of the specimen's own `pyproject.toml`; Gate SDK `@v1` resolved to 1.3.4 `5c1cfc2049b7d8d762d6a08289b465929d6f732e` | `9b33d133af9177e0be14c994d3baab223ba2681f62b874c1ec1d58665e8e6c7e` |
| `state-packaging/uv.lock` | `STATE_PACKAGING` (`tests/test_node_distribution.py`) | `uv lock` of `state-packaging/pyproject.toml`, which mirrors that declaration (Gate SDK pinned at `bc1c74c`) | `0c3bf6eefe44c92248609c3da2cd92bc1c9b5d2f876daf26023ec1200cb9f753` |
| `ledger-fixture/uv.lock` | the ledger fixture node (`tests/test_node_deploy.py` `FIXTURE_RESOLVED`) | `uv lock` of `ledger-fixture/pyproject.toml`, which mirrors that declaration | `510ff05b0a5e09bfa2b608cd0b5f4f18328188928eefbc8091e3b763db67d604` |
