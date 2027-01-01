# SCE-FULL-PRODUCT-REALIZATION-01: STORES-RELATION

Brief-SHA256: 6cdaae16f31bb54e56b1925e6e94449d9cb75904c11a14ae91960fa5ea430290

A consumed package is judged by the relation the product declares, and the output says what was consumed. Repairs D1, D2 and D3 of
FOUNDATION-REQUESTS.md (pull request #290).

## Which relation excludes a package

`vocabulary.yaml`, `terms.product_relationship`, at `Quantum-L9/.github@d00784301547a2e3fd97ff2fbb36b22093d7deff`. The definition: "Declared
directed relationship between two L9 products preserving product boundaries, consumption direction, capability references, contract
coordinates, and authority separation."

| Relation | What the vocabulary says | A package of a product named only so |
| --- | --- | --- |
| `invoke` | "Remote capability consumption of an independently running product." | Refused. The capability is used where the other product runs, so nothing of it runs in this one. `product_topology.schema.yaml`, `adapter_composition_resolution.package`, says the same: "whose relation is not invoke, which is a remote call" |
| `provide_to` | "Declaration that a product exposes a capability or contract intended for another product or product family." | Refused. This product is the one that exposes, and the named one is the other product. The entry says who may use this product and says no use of the named one |
| `compose` | "Local composition of an installable product inside a consumer runtime." | Accepted |
| `integrate` | "Explicit integration across a declared public contract without implying ownership transfer." | Accepted as before: open (R11) |
| none, or another word | nothing | Accepted as before: open (R11) |

A product may be named more than once. One entry that is not `invoke` or `provide_to` is enough.

## Where the kind comes from (SCEF-M130)

No package states its kind. Every package names its target binding, and the binding catalog of the pinned authority says which kind that
binding applies to (`applies_to.product_kind`). The package was compiled at the same revision, or it is refused. So the output has the kind
of that entry and `kind_from: target_binding`. An entry with no kind, with several, or none at all gives `not_stated` twice. A catalog
that cannot be read gives `not_readable` twice. The name of a
binding decides nothing.

```yaml
consumed_products:
- product_ref: example.order-service
  relations: [compose]
  target_binding: l9.binding/python-http-service@1
  kind: service
  kind_from: target_binding
```

## Spec (acceptance)

- AC-1: a package of a product named only with `invoke`, or only with `provide_to`, is refused by name with nothing written, in every command
  that takes `--consumed-package`: `product-build`, `package-build`, `implementation-build`, `node-build` and `birth-closure`, each tested by
  itself. `repo-contracts` refuses every package already.
- AC-2: `compose`, `integrate`, no relation, and a product named twice of which one entry allows a local use build as before.
- AC-3: the files a build writes keep their bytes for every product that is still accepted. The relation and the kind stand in the command
  output and not in a manifest or receipt.
- AC-4: the output names kind and relation of each consumed product; an unstated kind is never guessed. The shape of an output is only
  extended where `--consumed-package` was given.
- AC-5: the help text is true for integrity and origin, and a test holds it.
- AC-6: each new check fails its test when it is taken out. Existing tests pass, slow modules that this change touches included, and no
  refusal or assertion is weakened.
- AC-7: the table of D1 to D3 in FOUNDATION-REQUESTS.md says what is repaired, once #290 is on main.

## Evidence

Run on 2026-12-31 and 2027-01-01, on main `c0f6413f`. Tests are in `tests/test_consumed_relation.py`. Synthetic products only.

| AC | Shown by |
| --- | --- |
| The defect | On main `8306225a`, before the change: `product-build`, `package-build` and `birth-closure` of a product that names the provider with `invoke` alone, and with `provide_to` alone, end with exit 0 |
| AC-1 | `test_a_product_named_for_no_local_use_gives_no_package`: three sets of relations in five commands. Without the package the same product builds |
| AC-2 | `test_every_other_relation_builds_and_the_output_names_it`: six sets of relations in five commands |
| AC-3 | Packages and closures of a chain of three, a chain of six and a shared dependency: 145 files, the same bytes from the compiler of main and from this one. No file of a build holds the new key |
| AC-4 | The same test; `test_the_package_of_a_service_is_told_apart`; `test_the_kind_is_the_one_the_catalog_states_and_never_the_name`; `test_an_output_without_a_consumed_package_has_its_old_shape` |
| AC-5 | `test_the_help_says_what_is_checked_and_what_is_not` |
| AC-6 | 17 changes, each one taking a check out or turning it round, one of them for each command that could leave the kind out: every one fails a test. 385 tests of 13 modules that this touches pass, and the composed case of `test_dependency_closure_runner` with l9-conformance. The full suite was not run here |
| AC-7 | The table of D1 to D3 and the "until then" of R11, R12 and R13 in [FOUNDATION-REQUESTS.md](../FOUNDATION-REQUESTS.md) |

## To know

- **No fixture was changed.** The one that names `invoke` (`tests/fixtures/http-service/adapter-composition.yaml`) expects a refusal already.
- **Lines in `cli.py`** outside the two functions of the brief: the authority lock as one more argument in the five calls of `_composition`
  (SCEF-M130).
- **The catalog is not readable only when it changed after the build, except in `node-build`.** That command reports what it consumes
  before it asks for a binding. With a catalog that was damaged from the start it prints `not_readable` and then refuses with
  `UNRESOLVED_REFERENCE` (`test_node_build_tells_of_a_catalog_damaged_from_the_start_and_then_refuses_it`; found by the audit of #293).
  The rest of this entry is about the other commands. This record first said that a lock without the catalogs of Stage 14
  can still build a product. No such build was found. Without a consumed package the product stays unresolved (exit 2). With one, the package
  is refused: a lock that lacks a catalog has no revision that the package could match (tried for each of its 15 catalogs), and so has one
  with a damaged catalog (tried for the three of Stage 14). So there `not_readable` is for a file that changed between the build and its report.
  It refuses nothing, because the files are written by then
  (`test_a_catalog_that_changed_since_the_build_is_told_and_refuses_nothing`).
- **A relation that is no text**, such as a list with `invoke` in it, is accepted like an unknown word, and the output shows it as it stands.
  The topology schema gives an entry no shape, so no rule says that it is wrong (R11).
- **ADR-0023 has a table of what is resolved against what.** The row of the relation was added by lane TRIAL-IDENTITY.
