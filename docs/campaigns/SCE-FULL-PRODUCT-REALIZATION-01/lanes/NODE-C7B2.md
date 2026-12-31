# NODE-C7B2: every build command judges a composed product with its packages

Brief-SHA256: 032e80c5d9517ee83842680e1203c686d7ecc4796c6a3c7e5efe6a33a302fc58

Second part of work package C7B (RC-5). Base: `8306225`, with #284 to #288. The census is
[COMPOSITION-CENSUS.md](../COMPOSITION-CENSUS.md).

## Dispositions

| Command | On main | Now |
|---|---|---|
| `implementation-build` | No `--consumed-package`. A synthetic service that composes has 4 blockers; `package-build` with the package has none | **Uses it.** The files it writes are the files of `package-build`'s implementation stage, and the report names the package and its digest |
| `node-build` | No argument. A guard that a consumed behavior decides stays open | **Uses it.** The ProductManifest under `product/` holds the package and its digest, and the node is bound to that manifest |
| `node-build --birth-ready` | No argument | **Refuses it**, `consumed_package_not_expressible`: the conformance closure of a node has no field for a package. `birth-closure` refuses it for a node for the same reason |
| `repo-contracts`, also with `--check` | No argument | **Refuses it**, `consumed_package_not_expressible`: the contracts and documents record nothing of a package and are the same bytes with and without it |

One edit lies outside the paths of this lane, granted by the CTO (SCEF-M79): `verify_package_build` in
`product/compiler.py` loads the receipt and the manifest of a package. When one is missing or cannot be read, it now
refuses with `UNSATISFIED_PRECONDITION` and names the path. On main `package-build`, `product-build` and every other
reader of a package ended there with a traceback.

## Decisions

1. **A node may consume a package.** `product_kinds.yaml` says that a dependency is consumed "inside another product's
   runtime boundary" and names no kind of that product. An adapter of a node is still not generated from a composition,
   because no node binding maps one: the port stays open, as the census says.
2. **`repo-contracts` refuses instead of accepting in silence.** Accepting would change nothing in the output, and the
   caller would believe that it had. A test compares the bytes with and without a package. When it fails, there is
   something to take a package for.
3. **The two refusals come before the path is read**, as in `birth-closure`. They say the same for a missing package and
   for a sound one.
4. **One resolution.** Argument, output guard, `compile_product` and the reported composition are the ones `package-build`
   uses. No second way to resolve a package was added.
5. **`implementation-build` checks its output folder only when a package is given.** Without the argument it never did, and
   that is unchanged.
6. The capability of a public surface is judged where the surface is published
   (`require_public_surface_capabilities`), so `implementation-build` still does not judge it.
7. **A refused `implementation-build` or `node-build` repeats the product build with the package** for its partial output
   (docs/adr/0040), so the partial model names what the product was judged against.

## Acceptance

- **AC-1** `test_implementation_build_judges_what_package_build_judges`: a dependency, a service, and a service with one
  more open port. Files, blockers, diagnostics, residual obligations and consumed packages are equal.
- **AC-2** `test_a_node_is_built_against_the_package_and_records_its_digest`, `test_a_birth_ready_node_refuses_a_package`,
  `test_repo_contracts_refuses_a_package`.
- **AC-3** `test_a_package_that_does_not_fit_is_refused_as_package_build_refuses_it`: missing, damaged, with edited
  evidence, stale and foreign. `implementation-build` and `node-build` print the report of `package-build` and write
  nothing. `repo-contracts` refuses every package for its one reason and writes nothing.
  `test_a_package_without_readable_evidence_is_a_typed_refusal` runs the granted edit through all four commands.
- **Partial output** `test_a_refused_implementation_build_leaves_what_package_build_leaves`: the same document, model and
  modules as `package-build`, apart from the command's name.
- **Two providers** (ADR-0042) `test_the_reports_tell_two_providers_apart_by_their_packages`: an accepted product over two
  packages that only the packages tell apart. Both commands hand the package directories to both of their reports, in
  either order; the records alone would leave the provider open.
- **AC-4** Five synthetic products (two dependencies, a provider, a composed service, a node) through six commands without
  the argument, with the source of the merged base and of this branch: exit code, output and every written byte are the same.
- **AC-5** The rows on RC-5 in sections 1 and 2 of the census.
- **AC-6** See the pull request for the modules that ran.

No real product was compiled. The numbers of RC-5 for the real service (15 blockers, 20 guards) were not taken again.
