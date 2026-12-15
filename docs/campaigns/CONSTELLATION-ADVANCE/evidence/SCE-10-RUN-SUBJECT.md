# SCE-10 — the pytest/v2 run record names its subject

Lane C1 (SCE-10) of CONSTELLATION-ADVANCE. The change is generic: no product, provider or
Foundation vocabulary is involved, the authority pin in `compiler.py` is unchanged, and no
release is part of it.

## What changed

The Gate `pytest/v2` conftest (`passes/pytest_suite.py`, `_CONFTEST`) asks the driver for an
optional `subject_identity()`. When `L9_CONFORMANCE_RUN` names a path, it writes a run record:

| Field | Value |
|---|---|
| `binding` | `pytest/v2` |
| `outcomes` | the same per-case outcomes `L9_CONFORMANCE_OUTCOMES` already receives |
| `subject` | the identity every executable case's driver reported, or `null` |
| `subject_status` | `identified`, `absent`, `malformed` or `inconsistent` |
| `qualification` | `subject_identified` only when `identified`; otherwise `unqualified` |

An identity is exactly `subject_ref` and `subject_kind` (non-empty strings) plus `provider` and
`provider_server_version` (non-empty strings or null). Nothing is inferred: a driver that
reports nothing is `absent`, one that raises or reports another shape is `malformed`, and
identities that differ between cases are `inconsistent`.

`subject_identified` is not runtime qualification. `runtime_receipt_subject()` carries only an
identified subject into receipt coordinates, and the existing provider compatibility evaluator
still decides: `src/l9_semantic_compiler/passes/provider_compatibility.py:316` returns
`non_live_subject` for any receipt whose `subject_kind` is in `_NON_LIVE_SUBJECTS`
(`in_memory`, `fake`, `mock`; line 47). An in-memory run therefore names its subject and stays
non-runtime.

`tools/run_conformance_suite.py` gains `run_record=` / `--run-record`; its return value is
unchanged. When `L9_CONFORMANCE_RUN` is unset the conftest writes nothing new.

## Witnesses (`tests/test_conformance_run_subject.py`)

| Witness | Driver | Expected |
|---|---|---|
| positive, store-like | reports a live-deployment identity | `identified`, `subject_identified` |
| positive, non-product | the existing in-memory counter fixture | `identified`, names its own subject |
| negative, missing | no `subject_identity` | `absent`, `unqualified` |
| negative, malformed | missing key / raises / empty kind | `malformed`, `unqualified` |
| negative, varying | a different identity per case | `inconsistent`, `unqualified` |
| negative, driver never starts | the first case's factory raises, later ones report | `absent`, `unqualified` |
| exclusion | in-memory run subject placed in a receipt | evaluator result is not runtime; receipt ignored |
| control | live-deployment subject in the same receipt | evaluator result is runtime |

## Byte pins that moved

Two tests pin the Gate suite bytes as regression guards. The conftest changed on purpose, so
both were re-pinned:

- `tests/test_w2_rg08_witness_local_call.py` `GATE_SUITE_SHA256["conftest.py"]`
- `tests/test_dependency_realization_seam.py` `BASE_NODE_CLOSURE_FILES`

The seam closure was built at main `233f893` and with this change from the same test helper
(`test_birth_closure._state`), then diffed:

| Item | Before | After |
|---|---|---|
| `suite/conftest.py` | `de605ed4c1bce8eedc14daa061a21a6f13dab61ad713d91dacc897fbb6c6fb07` | `087c52dc1bf5b8e5a0b59c8ae5dd6a8dc590b38da79a81518cdca483413e18b3` |
| `closure.json` | `352e05c05c8a7f7828bca6a56b225cc5313b29f6d395d046fe3f4891441d330f` | `3a4014d1975bcc9ba48d1b5f5ad821f793bcd50b9c5019dd49e81c50352b1262` |
| `conformance-ir.json`, `fixture-ir.json`, cases, eval module, suite test, requirements | unchanged | unchanged |

The only `closure.json` field that differs is the `sha256` entry recording `suite/conftest.py`.
Historical evidence under `docs/` that records the old conftest digest describes past
revisions and is left as it was.
