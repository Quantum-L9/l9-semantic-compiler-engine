# v0.26.0 version restamp: version-only proof

v0.26.0 is a minor release (SCE-FULL-PRODUCT-REALIZATION-01; see `RELEASE-NOTES.md`). The version moves `0.25.0 -> 0.26.0` in
three places: `pyproject.toml`, `uv.lock` and `SemanticCompiler.version` (`src/l9_semantic_compiler/engine/compiler.py:598`).

Every artifact embeds the compiler version, so every digest pinned over such an artifact moves. The authority pin is
unchanged by the restamp. Base: `19b505c1` (#269), at `0.25.0`.

## 1. Proof

- **Every leaf compared**, base against restamp, on the Node birth closure and the State specimen. Only the version fields and
  digests derived from them differ: closure.json 6 of 44, conformance-ir.json 5 of 610, fixture-ir.json 3 of 7109, suite
  cases 1 of 6813, ImplementationIR 3 of 186, its receipt 6 of 31, ProductManifest 2 of 346, the Node manifest 5 of 228, its
  receipt 6 of 29, birth requirements 1 of 47. The other suite files are identical.
- **The projection baseline** was compiled from both trees. The base reproduces the committed file byte for byte
  (`e1280b81…`). At 0.26.0 only `artifact_sha256`, `digest` and `receipt_sha256` differ, 337 entries each, and the 74 results
  are the same (55 `pass`, 19 `unknown`).

## 2. Per-artifact moves

| Pinned subject | Moved (0.25.0 -> 0.26.0) |
|---|---|
| `tests/fixtures/scu_2026_12/p2/baseline.json` | file sha256 `e1280b81…` -> `79b354e6…` |
| `tests/specimens/content-to-record/compiled/product-manifest.yaml` | `compiler_version`; `manifest_digest` `84e84a5a…` -> `534e5b6b…` |
| `AGENTS.md`, `CLAUDE.md` | `compiler_version`; the `l9.product-manifest/l9.semantic-compiler` digest `e64be7f5…` -> `00095f54…` |
| `tests/test_dependency_realization_seam.py` | closure.json `77b83322…` -> `a405f0ee…`; conformance-ir.json `92674489…` -> `a3e0133b…`; fixture-ir.json `820977ed…` -> `2611f84f…`; cases `6528d8c2…` -> `affaf68c…`; requirements `2e94acde…` -> `d08e566c…`; manifest `d18132f5…` -> `88fdc80c…` |
| `tests/test_scu_impl_ir_v2_candidate.py` | IR `226beaf3…` -> `6068ccb0…`; receipt `305940a6…` -> `4a2caf29…` |
| `tests/test_w2_rg03_distribution_plan.py` | `e9aa0a2c…` -> `fbc4a338…` |
| `tests/test_rehearse_product.py` (711da68) | `0aaa453c…` -> `c8111bc4…` |
| `tests/test_sce_gdr_e3_templated_text.py`, two receipts | `065b233b…` -> `f2004c0e…`; `50123459…` -> `6022d07a…` |
| `tests/test_sce_gdr_01_baseline.py` | `BASELINE_VERSION` |

Every new value is tool output. No assertion was changed.

## 3. What was run

- 153 test modules at 0.26.0, with l9-conformance main `26b2621` as the runner: every module that pins a version, a digest or
  the authority, and the closures, services and packages. One test fails and needs `pip` in the interpreter that runs it
  (`test_the_interpreter_is_bound_to_its_venv_receipt`).
- `ruff check`, `ruff format`, `mypy src/l9_semantic_compiler`: clean.
- The full suite: NOT RUN in the session (gate). The trial of the release runs the repository's own `make test`; its result is
  recorded in the pull request.
