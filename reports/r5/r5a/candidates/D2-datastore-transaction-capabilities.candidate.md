# CANDIDATE: D2 — datastore transaction capability semantics and provider bindings

> **Status: CANDIDATE. NOT ADMITTED. No authority.** The owner is `Quantum-L9/.github` (`technology_capabilities.yaml`, `binding_catalog.yaml` provider family). The compiler does not consume this file.

## Gap

At `.github@dcd9d009`:
- `technology_capabilities.yaml` L228-239 gives `mongodb` the undefined token `transactions`. No isolation, durability or commit-ambiguity capability is declared.
- The `provider` binding family has zero entries.
- `RequiredCapabilities(StateStorePort) ⊆ ProviderCapabilities(mongodb)` therefore cannot be evaluated.
- `binding_catalog.yaml` and `technology_capabilities.yaml` make an unknown capability `incompatible_until_resolved`.

Evidence: `../sufficiency_and_irreducibility.md` §3 D2 and §4.

## Minimal proposal (exact token set is an owner decision)

1. **Define the existing tokens.** `transactions` becomes atomic multi-record commit with all-or-nothing visibility. `conditional_updates` becomes compare-and-set on a declared predicate.
2. **Add provider-neutral tokens:**
   - `snapshot_isolation` or `serializable_isolation` (the second is already listed for postgresql)
   - `majority_durable_commit`
   - `commit_outcome_unknown_signal`
   - `server_authoritative_time_in_predicates`
3. **Admit at least one `class: provider` binding entry per datastore that is actually used.** Each entry maps those tokens to verified provider facts and carries a live-conformance obligation.

## Rules

- A provider binding does not become a semantic owner. This is already law: `binding_catalog.yaml` `provider_does_not_become_semantic_owner`.
- A token is satisfied only by a live conformance receipt, never by a provider name. An in-memory store proves nothing about provider transactions.

## Second Node (constructed)

Any Node persisting immutable decisions on `postgresql` needs the same facts. It needs none of State's semantics.

## Scope

Irreducible for a mechanical provider-compatibility proof and for generated provider adapters. Not needed for a `bound` `MongoStateStore`. Live replica-set conformance (`docs/MONGODB_RUNTIME.md` L138-155 in State) is mandatory either way. That is R5-C.
