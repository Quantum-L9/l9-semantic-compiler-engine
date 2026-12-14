# SCE-03: State realization witness (Integration B, Compiler to State)

- **Campaign:** CONSTELLATION-ADVANCE
- **Lane:** SCE
- **Package:** SCE-03
- **Date:** 2026-12-14
- **Recorded by:** the SCE builder session

The State checkout was read-only: a local clone in a scratch directory, never modified, and nothing was pushed to State.

## Revisions

| Input | Revision |
|---|---|
| Compiler | `Quantum-L9/l9-semantic-compiler-engine@238928504fb2fe3951a0249ed59807801435089a` (main; package `0.22.0`; includes #171, #175, #167, #186, #194). Run from source (`PYTHONPATH=src`), Python 3.13.18. |
| State | `Quantum-L9/l9-state@bf09595d1ee89a5b31b04221bf9321795dbd01f7` (main at witness time) |
| Authority (State lock) | `Quantum-L9/.github@88f6f96c2c1d7b61d7be3ede05df603f2174110b` (v3.55.0), read from State's own `semantics.lock.yaml` `effective_revision` |
| Authority (compiler conformance pins) | `conformance-closure@2`: v1 schemas at `.github@41df652b` (v3.40.0), `fixture-ir@2` at `.github@f2e8d0a5` (v3.57.0, admitted), `harness-surface@2` at `.github@88f6f96c` (v3.55.0). All are byte-verified upstream in `SCE-02.md`. |
| Target binding | `l9.binding/python-gate-node@1` (`unique_applicable_catalog_entry` at catalog `88f6f96c`) |

## Commands and results

Every command ran against a fresh clone of State at the revision above. Output went outside the State tree.

| # | Command | Exit | Result |
|---|---|---|---|
| 1 | `l9-semantic-compiler birth-closure --source-root STATE --source-revision bf09595d… --output-dir BC` | 0 | `status: closure_compiled`; birth class `org_seeded_self_governed`; four fixture-profile admission candidates |
| 2 | `l9-semantic-compiler node-build --birth-ready --source-root STATE --source-revision bf09595d… --output-dir NB` | 0 | `status: birth_ready`, `ready: true`, `missing: []`, `grants_authority: false`; nine externally owned obligations listed as `blocked` with their owners (conformance run, install, image, deployment, secrets, Core stamping) |
| 3 | The same as #2 into `NB2` | 0 | `diff -r NB NB2` is empty and stdout is identical: the build is **byte-identical and deterministic** |
| 4 | `tools/build_rehearsal_venv.py RVENV STATE/repository-spec.yaml RECEIPT --with pytest==9.1.1` | 0 | State's declared runtime dependencies plus `pytest==9.1.1`; receipt sha256 `d9be92267559af5a3d01f52f788fa1ad06250ad1aa9d601a44cc5e3ff1259be9` |
| 5 | `tools/run_conformance_suite.py NB/conformance/suite STATE FACTORY OUTCOMES --python RVENV/bin/python --timeout 900` | 0 | **74 / 74 cases `pass`**; outcomes sha256 `3c8bd659a083e4b3e477f45716274abb4af811addfb1d04b7c87b675a740a56a` |
| 6 | `l9-semantic-compiler repo-contracts --source-root STATE --output-dir RC`, compared with State's committed files | 0 | 4 of 7 files are byte-identical; 3 differ (see finding S-1) |

The driver factory is `l9_state_conformance_harness.driver:create_driver`, at `src/l9_state_conformance_harness/driver.py` under the declared harness root. Its raw digest is `sha256:8b37452e7dc8398a4c1a221ff7bc509d56c682ca88d50368a3da9f1f455246f3`, and the runner re-verified it before executing.

## Generated closure and artifact digests (node-build #2)

| Closure field | Value |
|---|---|
| `product_manifest_closure_digest` | `sha256:3ad23670b17320732f5dedc8ca75eef69d49a2f4a4aa7e260d9f44304ef5e204` |
| `fixture_ir_digest` (canonical) | `sha256:e768eefd6bd3d13f81dcf9b231a044e0860061873ef47c456854a97ba2a95b30` |
| `ir_digest` (conformance IR) | `sha256:9fa63fbbee3294294f6836f8690c53a10a1f66c02011cbba444e29e60f45188c` |
| `artifact_manifest_digest` | `sha256:d2ad4e4d1c3770027f2fb7325fef85f28d965d45ab0fd0e8448c5b2346473e65` |
| `node_manifest_digest` | `sha256:c1f51c21ece01d7629bc63c74510b96ea0cd32db4657fa85846672a0972c9d8b` |
| `schema_binding.binding_ref` | `l9.binding/conformance-closure@2`. `fixture_ir_v2` is `authority_status: admitted`; the closure as a whole is `candidate_not_admitted` (see finding A-1) |

Raw file bytes (sha256):

| File | sha256 |
|---|---|
| `conformance/closure.json` | `sha256:d5d3af5d2c6b2232c58c65c10ba5a5a5025416d361a2b53be636ef007c5a92b1` |
| `conformance/conformance-ir.json` | `sha256:9fa63fbbee3294294f6836f8690c53a10a1f66c02011cbba444e29e60f45188c` |
| `conformance/fixture-ir.json` | `sha256:299f28188f83bde14b52e123a82c753fa30eebef10b9c547e438ddfc7f3ad5f2` |
| `conformance/suite/conftest.py` | `sha256:de605ed4c1bce8eedc14daa061a21a6f13dab61ad713d91dacc897fbb6c6fb07` |
| `conformance/suite/l9_conformance_cases.json` | `sha256:9e9f83ad9bf2bfb735c6351ac0dc8ed466a4728599574717aed9588774b9c23b` |
| `conformance/suite/l9_conformance_eval.py` | `sha256:004baaf7e72427fecf351770f59eb34310f83a918a0b573c7a5adebdf82f819f` |
| `conformance/suite/test_l9_conformance.py` | `sha256:ad645da60715cee739865172f86b7486258f6cc241b27bb1431057df3d1639e1` |
| `implementation/implementation-ir.receipt.yaml` | `sha256:04c27aa2bae99b76827f3cecd379dabc1f9c1a4ce4fb534a9bfc64976853558b` |
| `implementation/implementation-ir.yaml` | `sha256:4d10d2bff4e9d0c821b03a0b51cc07ae17aa8879b3ab73fbc515551893af6628` |
| `product/product-manifest.yaml` | `sha256:da365acae5e3823f80ca360e5eacd0bbecfea3bbe6e3adfe1896c7f2f2edf93f` |
| `product/product-topology.ir.yaml` | `sha256:8ea1af8bf51905166fee025eab26318a7f883cd0d73bdbb424c9c9c887849651` |
| `product/repository-spec.ir.yaml` | `sha256:c4d5b64e87a152637aed43020abb1c43ef3faaa6429e0c970225bbdfcf9a7976` |
| `product/workflow-spec.ir.yaml` | `sha256:0cc07639039b681bacbfc5cf3ec0284328d421d09b69fafd9108ff09acdd8775` |
| `conformance/node/` (40 files) | tree `d8fa490e1629a3e11fbf5cb94b18a1578d90f1e0d75a584b09e17790f58bf2b1` (`find . -type f \| sort \| xargs sha256sum \| sha256sum`) |
| `node/` (40 files) | tree `d8fa490e1629a3e11fbf5cb94b18a1578d90f1e0d75a584b09e17790f58bf2b1` (the same tree) |

## New capabilities exercised

| Capability | Exercised by State @bf09595 | Evidence |
|---|---|---|
| fixture IR v2 under `conformance-closure@2` (#171) | **Yes.** State's fixture document declares `l9.fixture-ir/v2`. | `fixture-ir.json` `schema: l9.fixture-ir/v2`. The closure binds `conformance-closure@2` with the admitted v2 pin. |
| Fixture idempotency context survives realization (#171) | **Yes.** | The declared key appears in the lowered fixture IR. The case `state.create.transport_idempotency_key_must_match_operation` is rendered into the suite and `pass`es against State. |
| Product-authored provenance (#175) | **No.** | State pins `.github` v3.55.0. The admission is v3.57.0 and State declares no product-authored claim, so no record is emitted (the inactive branch, as designed). |
| consumer_owned composition root (#167) | **No: not applicable.** | State is the node itself, so its binding maps a composition root. `implementation-ir.yaml` `composition.root.disposition: generable`, `binding_map: composition_root`, and `l9_state_node/composition.py` is generated. That is correct for a root product. |
| v0.22.0 release identity (#186) | **Yes.** | `compiler_version: 0.22.0` in the product manifest, the implementation receipt and the closure `compiler`. |

## Failures and findings, by class

No command failed. Every finding is classified below.

- **Compiler defects:** none.
- **S-1, product declaration (State-owned): generated root documents are stale against State's own declaration.**
  - State's `repository-spec.yaml:241` declares `facade: make-v2`, and State's `Makefile` is the make-v2 facade.
  - The compiler at 0.22.0 compiles `AGENTS.md` and `README.md` with `Facade: make-v2` and the `make test-fast -> repo-test-fast` route.
  - State's committed copies still say `make-v1`. `.l9/repo-contracts.json` differs only in those two documents' recorded digests.
  - Fix: regenerate State's compiled root documents (`repo-contracts`). That is a State-lane action. This builder does not modify State; it is reported to the CTO.
- **A-1, authority gap (pre-existing, Semantic Foundation-owned):** the State closure records `authority_status: candidate_not_admitted` at the binding level. `conformance-closure@2` is `@1` plus `fixture-ir@2`, and the three `@1` schemas (fixture-ir v1, conformance-ir v1, harness-surface v1) are pinned at v3.40.0, an ADDITIVE SUCCESSOR CANDIDATE. The admitted `fixture-ir@2` entry carries its own `authority_status: admitted`. Under-reporting is the truthful, conservative reading (`tests/test_fixture_ir_v2.py::test_the_state_v2_closure_binds_conformance_closure_2` asserts it). Only an admission of the `@1` schemas at `.github` would lift it. No compiler change is warranted.
- **A-2, authority pin (State-owned):** the v3.57.0 product-authored and v3.58.0 consumer_owned capabilities cannot reach State until State moves its lock past `88f6f96c`. That is a State-lane decision, reported to the CTO.
- **Unresolved optional port:** `urn:l9:state:port:ScopeAuthorization:1.0` is `unresolved`. It is State's declared `optional_scope_authorization` role, it does not block (`ready: true`), and no fabricated adapter is emitted. This is a product declaration, not a defect.
- **Independent-conformance defects:** none. The compiled suite is accepted by State's driver and all 74 cases pass.

## Conformance disposition

The compiled suite passed 74/74 against State's own harness driver in the offline rehearsal runner. This is rehearsal evidence only. The final conformance receipt belongs to `l9-conformance`, so State is **not** reported realized (L9-EVIDENCE-001, L9-ASSURANCE-001).
