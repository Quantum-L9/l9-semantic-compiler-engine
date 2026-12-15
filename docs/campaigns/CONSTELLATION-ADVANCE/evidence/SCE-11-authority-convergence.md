# SCE-11 — authority convergence at `.github@56e0bb25` (evidence only)

Brief-SHA256: b5bb24ed8abd4bcd1bf0edf82e098b21a30e4a155f31ea563c5016b03f122b64

That is the sha256 of the CONSTELLATION-ADVANCE L8-SCE builder brief (master ASSIGN MC-A241), taken
from its heading line through its `## PUBLISH` paragraph, LF line endings, one trailing newline.

## Spec (lane L8b)

- Run `tools/authority_convergence.py --revision 56e0bb25`, the current `Quantum-L9/.github` main.
- Record the per-key delta against the pinned `88f6f96c` here and in `SCE.md`.
- Do not move the `.github@88f6f96c` pin. Evidence only.
- Not part of this lane: tags, releases, `.github` writes, and new credentials.

## Run

| | |
|---|---|
| Command | `python tools/authority_convergence.py --authority-root ~/.l9/authority/.github --revision 56e0bb2570e32f45c9df3828348212e1e48f4dcd` |
| Compiler source | `l9-semantic-compiler-engine` main `052e650b` |
| Authority checkout | non-shallow, HEAD = `origin/main` = `56e0bb2570e32f45c9df3828348212e1e48f4dcd` (2026-12-12, `.github` #407) |
| Current pin | `_CANONICAL_AUTHORITY_REVISION` = `88f6f96c2c1d7b61d7be3ede05df603f2174110b` (2026-12-10, Foundation v3.55.0 admission, `.github` #349) |
| Exit status | `0` |
| Report | `convergent: true`, `refused: []`, `admission: not_evaluated_here` |

`--authority-root` is a required argument of the tool. The brief's command omits it, and this run
supplies it.

## Per-key delta, `88f6f96c` → `56e0bb25`

| Key | Status | Current blob | Target blob | Target semantic digest |
|---|---|---|---|---|
| `authority_model.yaml` | unchanged | `b0337e89` | — | — |
| `binding_catalog.yaml` | **changed** | `454e3187` | `c1869bd33f94f11092df9aa6373c69a05868ae50` | `sha256:c127b98b525011837a2355c9f7bb27357c0fb5988f8571e2f34886890c3e2f0e` |
| `dependency_archetypes.yaml` | unchanged | `88fb55a5` | — | — |
| `implementation_ir.schema.yaml` | unchanged | `79f41ae3` | — | — |
| `node_archetypes.yaml` | unchanged | `c1d0b422` | — | — |
| `product_kinds.yaml` | unchanged | `7f68d961` | — | — |
| `product_topology.schema.yaml` | unchanged | `29021246` | — | — |
| `repository_registry.yaml` | unchanged | `5f00e521` | — | — |
| `technology_capabilities.yaml` | **changed** | `153ae7e7` | `00b60a1c9978f4d907f5b20d225f2a767d8cded0` | `sha256:aed7e8a3fd8ebef33edf488571b6b132454c3636248c6f1cb3bb8cc5e8b428c0` |

Both changed keys keep their `artifact_id` (`l9.binding-catalog/global@1`,
`l9.technology-capabilities/global@1`) and are valid canonical documents at the target.

### What changed in the source

Both changes come from one `.github` commit, `5a86419` (2026-12-12): "disambiguate gate-sdk
technology id as gate-sdk-transport (F-M161, option C)". Each file has a one-line diff:

- `semantics/technology_capabilities.yaml:86`: `- id: gate-sdk` → `- id: gate-sdk-transport`
- `semantics/binding_catalog.yaml:160`: `transport_technology: gate-sdk` → `transport_technology: gate-sdk-transport`

### Replay coordinates a future pin move would need

These come from the tool and are recorded here, not applied:

- `_HISTORICAL_REPLAY_CATALOG_PINS["88f6f96c2c1d7b61d7be3ede05df603f2174110b"]`:
  - `binding_catalog.yaml`: `("l9.binding-catalog/global@1", "454e3187b6ce46bd5669452b3f3bf844e97bf8fc", "sha256:b33c06d191ab41f752886dba5f48b8e8191be33fb4aaa90f252ff275c2ceb9da")`
  - `technology_capabilities.yaml`: `("l9.technology-capabilities/global@1", "153ae7e7af5a89965990e061e5d94180b6d3a9b6", "sha256:849867e49f8b219aa47d9421bec18fc92e25162f2099d06756ec8e30352dbb20")`
- Replay bytes `authority/admitted/.github/<file>` → `authority/replay/88f6f96c/<file>`, for both files.

## Finding: a pin move to `56e0bb25` is not catalog-only

The renamed technology id is consumed by compiler code and tests that still name `gate-sdk`:

- `src/l9_semantic_compiler/passes/python_node.py:51`: `TRANSPORT_TECHNOLOGY = "gate-sdk"`
- `tests/test_implementation.py:537`, `tests/test_dependency_realization_seam.py:208`,
  `tests/test_scu_a4_obligation_binding_satisfaction.py:321`

A move would therefore need these changes in the same change as the pin:

- rename those uses to `gate-sdk-transport`;
- add the replay override;
- move the replay bytes.

`repository_registry.yaml:418` `id: gate-sdk` is a repository id, not the technology id. Its blob
is unchanged at the target and needs no change. This is inferred from the unchanged status above,
not from a compile run at the target.

## Not established here

- Whether `56e0bb25` is an admitted Foundation release. The tool reports
  `admission: not_evaluated_here`, and the packet runtime decides admission (CA11).
- Whether the compiler compiles at `56e0bb25`. NOT RUN: no compile was run at the target, because
  that would need the pin moved.

## Pin

`src/l9_semantic_compiler/product/compiler.py` `_CANONICAL_AUTHORITY_REVISION` is unchanged at
`88f6f96c`. This PR changes documentation only.
