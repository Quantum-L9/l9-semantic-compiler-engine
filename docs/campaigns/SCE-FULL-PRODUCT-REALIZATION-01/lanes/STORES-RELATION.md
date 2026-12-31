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

## Spec (acceptance)

- AC-1: a package of a product named only with `invoke`, or only with `provide_to`, is refused by name with nothing written, in every command
  that takes `--consumed-package`.
- AC-2: `compose`, `integrate`, no relation, and a product named twice of which one entry allows a local use build as before.
- AC-3: the files a build writes keep their bytes for every product that is still accepted. The relation and the kind stand in the command
  output and not in a manifest or receipt.
- AC-4: the output names kind and relation of each consumed product; an unstated kind is never guessed. The shape of an output is only
  extended where `--consumed-package` was given.
- AC-5: the help text is true for integrity and origin, and a test holds it.
- AC-6: each new check fails its test when it is taken out. Existing tests pass, slow modules that this change touches included, and no
  refusal or assertion is weakened.
- AC-7: the table of D1 to D3 in FOUNDATION-REQUESTS.md says what is repaired, once #290 is on main.
