# v0.27.0 version restamp: version-only proof

v0.27.0 is a minor release (SCE-FULL-PRODUCT-REALIZATION-01; see `RELEASE-NOTES.md`). The version moves `0.26.0 -> 0.27.0` in
three places: `pyproject.toml`, `uv.lock` and `SemanticCompiler.version` (`src/l9_semantic_compiler/engine/compiler.py`).

Every artifact embeds the compiler version, so every digest pinned over such an artifact moves. The authority pin is
unchanged. Base: `c2d06485` (#296), at `0.26.0`. The first restamp was made on `4828e6a3` (#274). Since then only #285 moved a
pinned digest: a generated Node carries `py.typed`, so `closure.json` and the Node manifest were recorded again.

## 1. Proof

- **Every leaf of the Node birth closure compared**, base `c2d06485` against the restamp. Only the version fields and digests
  derived from them differ: closure.json 6 of 44, conformance-ir.json 5 of 610, fixture-ir.json 3 of 7109, suite cases 1 of
  6813, the Node receipt 6 of 29, birth requirements 1 of 47. The other suite files are identical.
- **The State specimen** was compared leaf by leaf on the first base, `4828e6a3`, and not again: ImplementationIR 3 of 186,
  its receipt 6 of 31, ProductManifest 2 of 346, the Node manifest 5 of 228. The digests pinned over it did not move since.
- **The projection baseline** was compiled from both trees on the first base. That base reproduces its committed file byte for byte
  (`79b354e6…`). At 0.27.0 only `artifact_sha256`, `digest` and `receipt_sha256` differ, 337 entries each. The merged tree
  reproduces the 0.27.0 file (`tests/test_scu_p2_computed_closure.py`).

## 2. Per-artifact moves

| Pinned subject | Moved (0.26.0 -> 0.27.0) |
|---|---|
| `tests/fixtures/scu_2026_12/p2/baseline.json` | file sha256 `79b354e6…` -> `82183ba0…` |
| `tests/specimens/content-to-record/compiled/product-manifest.yaml` | `compiler_version`; `manifest_digest` `534e5b6b…` -> `cf7766c7…` |
| `AGENTS.md`, `CLAUDE.md` | `compiler_version`; the `l9.product-manifest/l9.semantic-compiler` digest `00095f54…` -> `3cd944a4…` |
| `tests/test_dependency_realization_seam.py` | closure.json `c8ca50ee…` -> `32f48abe…`; conformance-ir.json `a3e0133b…` -> `ead20534…`; fixture-ir.json `2611f84f…` -> `23bee36e…`; cases `affaf68c…` -> `ebe10078…`; requirements `d08e566c…` -> `4a25abf7…`; manifest `96f40a06…` -> `19804329…` |
| `tests/test_scu_impl_ir_v2_candidate.py` | IR `6068ccb0…` -> `5711af81…`; receipt `4a2caf29…` -> `f39702c5…` |
| `tests/test_w2_rg03_distribution_plan.py` | `fbc4a338…` -> `f99201f6…` |
| `tests/test_rehearse_product.py` (711da68) | `c8111bc4…` -> `794b9389…` |
| `tests/test_sce_gdr_e3_templated_text.py`, two receipts | `f2004c0e…` -> `92847d68…`; `6022d07a…` -> `984237af…` |
| `tests/test_sce_gdr_01_baseline.py` | `BASELINE_VERSION` |

Every new value is tool output. No assertion was changed.

## 3. What was run

- The modules that pin a version or a digest: pass. Two tests need `uv` or `pip` in the interpreter that runs them and are
  covered by the trial.
- `ruff check`, `ruff format`, `mypy`: clean.
- The full suite: NOT RUN in the session (gate). The trial of the release runs the repository's own `make test`; its result is
  recorded in the pull request.
