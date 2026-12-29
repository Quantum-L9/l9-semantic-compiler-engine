# ADR-0031: An outbound adapter generated from a composition

## Status

Proposed. Source: campaign SCE-FULL-PRODUCT-REALIZATION-01, 2026-12-29. Closes SCE-FPR-B16. Replaces item 8 of ADR-0030.

## Context

- A product that calls another compiled product in the same process needed a handwritten adapter: one method for each
  operation that calls a function and restates its answer.
- Foundation v3.66.0 lets an outbound adapter declare that instead: `composition` names the product, and for each operation
  the surface, the request and what every outcome of the surface means to the port.
- Since ADR-0029 a package carries the behavior documents such a declaration is checked against.

## Decision

1. **`passes/adapter_composition.py` judges the declaration in the product build.** It has the 16 refusals and 2 unresolved
   codes of `adapter_composition_resolution`. A refusal makes the topology invalid. An unresolved code leaves the adapter an
   open obligation, and every surface that calls its port with it.
2. **It reads documents only.** The operations come from the product's own behavior contracts, the outcomes from the ones the
   package attests and carries. While a behavior contract of the product is refused, no composition is judged.
3. **ImplementationIR v4 records the declaration and what the package attests.** The rules compare it with the manifest, with
   the package the manifest was resolved against, and with the judgement of the build. Another package makes it stale.
4. **The HTTP service generates the adapter.** One module and one class without state for each such adapter, constructed by the
   composition root and never given to it. It adds no condition, default, retry or outcome. An outcome the declaration does
   not name raises, and the calling behavior treats that as no answer.
5. **No other binding generates one.** Under any other the adapter is unresolved, as it was refused before.
6. **An older revision has no such field**, and a replay keeps it descriptive.

## Consequences

- `require_no_composition` is gone. A composition is judged or left open, never ignored.
- A package compiled before ADR-0029 carries no document, so a surface of it stays unresolved until it is compiled again.
- The provider's package has no `py.typed` marker, so strict type checking of the consumer reports its import as untyped. A
  handwritten adapter has the same finding.
- Advertising-Bot can replace `decisions_adapter.py` by its declaration. That is the product's change.
