# UNKNOWNS — consolidated (lane W4-COG, CTO REMEDIATE 103 / operator D11)

**Denominator: 9 blocking items.** These are the 7 material Unknowns and 2 failing `resolved_manifest_gate` checks from W2 run1.

**Outcome: none of the 9 is fully resolved.** Split into their 22 stated parts, 7 parts are settled by admitted authority `.github@95015fcb`, the pack's evidence, the donor `l9-cognitive-runtime@50621935` or the native W2 run. 14 parts stay unresolved, and their owners are named below. 1 part is a DECISION.

A candidate successor, `candidate-0.3`, narrows each Unknown to its unresolved remainder and reclassifies the publication-only part of U02R. That takes the material Unknowns from 7 to 6, while the 9 items still block. It was compiled in scratch only; `pack-v0.4/` was not edited.

Sources:
- Roots: PT `product-topology.yaml` `sha256:ad01c86c32abc52767d72e96e6b05eefd7d42de01bea55f06b707379c328531d`, RS `repository-spec.yaml` `sha256:23a408eb203f3f2d1df125ec5cdb6f5e50c1838499d2f87419dbb75efcef2833`, WS `workflow-spec.yaml` `sha256:71b294d6e3fb872ee6f5afefd9cf1af673b2b4358c8ec85600a97834793bc5b9`.
- Engine `612366993fb2`.
- Admitted authority `95015fcb19fa5125073d38b1f706088676853598`.
- Times: 2026-12-04, EST.

## The 9 items

| # | Item | Pointer | Parts settled | State |
|---|---|---|---|---|
| 1 | PT U03 | PT `/unknowns/material/0` | 1 of 3 | unresolved |
| 2 | PT U04 | PT `/unknowns/material/1` | 1 of 3 | unresolved |
| 3 | RS U02R | RS `/unknowns/material/0` | 1 of 3 | unresolved (publication-only remainder) |
| 4 | RS U03 | RS `/unknowns/material/1` | 2 of 3 | unresolved |
| 5 | RS U05 | RS `/unknowns/material/2` | 1 of 4 | unresolved, includes DECISION-1 |
| 6 | WS U03 | WS `/unknowns/material/0` | 0 of 1 | unresolved |
| 7 | WS U04 | WS `/unknowns/material/1` | 1 of 3 | unresolved |
| 8 | gate `repository_structure_realized` | manifest `/resolved_manifest_gate` (`compiler.py:2582`) | 0 of 1 | unresolved |
| 9 | gate `unresolved_hard_semantic_gaps_empty` | manifest `/resolved_manifest_gate` (`compiler.py:2584`) | 0 of 1 | unresolved (derived from 1–7) |

## RESOLVED parts — settled by an exact citation

| Part | Settled by | Successor edit the owner would make |
|---|---|---|
| PT U03: "workflow contract coordinate support at the selected engine" | W2 run1. `repository-spec.ir.yaml:166-170` binds `l9.cognitive-runtime.contract/mission-demand@1` → `workflow-spec.yaml` (`semantic_role: product_workflow_contract`). The manifest carries `target_contract_closure_digest: sha256:8c5f15f8…37eb` with `repository_source_surfaces_resolved: true` (`W2/run1/build/product-manifest.yaml:121`). | Drop the engine clause from U03 (candidate-0.3). |
| RS U03: "workflow contract coordinate" | same W2 evidence | Drop the clause (candidate-0.3). |
| RS U03: "exact compiler compatibility" | W2. The current engine `61236699` parses and compiles all three roots with lock exit 0 and build exit 2 (unresolved only), and the replay is byte-identical. Seed shape checks in `passes/validate.py:256-293` pass. | Keep only the factory-pin clause (candidate-0.3). |
| WS U04: "native contract identity resolution" | same W2 evidence (coordinate → single-file raw-byte binding) | Drop the clause (candidate-0.3). |
| PT U04: "Cog-local capability/effect-class ownership" | `.github@95015fcb semantics/capabilities.yaml:27-30`: the catalog "does not promote component-local capability identities … into global law". `:33-37`: `semantic_owner_must_be_explicit`, `semantic_scope_must_be_explicit`, `effect_class_must_be_explicit`. `:57-58`: `.github` `does_not_own: component_local_capability_meaning_without_explicit_owner_admission`. `capability_resolution.yaml:36`: `unregistered_component_local_capability_may_be_resolved_only_from_its_semantic_owner_source`. PT declares all three explicitly: `/identity/semantic_owner` = `Quantum-L9/l9-cognitive-runtime-next`, `/identity/semantic_scope`, `/effects/effect_classes: [derived_artifact_production]`. The compiler reports `capability_closure_resolved: true`. Ownership is the Cog semantic owner's, and no global registration is required. | Drop the ownership clause (candidate-0.3). |
| RS U02R: "canonical repository/identity continuity" | `product_topology.schema.yaml:516` `identity_dimensions_must_not_be_collapsed`: `product.id` `l9.cognitive-runtime` and dimension `l9.product/l9-cognitive-runtime` are legitimately distinct. RS `/product_binding/product_ref` equals PT `/identity/dimensions/product/identity_ref`. W2 gates `identity_topology_resolved`, `identity_resolution_contract_resolved` and `dependency_identity_dimensions_resolved` are all true. The donor declares no competing `l9.product/*` coordinate: `.l9/deployment.yaml:14-15` names only `id: l9-cognitive-runtime`, `repository: Quantum-L9/l9-cognitive-runtime`. **Not settled here:** product *admission* of the identity, which belongs to the admission authority (`l9.authority/product-admission`) and is not one of these Unknowns. | Drop the continuity clause (candidate-0.3). |
| RS U05: "source roots" | RS `/repository_structure` (lines 97–106) already declares `implementation_roots: [src/]`, `validation_roots: [tests/]`, `generated_roots: [.l9/]`. They are declared, not undetermined. Their *realization* is item 8. | Drop "source roots" from U05 (candidate-0.3). |

## UNRESOLVED parts, grouped by root cause

### Global meaning gap: schema owner not admitted (items 1, 4, 6)

| Part | Evidence | Owner |
|---|---|---|
| PT U03, RS U03: RepositorySpec schema owner | `.github@95015fcb semantics/product_topology.schema.yaml:546-548`: "The RepositorySpec schema is not owned here". No RepositorySpec schema exists under `semantics/` at `95015fcb` (`git ls-tree`). The compiler validates the `l9.repository-semantics/v1` seed only by required keys (`passes/validate.py:249-293`). | `.github` semantic owner (admission), with the compiler CTO |
| PT U03, WS U03: WorkflowSpec schema and workflow calculus owner | `l9.schema/workflow-spec@1` and `l9.workflow-calculus/global@1` exist only in the compiler's bundle. Engine `semantics.lock.yaml:2-10,85-86` records `mode: assumed_admitted_bundle`, `assumption_basis: explicit_user_instruction`. `.github@95015fcb semantics/` holds no workflow-spec schema. Cog's derived lock binds 7 `.github` catalogs and no workflow schema (`W2/run1/out/semantics.lock.yaml`). | `.github` semantic owner (admission of an existing schema, not new meaning), with the compiler CTO |

This lane cannot settle these. No fourth semantic root and no global edit is proposed.

### Factory gap — l9-repo-template#82 and #83 (items 1, 2, 4, 5)

| Part | Evidence | Owner |
|---|---|---|
| PT U03, RS U03: factory engine-pin compatibility | W3 §1; l9-repo-template#82 (open): pin `f3883cbb`/`dcd9d009` against engine `61236699`/`95015fcb` | l9-repo-template |
| RS U05, PT U04 (factory side): regular-product activation | W3 §2; l9-repo-template#83 (open): `NODE_TARGET_BINDING` hardwired (`product_resolution.py:142-144,765-766`) | l9-repo-template |

### Binding gap — .github#305 (items 2, 7)

| Part | Evidence | Owner |
|---|---|---|
| PT U04: native target-binding closure for `dependency` | `.github@95015fcb semantics/binding_catalog.yaml` has six `class: target` entries. `:154` `l9.binding/python-gate-node@1` (`applies_to.product_kind: node`) is the only one with an `applies_to.product_kind`, so no target binding applies to `dependency`. The W2 run4 `birth-closure` refuses with `UNRESOLVED_REFERENCE`. Since DEP-C #107 (`4bd4a711`), the engine names this admission as pending: `passes/binding_selection.py` `PENDING_ADMISSION = {"dependency": "Quantum-L9/.github#305"}`. | `.github` binding owner |
| WS U04: executable predicate and realization bindings | No admitted binding lowers WorkflowSpec predicates for a dependency. `workflow-spec.ir.yaml` is IR only (W2 row 15). | `.github` binding owner; compiler CTO |

The routing to `.github#305` is the CTO's. This session cannot read `Quantum-L9/.github` issues (REST 403, "not enabled for this session"), so the issue's text is **UNKNOWN** here.

### Compiler-owned defect / capability gap — RW-1 (item 2): **CLOSED at `4bd4a711` (DEP-C #107)**

| Part | Evidence | Owner |
|---|---|---|
| PT U04: closure selection knew only Gate lowering | At `61236699`, `passes/binding_selection.py:22-23,38-42` selected only `technology: python` + `transport_technology: gate-sdk`, and `product/birth_closure.py:302-328` always lowered through `compile_node`. **Closed** by DEP-C #107, squash-merged as `4bd4a711`: selection is now product-kind aware (`binding_selection.py` docstring lines 13-17: a binding applies when it is a `class: target` entry whose `applies_to.product_kind` is the product's kind, with no fallback to another kind's binding), and `birth_closure.py` realizes a Dependency without the Node stage (commit title). This is no longer an open gap. The binding gap above (`.github#305`) remains open. | compiler CTO (closed) |

### Conformance gap — l9-conformance#13 (+#10) (items 2, 7)

| Part | Evidence | Owner |
|---|---|---|
| PT U04, WS U04: independent `core` profile for `dependency` | l9-conformance#13 (open). `.github@95015fcb dependency_archetypes.yaml` requires class `core`. PT `/conformance/profile_refs: []`. The manifest shows fixtures `schema_unbound` and conformance `stage_12_not_compiled`. W2 run3-conf bound nothing. | l9-conformance owner |
| any independent run (W5) | l9-conformance#10 (open, G1): closure drops harness data files | l9-conformance owner (G1-C lane) |

### Publication-only fact (item 3)

| Part | Evidence | Owner |
|---|---|---|
| RS U02R: remote name availability and create permission | This session cannot observe either fact. The factory refuses an existing target by source (`new_repo_legacy.py:1026-1035`), and its preflight is the authoritative check at birth (runbook §1, §6). | l9-repo-template preflight at W6 |

Candidate-0.3 moves this remainder to `unknowns.non_material` in RS. The text is kept, and it says no create permission is claimed. The ground is that the admitted schema blocks a resolved manifest only on *material* Unknowns (`product_topology.schema.yaml:511`), and the pack itself asks for publication-only facts to be kept separate from product-resolution requirements (`pack-v0.4/evidence/REALIZATION-GAPS.md`, G05). This is a proposal for the Cog semantic owner, not a deletion.

### Product-owned residual — realization not yet performed (items 5, 8)

| Part | Evidence | Owner |
|---|---|---|
| RS U05: realized payload | semantic-only seed (RS `/repository_structure/rules/0`) | Cog implementation lane (W4) |
| gate `repository_structure_realized` | `compiler.py:1388-1395` requires the declared `src/` and `tests/` to exist, and they do not exist in the seed | Cog implementation lane (W4); depends on DECISION-1 |

Of the listed classes, the nearest is a local-spec gap, but the spec itself is correct and nothing in it needs to change. The gate clears when W4 realizes the roots. It cannot be cleared by an edit.

### Derived (item 9)

`unresolved_hard_semantic_gaps_empty` is `len(unresolved) == 0` (`compiler.py:2584`). It clears only when items 1–7 do.

### Product architecture DECISION (item 5)

**DECISION-1 — Python build backend (RS `/packaging/build_system: unknown`).** Admitted law requires the backend to be resolved by an authority and gives no default (`.github@95015fcb binding_catalog.yaml:103-131`: `build_backend_and_build_requirements_must_be_authoritatively_resolved`, `existing_pyproject_bytes_have_no_authority_or_preservation_privilege`).

| Option | Evidence |
|---|---|
| A. `setuptools.build_meta`, src layout | Factory birth fixtures: `l9-repo-template@f621f95 tests/integration/test_new_repo_local_birth.py:663`, `tests/integration/test_v2_payload_birth.py:113`. Factory `pyproject.toml:3`. Compiler `pyproject.toml:3`. |
| B. `hatchling.build` (`hatchling>=1.25`) | Donor `l9-cognitive-runtime@50621935 pyproject.toml:1-3` |

**Recommended: A.** It is the backend the factory's own birth tests exercise, so it adds no new factory-compatibility variable to a birth path already blocked by #82 and #83. Keeping B would only preserve donor packaging, which has no preservation privilege under the rule above and which the campaign says not to modernize wholesale. Either way, the owner writes the value into RS `/packaging/build_system` and rebinds the digests. The accepted value spelling is itself governed by the RepositorySpec schema, whose owner is unresolved (global meaning gap above). Candidate-0.3 therefore leaves `build_system: unknown`.

D3 (repo class) is pending under the pack's own decision lock. It is not one of these 9 items and is outside this denominator.

## Candidate-0.3 successor (proposal only — the pack is unchanged)

- Diff: [`UNKNOWNS/candidate-0.3.diff`](UNKNOWNS/candidate-0.3.diff). It is generated reproducibly by [`UNKNOWNS/successor.py`](UNKNOWNS/successor.py): `python3 -I UNKNOWNS/successor.py pack-v0.4/semantic-source <empty dir>`.
- Edits:
  - It narrows PT U03, PT U04, RS U03, RS U05 and WS U04 to their unresolved remainders, each naming its owner issue.
  - It moves the publication-only U02R remainder to RS `non_material`.
  - It bumps the three `current_revision` / `revision_ref` labels from `candidate-0.2` to `candidate-0.3`.
- It makes no behavioural, boundary, identity or witness change.

**Raw-digest rebinding implied:**

| Root | candidate-0.2 | candidate-0.3 |
|---|---|---|
| PT | `sha256:ad01c86c32abc52767d72e96e6b05eefd7d42de01bea55f06b707379c328531d` | `sha256:176829c4f982d1e3eb2ddf00c8607b9cb0c3cf18aa05bc50275d7a1db14dec1b` |
| RS | `sha256:23a408eb…2833` | `sha256:ed0615abfed3bd3039ade6606f006dd71f40686cf0ccbb99c2326836edcea82a` (RS `/product_binding/topology/digest` rebound to the new PT digest) |
| WS | `sha256:71b294d6…b5b9` | `sha256:408345d6c99114a761ca1f457575e5a3a117ec82b21dc17a62bbf05832fd6093` |

The pack's `capture.yaml` and `SHA256SUMS.txt` would need the same rebinding by their owner. Native check in scratch, using the same engine, authority and harness as W2:

| Run | Inputs | lock / build | Result |
|---|---|---|---|
| `UNKNOWNS/run5-successor` | candidate-0.3 | 0 / 2 | `product_topology_exact_binding_current: true`. 6 material Unknowns, the narrowed texts verbatim, plus the same 2 gate failures. |
| `UNKNOWNS/run6-stale` (negative control) | candidate-0.3 PT/WS with RS still bound to `ad01c86c` | 0 / 2 | adds `resolved_manifest_gate:product_topology_exact_binding_current` and `source_product_topology_valid`. The rebinding is load-bearing. |

The whitespace hooks normalized the readable stdout and cmd copies, exactly as in W2. The raw bytes are in `UNKNOWNS/raw-outputs.tar.gz`, with hashes in `UNKNOWNS/raw-outputs.sha256`.

Not run: W01–W14, factory, birth. Nothing was written to `.github`, l9-repo-template, l9-conformance or the donor.
