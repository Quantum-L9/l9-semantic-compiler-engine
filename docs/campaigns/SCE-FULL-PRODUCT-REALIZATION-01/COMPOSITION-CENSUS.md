# What composes today

Work package C7, first part. Measured at `4828e6a`, Foundation v3.67.1. Nothing under `src/` was changed for it.

**Two answers.** Between products, composition works at every depth tried: each layer is compiled against the packages below it,
bound by digest, and runs on them. Between the stages of one product it exists only inside one command: no command can be
given what an earlier one wrote.

Classes: **consumed** (the successor opens and verifies it), **disconnected** (nothing reads it), **unsupported** (refused, or no
way to give it), **blocked** (a law or another owner decides).

## 1. The stages of one product

All functions are in `product/compiler.py` unless a file is named. A dependency and a service take the same path through
the first six rows; where they differ, the row says so.

| Boundary | Producer | Consumer | Contract and pins | What is verified | Class |
|---|---|---|---|---|---|
| Store declaration to source | `port-realize`: `compile_port_realizations`, `write_port_realizations` (`passes/port_realization.py`) | `compile_package`: `verified_port_realizations` | `l9.port-realizations/v1` declarations into generated modules in the product's own source | The file on disk equals what the declaration generates now | consumed. Service only in practice; a product without stores has none |
| Lock to every build | `product-lock`: `generate_product_lock` | `compile_product`, `compile_implementation`, `compile_package`, `compile_repo_contracts`: `_load_authority_lock`, `_pinned_catalog` | The Foundation revision and the digest of each catalog | Bytes against the pin of the revision; labels against the bytes | consumed |
| Product build to implementation build | `compile_product`, `write_product_build` | in memory `compile_implementation(build)`. **On disk: nobody** | `l9.product-manifest/v1` and three IR files | In memory the resolved-manifest gate. No function verifies the written files | consumed in one command, **disconnected** between two |
| Implementation build to package build | `compile_implementation`, `write_implementation_build` | in memory `compile_package`: `_verified_package_implementation`. On disk only its own writer: `verify_implementation_build` | `l9.implementation-ir/v3` (dependency), `/v4` (service), receipt, residuals | Receipt, digest and all IR rules, before the package is made | consumed in one command, **disconnected** between two |
| Package build to closure of the same product | `compile_package`, recorded by `package-build --stage-store` (`record_package_stage`) | `birth-closure --stage-store`: `reuse_package_stage`. Without the option, `compile_dependency_conformance` (`product/dependency_closure.py`) calls `compile_package` again | A stage checkpoint (`engine/stages.py`, ADR-0043) with the manifest and receipt of the package | Every input by digest: source, declarations, authority revision, compiler version, consumed packages. Then the package against its own evidence | **consumed** when the store is given (CORE-C7B3); otherwise made twice, with the same bytes. The written `package/` folder itself is still read by no command of the same product |
| Any stage to `repo-contracts` | `compile_product` | `compile_repo_contracts`; the closure calls it from `_birth_package` | The compiled documents | `check_repo_contracts` compares written files | **disconnected**: it starts from source |
| Closure to conformance | `compile_birth_closure`, `write_birth_closure` (`product/birth_closure.py`) | the runner of l9-conformance | `l9.conformance-closure/v3` | By the runner: schemas, digests, records, imports | consumed, by another product |
| Closure to strict acceptance | `birth-closure --birth-ready` | dependency: `verify_package_birth_ready`. Service: `judge_service` | Birth requirements | dependency: each obligation. Service: each admitted requirement as fulfilled, missing or not decidable | dependency consumed in memory; service always refused, because no admitted rule defines readiness (RC-6, ADR-0044) |

A node takes `compile_node` with `_verified_implementation` in place of the package rows. Since 2027-01-01 its node build is handed
to its closure as a package build is (`record_node_stage`, `reuse_node_stage`), and its declared adapters are held to their
declarations as in the first row. The other places are disconnected as for a package.

### Consequence for the later lane

- The checks a stage needs before it trusts its predecessor exist already for the implementation model and for the package.
  What is missing is a way to hand the files over. The product model has no check of its written files yet.
- `implementation-build` had no `--consumed-package` (RC-5), so for a product that composes it judged less than
  `package-build` does. **Corrected by [NODE-C7B2](lanes/NODE-C7B2.md):** with the package it writes the files
  `package-build` writes for its implementation stage.
- **Resumable stages exist in one place:** `engine/stages.py`, used by `engine/compiler.py` for the projection pipeline
  (`compile`, stages P3 to P10). `StageCheckpointStore` keeps each stage by digest, and
  `StageCheckpointSession.try_reuse` accepts one only for the same input, subject, profile, authority, compiler version,
  dependency closure and predecessor receipt. `resume_profile.mode: reuse` turns it on. `REUSABLE_STAGE_REFS` names the
  stages; no stage of the product build is among them. This is the mechanism to extend. CORE-C7B3 extended it to the
  package build (ADR-0043); the product model and the implementation build remain (RC-10).

The openings and seconds of each stage are in MEASUREMENTS.md of the campaign pack, taken at this same revision, and were
not taken again.

## 2. Between products

| Boundary | Consumer | What is verified | Class |
|---|---|---|---|
| Package to `product-build`, `package-build`, `implementation-build` and `node-build` | `compile_product`: `verify_package_build`, then `resolve_consumed_packages` (`product/consumed_packages.py`) | Every byte and digest; relation, capability, contract, exact version, authority revision | consumed |
| Package to closure | `_bind_consumed` (`product/dependency_closure.py`) | Also: what a package was itself built against is bound under the same record | consumed |
| Behavior documents to a generated adapter | `_adapter_compositions`, `compose` (`passes/adapter_composition.py`) | 16 refusals of the admitted law | consumed, service only |
| Package to `repo-contracts` and `node-build --birth-ready` | none | Nothing: the argument is refused before the path is read (`consumed_package_not_expressible`). The contracts are the same bytes with and without a package, and the closure of a node has no field for one | **unsupported**, refused by name |
| Port adapter of a dependency | handwritten source, bound by `implementation_ref` | That the source exists and fits | **blocked**: `python-dependency-package@2` says adapters are "not regenerated". Owner: Quantum-L9/.github |

## 3. Depth

| Fixtures | Greatest depth shown |
|---|---|
| Synthetic | **Six packages in a chain**, each decision generated and reading the one below, then the closure of the last. A chain of three was also judged by l9-conformance 0.5.1: its case passes and both lower packages were imported from their bound bytes. No limit was found; more were not tried |
| Engagement-Bot | **Three generated layers**, measured on 2026-12-31: core package, service closure, conformance receipt |

Two things bound the depth of *generated* composition, and both are law, not defects:

- A generated adapter reaches only a surface without ports (`composition_surface_not_composable`,
  `product_topology.schema.yaml#adapter_composition_resolution`). A service can compose the lowest layer and not one that
  asks another. Owner: Quantum-L9/.github.
- In a dependency the few lines that connect one layer to the next are its own source. They are not in its compiled package,
  so every consumer writes them for each layer below it, and must consume all of those layers.

## 4. The proof matrix

`T:` is a test in [test_recursive_composition.py](../../../tests/test_recursive_composition.py). `OBS-n` is printed by
`python tests/composition_observations.py` (about half a minute).
The rows about the defects of section 5 say what is true since their correction on `f5bd4e84`
([ADR-0042](../../adr/0042-products-that-do-not-compose-together.md)).

| Experiment | Observed | Shown by | Class |
|---|---|---|---|
| Two layers | Digest in manifest, receipt and closure | `T: each_layer_binds_exactly_the_packages_below_it` | supported |
| Chain of three, and of six | Every layer changes the answer and declines on its own | `T: a_chain_of_three…`, `six_layers…` | supported |
| Shared dependency | Bound once; both paths answer; a change on one path leaves the other | `T: a_shared_dependency…`, `a_change_on_one_path…` | supported |
| Changed upstream rule | Every descendant, and the package inside a finished closure, is refused against it | `T: a_changed_rule_makes_every_descendant_stale` | supported |
| Rebuild in order | The change arrives through both branches. The caller chooses the order; the compiler rebuilds nothing by itself | `T: a_rebuild_in_order…` | supported, by hand |
| Unrelated build | The same bytes from another folder and commit | `T: the_same_inputs_give_the_same_bytes_elsewhere` | supported |
| Missing transitive package | Closure refused and the package named. `package-build` accepts it: nothing it was given disagrees | `T: a_closure_needs_the_very_package…`, `T: a_shared_package_nobody_gave…` | supported in the closure |
| Shared package in two builds or versions | Refused by every build, with each digest and the branch that brought it, also when the package itself is not given | `T: two_builds_of_a_shared_package…` | supported (was defect 3) |
| Missing direct package | Built and closed, reported with `provided_by: null` | `T: a_missing_direct_package…`, OBS-4 | supported as decided (ADR-0025, point 3); see section 7 |
| Tampered artifact, missing or stray file | Refused before anything is written | `T: a_damaged_package…` | supported |
| Stale manifest | Refused, also when the evidence is whole and of another build | `T: the_evidence_of_another_build…` | supported |
| Incompatible version or contract | Refused with the problem named | `T: a_package_that_does_not_fit…` | supported |
| Incompatible authority | Refused | `tests/test_consumed_packages.py` (`package_was_compiled_at_another_authority_revision`), on a changed record; not with a package of another release | supported, unproven end to end |
| One package twice, two builds of one product | Refused | `T: a_package_that_does_not_fit…` | supported |
| Two products that provide one contract | Refused with both named, unless the composition of an adapter names the one that is meant; then the report names that one | `T: two_products_that_provide_one_contract…`, `T: a_composition_says_which…` | supported (was defect 1) |
| Two packages with one import name | Refused by every build, with both named | `T: two_packages_with_one_import_name…` | supported (was defect 2) |
| Two packages with one distribution name | Refused by every build, with both named; two spellings of one name are one | `T: two_packages_with_one_distribution_name…` | supported (was defect 4) |
| The packages in another order | The same verdict, and the same bytes | `T: the_order_of_the_packages_changes_no_byte`, and each of the four rows about defects | supported |
| Own source under a consumed name | Refused | `tests/test_composed_closure.py` | supported |
| Cycle | Each half builds over an older build of the other; no closure binds both | `T: a_cycle_has_no_closure` | supported in the closure |
| Binding that generates no adapter | The port and the adapter stay open: `package-build` names both and writes no package | `T: a_binding_that_generates_no_adapter_leaves_it_open` | supported |
| Composed surface that needs a port | Refused | `T: a_service_composes_no_layer_that_needs_a_port_itself` | authority-bound |
| Partial output, unavailable provider | Not run: C3 owns partial output | | unproven |
| Stage given a verified, tampered or foreign predecessor of its own product | No command takes one | section 1 | unsupported (RC-10) |

## 5. Defects

Found by this census and corrected by the first part of C7B in `product/consumed_packages.py` (ADR-0042). None is open. What each one
did before:

1. **Two providers of one contract.** `required_capabilities` kept the last record per capability, so a product could be
   reported as provided by one it never calls.
2. **One import name twice.** `_bind_consumed` compared a consumed name with the product's own packages and not with the
   other consumed ones. Which module ran then depended on the order of the path. l9-conformance 0.5.1 refused that closure
   (`import_package 'layer_alpha' is bound twice`).
3. **A shared package at two versions.** `package-build` accepted a branch that was built against another build of the
   package given beside it. Only the closure refused it, one stage later, and a consumer that builds no closure never heard it.
4. **One distribution name twice.** Found with the correction of the others. Every build accepted it, and one pin in
   `runtime_dependencies` stood for both products. l9-conformance refuses that closure as well.

## 6. Open questions for Quantum-L9/.github

1. **May the package of a service be consumed in process?** It is accepted today (OBS-5). The law of the kind says that a service is
   used at an endpoint it operates, and no admitted rule says anything about its package.
2. **Does a consumed package have to prove where it comes from?** Verification shows integrity and not origin (OBS-6): a package
   whose rule was edited and whose digests were all written again is accepted. It has another digest, so everything
   already built on the true one refuses it.

## 7. A recorded decision to know

A closure can be written for a product that cannot run, when the package its code calls was not given (OBS-4). ADR-0025, point 3,
decided that it is reported and not refused. The report says it; the closure does not.
