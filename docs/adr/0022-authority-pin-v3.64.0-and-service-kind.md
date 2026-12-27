# ADR-0022: Authority pin at Semantic Foundation v3.64.0, and what a Service must declare

## Status

Proposed. Source: campaign SCE-FULL-PRODUCT-REALIZATION-01, 2026-12-26.

## Context

- `.github` #469 (v3.64.0) admits the ProductKinds `service` and `website`. The owner's record is issue comment
  8080461017; the merge `bd9cf664` holds the signed `semantics/` tree `c9961be4`.
- Its ADR-059 says that until the compiler enforces the topology rules of a Service, only a reviewer does.
- It admits no target binding for a Service, and the one for a Website states that its realization is unknown.

## Decision

1. **The pin moves to `bd9cf6641f8cd11837c5abce220381539e862227`.** `1a98aa83` (v3.63.0) becomes a historical
   replay with its own bytes of the six catalogs that change. Evidence:
   [PIN-MOVE.md](../evidence/authority-pin-v3.64.0/PIN-MOVE.md).
2. **The two archetype catalogs are pinned.** A derived lock takes the one of its own kind and no other.
3. **A kind's own `requires` blocks a product that does not declare it.** `declared_operated_endpoint` needs
   `consumption.public_entry_modes`. `declared_authentication_contract` needs `security.authentication_contract_refs`,
   each listed under `contracts`. The product stays unresolved and the report names the field. This is read from the
   catalog, never from the name of the kind, so a Node, a Dependency and a Website are not touched.
4. **No binding is invented for a Service.** `package-build` refuses with `UNRESOLVED_REFERENCE`, as it did for every
   kind without a binding.

## Not enforced

- That the authentication contract names every public path, and that every invoked L9 product is listed with
  `invoke`. A topology does not hold what these compare with. They stay with the reviewer.
- `birth-closure` reads an inbound adapter of any kind but Node as Gate exposure. A Service is refused before that,
  because it has no binding. The rule has to change with the binding, not before.

## Consequences

- Existing products do not change. Between the two pins only the revision, the re-vendored catalogs' digests and the
  digests derived from them differ.
- A lock at v3.63.0 replays byte-identically. `--authority-root` verifies a lock against the current pin only, so a
  command that uses it needs a new lock.
